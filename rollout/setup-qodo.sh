#!/usr/bin/env bash
# The Qodo stack on the model host: dispatcher and model router on loopback, their users and keys. NVIDIA GPU only.
# Run as root; safe to run again. Settings: rollout/site.env (see site.env.example).
#   sudo bash rollout/setup-qodo.sh
#   sudo bash rollout/setup-qodo.sh --single-engine   the way back: one router (LLAMA_DIR) serves both models; remembered by later runs
#   sudo bash rollout/setup-qodo.sh --two-engines     forget that: the main model on its own engine again (QODO_REVIEW_LLAMA_DIR)
#   bash rollout/setup-qodo.sh --render DIR           only write the files it would install to DIR: no root, nothing changed
# One router serves both models, or, with QODO_REVIEW_LLAMA_DIR in site.env, each model has a router of its own (docs/engines.md).
# A router loads no model by itself, so starting it uses no GPU memory: a model is loaded when a review asks for it.
# The HTTPS endpoint in front of the dispatcher is rollout/lan/endpoint.sh.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/site.sh"
usage() { echo "usage: $0 [--single-engine | --two-engines] [--render DIR]" >&2; exit 2; }
out_dir="" choice=""
while [ $# -gt 0 ]; do
  case "$1" in
    --render) [ -n "${2:-}" ] || usage; out_dir=$2; shift 2 ;;
    --single-engine) choice=single; shift ;;
    --two-engines) choice=two; shift ;;
    *) usage ;;
  esac
done
case "$choice" in
  single) export QODO_SINGLE_ENGINE=yes ;;
  two) export QODO_SINGLE_ENGINE=no; need QODO_REVIEW_LLAMA_DIR ;;
esac
need LLAMA_DIR CUDA_LIB_DIR MODELS_DIR QODO_REVIEW_MODEL QODO_BACKUP_MODEL
render() { python3 -I -B "$here/render.py" "$@"; }
names=(config models llm-unit dispatcher-unit)
engines=(qodo-llm.service)
ports=("$QODO_ROUTER_PORT")
if two_engines; then
  names+=(backup-models llm-backup-unit)
  engines+=(qodo-llm-backup.service)
  ports+=("$QODO_BACKUP_ROUTER_PORT")
fi
if [ -n "$out_dir" ]; then
  if [ -n "$QODO_PG_ADDR" ]; then export AUDIT=yes; names+=(audit-unit); fi
  render "$out_dir" "${names[@]}"
  cp "$here/qodo-gpu-probe.service" "$out_dir"/
  cp "${QODO_SETTINGS_FILE:-$here/settings.example.json}" "$out_dir/settings.json"
  echo "rendered into $out_dir"
  exit 0
fi
[ "$(id -u)" = 0 ] || { echo "run as root: sudo bash $0" >&2; exit 1; }
# everything that is missing is reported before anything is changed
bash "$here/check.sh" model-host
cfg=/etc/qodo-dispatcher

# 1. the user of the dispatcher
id qododisp >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /var/lib/qodo-dispatcher --shell /usr/sbin/nologin qododisp
# the user of the model router
id "$QODO_LLM_USER" >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /var/lib/qodo-llm --shell /usr/sbin/nologin "$QODO_LLM_USER"

# 2. the keys: new, random, root only, never printed
# The folder is readable by the dispatcher's user (it reads its config); the keys in it are root-only and reach the service as
# systemd credentials.
install -d -m 750 -o root -g qododisp "$cfg"
chmod 750 "$cfg"            # install -d leaves the mode of a folder that exists
chown root:qododisp "$cfg"
for key in ci.key up-llm.key; do
  if [ ! -s "$cfg/$key" ]; then
    (umask 077; openssl rand -hex 32 > "$cfg/$key")
  fi
  chmod 600 "$cfg/$key"
done

