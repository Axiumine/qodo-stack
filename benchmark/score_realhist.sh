#!/usr/bin/env bash
# Parse and score the real-history review set (the published set holds public repositories only).
# Answers come from:
#   python3 bench.py --prompts prompts_realhist --label realhist/<engine>__<model> ...   (writes results/realhist/<engine>__<model>.json)
#   ./score_realhist.sh [extra score.py options, e.g. --matrix]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score_hard.sh;
# scoring is score.py --cases cases_realhist --dir results/realhist (extra columns: clean PRs flagged, high+critical found).
# First ranking criterion: false alarms (extra issues on clean PRs, clean PRs flagged), then bugs found.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/realhist
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/realhist
uv run -q --with pyyaml python -B score.py --cases cases_realhist --dir results/realhist "$@"
