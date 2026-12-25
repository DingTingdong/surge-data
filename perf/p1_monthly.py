"""Compare monthly candidate reuse against the unmodified P1-A revision."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

import numpy as np
import pandas as pd


REPO = Path(__file__).resolve().parents[1]
BASE = "d3977fb0d1fcb7b47c36ca7a971f20c2bab32bfc"


def original_function(module, name, **overrides):
    relative = Path(module.__file__).relative_to(REPO)
    text = subprocess.check_output(["git", "show", f"{BASE}:{relative}"], cwd=REPO, text=True)
    functions = ast.parse(text).body
    definition = next(f for f in functions if isinstance(f, ast.FunctionDef) and f.name == name)
    scope = dict(vars(module), **overrides)
    exec(compile(ast.Module(body=[definition], type_ignores=[]), str(relative), "exec"), scope)
    return scope[name]


def check_order(frame, book):
    checked = 0
    for date, rows in frame.groupby("date"):
        ranked = rows.sort_values("cs", ascending=False)
        rank = {code: number for number, code in enumerate(ranked.code, start=1)}
        for top_k in (7, 20, 50):
            top = ranked.head(top_k).assign(v=lambda group: group.vol20.fillna(np.inf))
            candidates = tuple(top.sort_values(["v", "cs"], ascending=[True, False]).code)
            candidates += tuple(ranked.code.iloc[top_k:])
            assert book.for_period(date, top_k) == (rank, candidates)
            checked += 1
    return checked


def check_results(expected, actual):
    assert list(expected) == list(actual)
    for name, (periods, counts) in expected.items():
        pd.testing.assert_frame_equal(periods, actual[name][0], check_exact=True)
        assert counts == actual[name][1], name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(REPO / "research"))
    import mp_exec
    import review7
    import review8
    from monthly_candidates import MonthlyCandidates

    original_sim = original_function(mp_exec, "sim")
    original_cap = original_function(review7, "sim_cap",
                                     M=SimpleNamespace(sim=original_sim, COST=mp_exec.COST))
    data = review8.load(str(args.snapshot))
    review7.rescore(data, keep=review8.NOTDR)
    data["FDS"] = sorted(data["F"].date.unique())
    kw = review8.KW
    variations = [("base", kw)]
    variations += [(f"n={n}", dict(kw, n=n)) for n in (3, 4, 6, 7, 8, 9, 10, 20)]
    variations += [(f"cap={cap}", dict(kw, cap=cap)) for cap in (500, 2000)]
    order_checks = check_order(data["F"], MonthlyCandidates(data["F"]))

    def baseline():
        return {name: original_cap(data, wcap=.30, **variant) for name, variant in variations}

    def reused():
        book = MonthlyCandidates(data["F"])
        return {name: review7.sim_cap(data, wcap=.30, candidates=book, **variant)
                for name, variant in variations}

    # Check the execution variants separately from the timed fixed-pool batch.
    book = MonthlyCandidates(data["F"])
    for top_k in (7, 20, 50):
        for policy in ({}, kw, dict(kw, cap=500)):
            opts = dict(policy, K=top_k)
            for actual in (mp_exec.sim(data, **opts), mp_exec.sim(data, candidates=book, **opts)):
                check_results({"sim": original_sim(data, **opts)}, {"sim": actual})
    for extra in ({}, {"wcap": .30}, {"xcost": lambda date, codes, weights: .001 * len(codes)}):
        check_results({"cap": original_cap(data, **extra, **kw)},
                      {"cap": review7.sim_cap(data, candidates=book, **extra, **kw)})
    del book

    timings = {"original": [], "reuse": []}
    for order in ((baseline, reused), (reused, baseline), (baseline, reused)):
        output = {}
        for task in order:
            mode = "original" if task is baseline else "reuse"
            start = perf_counter()
            output[mode] = task()
            timings[mode].append(perf_counter() - start)
        check_results(output["original"], output["reuse"])
    with args.snapshot.open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
    result = {
        "baseline_commit": BASE, "snapshot_sha256": digest,
        "candidate_rows": len(data["F"]), "period_rows": len(output["original"]["base"][0]),
        "order_checks": order_checks,
        "variants": {name: len(table) for name, (table, _) in output["original"].items()},
        "timings_wall_s": timings, "median_wall_s": {k: median(v) for k, v in timings.items()},
        "exact_parity": True,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
