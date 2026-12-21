#!/usr/bin/env bash
# More review-model candidates (2026-12-18): Mellum 2.1 and Gemma 4. Network and disk only.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ROOT=$BENCH_MODELS
LOG="$(cd "$(dirname "$0")" && pwd)/download-candidates.log"
for item in "JetBrains/Mellum2.1-12B-A2.5B-Thinking-GGUF *Thinking-Q6_K.gguf" "unsloth/gemma-4-26B-A4B-it-GGUF *UD-IQ4_XS.gguf"; do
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
echo "$(date -Is) ALL FINISHED (2)" >> "$LOG"
