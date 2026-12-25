"""Audit a Rust implementation of the P0 trailing-stop spec on the P1 snapshot."""

import argparse
from functools import partial
from hashlib import file_digest
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter

import numpy as np
import pandas as pd
from numba import njit

from binding import RustTrailing

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "perf"), str(ROOT)]
import benchmark
from trailing import assert_pair, cases, inputs, linear, names, oracle


def digest(path):
    with path.open("rb") as raw:
        return file_digest(raw, "sha256").hexdigest()


def numba_kernel():
    return njit(cache=True, fastmath=False, error_model="numpy")(linear)


def parity_and_kernel(snapshot, library):
    data, events = inputs(snapshot)
    codes = events.kind.map({"fd": 0, "pk": 1, "nh": 2}).to_numpy(dtype=np.int8)
    original = oracle()
    python = numba_kernel()
    rust = RustTrailing(library)
    expected = original(*data, names(codes))
    assert_pair(tuple(np.where(np.isfinite(col), col, np.nan) for col in expected),
                (events.yt.to_numpy(), events.bt.to_numpy()))
    assert_pair(expected, python(*data, codes))
    assert_pair(expected, rust(*data, codes))
    fixture, edge_codes = cases()
    edge = original(*fixture, names(edge_codes))
    assert_pair(edge, python(*fixture, edge_codes))
    assert_pair(edge, rust(*fixture, edge_codes))
    timings = {"python": [], "rust": []}
    for i in range(7):
        kernels = (("python", python), ("rust", rust))
        for key, scan in kernels if i % 2 == 0 else reversed(kernels):
            start = perf_counter()
            result = scan(*data, codes)
            timings[key].append(perf_counter() - start)
            assert_pair(expected, result)
    return {
        "events": len(events),
        "edge_cases": len(edge_codes),
        "finite_stock_returns": int(np.isfinite(expected[0]).sum()),
        "raw_strides_bytes": [list(matrix.strides) for matrix in data[:4]],
        "exact_parity": True,
        "warm_seconds": timings,
        "median_warm_seconds": {mode: median(values) for mode, values in timings.items()},
    }


def build_worker(args):
    import radar_core
    from research.radar_inputs import load_cached_prices, pack_tier_inputs
    import vs0050

    prepared_root = args.snapshot / "root_all"
    if not (prepared_root / "data/history").is_dir():
        raise ValueError("Missing previously prepared P0 source root")
    if list((prepared_root / "data/chips").glob("*.failed.txt")):
        raise ValueError("Prepared P0 root contains a failed-download marker")

    kernel = numba_kernel() if args.mode == "python" else RustTrailing(args.library)
    clock = benchmark.Measurements()
    benchmark.isolated_root(vs0050, args.output, partial(clock.measure, "event_kernel", kernel))
    vs0050.make_root = lambda: str(prepared_root)
    vs0050.CACHE = str(args.output / "vs0050.pkl")
    radar_core.load_prices = partial(load_cached_prices, args.cache)
    radar_core.tiers = partial(radar_core.tiers, pack=pack_tier_inputs)
    for name in ("load_prices", "panels", "features", "tiers"):
        clock.wrap(radar_core, name)
    clock.wrap(pd, "to_pickle")
    frame = clock.measure("build_total", vs0050.build)
    (args.output / "stages.json").write_text(json.dumps({"rows": len(frame), "stages": clock.stages}, indent=2))


def check_value(expected, actual):
    if isinstance(expected, dict):
        assert expected.keys() == actual.keys()
        for key in expected:
            check_value(expected[key], actual[key])
    elif isinstance(expected, pd.DataFrame):
        pd.testing.assert_frame_equal(expected, actual, check_exact=True)
    elif isinstance(expected, pd.Index):
        pd.testing.assert_index_equal(expected, actual, exact=True)
    elif isinstance(expected, np.ndarray):
        np.testing.assert_array_equal(expected, actual, strict=True)
    else:
        raise TypeError(f"Unhandled baseline type: {type(expected)}")


def trial(args, mode, round_, cache):
    directory = args.output / f"{mode}-{round_}"
    directory.mkdir()
    command = [sys.executable, __file__, str(args.snapshot), str(args.library),
               str(directory), "--mode", mode, "--cache", str(cache)]
    start = perf_counter()
    with (directory / "worker.log").open("w") as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=log)
        _, status, usage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
    elapsed = perf_counter() - start
    if process.returncode:
        raise RuntimeError(f"{mode} failed: {directory / 'worker.log'}")
    stages = json.loads((directory / "stages.json").read_text())
    result = {"mode": mode, "round": round_, "wall_s": elapsed,
              "cpu_s": usage.ru_utime + usage.ru_stime, "peak_rss_mib": usage.ru_maxrss / 1024,
              **stages}
    (directory / "timing.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{mode}-{round_}: {elapsed:.3f}s, peak RSS {result['peak_rss_mib']:.1f} MiB", flush=True)
    return directory, result


def replay(args):
    from research.radar_inputs import load_cached_prices

    args.output.mkdir(parents=True, exist_ok=False)
    timings = parity_and_kernel(args.snapshot, args.library)
    (args.output / "kernel.json").write_text(json.dumps(timings, indent=2) + "\n")
    print(json.dumps(timings), flush=True)
    cache = args.output / "prices-cache"
    os.chdir(args.snapshot / "root_all")
    try:
        load_cached_prices(cache)
    finally:
        os.chdir(ROOT)
    reference = {name: digest(args.snapshot / name) for name in ("vs0050.pkl", "vs0050_extra.pkl")}
    rows = []
    for round_ in range(1, args.runs + 1):
        order = ("python", "rust") if round_ % 2 else ("rust", "python")
        for mode in order:
            directory, result = trial(args, mode, round_, cache)
            for name, checksum in reference.items():
                if digest(directory / name) != checksum:
                    check_value(pd.read_pickle(args.snapshot / name), pd.read_pickle(directory / name))
            result["exact_parity"] = True
            rows.append(result)
    assert len(list(cache.glob("*.parquet"))) == 1
    fields = ("wall_s", "cpu_s", "peak_rss_mib")
    comparison = {
        "input_pickle_sha256": reference,
        "kernel": timings,
        "research_build": rows,
        "build_medians": {mode: {field: median(row[field] for row in rows if row["mode"] == mode)
                                 for field in fields} for mode in ("python", "rust")},
        "exact_parity": True,
    }
    (args.output / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n")
    print(json.dumps(comparison["build_medians"], indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("snapshot", "library", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--mode", choices=("python", "rust"))
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    args.snapshot, args.library, args.output = (p.resolve() for p in (args.snapshot, args.library, args.output))
    if args.runs < 1:
        parser.error("requires at least one round")
    if args.mode:
        build_worker(args)
    else:
        replay(args)


if __name__ == "__main__":
    main()
