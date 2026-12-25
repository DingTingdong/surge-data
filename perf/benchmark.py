"""P0 worker. Run only from a clean snapshot with a fresh --scratch directory."""
import argparse
import ast
import cProfile
import functools
import hashlib
import json
import os
from pathlib import Path
import pstats
import resource
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[1]
BASE = "4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b"
sys.path[:0] = [str(ROOT), str(ROOT / "research")]


def io():
    fields = dict(line.split(": ") for line in Path("/proc/self/io").read_text().splitlines())
    return {k: int(fields[k]) for k in ("read_bytes", "write_bytes", "rchar", "wchar")}


def digest(value):
    if isinstance(value, dict):
        return {k: digest(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [digest(v) for v in value]
    if isinstance(value, (pd.DataFrame, pd.Series)):
        hashed = pd.util.hash_pandas_object(value, index=True).to_numpy()
        return dict(rows=len(value), hash=hashlib.sha256(hashed).hexdigest(),
                    types=str(value.dtypes), columns=list(value.columns) if value.ndim == 2 else None)
    if isinstance(value, np.ndarray):
        return hashlib.sha256(np.ascontiguousarray(value)).hexdigest()
    return value


class Measurements:
    def __init__(self):
        self.stages = []

    def measure(self, stage, fn, *args, **kwargs):
        before = io()
        rss = psutil.Process().memory_info().rss
        cpu, wall = time.process_time(), time.perf_counter()
        value = fn(*args, **kwargs)
        elapsed, processor = time.perf_counter() - wall, time.process_time() - cpu
        end_rss = psutil.Process().memory_info().rss
        after = io()
        self.stages.append(dict(stage=stage, wall_s=elapsed, cpu_s=processor,
                                peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                                rss_delta_mib=(end_rss - rss) / 2**20,
                                **{k: after[k] - before[k] for k in before}))
        print(f"{stage}: {elapsed:.3f}s", file=sys.stderr, flush=True)
        return value

    def wrap(self, owner, name, label=None):
        fn = getattr(owner, name)

        @functools.wraps(fn)
        def timed(*a, **kw):
            return self.measure(label or name, fn, *a, **kw)

        setattr(owner, name, timed)


def isolated_root(vs, scratch, event_kernel=None):
    path = ROOT / "research/vs0050.py"
    tree = ast.parse(path.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "make_root")
    literals = [n for n in ast.walk(node) if isinstance(n, ast.Constant) and n.value == "/tmp/root_all"]
    if len(literals) != 1:
        raise ValueError("Review upstream scratch path before running")
    literals[0].value = str(scratch / "root_all")
    build = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "build")
    targets = [n for n in ast.walk(build) if isinstance(n, ast.Call)
               and ast.unparse(n) == "np.array(sorted(U.date.unique()))"]
    if len(targets) != 1:
        raise ValueError("Review the incompatible reference-date expression")
    # On pandas 2.2/NumPy 2.3, sorting produces Timestamp objects, which
    # NumPy cannot compare to int-cast datetime64[ns] during searchsorted.
    # Match K.date's physical unit explicitly. No policy or branch changes.
    targets[0].keywords.append(ast.keyword(arg="dtype", value=ast.parse("U.date.values.dtype", mode="eval").body))
    if event_kernel is not None:
        loops = [i for i, stmt in enumerate(build.body) if isinstance(stmt, ast.For)
                 and ast.unparse(stmt.iter) == "enumerate(zip(ti, ji, R.kind.values))"]
        if len(loops) != 1:
            raise ValueError("Review the original trailing-stop loop")
        build.body[loops[0]] = ast.parse(
            "yt, bt = event_kernel(C60, Ov, Onext, lockn, bidx, ti, ji, "
            "R.kind.map({'fd': 0, 'pk': 1, 'nh': 2}).to_numpy(dtype=np.int8))"
        ).body[0]
        vs.event_kernel = event_kernel
    module = ast.fix_missing_locations(ast.Module(body=[node, build], type_ignores=[]))
    exec(compile(module, str(path), "exec"), vars(vs))


def stack_price_features(sub):
    """Probe single-level, aligned numeric panels used by this snapshot."""
    price, age = sub["c"], sub["n60"]
    panels = {}
    for name, panel in sub.items():
        raw = panel.to_numpy(copy=False)
        if (not panel.index.equals(price.index) or not panel.columns.equals(price.columns)
                or raw.dtype.kind not in "fiu" or not all(dtype == raw.dtype for dtype in panel.dtypes)):
            raise ValueError(f"Feature packing requires aligned homogeneous panels: {name}")
        panels[name] = raw
    if not price.index.is_unique or not price.columns.is_unique:
        raise ValueError("Feature packing requires unique date and code axes")
    eligible = price.notna().to_numpy() & age.notna().to_numpy() & (panels["n60"] >= 55)
    i, j = np.nonzero(eligible)
    index = pd.MultiIndex.from_arrays([price.index.take(i), price.columns.take(j)])
    return pd.DataFrame({name: raw[i, j] for name, raw in panels.items()}, index=index)


def radar_tiers_probe(radar, name):
    path = ROOT / "radar_core.py"
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "tiers")
    if name.endswith("-slice"):
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n) == "MK.stack()"]
        if len(calls) != 1:
            raise ValueError("Review original market lookup")
        calls[0].func.value = ast.parse("MK.loc[since:] if since is not None else MK", mode="eval").body
    else:
        target = 'S = pd.DataFrame({k: v.stack(future_stack=True) for k, v in sub.items()})'
        indexes = [i for i, node in enumerate(fn.body) if ast.unparse(node) == target]
        if len(indexes) != 1:
            raise ValueError("Review original feature packing")
        fn.body[indexes[0]] = ast.parse("S = stack_price_features(sub)").body[0]
    env = {**vars(radar), "stack_price_features": stack_price_features}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), str(path), "exec"), env)
    return env["tiers"]


