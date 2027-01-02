# The monitoring host: GitHub webhook receiver and review recorder

Everything that comes from GitHub runs on the monitoring host (the machine with Prometheus), not on the model host. GitHub sends an
organisation webhook (events `workflow_job` and `workflow_run`) through a Cloudflare tunnel to a small receiver. There is no GitHub API
call, no GitHub token and no polling anywhere.

```
GitHub organisation webhook  --HTTPS-->  Cloudflare tunnel  -->  cloudflared  -->  receiver :9200  (POST /webhook only)
                                                                                    |-- :9201 /metrics  <-- Prometheus  --> Grafana
                                                                                    '-- qodo.github_runs (PostgreSQL)
                                                                                              |
                                          recorder (--jobs reviews) reads qodo.github_runs + dispatcher.request_log + qodo.model_events
                                                                                              '--> qodo.reviews  --> Grafana
```

## What runs where

| Part | Where | Why |
|---|---|---|
| `receiver/qodo_webhook_receiver.py`: webhook in, `qodo_github_*` metrics out, rows into `qodo.github_runs` | monitoring host | it only needs the Internet (through the tunnel) and the database |
| `collector/qodo_recorder.py --jobs reviews`: one `qodo.reviews` row per finished PR-Agent run | monitoring host | it reads only the database |
| cloudflared tunnel | monitoring host (optional, in the same compose file) | brings the webhook to the receiver without an open port |
| Prometheus scrape job `qodo-webhook-receiver` | monitoring host | |
| dispatcher, GPU probe, model router (`rollout/`) | model host | they use the GPU |
| `exporter/qodo_exporter.py` (router and dispatcher metrics for the node_exporter) | model host | the router and the dispatcher listen on the model host's loopback |
| `collector/qodo_recorder.py --jobs events` (model load events) | model host | it reads the routers every second, and they listen on loopback |

The recorder is the same program in two places, with different jobs: the model host keeps the one that notes which model the router has
loaded, the monitoring host runs the one that builds the review rows. Both write to the same database.

## What you need

- A Linux host with Prometheus (or reachable by it): Debian, Ubuntu, Fedora, RHEL 9 and its rebuilds (Rocky, Alma; SELinux enforcing),
  Alpine (OpenRC, musl). Any other Linux with Python 3.9 or newer, or with Docker or Podman. What was tried: see "What was tested" at the end.
- The database of the stack (`db/create-qodo-db.sh`), including `db/04-github-runs.sql` and the login `qodo_receiver`. Run the script again after
  updating (it renews the passwords; it asks for the PostgreSQL admin password and is run on the model host). To put the receiver's and the
  recorder's logins on this host in one step: `MONITORING_SSH="ssh admin@monitoring.example" bash db/create-qodo-db.sh` (the remote user needs
  passwordless sudo; the files go to `/etc/qodo-monitoring/receiver` and `/etc/qodo-monitoring/recorder`; set `MONITORING_OWNER=user:group` for
  the owner they should have, 10001:10001 by default, the user of the container image).
- A Cloudflare account with a domain, for the tunnel (or your own reverse proxy with a public HTTPS address).
- Owner of the GitHub organisation, to add the webhook.

The receiver and the exporter use only the Python standard library (3.9 or newer, no `match`, no `X | Y` types, no module added after 3.9).
Only the database driver (psycopg) is a package; `monitoring/requirements.txt` pins it with hashes, and the binary wheels exist for glibc and musl.

## With containers (the main way)

The image (`monitoring/Containerfile`) is Python on Alpine, pinned by tag and digest, runs as user 10001 and works with a read-only root file
system. `monitoring/compose.yaml` has the services `receiver`, `recorder` and, optional, `cloudflared` (profile `tunnel`), with health
checks, a restart policy, dropped capabilities and `:Z` labels on the secret directories.

### 1. The container engine

