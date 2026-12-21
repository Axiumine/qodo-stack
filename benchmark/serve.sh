#!/usr/bin/env bash
# Start an inference engine natively on the GPU as the sandbox user (bench.env: BENCH_ENGINE_USER), sandboxed:
# no access to /home, client folders or the internet; models read-only; 127.0.0.1 only.
#
#   serve.sh start <name> <port> <command> [args...]   start and wait until /v1/models answers
#   serve.sh stop  <name>                                stop it
#   serve.sh logs  <name>                                last log lines
#   serve.sh net   <name> <command> [args...]            one-off command WITH internet (installs)
set -euo pipefail

. "$(cd "$(dirname "$0")" && pwd)/bench_env.sh"
ENGINES=$BENCH_ENGINES
HIDE=(--property=InaccessiblePaths=-/srv --property=InaccessiblePaths=-/mnt --property=InaccessiblePaths=-/var/www
  --property=InaccessiblePaths=-/etc/ssl/private)
for path in ${BENCH_HIDE_PATHS:-}; do HIDE+=("--property=InaccessiblePaths=-$path"); done
SANDBOX=(
  --uid="$BENCH_ENGINE_USER" --gid="$BENCH_ENGINE_USER"
  --property=SupplementaryGroups=video --property=SupplementaryGroups=render
  --property=ProtectHome=yes --property=ProtectSystem=strict
  --property=ReadWritePaths=$ENGINES
  "${HIDE[@]}"
  --property=PrivateTmp=yes --property=NoNewPrivileges=yes
  --property=LimitMEMLOCK=infinity
  --setenv=HOME=$ENGINES --setenv=XDG_CACHE_HOME=$ENGINES/.cache
  --setenv=HF_HUB_OFFLINE=1 --setenv=VLLM_NO_USAGE_STATS=1 --setenv=DO_NOT_TRACK=1
  --setenv=TRTLLM_NO_USAGE_STATS=1 --setenv=STRATA_UPDATE_CHECK=0
  --setenv=PATH=$CUDA_DIR/bin:/usr/local/bin:/usr/bin:/bin
  --property=WorkingDirectory=$ENGINES
)
OFFLINE=(--property=IPAddressDeny=any --property=IPAddressAllow=localhost)

# Without passwordless sudo the engine runs as a sandboxed *user* unit: same rule, no /home, no /run/user sockets,
# no project folders, no LAN or internet, everything read-only.
RUN=(sudo -n systemd-run) CTL=(sudo -n systemctl) LOGS=(sudo -n journalctl -u)
if ! sudo -n true 2>/dev/null; then
  RUN=(systemd-run --user) CTL=(systemctl --user) LOGS=(journalctl --user -u)
  MASK=()
  [ -n "${BENCH_SANDBOX_MASK:-}" ] && MASK=(--property=TemporaryFileSystem="$BENCH_SANDBOX_MASK" --property=BindReadOnlyPaths="$ENGINES")
  SANDBOX=(
    --property=PrivateUsers=yes --property=ProtectHome=yes --property=ProtectSystem=strict
    "${MASK[@]}" "${HIDE[@]}"
    --property=PrivateTmp=yes --property=NoNewPrivileges=yes
    --property=Nice=10                      # other work comes first on the CPU (hybrid models use it)
    --setenv=HOME=/tmp --setenv=XDG_CACHE_HOME=/tmp/.cache
    --setenv=HF_HUB_OFFLINE=1 --setenv=DO_NOT_TRACK=1
    --setenv=PATH=$CUDA_DIR/bin:/usr/local/bin:/usr/bin:/bin
    --property=WorkingDirectory=/tmp
  )
fi

cmd=${1:?start|stop|logs|net}
name=${2:?name}
unit="llmb-$name"

case "$cmd" in
  start)
    port=${3:?port}
    shift 3
    "${CTL[@]}" stop "$unit" 2>/dev/null || true
    "${CTL[@]}" reset-failed "$unit" 2>/dev/null || true
    "${RUN[@]}" --quiet --unit="$unit" --collect "${SANDBOX[@]}" "${OFFLINE[@]}" "$@"
    for _ in $(seq 1 "${SERVE_WAIT_S:-900}"); do
      if curl -s -m 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/v1/models" | grep -q '^[24]'; then
        echo "$unit ready on 127.0.0.1:$port"
        exit 0
      fi
      if ! "${CTL[@]}" is-active --quiet "$unit"; then
        echo "$unit exited:" >&2
        "${LOGS[@]}" "$unit" --no-pager -n 40 >&2
        exit 1
      fi
      sleep 1
    done
    echo "$unit not ready in time (SERVE_WAIT_S, default 900 s)" >&2
    exit 1
    ;;
  stop)
    "${CTL[@]}" stop "$unit" 2>/dev/null || true
    for _ in $(seq 1 60); do
      "${CTL[@]}" is-active --quiet "$unit" || break
      sleep 1
    done
    echo "$unit stopped"
    ;;
  logs)
    "${LOGS[@]}" "$unit" --no-pager -n "${3:-60}"
    ;;
  net)
    shift 2
    sudo -n systemd-run --quiet --wait --pipe --collect --unit="$unit-net" "${SANDBOX[@]}" \
      --setenv=HF_HUB_OFFLINE=0 "$@"
    ;;
  *)
    echo "unknown command $cmd" >&2
    exit 2
    ;;
esac
