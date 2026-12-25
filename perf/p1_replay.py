"""Replay the original and opt-in research backtest sequentially on Linux."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
BASE_TRIALS = ("original-1", "cold-1", "warm-1", "original-2", "warm-2", "original-3", "warm-3")
GATHER_TRIALS = ("gather-1", "gather-2", "gather-3")
TRIALS = BASE_TRIALS + GATHER_TRIALS


def replay(scratch, trials=TRIALS):
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONHASHSEED="0", TZ="UTC")
    for name in trials:
        trial = scratch / name
        trial.mkdir()
        options = [] if name.startswith("original") else [
            "--cache-dir", str(scratch / "cache"), "--pack-tiers",
        ]
        if name in GATHER_TRIALS:
            options.append("--gather-returns")
        command = [sys.executable, "research/backtest.py", "--output-dir", str(trial),
                   "--trade-ledger", str(trial / "trades.parquet"), *options]
        start = perf_counter()
        with (trial / "log").open("w") as log:
            process = subprocess.Popen(command, stdout=log, stderr=log, cwd=REPO, env=env)
            _, code, usage = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(code)
        result = dict(wall_s=perf_counter() - start, cpu_s=usage.ru_utime + usage.ru_stime,
                      peak_rss_mib=usage.ru_maxrss / 1024, exit_code=process.returncode)
        (trial / "timing.json").write_text(json.dumps(result, indent=2))
        print(name, result, flush=True)
        if process.returncode:
            raise SystemExit(f"Replay failed: {trial / 'log'}")


def artifact_digest(path):
    with path.open("rb") as artifact:
        return file_digest(artifact, "sha256").hexdigest()


def verify(scratch):
    first = scratch / TRIALS[0]
    expected = pd.read_parquet(first / "trades.parquet")
    artifacts = ("summary.json", "weekly.csv")
    expected_hashes = {name: artifact_digest(first / name) for name in artifacts}
    timings = {}
    for name in TRIALS:
        trial = scratch / name
        timings[name] = json.loads((trial / "timing.json").read_text())
        if timings[name]["exit_code"] != 0:
            raise AssertionError(f"{name} failed")
        if name != TRIALS[0]:
            pd.testing.assert_frame_equal(expected, pd.read_parquet(trial / "trades.parquet"),
                                          check_exact=True)
        for artifact, digest in expected_hashes.items():
            if artifact_digest(trial / artifact) != digest:
                raise AssertionError(f"{name}/{artifact} differs")
    fields = ("wall_s", "cpu_s", "peak_rss_mib")
    aggregates = {
        mode: {field: median(row[field] for name, row in timings.items() if name.startswith(mode))
               for field in fields}
        for mode in ("original", "cold", "warm", "gather")
    }
    result = dict(rows=len(expected), ledger_columns=list(expected.columns),
                  report_sha256=expected_hashes, trials=timings, median=aggregates,
                  parity=True)
    (scratch / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    if scratch == REPO or REPO in scratch.parents:
        parser.error("choose scratch space outside the repository")
    if not args.verify_only:
        scratch.mkdir(parents=True, exist_ok=False)
        replay(scratch)
    verify(scratch)


if __name__ == "__main__":
    main()
