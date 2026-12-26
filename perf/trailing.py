"""Compare the unmodified vs0050 event loop with a P0-only Numba scan."""
import ast
from pathlib import Path

import numpy as np
import pandas as pd


def oracle():
    path = Path("research/vs0050.py")
    tree = ast.parse(path.read_text())
    build = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "build")
    loops = [node for node in build.body if isinstance(node, ast.For)
             and ast.unparse(node.iter) == "enumerate(zip(ti, ji, R.kind.values))"]
    if len(loops) != 1:
        raise ValueError("Review the upstream event loop before benchmarking")
    tree = ast.parse("""
def exact(C60, Ov, Onext, lockn, bidx, ti, ji, kind):
    N = len(C60)
    R = SimpleNamespace(kind=SimpleNamespace(values=kind))
    yt = np.full(len(ti), np.nan)
    bt = np.full(len(ti), np.nan)
    return yt, bt
""")
    tree.body[0].body.insert(-1, loops[0])
    from types import SimpleNamespace
    env = {"np": np, "SimpleNamespace": SimpleNamespace}
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), env)
    return env["exact"]


def linear(C60, Ov, Onext, lockn, bidx, ti, ji, kind):
    """Whole-window validation is required even after the first stop."""
    N = len(C60)
    yt = np.full(len(ti), np.nan)
    bt = np.full(len(ti), np.nan)
    for i in range(len(ti)):
        t, j, k = ti[i], ji[i], kind[i]
        if k == 0:
            continue
        horizon = 20 if k == 1 else 60
        entry = Onext[t, j]
        if not (entry > 0) or lockn[t, j] or t + horizon + 1 >= N:
            continue
        peak = -np.inf
        hit = -1
        missing = False
        for q in range(t + 1, t + horizon + 1):
            close = C60[q, j]
            if np.isnan(close):
                missing = True
                break
            if close > peak:
                peak = close
            if hit == -1 and close <= 0.9 * peak:
                hit = q
        if missing:
            continue
        if hit != -1 and hit < t + horizon:
            exit_price = Ov[hit + 1, j]
            if not (exit_price > 0):
                exit_price = C60[hit + 1, j]
            bb = bidx[hit] / bidx[t]
        else:
            exit_price = C60[t + horizon, j]
            bb = bidx[t + horizon] / bidx[t]
        yt[i] = (exit_price / entry - 1) * 100
        bt[i] = (bb - 1) * 100
    return yt, bt


def assert_pair(expected, actual):
    for left, right in zip(expected, actual, strict=True):
        np.testing.assert_array_equal(np.isnan(left), np.isnan(right))
        np.testing.assert_array_equal(left, right)


def cases():
    C = np.full((85, 10), 100.0)
    O = C.copy()
    lock = np.zeros_like(C, dtype=bool)
    C[4:, 0] = 90
    O[5, 0] = 93
    C[20, 1] = 90
    C[5, 2] = 89
    C[6, 2] = 87
    O[6, 2] = 0
    C[5, 3] = 89
    C[17, 3] = np.nan
    lock[0, 4] = True
    O[1, 5] = np.nan
    C[10, 6] = np.inf
    C[60, 7] = 89
    O[61, 7] = 76
    C[4, 8] = np.nextafter(90.0, np.inf)
    C[5, 8] = np.nextafter(90.0, -np.inf)
    O[5:7, 8] = [81, 82]
    ti = np.array([0] * 10 + [64, 63])
    ji = np.array(list(range(10)) + [9, 9])
    kinds = np.array([1, 1, 1, 1, 1, 1, 2, 2, 1, 0, 1, 1], dtype=np.int8)
    return (C, O, np.vstack([O[1:], np.full((1, O.shape[1]), np.nan)]), lock,
            np.arange(85.0) + 100, ti, ji), kinds


def inputs(scratch):
    X = pd.read_pickle(scratch / "vs0050_extra.pkl")
    K = pd.read_pickle(scratch / "vs0050.pkl")
    t = X["days"].get_indexer(K.date)
    j = X["cols"].get_indexer(K.code)
    assert (t >= 0).all() and (j >= 0).all()
    O = X["O"]
    C = pd.DataFrame(X["C"]).ffill(limit=60).to_numpy()
    Onext = np.vstack([O[1:], np.full((1, O.shape[1]), np.nan)])
    return (C, O, Onext, X["lockn"], X["bidx"], t, j), K


def names(kinds):
    return np.array(["fd", "pk", "nh"])[kinds]


def run(m, scratch):
    from numba import njit

    reference = oracle()
    candidate = njit(fastmath=False, error_model="numpy")(linear)
    data, K = m.measure("fixture_prep", inputs, scratch)
    kinds = K.kind.map({"fd": 0, "pk": 1, "nh": 2}).to_numpy(dtype=np.int8)
    n = len(kinds)
    expected = m.measure("numpy_original_full", reference, *data, names(kinds))
    # build() normalizes infinities before cache write.
    assert_pair(tuple(np.where(np.isfinite(x), x, np.nan) for x in expected),
                (K.yt.to_numpy(), K.bt.to_numpy()))
    jit = m.measure("numba_first_call_full", candidate, *data, kinds)
    assert_pair(expected, jit)
    fixture, edge_kinds = cases()
    edge_original = reference(*fixture, names(edge_kinds))
    edge_candidate = candidate(*fixture, edge_kinds)
    assert_pair(edge_original, edge_candidate)
    prices = np.array([93, 90, 87, np.nan, np.nan, np.nan, 100, 89, 82, np.nan, np.nan, 100])
    np.testing.assert_array_equal(edge_original[0], (prices / 100 - 1) * 100)
    expected_bench_index = np.array([4, 20, 5, -1, -1, -1, 10, 60, 5, -1, -1, 83])
    eligible = expected_bench_index >= 0
    base = fixture[4]
    t = fixture[5]
    np.testing.assert_array_equal(edge_original[1][eligible],
                                  (base[expected_bench_index[eligible]] / base[t[eligible]] - 1) * 100)
    for size in (min(1000, n), min(10000, n), n):
        order = np.linspace(0, n - 1, size, dtype=int)
        selected = (*data[:5], data[5][order], data[6][order])
        labels = names(kinds[order])
        for trial in range(1, 6):
            original = m.measure(f"numpy_{size}_{trial}", reference, *selected, labels)
            optimized = m.measure(f"numba_{size}_{trial}", candidate, *selected, kinds[order])
            assert_pair(original, optimized)
    return dict(events=n, edge_cases=len(edge_kinds), output=expected, parity=True)
