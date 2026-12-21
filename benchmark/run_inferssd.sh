#!/usr/bin/env bash
# One inferssd benchmark run: start inferssd-server (the llama.cpp-based engine binary, not the `inferssd serve`
# launcher, which needs a systemd user manager the sandbox user does not have) in the sandbox, one request at a
# time, 32K context, API key; run bench.py against it; stop it. Never run it while another job uses the GPU.
#   run_inferssd.sh <model> [bench.py args, e.g. --speed-only]
#   <model>:  qwen4-iq4xs | flashnext-iq2xs | flashnext-iq4xs | deepseek-iq2xxs
#   env ENGINE_ARGS = extra inferssd-server arguments, e.g. the SSD expert path:
#       ENGINE_ARGS="--defer-experts --ssd-settings /path/settings.ssd" (see the notes: untested without the launcher)
set -euo pipefail
cd "$(dirname "$0")"
. ./engines_common.sh
key=${1:-}
[ -n "$key" ] || { sed -n '2,10p' "$0" >&2; exit 2; }
shift

QWEN4=$HFREPOS/unsloth--Qwen4-35B-A3B-GGUF/UD-IQ4_XS
FN=$HFREPOS/unsloth--Qwen3.8-Flash-Next-GGUF
DS=$HFREPOS/ISTA-DASLab--DeepSeek-V4.1-Flash-1017-GSQ-RCO-GGUF
shard=()
case "$key" in
  qwen4-iq4xs)     model=$QWEN4/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf;       label=inferssd__qwen4-35b-a3b-ud-iq4_xs ;;
  flashnext-iq2xs) model=$FN/UD-IQ2_XS/Qwen3.8-Flash-Next-UD-IQ2_XS-00001-of-00003.gguf; label=inferssd__qwen3.8-flash-next-ud-iq2_xs ;;
  flashnext-iq4xs) model=$FN/UD-IQ4_XS/Qwen3.8-Flash-Next-UD-IQ4_XS-00001-of-00004.gguf; label=inferssd__qwen3.8-flash-next-ud-iq4_xs ;;
  deepseek-iq2xxs) # first shard found by glob; the Engram table is a separate file passed with --shard (file names unverified until downloaded)
    model=$(ls "$DS"/*GSQ-RCO-IQ2_XXS-00001-of-*.gguf 2>/dev/null | head -1 || true)
    [ -z "$model" ] || shard=(--shard "$(ls "$DS"/*Engram-IQ4_NL.gguf | head -1)")
    label=inferssd__deepseek-v4.1-flash-gsq-rco-iq2_xxs ;;
  *) echo "unknown model '$key' (qwen4-iq4xs | flashnext-iq2xs | flashnext-iq4xs | deepseek-iq2xxs)" >&2; exit 2 ;;
esac
[ -n "${model:-}" ] && [ -f "$model" ] || { echo "model not downloaded yet: ${model:-$key}" >&2; exit 1; }

PORT=8083
BIN=${INFERSSD_BIN:?set INFERSSD_BIN to the inferssd-server binary of your build}
keytmp=$(engine_key_copy)
cleanup() { rm -f "$keytmp"; ./serve.sh stop inferssd >/dev/null 2>&1 || true; }
trap cleanup EXIT

./gpu_free.sh
# -np 1 = one slot, one request at a time. The other flags are the ones `inferssd serve` itself passes
# (mmap, no weight repacking, --fit, no warm-up); chat template and reasoning come from the GGUF (--jinja).
# shellcheck disable=SC2086
./serve.sh start inferssd "$PORT" env LD_LIBRARY_PATH="$CUDA_DIR/lib64" "$BIN" \
  -m "$model" "${shard[@]}" --host 127.0.0.1 --port "$PORT" -c "$CONTEXT" -np 1 -ngl auto --fit on \
  --mmap --no-repack --no-warmup --jinja --no-webui --alias local --api-key-file "$KEYFILE" ${ENGINE_ARGS:-}
save_server_log inferssd "$label" 'offload|CUDA0|VRAM|buffer|n_ctx|n_slots|fit|expert|ssd|error|warn'
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" --key-file "$keytmp" "$@" || echo "bench failed"
