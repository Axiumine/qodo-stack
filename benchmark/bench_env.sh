# Sourced by the benchmark scripts: loads bench.env (or the file named by BENCH_ENV) and sets the defaults.
_bench_env=${BENCH_ENV:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/bench.env}
if [ -f "$_bench_env" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$_bench_env"
  set +a
fi
export BENCH_MODELS=${BENCH_MODELS:-/opt/models}
export BENCH_ENGINES=${BENCH_ENGINES:-/opt/llm-engines}
export BENCH_ENGINE_USER=${BENCH_ENGINE_USER:-llmrun}
export BENCH_LLAMA_BIN=${BENCH_LLAMA_BIN:-/opt/llama.cpp/llama-server}
export PRISM_DIR=${PRISM_DIR:-/opt/prism-llama.cpp}
export STRATA_JB_DIR=${STRATA_JB_DIR:-/opt/strata-jb}
export CUDA_DIR=${CUDA_DIR:-/usr/local/cuda}
export BENCH_DATA=${BENCH_DATA:-/var/tmp/llm-datasets}
unset _bench_env
