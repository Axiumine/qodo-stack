#!/usr/bin/env bash
# Parse all light-track answers with PR-Agent's own code (inside its image), then score them.
#   ./score_light.sh [results folder]      default: results/light
# Answers come from: python3 bench.py --prompts prompts_light --label light/<engine>__<model> ...
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
DIR="$(realpath "${1:-results/light}")"
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench:ro" -v "$DIR:/results" -w /bench \
  --entrypoint python "$IMAGE" -B parse_light.py --dir /results
python3 -B score_light.py --dir "$DIR"
