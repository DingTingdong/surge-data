#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  echo "Usage: perf/run.sh NEW_SCRATCH_DIR  (set P0_PYTHON to the pinned interpreter)" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
repo=$(pwd -P)
scratch=$(realpath -m "$1")
if [[ "$scratch" == "$repo" || "$scratch" == "$repo/"* || -e "$scratch" ]]; then
  echo "Choose a new scratch directory outside the checkout" >&2
  exit 2
fi
mkdir -p "$scratch"
python_bin=${P0_PYTHON:-python}
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 POLARS_MAX_THREADS=1
export NUMBA_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC
unset FD_OFFSETS FD_TAG INCLUDE_OLDEST OLDEST_ONLY FD_RULE FD_DLOFF RADAR_MIN_AMT

base=4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b
git diff --exit-code "$base" -- data research radar_core.py
if [[ -n $(git ls-files --others -- data) ]]; then
  echo "Use the tracked data snapshot without untracked files under data/" >&2
  exit 2
fi
git rev-parse "$base" > "$scratch/base.txt"
git ls-tree -r "$base" data | sha256sum > "$scratch/data-tree.sha256"
git ls-tree -r -l "$base" data | awk '{n++; b+=$4} END{print n,b}' > "$scratch/data-size.txt"
"$python_bin" -m pip freeze > "$scratch/packages.txt"
date -u -Iseconds > "$scratch/start-utc.txt"
lscpu > "$scratch/cpu.txt"
cat /sys/fs/cgroup/memory.max > "$scratch/memory-max.txt"
cat /sys/fs/cgroup/cpu.max > "$scratch/cpu-max.txt"

run() {
  local case=$1 label=$2
  shift 2
  "$python_bin" perf/benchmark.py "$case" --scratch "$scratch/$label" \
    --output "$scratch/$case-$label.json" "$@" > "$scratch/$case-$label.log" 2>&1
}

for t in 1 2 3; do
  run cold hist$t
  run warm hist$t
done
if [[ ${P0_COLD_PROFILE:-0} == 1 ]]; then
  run cold profile --profile "$scratch/cold-profile.txt"
fi
for t in 1 2 3; do
  OLDEST_ONLY=1 run cold old$t
  OLDEST_ONLY=1 run warm old$t
done
for t in 1 2 3 4 5; do
  run recent r$t
  run recent-slice r$t
  run recent-pack r$t
  run full r$t
done
for t in 1 2 3; do
  run full-pack r$t
  run recent-pair r$t
  run full-pair r$t
done
run full p --profile "$scratch/full-profile.txt"
run make-parquet parquet
for t in 1 2 3; do
  for case in full-arrow full-polars; do
    "$python_bin" perf/benchmark.py "$case" --scratch "$scratch/parquet" \
      --output "$scratch/$case-$t.json" > "$scratch/$case-$t.log" 2>&1
  done
done
for t in 1 2 3 4 5; do
  for case in csv arrow polars; do
    "$python_bin" perf/benchmark.py "$case" --scratch "$scratch/parquet" \
      --output "$scratch/$case-$t.json" > "$scratch/$case-$t.log" 2>&1
  done
done
for t in 1 2 3 4 5; do
  "$python_bin" perf/benchmark.py month --scratch "$scratch/hist1" \
    --output "$scratch/month-$t.json" > "$scratch/month-$t.log" 2>&1
done
run month hist1 --profile "$scratch/month-profile.txt"
run trailing hist1
OLDEST_ONLY=1 run trailing old1
date -u -Iseconds > "$scratch/end-utc.txt"
"$python_bin" perf/summarize.py "$scratch" "$scratch/report" --verify
