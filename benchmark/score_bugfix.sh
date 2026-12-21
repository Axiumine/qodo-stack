#!/usr/bin/env bash
# Parse and score the real bug-fix review set (cases_bugfix, see BUGFIX-TRACK.md). Answers come from:
#   python3 bench.py --prompts prompts_bugfix --label bugfix/<engine>__<model> ...   (writes results/bugfix/<engine>__<model>.json)
#   ./score_bugfix.sh [extra score.py options, e.g. --matrix]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score_hard.sh;
# scoring is score.py --cases cases_bugfix --dir results/bugfix (extra columns: clean PRs flagged, high+critical found; this set has no critical).
# With --matrix the recent-vs-old, source and language split of split_bugfix.py is printed at the end.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/bugfix
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/bugfix
out=$(uv run -q --with pyyaml python -B score.py --cases cases_bugfix --dir results/bugfix "$@")
printf '%s\n' "$out"
case " $* " in
  *" --matrix "*) printf '%s\n' "$out" | python3 -B split_bugfix.py ;;
esac