def read_polars(source):
    import polars as pl

    return pl.scan_parquet(source).collect().to_pandas().set_index("__index_level_0__").rename_axis(None)


def run_radar(m, name, scratch):
    import radar_core as radar
    recent = name.startswith("recent")
    tiers = radar_tiers_probe(radar, name) if name.endswith(("-slice", "-pack")) else radar.tiers

    if name.endswith("-pair"):
        p = m.measure("load_prices", radar.load_prices, years_back=1 if recent else None)
        P = m.measure("panels", radar.panels, p)
        f = m.measure("features", radar.features, P)
        days = P["C"].index
        since = days[max(0, len(days) - 70)] if recent else None
        probe = radar_tiers_probe(radar, "pack")
        original = m.measure("original_tiers", radar.tiers, f, P["MK"], since=since)
        optimized = m.measure("packed_tiers", probe, f, P["MK"], since=since)
        pd.testing.assert_frame_equal(original, optimized, check_exact=True)
        return dict(prices=len(p), rows=len(original), parity=True)

    def workload():
        if name == "full-arrow":
            p = m.measure("load_prices", pd.read_parquet, scratch / "radar_prices.parquet", engine="pyarrow")
        elif name == "full-polars":
            p = m.measure("load_prices", read_polars, scratch / "radar_prices.parquet")
        else:
            p = m.measure("load_prices", radar.load_prices, years_back=1 if recent else None)
        P = m.measure("panels", radar.panels, p)
        f = m.measure("features", radar.features, P)
        shape_days = len(P["C"].index)
        since = P["C"].index[max(0, shape_days - 70)] if recent else None
        result = m.measure("tiers", tiers, f, P["MK"], since=since)
        return p, result, P["C"].shape

    p, result, shape = m.measure("radar_total", workload)
    return dict(prices=len(p), panel_shape=shape, result=result)


def run_build(m, scenario, scratch):
    import radar_core
    import vs0050 as vs

    if scenario == "cold" and any(scratch.glob("root_all*")):
        raise ValueError("Cold run requires a new root namespace")
    isolated_root(vs, scratch)
    make_root = vs.make_root

    def prepare_root():
        location = Path(make_root())
        # research-run.yml excludes failed-download marker files before its run.
        # Only unlink corresponding scratch symlinks. The tracked snapshot stays intact.
        for marker in sorted((location / "data").glob("*/*.failed.txt")):
            if not marker.is_symlink():
                raise ValueError(f"Unexpected scratch marker: {marker.name}")
            marker.unlink()
            print(f"Excluded workflow marker: {marker.name}", flush=True)
        return str(location)

    vs.make_root = prepare_root
    vs.CACHE = str(scratch / "vs0050.pkl")
    for n in ("load_prices", "panels", "features", "tiers"):
        m.wrap(radar_core, n)
    for n in ("make_root", "bench"):
        m.wrap(vs, n)
    for n in ("to_pickle", "read_pickle"):
        m.wrap(pd, n)
    if (Path(vs.CACHE).exists()) != (scenario == "warm"):
        raise ValueError("Unexpected cache state")
    K = m.measure("build_total", vs.build)
    return K