| System | Commands |
|---|---|
| Debian, Ubuntu | Docker Engine with the Compose plugin from Docker's repository (docs.docker.com/engine/install), or `sudo apt install podman podman-compose` |
| Fedora | `sudo dnf install podman podman-compose`, or `moby-engine docker-compose` |
| RHEL, Rocky, Alma (SELinux enforcing) | `sudo dnf install podman`; for `podman-compose` enable EPEL, or use Docker's repository for the Compose plugin |
| Alpine | `apk add docker docker-cli-compose && rc-update add docker boot && service docker start` |

Below `docker compose` can be `podman-compose`, or `podman compose`.

### 2. Files and secrets

Secrets are files, not environment variables, and each service sees only its own directory.

```bash
sudo install -d -m 755 /etc/qodo-monitoring
sudo install -d -m 750 -o 10001 -g 10001 /etc/qodo-monitoring/receiver /etc/qodo-monitoring/recorder

# The webhook secret: random, written straight to the file. It is shown once, when you paste it into GitHub (step 6).
sudo sh -c 'umask 077 && openssl rand -hex 32 > /etc/qodo-monitoring/receiver/webhook.secret'
sudo chown 10001:10001 /etc/qodo-monitoring/receiver/webhook.secret

# The database logins and the CA certificate of the database: pg.pass and pg-nodes.crt in each directory. create-qodo-db.sh writes them
# (see "What you need"). The receiver gets the login qodo_receiver, the recorder qodo_recorder.
```

Rootless Podman (no sudo): use a directory of yours, `export QODO_CONFIG_DIR=$HOME/qodo-monitoring`, and give the files to the container's user
with `podman unshare chown -R 10001:10001 $QODO_CONFIG_DIR/receiver $QODO_CONFIG_DIR/recorder`. For the containers to start at boot run
`loginctl enable-linger`.

### 3. Settings

```bash
cp monitoring/qodo-monitoring.env.example monitoring/qodo-monitoring.env     # edit QODO_PG_HOST and, if you need them, the other lines
```

No secret is in this file. It is ignored by git (`monitoring/*.env`).

### 4. The image, and start

```bash
monitoring/build-image.sh                    # docker or podman; the image localhost/qodo-monitoring:latest
docker compose -f monitoring/compose.yaml up -d
docker compose -f monitoring/compose.yaml ps  # receiver and recorder: healthy
```

To use the ready image instead of building one (linux/amd64 and linux/arm64), set its name and start without a build:

```bash
export QODO_IMAGE=ghcr.io/axiumine/qodo-monitoring:1.0.0
docker compose -f monitoring/compose.yaml up -d --no-build
```

The workflow `.github/workflows/monitoring-image.yml` builds it on a tag `monitoring-v<version>`. In a fork it is off until you set the repository
variable `QODO_IMAGE_BUILD` to `true`; the image is then `ghcr.io/<your organisation>/qodo-monitoring`. Other settings of the compose file are environment variables:
`QODO_CONFIG_DIR` (default `/etc/qodo-monitoring`), `QODO_METRICS_BIND` (the address the metrics port is published on, default `127.0.0.1`),
`QODO_UID` and `QODO_GID`.

### SELinux (Fedora, RHEL, Rocky, Alma)

- The label `:Z` on each secret directory gives it to that container alone (`container_file_t` with its own category). Use a directory made for
  this, as above: never put `:Z` on a system directory such as `/etc` itself, and do not share one directory between two services (the second
  container would take the label from the first). The compose file therefore mounts one directory per service.
- `ls -dZ /etc/qodo-monitoring/receiver` shows `container_file_t` after the first start.
- A denial shows in `sudo ausearch -m avc -ts recent`. Do not switch SELinux off.
- The metrics port is published on 127.0.0.1 by Podman or Docker: no `semanage port` is needed. For Prometheus on another host set
  `QODO_METRICS_BIND` to this host's address and open the port: `sudo firewall-cmd --permanent --add-port=9201/tcp && sudo firewall-cmd --reload`.

### 5. Prometheus

