#!/usr/bin/env bash
# Put dashboards/qodo.json into Grafana's root folder over SSH, with its own file provider.
#   GRAFANA_SSH="ssh admin@grafana.example" bash deploy/deploy-grafana.sh
# The remote user needs passwordless sudo. Grafana is restarted only when the provider file is new or changed; a changed
# dashboard file is picked up within a minute, and replaces what was saved in Grafana's editor.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
. "$here/rollout/site.sh"
[ -n "${GRAFANA_SSH:-}" ] || { echo 'set GRAFANA_SSH, for example "ssh admin@grafana.example"' >&2; exit 1; }
read -r -a ssh_command <<< "$GRAFANA_SSH"
python3 -I -c 'import json,sys; json.load(open(sys.argv[1]))' "$here/dashboards/qodo.json"
tar -C "$here" --owner=0 --group=0 -cf - dashboards/qodo.json deploy/grafana-provider.yaml | "${ssh_command[@]}" 'sudo -n bash -c "
set -euo pipefail
t=\$(mktemp -d)
tar -C \$t -xf -
install -d -o root -g grafana -m 750 /etc/grafana/dashboards/root
install -o root -g grafana -m 640 \$t/dashboards/qodo.json /etc/grafana/dashboards/root/qodo.json
changed=0; cmp -s \$t/deploy/grafana-provider.yaml /etc/grafana/provisioning/dashboards/qodo-root.yaml || changed=1
install -o root -g grafana -m 640 \$t/deploy/grafana-provider.yaml /etc/grafana/provisioning/dashboards/qodo-root.yaml
rm -rf -- \"\$t\"
if [ \$changed = 1 ]; then systemctl restart grafana-server; fi
for i in \$(seq 1 60); do curl -sf -o /dev/null http://127.0.0.1:3000/api/health && break; sleep 2; done
echo grafana \$(systemctl is-active grafana-server), dashboard in the root folder, provider changed=\$changed
"'