def load_month():
    import combo81
    import dsr_pbo
    import mp_exec
    import review7
    import review8

    return combo81, dsr_pbo, mp_exec, review7, review8


def run_month(m, scratch):
    combo, pbo, mp, review, r8 = m.measure("module_import", load_month)
    path = str(scratch / "vs0050_extra.pkl")
    original_read = pd.read_pickle
    reads = 0

    def tracked_read(*args, **kwargs):
        nonlocal reads
        reads += 1
        return m.measure(f"month_pickle_read_{reads}", original_read, *args, **kwargs)

    pd.read_pickle = tracked_read

    def prepare():
        data = m.measure("load_market_and_candidates", r8.load, path)
        m.measure("rescore", review.rescore, data, keep=r8.NOTDR)
        data["FDS"] = sorted(data["F"].date.unique())
        return data

    try:
        D = m.measure("prep", prepare)
    finally:
        pd.read_pickle = original_read
    kw = r8.KW
    A = m.measure("mp_exec", mp.sim, D, **kw)
    B = m.measure("review7", review.sim_cap, D, wcap=0.30, **kw)
    C = m.measure("combo81_open", combo.sim_at, D, buy="open", **kw)
    Q = m.measure("combo81_close", combo.sim_at, D, buy="close", **kw)
    pd.testing.assert_frame_equal(B[0], C[0], check_exact=True)
    assert B[1]["減碼次數"] == C[1]["減碼次數"]

    def batch():
        rows = {"base": B}
        for n in (3, 4, 6, 7, 8, 9, 10, 20):
            rows[f"n={n}"] = review.sim_cap(D, wcap=0.30, **{**kw, "n": n})
        for cap in (500, 2000):
            rows[f"cap={cap}"] = review.sim_cap(D, wcap=0.30, **{**kw, "cap": cap})
        return rows

    samples = m.measure("review7_batch_10", batch)
    matrix = pd.DataFrame({k: t.r - t.b for k, (t, _) in samples.items()})
    return dict(candidates=len(D["F"]), periods=len(D["FDS"]), mp=A, review=B,
                combo_open=C, combo_close=Q, batch=samples,
                pbo=m.measure("pbo_s16", pbo.pbo, matrix))


def run_io(m, name, scratch):
    import radar_core as radar
    source = scratch / "radar_prices.parquet"
    if name == "make-parquet":
        p = m.measure("pandas_csv", radar.load_prices)
        m.measure("write_parquet", p.to_parquet, source, engine="pyarrow")
        return p
    if name == "csv":
        return m.measure("pandas_csv", radar.load_prices)
    if name == "arrow":
        return m.measure("pandas_parquet", pd.read_parquet, source, engine="pyarrow")
    return m.measure("polars_parquet_to_pandas", read_polars, source)


def main():
    parser = argparse.ArgumentParser()
    radar_cases = ("recent", "recent-slice", "recent-pack", "recent-pair",
                   "full", "full-pack", "full-pair", "full-arrow", "full-polars")
    other_cases = ("cold", "warm", "month", "make-parquet", "csv", "arrow", "polars", "trailing")
    parser.add_argument("case", choices=radar_cases + other_cases)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    os.chdir(ROOT)
    scratch = args.scratch.resolve()
    if scratch == ROOT or ROOT in scratch.parents or scratch == Path("/tmp"):
        raise ValueError("Use an isolated scratch directory outside the source tree")
    scratch.mkdir(parents=True, exist_ok=True)
    m = Measurements()
    if args.case in radar_cases:
        task = run_radar
    elif args.case in ("cold", "warm"):
        task = run_build
    elif args.case == "month":
        task = lambda m, name, path: run_month(m, path)
    elif args.case == "trailing":
        from trailing import run
        task = lambda m, name, path: run(m, path)
    else:
        task = run_io
    profile = cProfile.Profile() if args.profile else None
    try:
        if profile:
            profile.enable()
        result = m.measure("workload_total", task, m, args.case, scratch)
    finally:
        if profile:
            profile.disable()
            with args.profile.open("w") as stream:
                for sort in ("cumulative", "tottime"):
                    pstats.Stats(profile, stream=stream).strip_dirs().sort_stats(sort).print_stats(35)
    case = f"old-{args.case}" if os.environ.get("OLDEST_ONLY") == "1" else args.case
    out = dict(case=case, stages=m.stages, output=digest(result),
               base=BASE,
               worker_checkout=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
