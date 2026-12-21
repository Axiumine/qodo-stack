#!/usr/bin/env bash
# Download benchmark models into $BENCH_MODELS/<org>--<repo>, in priority order:
# first the main 4-bit file of every model, then the other quantizations, then the offload tier.
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ROOT=$BENCH_MODELS
LOG="$(cd "$(dirname "$0")" && pwd)/download.log"

ORDER=(
  "unsloth/Qwen4-35B-A3B-GGUF *UD-IQ4_XS*"
  "unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF *-Q5_K_M.gguf"
  "unsloth/Inkling-2-Mini-GGUF Inkling-2-Mini-UD-Q4_K_XL.gguf"
  "bartowski/Laguna-XS-2.1-GGUF *-Q4_K_M.gguf"
  "bartowski/Nanbeige_Nanbeige4.3-33B-GGUF *-IQ4_XS.gguf"
  "unsloth/Qwen3.8-Flash-Next-GGUF *UD-IQ2_XS*"
  "unsloth/GLM-5.3-Flash-GGUF UD-IQ3_XXS/*"
  "unsloth/Laguna-S-2.1-GGUF *UD-IQ4_XS*"
  "ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-GGUF *Engram-IQ4_NL.gguf"
  "ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-GGUF *GSQ-RCO-IQ2_XXS-*"
  "ISTA-DASLab/DeepSeek-V4.1-Flash-1017-GSQ-RCO-Coder-GGUF IQ2_XXS/*"
  "unsloth/Qwen4-35B-A3B-GGUF *UD-IQ3_XXS*"
  "unsloth/Qwen4-35B-A3B-GGUF *UD-Q5_K_M*"
  "unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF *-Q4_K_M.gguf"
  "unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF *-Q6_K.gguf"
  "unsloth/Inkling-2-Mini-GGUF Inkling-2-Mini-UD-IQ4_XS.gguf"
  "bartowski/Laguna-XS-2.1-GGUF *-IQ4_XS.gguf"
  "bartowski/Laguna-XS-2.1-GGUF *-Q3_K_M.gguf"
  "bartowski/Nanbeige_Nanbeige4.3-33B-GGUF *-Q3_K_M.gguf"
  "bartowski/Nanbeige_Nanbeige4.3-33B-GGUF *-Q4_K_M.gguf"
  "unsloth/Inkling-2-Small-GGUF UD-IQ2_XXS/*"
  "unsloth/Devstral-2-123B-Instruct-2512-GGUF *UD-Q3_K_XL*"
  "unsloth/Qwen3.8-Flash-Next-GGUF *UD-IQ4_XS*"
  "unsloth/GLM-5.3-Flash-GGUF UD-Q4_K_XL/*"
  "unsloth/Qwen4-35B-A3B-GGUF *Qwen4-35B-A3B-Q8_0*"
  "unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF *-Q8_0.gguf"
  "unsloth/Inkling-2-Mini-GGUF Inkling-2-Mini-UD-Q8_K_XL.gguf"
  "bartowski/Laguna-XS-2.1-GGUF *-Q5_K_M.gguf"
  "bartowski/Nanbeige_Nanbeige4.3-33B-GGUF *-Q6_K.gguf"
  "unsloth/Laguna-S-2.1-GGUF *UD-IQ3_XXS*"
)

for item in "${ORDER[@]}"; do
  repo=${item%% *}
  pattern=${item#* }
  dir="$ROOT/${repo%%/*}--${repo#*/}"
  mkdir -p "$dir"
  echo "$(date -Is) START $repo $pattern" >> "$LOG"
  if timeout 14400 uvx --from 'huggingface_hub==2.6.0' hf download "$repo" --include "$pattern" --local-dir "$dir" >/dev/null 2>>"$LOG"; then
    echo "$(date -Is) DONE  $repo $pattern" >> "$LOG"
  else
    echo "$(date -Is) FAIL  $repo $pattern" >> "$LOG"
  fi
done
echo "$(date -Is) ALL FINISHED" >> "$LOG"
