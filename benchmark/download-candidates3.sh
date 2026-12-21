#!/usr/bin/env bash
# Mellum 2.1 in 4-bit (8.1 GB) so that it fits the GPU alone. Network and disk only.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ROOT=$BENCH_MODELS
LOG="$(cd "$(dirname "$0")" && pwd)/download-candidates.log"
repo=JetBrains/Mellum2.1-12B-A2.5B-Thinking-GGUF; pattern='*Thinking-Q4_K_M.gguf'
dir="$ROOT/${repo%%/*}--${repo#*/}"; mkdir -p "$dir"
echo "$(date -Is) START $repo $pattern" >> "$LOG"
if nice -n 19 timeout 14400 uvx --from 'huggingface_hub==2.6.0' hf download "$repo" --include "$pattern" --local-dir "$dir" >/dev/null 2>>"$LOG"; then
  echo "$(date -Is) DONE  $repo $pattern" >> "$LOG"
else
  echo "$(date -Is) FAIL  $repo $pattern" >> "$LOG"
fi
