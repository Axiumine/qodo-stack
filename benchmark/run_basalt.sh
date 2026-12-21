#!/usr/bin/env bash
# One Basalt benchmark run: start `basalt serve` in the sandbox (one request at a time, 32K context, API key),
# run bench.py against it, stop it. Never run it while another job uses the GPU.
#   run_basalt.sh <model> [bench.py args, e.g. --speed-only]
#   <model>:  qwen3.8-27b | flashnext-iq2xs | flashnext-iq4xs | deepseek-iq1m
#   env ENGINE_ARGS = extra `basalt serve` arguments (e.g. "--kv int8"), left unset by default.
set -euo pipefail
cd "$(dirname "$0")"
. ./engines_common.sh
key=${1:-}
[ -n "$key" ] || { sed -n '2,7p' "$0" >&2; exit 2; }
shift

case "$key" in
  qwen3.8-27b)     pack=$HFREPOS/jesdga--Qwen3.8-27B-Basalt/Qwen3.8-27B-QUASAR-NVFP4.basalt;                  label=basalt__qwen3.8-27b-nvfp4 ;;
  flashnext-iq2xs) pack=$HFREPOS/jesdga--Qwen3.8-Flash-Next-Basalt/Qwen3.8-FN-UD-IQ2_XS.basalt;              label=basalt__qwen3.8-flash-next-ud-iq2_xs ;;
  flashnext-iq4xs) pack=$HFREPOS/jesdga--Qwen3.8-Flash-Next-Basalt/Qwen3.8-FN-UD-IQ4_XS.basalt;              label=basalt__qwen3.8-flash-next-ud-iq4_xs ;;
  deepseek-iq1m)   pack=$HFREPOS/jesdga--DeepSeek-V4.1-Flash-1017-Basalt/DeepSeek-V4.1-Flash-1017-UD-IQ1_M.basalt; label=basalt__deepseek-v4.1-flash-ud-iq1_m ;;
  *) echo "unknown model '$key' (qwen3.8-27b | flashnext-iq2xs | flashnext-iq4xs | deepseek-iq1m)" >&2; exit 2 ;;
esac
[ -f "$pack" ] || { echo "pack not downloaded yet: $pack" >&2; exit 1; }

PORT=8081
BASALT=$ENGINES/basalt/basalt-v0.6.2-linux-x64
keytmp=$(engine_key_copy)
cleanup() { rm -f "$keytmp"; ./serve.sh stop basalt >/dev/null 2>&1 || true; }
trap cleanup EXIT

./gpu_free.sh
# --parallel 1 = one request at a time (Basalt's default, given explicitly); other requests wait their turn.
# shellcheck disable=SC2086
./serve.sh start basalt "$PORT" bash -c 'cd "$0" && exec env LD_LIBRARY_PATH='"$CUDA_DIR"'/lib64 bin/basalt "$@"' "$BASALT" \
  serve "$pack" --host 127.0.0.1 --port "$PORT" --max-context "$CONTEXT" --parallel 1 --alias local \
  --api-key-file "$KEYFILE" --image-remote-only ${ENGINE_ARGS:-}
save_server_log basalt "$label" 'GiB|VRAM|RAM|expert|context|kv|slot|parallel|draft|mtp|warn|error|fail'
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" --key-file "$keytmp" "$@" || echo "bench failed"