Add the job of `monitoring/prometheus-scrape.yml` to `prometheus.yml`, then reload Prometheus (`kill -HUP`, or `systemctl reload prometheus`).
`qodo_github_jobs_queued` should answer within a scrape interval.

### 6. The tunnel and the organisation webhook

See the next two sections. When both are done the first delivery is GitHub's `ping`.

## Without containers

Python 3.9 or newer: Debian 11 and 12 have 3.9 and 3.11, Ubuntu 22.04 and 24.04 have 3.10 and 3.12, RHEL 9 and rebuilds have 3.9, Fedora and
Alpine are newer (RHEL 8 has 3.6: `sudo dnf install python3.9` and use `python3.9` below). One virtual environment holds the driver for both programs.

| System | Packages |
|---|---|
| Debian, Ubuntu | `sudo apt install python3 python3-venv` |
| Fedora, RHEL, Rocky, Alma | `sudo dnf install python3 python3-pip` |
| Alpine | `apk add python3 py3-pip` |

```bash
sudo install -d -m 755 /opt/qodo-monitoring /etc/qodo-monitoring
sudo python3 -m venv /opt/qodo-monitoring/venv
sudo /opt/qodo-monitoring/venv/bin/pip install --require-hashes --only-binary=:all: -r monitoring/requirements.txt
sudo install -m 644 receiver/qodo_webhook_receiver.py collector/qodo_recorder.py /opt/qodo-monitoring/
sudo install -m 644 monitoring/qodo-monitoring.env.example /etc/qodo-monitoring/qodo.env      # then edit QODO_PG_HOST
```

Two system users, one per service. The receiver is the one that faces the Internet, so it cannot read the recorder's database login.

```bash
# Debian, Ubuntu, Fedora, RHEL, Rocky, Alma
sudo useradd --system --no-create-home --shell /usr/sbin/nologin qodo-receiver
sudo useradd --system --no-create-home --shell /usr/sbin/nologin qodo-recorder
# Alpine
sudo addgroup -S qodo-receiver && sudo adduser -S -D -H -G qodo-receiver -s /sbin/nologin qodo-receiver
sudo addgroup -S qodo-recorder && sudo adduser -S -D -H -G qodo-recorder -s /sbin/nologin qodo-recorder
```

Secrets: `/etc/qodo-monitoring/receiver/{webhook.secret,pg.pass,pg-nodes.crt}` and `/etc/qodo-monitoring/recorder/{pg.pass,pg-nodes.crt}`, as above,
but owned by the service's user (`root:qodo-receiver`, directory 0750, files 0640; the same for the recorder). If `create-qodo-db.sh` wrote them
for the containers (owner 10001), change the owner:

```bash
sudo chown -R root:qodo-receiver /etc/qodo-monitoring/receiver && sudo chmod 750 /etc/qodo-monitoring/receiver && sudo chmod 640 /etc/qodo-monitoring/receiver/*
sudo chown -R root:qodo-recorder /etc/qodo-monitoring/recorder && sudo chmod 750 /etc/qodo-monitoring/recorder && sudo chmod 640 /etc/qodo-monitoring/recorder/*
```

### systemd (Debian, Ubuntu, Fedora, RHEL, Rocky, Alma)

```bash
sudo install -m 644 monitoring/systemd/qodo-webhook-receiver.service monitoring/systemd/qodo-review-recorder.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now qodo-webhook-receiver qodo-review-recorder
systemctl status qodo-webhook-receiver qodo-review-recorder      # active (running)
journalctl -u qodo-webhook-receiver -n 20
```

The units have the usual sandbox (`ProtectSystem=strict`, no capabilities, system call filter, `MemoryDenyWriteExecute`, own network families only).
`systemd-analyze security qodo-webhook-receiver` shows the score. SELinux enforcing needs no policy for them: the files under `/opt` and `/etc` have
the default labels (`sudo restorecon -Rv /opt/qodo-monitoring /etc/qodo-monitoring` if you copied them from elsewhere), and the services run in the
`unconfined_service_t` domain. If something is denied, `sudo ausearch -m avc -ts recent` says what.

