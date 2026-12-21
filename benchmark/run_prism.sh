#!/usr/bin/env bash
# One run on PrismML's llama.cpp build (Bonsai 1-bit / ternary), on the GPU, in the sandbox.
#   run_prism.sh <label> <model.gguf> [--prompts DIR] [-- extra llama-server args...]
set -euo pipefail
cd "$(dirname "$0")"
. ./bench_env.sh
label=${1:?label}
model=${2:?model}
shift 2
bench_args=()
if [ "${1:-}" = "--prompts" ]; then bench_args=(--prompts "$2"); shift 2; fi
[ "${1:-}" = "--" ] && shift
P=$PRISM_DIR
PORT=8084

./gpu_free.sh
budget_args=()
if [ -n "${GPU_BUDGET_MIB:-}" ]; then
  margin=$(( $(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits) - GPU_BUDGET_MIB ))
  [ "$margin" -lt 256 ] && margin=256
  budget_args=(-ngl auto --fit on --fit-target "$margin")
fi
./serve.sh start prism "$PORT" /usr/bin/env LD_LIBRARY_PATH="$P:$CUDA_DIR/lib64" "$P/llama-server" \
  -m "$model" --host 127.0.0.1 --port "$PORT" -c 32768 -np 1 -ngl 999 -fa on --jinja --no-webui --metrics "${budget_args[@]}" "$@"
mkdir -p "results/$(dirname "$label")"
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" "${bench_args[@]}" ${BENCH_MAX_TOKENS:+--max-tokens "$BENCH_MAX_TOKENS"} ${BENCH_TIMEOUT:+--timeout "$BENCH_TIMEOUT"} ${BENCH_MAX_SECONDS:+--max-seconds "$BENCH_MAX_SECONDS"} ${BENCH_NO_PARALLEL:+--no-parallel} ${BENCH_SPEED_ONLY:+--speed-only} || echo "bench failed"
./serve.sh stop prism
