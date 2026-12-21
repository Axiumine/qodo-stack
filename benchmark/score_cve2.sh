#!/usr/bin/env bash
# Parse and score the second real-CVE review set (cases_cve2; the first 36 cases are in score_cve.sh). Answers come from:
#   python3 bench.py --prompts prompts_cve2 --label cve2/<engine>__<model> ...   (writes results/cve2/<engine>__<model>.json)
#   ./score_cve2.sh [extra score.py options, e.g. --matrix]
# Parsing uses PR-Agent's own code in its image (CPU only, no network), like score_hard.sh;
# scoring is score.py --cases cases_cve2 --dir results/cve2 (extra columns: clean PRs flagged, high+critical found).
# With --matrix the recent-vs-old split of split_cve2.py is printed at the end.
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd
mkdir -p results/cve2
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/bench" -w /bench \
  --entrypoint python "$IMAGE" -B parse_pragent.py --dir results/cve2
out=$(uv run -q --with pyyaml python -B score.py --cases cases_cve2 --dir results/cve2 "$@")
printf '%s\n' "$out"
case " $* " in
  *" --matrix "*) printf '%s\n' "$out" | python3 -B split_cve2.py ;;
esac