### OpenRC (Alpine)

```bash
sudo install -m 755 monitoring/openrc/qodo-webhook-receiver monitoring/openrc/qodo-review-recorder /etc/init.d/
sudo rc-update add qodo-webhook-receiver default && sudo rc-update add qodo-review-recorder default
sudo rc-service qodo-webhook-receiver start && sudo rc-service qodo-review-recorder start
```

The scripts use `supervise-daemon` (it restarts the program when it dies), send the output to syslog (`logread -f | grep qodo`) and read
`/etc/qodo-monitoring/qodo.env`. Other users or paths: set `qodo_user`, `qodo_group`, `qodo_home`, `qodo_config` in `/etc/conf.d/<service name>`.

### Prometheus and the tunnel

The receiver listens on 127.0.0.1:9200 (webhook) and 127.0.0.1:9201 (metrics). Set `QODO_METRICS_HOST` in `qodo.env` when Prometheus is on another
host. Install cloudflared from Cloudflare's packages and run `sudo cloudflared service install <TOKEN>`; the public hostname points to
`http://127.0.0.1:9200`.

## The Cloudflare tunnel

Done by hand in the Cloudflare dashboard (nothing in this repository creates a tunnel):

1. Zero Trust, Networks, Tunnels, Create a tunnel, type Cloudflared, name it (for example `qodo-webhook`).
2. Copy the token Cloudflare shows. It is a secret. Put it in `monitoring/cloudflared.env` (copy `cloudflared.env.example`, mode 0600) as
   `TUNNEL_TOKEN=<token>`. Do not paste it in a chat or a commit.
3. Public hostname: a name in your domain, for example `qodo-hook.example.org`. Service type HTTP, URL `receiver:9200` (the service name in the compose
   file; `127.0.0.1:9200` when cloudflared runs on the host). Path: `webhook` (a second fence: the receiver serves nothing else on this port).
4. `docker compose -f monitoring/compose.yaml --profile tunnel up -d`. The tunnel shows "Healthy" in the dashboard.

Only the webhook port is behind the tunnel. `/metrics` and `/healthz` are on the other port, which is published on 127.0.0.1 only. Optionally add a
Cloudflare WAF rule that lets only GitHub's webhook addresses through (`curl -s https://api.github.com/meta`, key `hooks`).

## The organisation webhook (by hand)

GitHub, the organisation, Settings, Webhooks, Add webhook:

| Field | Value |
|---|---|
| Payload URL | `https://qodo-hook.example.org/webhook` (your public hostname, with `/webhook`) |
| Content type | `application/json` |
| Secret | the content of `/etc/qodo-monitoring/receiver/webhook.secret` (`sudo cat` it and paste) |
| SSL verification | Enable SSL verification |
| Which events | Let me select individual events: tick **Workflow jobs** and **Workflow runs**, untick everything else |
| Active | ticked |

Then open the webhook, "Recent Deliveries": the first one is `ping`, answered `200` with `{"result":"pong"}`. A `401` is a different secret on the
two sides; a `415` is a content type other than `application/json`. No other event is needed: the receiver answers `202` ("ignored") to any
other and does nothing with it.

The webhook of an organisation covers every repository of it, public and private. Repositories that belong to a user, not to the organisation, need
a webhook of their own.

## Rotating the webhook secret

GitHub signs each delivery with the secret it has at that moment, and the two sides cannot change at the same instant, so the receiver accepts
several secrets at once: the file has one per line, the first is the current one and the others are older ones.

1. Add the new secret on top, keep the old one below:
   `sudo sh -c 'umask 077 && { openssl rand -hex 32; cat /etc/qodo-monitoring/receiver/webhook.secret; } > /etc/qodo-monitoring/receiver/webhook.new && mv /etc/qodo-monitoring/receiver/webhook.new /etc/qodo-monitoring/receiver/webhook.secret'`
   and fix the owner as in "Files and secrets" (`10001`, or `root:qodo-receiver`).
