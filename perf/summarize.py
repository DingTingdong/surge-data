"""Reduce local P0 runs to timings, counts and digests without copying trading rows."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median


def median_for(rows):
    return {k: round(median(row[k] for row in rows), 6)
            for k in ("wall_s", "cpu_s", "peak_rss_mib", "read_bytes", "rchar")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    groups = {}
    timings = []
    docs = {}
    tree_hash = (args.scratch / 'data-tree.sha256').read_text().split()[0]
    for path in sorted(args.scratch.glob("*.json")):
        data = json.loads(path.read_text())
        # Case for profiled processes and for the one-time conversion remains visible.
        profiled = path.stem in ("cold-profile", "full-p", "month-hist1")
        case = "old-trailing" if path.stem == "trailing-old1" else data["case"]
        docs.setdefault(case, []).append(data["output"])
        for row in data["stages"]:
            worker = data.get("worker_checkout", data["base"])
            item = dict(commit="4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b",
                        worker_checkout=worker, snapshot_tree_sha256=tree_hash,
                run=path.stem, case=case, profiled=profiled, **row)
            timings.append(item)
            if not profiled:
                stage = row["stage"]
                if case.endswith("trailing") and stage.rsplit("_", 1)[-1].isdigit():
                    stage = stage.rsplit("_", 1)[0]
                groups.setdefault(f"{case}/{stage}", []).append(row)

    checks = {}
    minimum = dict.fromkeys(("recent", "recent-slice", "recent-pack", "full", "month",
                             "csv", "arrow", "polars"), 5)
    minimum.update(dict.fromkeys(("full-pack", "full-arrow", "full-polars", "cold", "warm",
                                  "old-cold", "old-warm", "recent-pair", "full-pair"), 3))
    minimum.update({"trailing": 1, "old-trailing": 1})
    measured_counts = {k: len({r["run"] for r in timings if r["case"] == k and not r["profiled"]})
                       for k in minimum}
    for c in minimum:
        values = docs.get(c, [])
        checks[c] = {"runs": len(values), "repeat_digest_match": bool(values) and
                      all(out == values[0] for out in values)}
    for title, cases in (("cold_warm", ("cold", "warm")),
                         ("old_cold_warm", ("old-cold", "old-warm")),
                         ("csv_parquet", ("make-parquet", "csv", "arrow", "polars")),
                         ("full_radar_backends", ("full", "full-arrow", "full-polars")),
                         ("recent_market_slice", ("recent", "recent-slice")),
                         ("recent_feature_pack", ("recent", "recent-pack")),
                         ("full_feature_pack", ("full", "full-pack"))):
        if all(k in docs for k in cases):
            checks[title] = len({json.dumps(v, sort_keys=True) for k in cases for v in docs[k]}) == 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "bench_results.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(timings[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(timings)
    summary = {key: dict(runs=len(values), **median_for(values),
                         wall_min_s=min(r["wall_s"] for r in values),
                         wall_max_s=max(r["wall_s"] for r in values))
               for key, values in sorted(groups.items())}
    result = dict(timings=summary, parity=checks, digests={k: v[0] for k, v in docs.items()})
    (args.output_dir / "bench_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if args.verify:
        missing = {k: v - measured_counts[k] for k, v in minimum.items() if measured_counts[k] < v}
        bad = [k for k, v in checks.items()
               if not (v["repeat_digest_match"] if isinstance(v, dict) else v)]
        if missing or bad:
            raise SystemExit(f"Incomplete or inconsistent P0 results: missing={missing}, parity={bad}")



if __name__ == "__main__":
    main()
