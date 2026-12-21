#!/usr/bin/env bash
# Install the Qodo exporter and the recorder of the model events on the model host. Run as root; safe to run again.
#   sudo bash deploy/install-exporter.sh
#   sudo bash deploy/install-exporter.sh --remove
# Everything that comes from GitHub (the webhook receiver and its metrics qodo_github_*, the recorder of the reviews) runs on the monitoring
# host, the Prometheus server: see docs/monitoring-host.md. This host keeps what needs the model router and the GPU: the exporter of the
# router and the dispatcher, and the recorder of the model events (needs the database: QODO_PG_ADDR in rollout/site.env).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
. "$here/../rollout/site.sh"
units=(qodo-metrics.timer)

if [ "${1:-}" = "--remove" ]; then
  systemctl disable --now "${units[@]}" qodo-recorder.service 2>/dev/null || true
  rm -f /etc/systemd/system/qodo-recorder.service
  rm -f /etc/systemd/system/qodo-metrics.service /etc/systemd/system/qodo-metrics.timer
  rm -f "$QODO_TEXTFILE_DIR/qodo.prom"
  rm -rf /usr/local/lib/qodo-metrics
  systemctl daemon-reload
  echo "removed (state kept in /var/lib/qodo-metrics)"
  exit 0
fi

[ -d "$QODO_TEXTFILE_DIR" ] || { echo "no textfile folder QODO_TEXTFILE_DIR=$QODO_TEXTFILE_DIR: install node_exporter with the textfile collector first" >&2; exit 1; }
[ -s /etc/qodo-dispatcher/up-llm.key ] || { echo "no /etc/qodo-dispatcher/up-llm.key: run rollout/setup-qodo.sh first" >&2; exit 1; }
render() { python3 -I -B "$here/../rollout/render.py" "$@"; }
out=$(mktemp -d)
trap 'rm -rf -- "${out:?}"' EXIT
render "$out" metrics-unit
install -d -m 755 /usr/local/lib/qodo-metrics /etc/qodo-metrics
install -m 644 "$here/../exporter/qodo_exporter.py" /usr/local/lib/qodo-metrics/
install -m 644 "$here/../collector/qodo_recorder.py" /usr/local/lib/qodo-metrics/
install -m 644 "$out/qodo-metrics.service" "$here/qodo-metrics.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now "${units[@]}"
systemctl start qodo-metrics.service
# The recorder needs the database login that create-qodo-db.sh makes.
if [ -s /etc/qodo-metrics/pg-recorder.pass ]; then
  need QODO_PG_ADDR
  render "$out" recorder-unit
  install -m 644 "$out/qodo-recorder.service" /etc/systemd/system/qodo-recorder.service
  systemctl daemon-reload
  systemctl enable qodo-recorder.service
  systemctl restart qodo-recorder.service
  echo "recorder (model events): $(systemctl is-active qodo-recorder.service)"
else
  echo "recorder not installed: the database login does not exist yet (db/create-qodo-db.sh)"
fi
grep -h '^qodo_router_up\|^qodo_dispatcher_up' "$QODO_TEXTFILE_DIR/qodo.prom"
