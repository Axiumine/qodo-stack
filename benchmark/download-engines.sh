#!/usr/bin/env bash
# Download the two small engine packs (Basalt Qwen3.8-27B, Strata Qwen4-35B-A3B Balanced), one after the other.
# Log: download-engines.log. The big packs (Flash-Next, DeepSeek) are NOT downloaded here: see downloads-engines.tsv.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
set -f  # no globbing: the patterns below contain *, they are fnmatch patterns for hf
ROOT=$BENCH_MODELS
LOG="$(cd "$(dirname "$0")" && pwd)/download-engines.log"

ORDER=(
  "jesdga/Qwen3.8-27B-Basalt|Qwen3.8-27B-QUASAR-NVFP4.basalt LICENSE README.md"
  "strata-engine/Qwen4-35B-A3B-Strata|Qwen4-35B-A3B-Balanced.strata Qwen4-35B-A3B-PLE-Q4.gguf Qwen4-35B-A3B-MTP.strata Qwen4-35B-A3B-Vision.strata tokenizer/* SHA256SUMS.txt README.md"
)

for item in "${ORDER[@]}"; do
  repo=${item%%|*}
  patterns=${item#*|}
  dir="$ROOT/${repo%%/*}--${repo#*/}"
  mkdir -p "$dir"
  inc=()
  for p in $patterns; do inc+=(--include "$p"); done
  echo "$(date -Is) START $repo $patterns" >> "$LOG"
  if timeout 14400 uvx --from 'huggingface_hub==2.6.0' hf download "$repo" "${inc[@]}" --local-dir "$dir" >/dev/null 2>>"$LOG"; then
    echo "$(date -Is) DONE  $repo" >> "$LOG"
  else
    echo "$(date -Is) FAIL  $repo" >> "$LOG"
  fi
done
echo "$(date -Is) ALL FINISHED" >> "$LOG"
