# Shared by run_basalt.sh, run_strata.sh, run_inferssd.sh (sourced, never run on its own).
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/bench_env.sh"
ENGINES=$BENCH_ENGINES
KEYFILE=$ENGINES/secrets/bench-api.key   # random key, owned by the engine user, mode 600; nothing prints it
HFREPOS=$BENCH_MODELS
CONTEXT=32768

# Copy the key into a private (mode 600) file on tmpfs so bench.py (your user) can send it. Prints the file's path only.
engine_key_copy() {
  local tmp
  tmp=$(mktemp -p "${XDG_RUNTIME_DIR:-/dev/shm}" benchkey.XXXXXX)
  sudo -n -u "$BENCH_ENGINE_USER" cat "$KEYFILE" > "$tmp"
  echo "$tmp"
}

# Save the lines of the engine's start log that matter (memory placement, context, slots, errors).
#   save_server_log <unit-name> <label> <egrep pattern>
save_server_log() {
  ./serve.sh logs "$1" 600 | grep -E -i "$3" | tail -40 > "results/$2.server.txt" || true
}
