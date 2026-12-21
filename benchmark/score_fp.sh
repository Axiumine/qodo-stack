#!/usr/bin/env bash
# Parse and score the false-alarm trap set (cases_fp.py). Answers come from:
#   python3 bench.py --prompts prompts_fp --label fp/<engine>__<model> ...   (writes results/fp/<engine>__<model>.json)
#   ./score_fp.sh [extra score_fp.py options, e.g. --matrix or --json out.json]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score.sh; scoring is score_fp.py.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/fp
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/fp
uv run -q --with pyyaml python -B score_fp.py "$@"
