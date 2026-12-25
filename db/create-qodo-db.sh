#!/usr/bin/env bash
# Create Qodo's own database on your PostgreSQL server and put the passwords where they belong. Run on the model host, in a terminal, as
# your own user. Asks for the PostgreSQL admin password and sudo. Settings: rollout/site.env (QODO_PG_*). Any PostgreSQL 16 or newer
# with TLS on (ssl = on) works; the logins must be allowed in pg_hba.conf from the hosts that use them (docs/INSTALL.md).
#   bash db/create-qodo-db.sh
# Safe to run again: roles and tables are kept, the four passwords are renewed and the files rewritten.
# The passwords are made here, hashed here (SCRAM-SHA-256: the server gets only the hash), and written straight to root-only
# files. They are never printed and never stored anywhere else.
# Set GRAFANA_SSH (for example "ssh admin@grafana.example", passwordless sudo there) to install the Grafana data source; without it
# the script tells you what to copy by hand.
# The webhook receiver and the recorder of the reviews run on the monitoring host, not on the model host (docs/monitoring-host.md). Their
# logins (qodo_receiver, qodo_recorder) are written there when MONITORING_SSH is set, for example
#   MONITORING_SSH="ssh admin@monitoring.example" bash db/create-qodo-db.sh
# The remote user needs passwordless sudo. The files go to /etc/qodo-monitoring/receiver and /etc/qodo-monitoring/recorder (each service sees
# only its own login), owned by MONITORING_OWNER (default 10001:10001, the user of the container image). Without MONITORING_SSH the two logins are renewed in the database and exist nowhere else: run
# the script again with it set, or the receiver and the recorder on the monitoring host cannot connect any more.
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "run as your own user, not with sudo" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
. "$here/../rollout/site.sh"
need QODO_PG_ADDR
getent group qododisp >/dev/null || { echo "no group qododisp: run rollout/setup-qodo.sh on this host first" >&2; exit 1; }
[ "$QODO_PG_SSLMODE" = require ] || need QODO_PG_CA_CERT
host=$QODO_PG_ADDR
admin=${PGADMIN:-postgres}

sudo -v
cert=$(mktemp)
trap 'rm -f -- "${cert:?}"' EXIT
[ "$QODO_PG_SSLMODE" = require ] || cat "$QODO_PG_CA_CERT" > "$cert"

read -r -s -p "Password of the PostgreSQL user $admin on $host: " PGPASSWORD
echo
export PGPASSWORD PGPORT="$QODO_PG_PORT" PGSSLMODE="$QODO_PG_SSLMODE"
[ "$QODO_PG_SSLMODE" = require ] || export PGSSLROOTCERT="$cert"
psql_admin() { psql -q -h "$host" -U "$admin" -v ON_ERROR_STOP=1 "$@"; }
psql_admin -d postgres -At -c 'SELECT 1' >/dev/null

newpass() { /usr/bin/python3 -I -c 'import secrets; print(secrets.token_urlsafe(32))'; }
verifier() { printf '%s' "$1" | /usr/bin/python3 -I "$here/scram.py"; }
dispatcher_pw=$(newpass); recorder_pw=$(newpass); reader_pw=$(newpass); receiver_pw=$(newpass)

echo "== roles, database, tables"
psql_admin -d postgres -v dispatcher_verifier="$(verifier "$dispatcher_pw")" -v recorder_verifier="$(verifier "$recorder_pw")" \
  -v reader_verifier="$(verifier "$reader_pw")" -v receiver_verifier="$(verifier "$receiver_pw")" -f "$here/01-roles.sql"
psql_admin -d postgres -v dbname="$QODO_PG_DB" -f "$here/02-database.sql"
psql_admin -d "$QODO_PG_DB" -f "$here/03-schema.sql"
psql_admin -d "$QODO_PG_DB" -f "$here/04-github-runs.sql"
psql_admin -d "$QODO_PG_DB" -f "$here/05-second-check.sql"
unset PGPASSWORD

