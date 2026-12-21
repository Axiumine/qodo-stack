#!/usr/bin/env bash
# Parse and score the hard review set. Answers come from:
#   python3 bench.py --prompts prompts_hard --label hard/<engine>__<model> ...   (writes results/hard/<engine>__<model>.json)
#   ./score_hard.sh [extra score.py options, e.g. --matrix]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score.sh; scoring is score.py --hard.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/hard
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/hard
uv run -q --with pyyaml python -B score.py --hard "$@"
