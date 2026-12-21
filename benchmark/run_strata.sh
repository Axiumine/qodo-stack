#!/usr/bin/env bash
# One Strata benchmark run: start `strata serve` in the sandbox from a prepared run config (one request at a
# time, 32K context, API key from the key file), run bench.py against it, stop it.
# Never run it while another job uses the GPU.
#   run_strata.sh <model> [bench.py args, e.g. --speed-only]
#   <model>:  qwen4-balanced | flashnext-iq2xs | flashnext-iq4xs
#   env ENGINE_ARGS = extra `strata serve` arguments, left unset by default.
# The run configs are made once, with internet, by ./strata_prepare.sh <model> (no GPU).
set -euo pipefail
cd "$(dirname "$0")"
. ./engines_common.sh
key=${1:-}
[ -n "$key" ] || { sed -n '2,9p' "$0" >&2; exit 2; }
shift

CFGDIR=$ENGINES/strata/install
case "$key" in
  qwen4-balanced)  cfg=$CFGDIR/strata-qwen4-35b-a3b-balanced.json; label=strata__qwen4-35b-a3b-balanced ;;
  flashnext-iq2xs) cfg=$CFGDIR/strata-unsloth-ud-iq2_xs.json;     label=strata__qwen3.8-flash-next-ud-iq2_xs ;;
  flashnext-iq4xs) cfg=$CFGDIR/strata-unsloth-ud-iq4_xs-v31.json; label=strata__qwen3.8-flash-next-ud-iq4_xs ;;
  *) echo "unknown model '$key' (qwen4-balanced | flashnext-iq2xs | flashnext-iq4xs)" >&2; exit 2 ;;
esac
sudo -n -u "$BENCH_ENGINE_USER" test -f "$cfg" || { echo "run config missing, run ./strata_prepare.sh $key first: $cfg" >&2; exit 1; }

PORT=8082
STRATA=$ENGINES/strata/bin/strata
keytmp=$(engine_key_copy)
cleanup() { rm -f "$keytmp"; ./serve.sh stop strata >/dev/null 2>&1 || true; }
trap cleanup EXIT

./gpu_free.sh
# --parallel 1 = one request at a time (Strata's default, given explicitly); the others wait in its queue.
# The API key goes in through STRATA_API_KEY, read from the key file inside the sandbox: it is on no command line.
# shellcheck disable=SC2086
./serve.sh start strata "$PORT" bash -c 'STRATA_API_KEY=$(cat "$0") && export STRATA_API_KEY && exec env STRATA_DATA_DIR="$1" STRATA_COMPONENTS_DIR="$2" "${@:3}"' \
  "$KEYFILE" "$ENGINES/strata/data" "$ENGINES/strata/components" \
  "$STRATA" serve --profile "$cfg" --host 127.0.0.1 --port "$PORT" --parallel 1 --offline ${ENGINE_ARGS:-}
save_server_log strata "$label" 'GiB|VRAM|RAM|expert|context|kv|slot|parallel|draft|mtp|warn|error|fail'
python3 -B bench.py --url "http://127.0.0.1:$PORT/v1" --model local --label "$label" --key-file "$keytmp" "$@" || echo "bench failed"
