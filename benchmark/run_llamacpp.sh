#!/usr/bin/env bash
# One llama.cpp benchmark run: start llama-server in the sandbox, run bench.py, stop it.
#   [BENCH_PROMPTS=prompts_hard] run_llamacpp.sh <label> <model.gguf> [extra llama-server args...]
set -euo pipefail
cd "$(dirname "$0")"
. ./bench_env.sh
label=${1:?label}
model=${2:?model}
shift 2
BIN=$BENCH_LLAMA_BIN
PORT=8080

./gpu_free.sh
# Stay inside the budget even when more is free: llama.cpp --fit leaves (free - budget) untouched (needs -ngl auto).
budget_args=()
if [ -n "${GPU_BUDGET_MIB:-}" ]; then
  margin=$(( $(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits) - GPU_BUDGET_MIB ))
  [ "$margin" -lt 256 ] && margin=256
  budget_args=(-ngl auto --fit on --fit-target "$margin")
fi
./serve.sh start lcpp "$PORT" "$BIN" -m "$model" --host 127.0.0.1 --port "$PORT" \
  -c 32768 -np 1 -ngl 999 -fa on --jinja --no-webui --metrics "${budget_args[@]}" "$@"
./serve.sh logs lcpp 400 | grep -E -i 'offload|CUDA0 (model|KV|compute) buffer|n_ctx|fit|error' | tail -12 \
  > "results/$label.server.txt" || true
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" --prompts "${BENCH_PROMPTS:-prompts}" ${BENCH_MAX_TOKENS:+--max-tokens "$BENCH_MAX_TOKENS"} ${BENCH_TIMEOUT:+--timeout "$BENCH_TIMEOUT"} ${BENCH_MAX_SECONDS:+--max-seconds "$BENCH_MAX_SECONDS"} ${BENCH_NO_PARALLEL:+--no-parallel} ${BENCH_SPEED_ONLY:+--speed-only} || echo "bench failed"
./serve.sh stop lcpp
