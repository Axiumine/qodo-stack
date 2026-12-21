#!/usr/bin/env bash
# Download two more review-model candidates (2026-12-18). Network and disk only: no GPU, almost no CPU.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ROOT=$BENCH_MODELS
LOG="$(cd "$(dirname "$0")" && pwd)/download-candidates.log"
for item in "unsloth/flint-v1.1-GGUF *UD-Q3_K_XL*" "unsloth/Qwen3.6-35B-A3B-GGUF *UD-IQ4_XS*"; do
  repo=${item%% *}; pattern=${item#* }
  dir="$ROOT/${repo%%/*}--${repo#*/}"
  mkdir -p "$dir"
  echo "$(date -Is) START $repo $pattern" >> "$LOG"
  if nice -n 19 timeout 14400 uvx --from 'huggingface_hub==2.6.0' hf download "$repo" --include "$pattern" --local-dir "$dir" >/dev/null 2>>"$LOG"; then
    echo "$(date -Is) DONE  $repo $pattern" >> "$LOG"
  else
    echo "$(date -Is) FAIL  $repo $pattern" >> "$LOG"
  fi
done
echo "$(date -Is) ALL FINISHED" >> "$LOG"
