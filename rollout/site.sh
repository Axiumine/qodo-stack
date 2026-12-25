# Sourced by the install scripts: loads rollout/site.env (or the file named by QODO_SITE_ENV) and sets the defaults.
#   need NAME...   stops with a message that names every setting that is empty
site=${QODO_SITE_ENV:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/site.env}
if [ -f "$site" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$site"
  set +a
fi
export QODO_ROUTER_PORT=${QODO_ROUTER_PORT:-8080}
export QODO_DISPATCHER_PORT=${QODO_DISPATCHER_PORT:-8092}
export QODO_LLM_USER=${QODO_LLM_USER:-llmrun}
export QODO_GPU=${QODO_GPU:-0}
export QODO_TEXTFILE_DIR=${QODO_TEXTFILE_DIR:-/var/lib/node_exporter/textfile}
export QODO_PG_PORT=${QODO_PG_PORT:-5432}
export QODO_PG_DB=${QODO_PG_DB:-qodo}
export QODO_PG_SSLMODE=${QODO_PG_SSLMODE:-verify-ca}
export QODO_PG_ADDR=${QODO_PG_ADDR:-}
export QODO_RUNNER_LABEL=${QODO_RUNNER_LABEL:-pr-agent}
export QODO_RUNNER_GROUP=${QODO_RUNNER_GROUP:-qodo}
export QODO_MODELS_INI=${QODO_MODELS_INI:-}
export QODO_SETTINGS_FILE=${QODO_SETTINGS_FILE:-}
export QODO_HIDE_PATHS=${QODO_HIDE_PATHS:-}
export QODO_REVIEW_LLAMA_DIR=${QODO_REVIEW_LLAMA_DIR:-}
export QODO_REVIEW_LIB_PATH=${QODO_REVIEW_LIB_PATH:-}
export QODO_REVIEW_ENGINE_MODEL=${QODO_REVIEW_ENGINE_MODEL:-}
export QODO_REVIEW_OPTIONS=${QODO_REVIEW_OPTIONS:-}
export QODO_REVIEW_ENGINE_OPTIONS=${QODO_REVIEW_ENGINE_OPTIONS:-}
export QODO_REVIEW_THINK_RESERVE=${QODO_REVIEW_THINK_RESERVE:-}
export QODO_BACKUP_ROUTER_PORT=${QODO_BACKUP_ROUTER_PORT:-8083}
# `setup-qodo.sh --single-engine` leaves a mark: until `--two-engines`, every script keeps to one router, whatever QODO_REVIEW_LLAMA_DIR says.
export QODO_LAYOUT_MARK=${QODO_LAYOUT_MARK:-/etc/qodo-llm/single-engine}
export QODO_SINGLE_ENGINE=${QODO_SINGLE_ENGINE:-}
if [ -z "$QODO_SINGLE_ENGINE" ] && [ -e "$QODO_LAYOUT_MARK" ]; then QODO_SINGLE_ENGINE=yes; fi
# Has the main model an engine of its own?
two_engines() { [ -n "$QODO_REVIEW_LLAMA_DIR" ] && [ "$QODO_SINGLE_ENGINE" != yes ]; }
need() {
  local name missing=()
  for name in "$@"; do
    [ -n "${!name:-}" ] || missing+=("$name")
  done
  [ ${#missing[@]} -eq 0 ] || { echo "not set in $site: ${missing[*]} (copy rollout/site.env.example and fill it in)" >&2; exit 1; }
}