# 3. the program: a copy, so that it does not depend on another service's folder
install -d -m 755 /opt/qodo-dispatcher
for source in "$here"/../dispatcher/*.py; do
  install -m 644 "$source" /opt/qodo-dispatcher/
done

# 4. config and units
# The settings file (what to do when the GPU is short, CPU offload): kept if it exists, so that an edit survives a new setup run.
[ -f "$cfg/settings.json" ] || install -m 640 -o root -g qododisp "${QODO_SETTINGS_FILE:-$here/settings.example.json}" "$cfg/settings.json"
chown root:qododisp "$cfg/settings.json"
chmod 640 "$cfg/settings.json"
# The audit log (request log in PostgreSQL) is switched on when the database password exists (create-qodo-db.sh makes it).
audit=no
[ -s "$cfg/pg-dispatcher.pass" ] && audit=yes
export AUDIT="$audit" SETTINGS_IN_USE="$cfg/settings.json"
if [ "$audit" = yes ]; then
  need QODO_PG_ADDR
  if [ "$QODO_PG_SSLMODE" != require ]; then need QODO_PG_CA_CERT; install -m 644 "$QODO_PG_CA_CERT" "$cfg/pg-nodes.crt"; fi
  names+=(audit-unit)
fi
out=$(mktemp -d)
render "$out" "${names[@]}"
install -m 640 -o root -g qododisp "$out/config.json" "$cfg/config.json"
install -d -m 755 /etc/systemd/system/qodo-dispatcher.service.d
if [ "$audit" = yes ]; then
  install -m 644 "$out/audit.conf" /etc/systemd/system/qodo-dispatcher.service.d/audit.conf
else
  rm -f /etc/systemd/system/qodo-dispatcher.service.d/audit.conf
fi
# The routers' preset files follow the settings (allow_cpu_offload) and site.env (the model files).
install -d -m 755 /etc/qodo-llm
install -m 644 "$out/models.ini" /etc/qodo-llm/models.ini
install -m 644 "$out/qodo-llm.service" /etc/systemd/system/qodo-llm.service
if two_engines; then
  install -m 644 "$out/models-backup.ini" /etc/qodo-llm/models-backup.ini
  install -m 644 "$out/qodo-llm-backup.service" /etc/systemd/system/qodo-llm-backup.service
fi
install -m 644 "$out/qodo-dispatcher.service" /etc/systemd/system/qodo-dispatcher.service
rm -rf -- "${out:?}"
install -m 644 "$here/qodo-gpu-probe.service" /etc/systemd/system/
systemctl daemon-reload
# The check sees the files under the names the service will see them: a folder of links.
credcheck=$(mktemp -d)
ln -s "$cfg/ci.key" "$credcheck/ci.key"
ln -s "$cfg/up-llm.key" "$credcheck/up-llm.key"
if [ "$audit" = yes ]; then
  ln -s "$cfg/pg-dispatcher.pass" "$credcheck/pg.pass"
  [ -f "$cfg/pg-nodes.crt" ] && ln -s "$cfg/pg-nodes.crt" "$credcheck/pg-nodes.crt"
fi
# The check creates the audit spool folder: in a throwaway state folder, so that nothing root-owned appears in the real one.
mkdir -p "$credcheck/state"
CREDENTIALS_DIRECTORY="$credcheck" STATE_DIRECTORY="$credcheck/state" /usr/bin/python3 -B /opt/qodo-dispatcher/dispatcher.py "$cfg/config.json" --check-config
rm -rf -- "${credcheck:?}"

# 5. start the dispatcher, enable the models
# Repair what an earlier run may have left root-owned in the dispatcher's state folder.
[ -d /var/lib/qodo-dispatcher ] && chown -R qododisp:qododisp /var/lib/qodo-dispatcher
# The choice of --single-engine is kept for later runs (and for check.sh) until --two-engines.
case "$choice" in
  single) : > "$QODO_LAYOUT_MARK" ;;
  two) rm -f -- "${QODO_LAYOUT_MARK:?}" ;;
esac
if ! two_engines && [ -e /etc/systemd/system/qodo-llm-backup.service ]; then
  systemctl disable --now qodo-llm-backup.service 2>/dev/null || true
  rm -f /etc/systemd/system/qodo-llm-backup.service /etc/qodo-llm/models-backup.ini
  systemctl daemon-reload
fi
# The exporter and the recorder of the model events (deploy/install-exporter.sh) read the second router from this file.
if two_engines; then
  install -d -m 755 /etc/qodo-metrics
  echo "QODO_EXTRA_ROUTERS=--router-url http://127.0.0.1:$QODO_BACKUP_ROUTER_PORT" > /etc/qodo-metrics/routers.env
  chmod 644 /etc/qodo-metrics/routers.env
else
  rm -f /etc/qodo-metrics/routers.env
fi
systemctl enable "${engines[@]}" qodo-gpu-probe.service qodo-dispatcher.service
systemctl restart "${engines[@]}" qodo-gpu-probe.service
systemctl try-restart qodo-recorder.service 2>/dev/null || true
for _ in $(seq 1 15); do [ -s /run/qodo-gpu/vram.json ] && break; sleep 1; done
[ -s /run/qodo-gpu/vram.json ] || echo "warning: the GPU probe wrote no file yet: systemctl status qodo-gpu-probe (the dispatcher goes on when the GPU memory is unknown, see settings.json: if_probe_unknown)" >&2
systemctl restart qodo-dispatcher.service
# The dispatcher checks its config before it starts and the routers need a moment: wait for all of them, up to 60 seconds.
ready=no
for _ in $(seq 1 60); do
  ready=yes
  for port in "$QODO_DISPATCHER_PORT" "${ports[@]}"; do curl -sf -m 2 -o /dev/null "http://127.0.0.1:$port/health" || ready=no; done
  [ "$ready" = yes ] && break
  sleep 1
done
[ "$ready" = yes ] || { echo "the dispatcher or a router did not become ready: systemctl status qodo-dispatcher ${engines[*]}" >&2; exit 1; }
curl -s -m 5 "http://127.0.0.1:$QODO_DISPATCHER_PORT/health" | head -c 400; echo
echo "OK: ${engines[*]} and the dispatcher are running (request log in PostgreSQL: $audit); no model is loaded until a review asks for it."