2. Tell the receiver to read the file again, without a restart: `docker compose -f monitoring/compose.yaml kill -s HUP receiver`
   (Podman: `podman kill --signal HUP <container>`), or `sudo systemctl reload qodo-webhook-receiver`, or `sudo rc-service qodo-webhook-receiver reload`.
   The log says "webhook secret read again".
3. In GitHub, edit the webhook and put the first line of the file in "Secret". Check "Recent Deliveries": new deliveries are `200`.
4. Remove the old secret (the second line) from the file and read it again as in step 2.

A restart also reads the file, but empties the queue gauges (see below). If the old secret leaked, do not keep it: write only the new one in step 1
and, in GitHub, redeliver the deliveries that failed.

The database passwords are renewed by running `db/create-qodo-db.sh` again (with `MONITORING_SSH`), then restarting the receiver and the recorder.

## What to expect

- The queue gauges (`qodo_github_jobs_queued`, `..._in_progress`, `..._oldest_queued_seconds`) are in memory. After a restart the receiver knows only the jobs
  it sees from then on; a job that starts or ends is still counted in the histograms and results. A job whose next event is lost leaves the gauges after
  `QODO_QUEUE_TTL` (6 hours by default) and shows in `qodo_github_jobs_expired_total`.
- GitHub does not send a delivery again by itself. After an outage open the webhook, "Recent Deliveries", and redeliver the failed ones: a repeated
  delivery is recognised by its id and counted once, an old `queued` event is ignored, and a `completed` event of a job still counts.
- A review run is only recorded in `qodo.reviews` when the receiver wrote its row to `qodo.github_runs`: a run that happened while the receiver was down
  needs its deliveries redelivered. The recorder checks every minute and waits 2 minutes after the end of a run for late request rows.
- Labels are capped (64 runner labels, 200 repositories); more are counted as `other`. Unknown conclusions are counted as `other`.
- The metric `qodo_github_db_rows_total{result="dropped"}` or `qodo_github_db_pending` above 0 for long means the database is not reachable or refuses
  rows; the receiver keeps up to 5000 rows in memory and tries again.
- Test without GitHub (the webhook port must be reachable; with the compose file publish it on 127.0.0.1 for the test):

  ```bash
  body='{"zen":"test"}'
  sig=$(printf '%s' "$body" | openssl dgst -sha256 -hmac "$(sudo head -n1 /etc/qodo-monitoring/receiver/webhook.secret)" | sed 's/^.* //')
  curl -si -X POST http://127.0.0.1:9200/webhook -H 'Content-Type: application/json' -H 'X-GitHub-Event: ping' -H "X-Hub-Signature-256: sha256=$sig" --data "$body"
  ```

## The model host

`sudo bash deploy/install-exporter.sh` on the model host installs the exporter of the router and the dispatcher and the recorder of the model events
(`--jobs events`). Set `QODO_PG_ADDR` in `rollout/site.env` first.

## What was tested

| What | How | Result |
|---|---|---|
| The receiver (its unit tests), the install of the driver from `monitoring/requirements.txt` with hashes, the recorder imports | in containers of Rocky 9 and Alma 9 (Python 3.9), Debian 12 (3.11), Ubuntu 22.04 (3.10) and 24.04 (3.12), Fedora (3.15), Alpine 3.23 (3.12, musl) | all passed |
| The image, the compose file, read-only root file system, dropped capabilities, health checks, secret rotation with SIGHUP | built and started with Docker Compose against a throwaway PostgreSQL: signed events in, rows of `qodo.github_runs` and `qodo.reviews` out | worked |
| The OpenRC scripts | OpenRC in an Alpine 3.23 container: start under `supervise-daemon` as the service user, status, reload, stop | worked |
| The systemd units | `systemd-analyze verify` (syntax and option names only) | no complaint except the missing files of this host |
| SELinux enforcing, the units running under systemd, the Cloudflare tunnel, the real GitHub webhook | not run: no such host in the development environment, and nothing is deployed from the repository | untested |
