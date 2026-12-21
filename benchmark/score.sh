#!/usr/bin/env bash
# Parse all answers with PR-Agent's own parser, then score them.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" parse_pragent.py
uv run -q --with pyyaml python -B score.py
