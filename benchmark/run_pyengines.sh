#!/usr/bin/env bash
# One vLLM / SGLang / ExLlamaV3 (TabbyAPI) benchmark run, same settings as the llama.cpp runs:
# one request at a time, 32K context, thinking effort medium, MTP draft 2 where the engine supports it.
# Started in the engine-user sandbox (serve.sh: no home, no internet, 127.0.0.1 only), then bench.py, then stop.
#   [BENCH_PROMPTS=prompts_hard] run_pyengines.sh <engine> <model> [label-prefix, e.g. hard/]
#   <engine>: vllm | sglang | exl3        <model>: qwen3.8-27b
# Weights: never with trust_remote_code (repos checked: no .py files).
set -euo pipefail
cd "$(dirname "$0")"
. ./engines_common.sh
engine=${1:-}; model=${2:-}; prefix=${3:-}
[ -n "$engine" ] && [ -n "$model" ] || { sed -n '2,7p' "$0" >&2; exit 2; }
EFFORT='{"reasoning_effort":"medium"}'

case "$engine:$model" in
  vllm:qwen3.8-27b|sglang:qwen3.8-27b)
    dir=$HFREPOS/RadixArk--Qwen3.8-27B-NVFP4; label=${engine}__qwen3.8-27b-nvfp4-mtp2 ;;
  exl3:qwen3.8-27b)
    dir=$HFREPOS/turboderp--Qwen3.8-27B-exl3-4.00bpw; label=exl3__qwen3.8-27b-4.0bpw ;;
  *) echo "unknown engine/model '$engine' '$model'" >&2; exit 2 ;;
esac
label=$prefix$label
ls "$dir"/*.safetensors >/dev/null 2>&1 || { echo "weights not downloaded yet: $dir" >&2; exit 1; }
# weights only: refuse a model folder that ships code or pickles (would run with trust_remote_code or old loaders)
code=$(find "$dir" -path "$dir/.cache" -prune -o -type f \( -name '*.py' -o -name '*.pyc' -o -name '*.pkl' -o -name '*.pickle' \
  -o -name '*.pt' -o -name '*.pth' -o -name '*.bin' -o -name '*.so' \) -print | head -3)
[ -z "$code" ] || { echo "refused: model folder contains code or pickle files: $code" >&2; exit 1; }
mkdir -p "$(dirname "results/$label")"
trap './serve.sh stop "$engine" >/dev/null 2>&1 || true' EXIT

./gpu_free.sh
case "$engine" in
  vllm)
    PORT=8085
    ./serve.sh start vllm "$PORT" /bin/sh -c 'cd "$0" && PATH=$0/.venv/bin:$PATH CUDA_HOME='"$CUDA_DIR"' exec .venv/bin/vllm serve "$@"' \
      "$ENGINES/vllm" "$dir" --host 127.0.0.1 --port "$PORT" --served-model-name local \
      --max-model-len "$CONTEXT" --max-num-seqs 1 --gpu-memory-utilization 0.93 --language-model-only \
      --enable-prefix-caching --reasoning-parser qwen3 --default-chat-template-kwargs "$EFFORT" \
      --speculative-config '{"method":"mtp","num_speculative_tokens":2}'
    pattern='GiB|memory|KV cache|max_model_len|speculative|mtp|graph|warn|error|fail' ;;
  sglang)
    PORT=8086
    ./serve.sh start sglang "$PORT" /bin/sh -c 'cd "$0" && PATH=$0/.venv/bin:$PATH CUDA_HOME='"$CUDA_DIR"' exec .venv/bin/python -m sglang.launch_server "$@"' \
      "$ENGINES/sglang" --model-path "$dir" --host 127.0.0.1 --port "$PORT" --served-model-name local \
      --context-length "$CONTEXT" --max-running-requests 1 --mem-fraction-static 0.88 \
      --reasoning-parser qwen3 --default-chat-template-kwargs "$EFFORT" \
      --speculative-algorithm NEXTN --speculative-num-steps 2 --speculative-eagle-topk 1 --speculative-num-draft-tokens 3
    pattern='GB|mem|KV|context|speculative|nextn|graph|warn|error|fail' ;;
  exl3)
    PORT=8087
    # ExLlamaV3 has no MTP; one generation job at a time; auth off is safe here: 127.0.0.1 only, offline sandbox.
    ./serve.sh start exl3 "$PORT" /bin/sh -c 'cd "$0" && exec ../.venv/bin/python main.py "$@"' \
      "$ENGINES/exllamav3/tabbyAPI" --host 127.0.0.1 --port "$PORT" --disable-auth true \
      --model-dir "$(dirname "$dir")" --model-name "$(basename "$dir")" \
      --max-seq-len "$CONTEXT" --cache-size "$CONTEXT" --max-batch-size 1 --vision false --warmup true \
      --reasoning true --template-vars-default "$EFFORT"
    pattern='GB|VRAM|cache|seq|batch|reason|warn|error|fail' ;;
esac
save_server_log "$engine" "$label" "$pattern"
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" \
  --prompts "${BENCH_PROMPTS:-prompts}" || echo "bench failed"
