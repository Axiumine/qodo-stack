#!/usr/bin/env bash
# Gemma 4 26B-A4B (13.6 GB). Network and disk only.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ROOT=$BENCH_MODELS; LOG="$(cd "$(dirname "$0")" && pwd)/download-candidates.log"
repo=unsloth/gemma-4-26B-A4B-it-GGUF; pattern='*UD-IQ4_XS.gguf'
dir="$ROOT/${repo%%/*}--${repo#*/}"; mkdir -p "$dir"
echo "$(date -Is) START $repo $pattern" >> "$LOG"
if nice -n 19 timeout 14400 uvx --from 'huggingface_hub==2.6.0' hf download "$repo" --include "$pattern" --local-dir "$dir" >/dev/null 2>>"$LOG"; then echo "$(date -Is) DONE  $repo $pattern" >> "$LOG"; else echo "$(date -Is) FAIL  $repo $pattern" >> "$LOG"; fi