echo "== passwords into root-only files on this host"
# /etc/qodo-dispatcher stays readable by the dispatcher's user (it reads its config there); the password file in it is root-only.
sudo install -d -m 750 -o root -g qododisp /etc/qodo-dispatcher
sudo chmod 750 /etc/qodo-dispatcher
sudo install -d -m 700 /etc/qodo-metrics
printf '%s\n' "$dispatcher_pw" | sudo tee /etc/qodo-dispatcher/pg-dispatcher.pass >/dev/null
printf '%s\n' "$recorder_pw" | sudo tee /etc/qodo-metrics/pg-recorder.pass >/dev/null
sudo chmod 600 /etc/qodo-dispatcher/pg-dispatcher.pass /etc/qodo-metrics/pg-recorder.pass

if [ -n "${MONITORING_SSH:-}" ]; then
  echo "== the receiver's and the recorder's logins on the monitoring host"
  read -r -a mon <<< "$MONITORING_SSH"
  owner=${MONITORING_OWNER:-10001:10001}
  [[ "$owner" =~ ^[0-9A-Za-z_.-]+:[0-9A-Za-z_.-]+$ ]] || { echo "MONITORING_OWNER must be user:group" >&2; exit 1; }
  put() {  # put NAME MODE: stdin becomes /etc/qodo-monitoring/NAME (NAME = receiver/pg.pass ...) on the monitoring host
    "${mon[@]}" "sudo -n install -d -m 755 /etc/qodo-monitoring && sudo -n install -d -m 750 -o ${owner%%:*} -g ${owner##*:} /etc/qodo-monitoring/${1%%/*} && sudo -n sh -c 'umask 077 && tee /etc/qodo-monitoring/$1 >/dev/null' && sudo -n chown $owner /etc/qodo-monitoring/$1 && sudo -n chmod $2 /etc/qodo-monitoring/$1"
  }
  printf '%s\n' "$receiver_pw" | put receiver/pg.pass 400
  printf '%s\n' "$recorder_pw" | put recorder/pg.pass 400
  if [ "$QODO_PG_SSLMODE" != require ]; then
    put receiver/pg-nodes.crt 444 < "$cert"
    put recorder/pg-nodes.crt 444 < "$cert"
  fi
else
  echo "MONITORING_SSH is not set: the logins qodo_receiver and qodo_recorder were renewed in the database but are NOT on the monitoring host" >&2
fi

out=$(mktemp -d)
python3 -I -B "$here/../rollout/render.py" "$out" grafana
datasource=$(cat "$out/qodo-pg.yaml")
rm -rf -- "${out:?}"
if [ -n "${GRAFANA_SSH:-}" ]; then
  echo "== the reader's password and the datasource on the Grafana host"
  read -r -a graf <<< "$GRAFANA_SSH"
  printf '%s\n' "$reader_pw" | "${graf[@]}" 'sudo -n install -d -o root -g grafana -m 750 /etc/grafana/secrets && sudo -n tee /etc/grafana/secrets/qodo-pg.pass >/dev/null && sudo -n chown root:grafana /etc/grafana/secrets/qodo-pg.pass && sudo -n chmod 640 /etc/grafana/secrets/qodo-pg.pass'
  if [ "$QODO_PG_SSLMODE" != require ]; then
    "${graf[@]}" 'sudo -n tee /etc/grafana/secrets/qodo-pg-ca.crt >/dev/null && sudo -n chown root:grafana /etc/grafana/secrets/qodo-pg-ca.crt && sudo -n chmod 644 /etc/grafana/secrets/qodo-pg-ca.crt' < "$cert"
  fi
  printf '%s\n' "$datasource" | "${graf[@]}" 'sudo -n tee /etc/grafana/provisioning/datasources/qodo-pg.yaml >/dev/null && sudo -n chown root:grafana /etc/grafana/provisioning/datasources/qodo-pg.yaml && sudo -n chmod 640 /etc/grafana/provisioning/datasources/qodo-pg.yaml && sudo -n systemctl restart grafana-server'
else
  echo "GRAFANA_SSH is not set: the Grafana data source was not installed (docs/INSTALL.md, \"Grafana\"). To install it, run this script again with" >&2
  echo "GRAFANA_SSH set (the passwords are renewed)." >&2
fi
unset dispatcher_pw recorder_pw reader_pw receiver_pw

echo "== restart the dispatcher and the recorder (model events) so that they connect"
sudo systemctl restart qodo-dispatcher.service
sudo systemctl restart qodo-recorder.service 2>/dev/null || echo "(the recorder is not installed yet)"
echo "done: database $QODO_PG_DB, four logins. On the monitoring host restart the receiver and the recorder so that they read the new passwords."
