#!/usr/bin/env bash
# End-to-end check of the chosen review model: start Bonsai 2.5 27B in the sandbox, run PR-Agent on it, stop it.
#   e2e_bonsai.sh <out-dir> <module:case>...
set -euo pipefail
cd "$(dirname "$0")"
. ./bench_env.sh
out=${1:?out dir}
shift
P=$PRISM_DIR
MODEL=${MODEL:-$BENCH_MODELS/prism-ml--Ternary-Bonsai-2.5-27B-GGUF/Ternary-Bonsai-2.5-27B-Q2_0.gguf}
PORT=8084
export GPU_BUDGET_MIB=${GPU_BUDGET_MIB:-11000}

./gpu_free.sh
margin=$(( $(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits) - GPU_BUDGET_MIB ))
[ "$margin" -lt 256 ] && margin=256
trap './serve.sh stop prism' EXIT
./serve.sh start prism "$PORT" /usr/bin/env LD_LIBRARY_PATH="$P:$CUDA_DIR/lib64" "$P/llama-server" \
  -m "$MODEL" --host 127.0.0.1 --port "$PORT" --alias local -c 49152 -np 1 -ngl auto --fit on --fit-target "$margin" \
  -ctk q8_0 -ctv q8_0 -fa on --jinja --no-webui --metrics
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
/usr/bin/python3 -B e2e_pragent.py --url "http://127.0.0.1:$PORT/v1" --out "$out" "$@"
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
