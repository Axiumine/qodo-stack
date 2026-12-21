#!/usr/bin/env bash
# Parse and score the 12-PR pilot set (cases_pilot.py) used for the huge offloaded models.
#   python3 bench.py --prompts prompts_pilot --label pilot/<engine>__<model> ...   (writes results/pilot/<engine>__<model>.json)
#   ./score_pilot.sh [extra score.py options, e.g. --matrix]
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/pilot
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/pilot
uv run -q --with pyyaml python -B score.py --cases cases_pilot --dir results/pilot "$@"
