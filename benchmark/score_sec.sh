#!/usr/bin/env bash
# Parse and score the security-depth review set (cases_sec.py). Answers come from:
#   python3 bench.py --prompts prompts_sec --label sec/<engine>__<model> ...   (writes results/sec/<engine>__<model>.json)
#   ./score_sec.sh [extra score.py options, e.g. --matrix]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score.sh; scoring is score.py --cases cases_sec.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/sec
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/sec
uv run -q --with pyyaml python -B score.py --cases cases_sec --dir results/sec "$@"
