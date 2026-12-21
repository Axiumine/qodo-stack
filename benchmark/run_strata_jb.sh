#!/usr/bin/env bash
# One benchmark run on the JetBrains Strata build (GPU compute, experts streamed from RAM), in the sandbox.
#   run_strata_jb.sh <label> <gguf-folder-or-shard1> [--prompts DIR] [-- extra run-strata.sh args]
# Needs the prepared bundle (run once: prepare_qwen4_gguf.py of the Strata build).
# One request at a time, reasoning on (= effort high), no internet, loopback only, lower CPU priority.
set -euo pipefail
cd "$(dirname "$0")"
. ./bench_env.sh
label=${1:?label}
model=${2:?model}
shift 2
bench_args=()
if [ "${1:-}" = "--prompts" ]; then bench_args=(--prompts "$2"); shift 2; fi
[ "${1:-}" = "--" ] && shift
S=$STRATA_JB_DIR
PORT=8082
unit=llmb-strata

./gpu_free.sh
systemctl --user stop "$unit" 2>/dev/null || true
systemctl --user reset-failed "$unit" 2>/dev/null || true
systemd-run --user --quiet --unit="$unit" --collect \
  --property=PrivateUsers=yes --property=ProtectHome=yes --property=ProtectSystem=strict \
  --property=ReadWritePaths="$S $model" \
  --property=InaccessiblePaths=-/srv --property=InaccessiblePaths=-/mnt \
  --property=InaccessiblePaths=-/var/www --property=InaccessiblePaths=-/etc/ssl/private \
  --property=PrivateTmp=yes --property=NoNewPrivileges=yes --property=Nice=10 \
  --property=IPAddressDeny=any --property=IPAddressAllow=localhost \
  --property=LimitMEMLOCK=infinity --property=WorkingDirectory=/tmp \
  --setenv=HOME=/tmp --setenv=XDG_CACHE_HOME=/tmp/.cache --setenv=HF_HUB_OFFLINE=1 --setenv=DO_NOT_TRACK=1 \
  --setenv=STRATA_UPDATE_CHECK=0 --setenv=PATH=$CUDA_DIR/bin:/usr/local/bin:/usr/bin:/bin \
  "$S/bin/run-strata.sh" "$model" --host 127.0.0.1 --port "$PORT" --parallel 1 --reasoning on --ctx-size 49152 "$@"
trap './serve.sh stop strata >/dev/null 2>&1; systemctl --user stop llmb-strata 2>/dev/null || true' EXIT
for _ in $(seq 1 "${SERVE_WAIT_S:-900}"); do
  if curl -s -m 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/v1/models" | grep -q '^[24]'; then ready=1; break; fi
  systemctl --user is-active --quiet "$unit" || { echo "strata exited:" >&2; journalctl --user -u "$unit" --no-pager -n 40 >&2; exit 1; }
  sleep 1
done
[ "${ready:-0}" = 1 ] || { echo "strata not ready in time" >&2; exit 1; }
echo "strata ready on 127.0.0.1:$PORT"
mkdir -p "results/$(dirname "$label")"
journalctl --user -u "$unit" --no-pager -n 400 2>/dev/null | grep -E -i 'GiB|VRAM|RAM|expert|context|slot|parallel|draft|warn|error' | tail -14 > "results/$label.server.txt" || true
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" "${bench_args[@]}" ${BENCH_MAX_TOKENS:+--max-tokens "$BENCH_MAX_TOKENS"} ${BENCH_TIMEOUT:+--timeout "$BENCH_TIMEOUT"} ${BENCH_MAX_SECONDS:+--max-seconds "$BENCH_MAX_SECONDS"} ${BENCH_NO_PARALLEL:+--no-parallel} ${BENCH_SPEED_ONLY:+--speed-only} || echo "bench failed"
ps -eo pcpu,args --sort=-pcpu | grep -E '[s]trata|[p]ython3 .*strata' | head -3 | cut -c1-120 > "results/$label.cpu.txt" || true
