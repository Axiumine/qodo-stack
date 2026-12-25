# Install from zero

PR-Agent (Qodo) reviews pull requests of your GitHub organisation with two local models on your own GPU.

**Only NVIDIA GPUs are supported.** The GPU probe, the router unit and the checks use `nvidia-smi` and CUDA. CPU-only and other GPUs do not work
(CPU-only support is a later task).

## 0. What you get, and the one settings file of each host

| Host role | What runs there | Settings file (the only one you edit) | Secrets (made on the host, never in a settings file) |
|---|---|---|---|
| Model host | model router, dispatcher, GPU probe, nginx endpoint, exporter | `rollout/site.env` | `/etc/qodo-dispatcher/*.key`, database password |
| Monitoring host (optional) | GitHub webhook receiver, review recorder, tunnel; Prometheus and Grafana | `monitoring/qodo-monitoring.env` (containers) or `/etc/qodo-monitoring/qodo.env` | `/etc/qodo-monitoring/*` |
| Runner host | GitHub self-hosted runner | none: the organisation's variables and secrets | runner registration |
| GitHub | reusable workflow, caller workflows | organisation variables and secrets | API key, GitHub App key |

The hosts may be one machine or several. GPU memory figures and waiting rules live in `/etc/qodo-dispatcher/settings.json` on the model host
(`docs/settings.md`).

## 1. Prerequisites

**Model host**

- An NVIDIA GPU with a current driver and CUDA. The main model needs about 10 GB of free GPU memory. The backup model needs about 21 GB to run
  completely on the GPU; with less it keeps part of the model in RAM (at least 6 GB free GPU memory, and about 32 GB of free RAM).
- Linux with systemd (developed on Debian 13), and `/usr/bin/python3` 3.11 or newer (Debian 12+, Ubuntu 24.04+, Fedora, RHEL 10; on RHEL 9 the
  system Python is too old).
- `openssl`, `curl`, `nginx`, about 35 GB of disk for the models.
- A DNS name for the endpoint and a TLS certificate for it (a public one, or your own CA).

**Elsewhere**

- A GitHub **organisation** (the workflow uses organisation secrets, variables and runner groups) and an owner's `gh` login.
- A runner host: Linux x64 with Python 3.12 or newer, internet access to PyPI and GitHub, and a network route to the endpoint.
- Optional: PostgreSQL 16 or newer with TLS, Prometheus, Grafana, a container engine.

Get the code on the model host, outside `/home` or readable by root:

```bash
git clone https://github.com/<owner>/<repository>.git qodo-stack && cd qodo-stack
cp rollout/site.env.example rollout/site.env     # then edit it
bash rollout/check.sh                             # reports everything that is missing, changes nothing
```

`check.sh` takes the roles `model-host`, `endpoint`, `database`, `monitoring`, `github`.

### llama.cpp

A mainline [llama.cpp](https://github.com/ggml-org/llama.cpp) build, b4169 or newer, with CUDA (MIT licence):

```bash
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
sudo install -d /opt/llama.cpp && sudo cp -a build/bin/. /opt/llama.cpp/      # LLAMA_DIR
```

### Models

| Setting | Model | Where | Licence |
|---|---|---|---|
| `QODO_REVIEW_MODEL` | Ternary Bonsai 2.5 27B, Q2_0 (about 8 GB) | `prism-ml/Ternary-Bonsai-2.5-27B-GGUF` on Hugging Face | read the model page before use (base model Qwen3.8-27B: Apache-2.0) |
| `QODO_BACKUP_MODEL` | Qwen4-35B-A3B, UD-IQ4_XS (two files, about 32 GB) | `unsloth/Qwen4-35B-A3B-GGUF` on Hugging Face | Apache-2.0 |

```bash
M=/opt/models     # MODELS_DIR
sudo install -d -o "$USER" "$M"
uvx --from huggingface_hub hf download prism-ml/Ternary-Bonsai-2.5-27B-GGUF Ternary-Bonsai-2.5-27B-Q2_0.gguf \
  --local-dir "$M/prism-ml--Ternary-Bonsai-2.5-27B-GGUF"
uvx --from huggingface_hub hf download unsloth/Qwen4-35B-A3B-GGUF --include 'UD-IQ4_XS/*' --local-dir "$M/unsloth--Qwen4-35B-A3B-GGUF"
```

Other GGUF models work: set the two paths in `site.env`, measure their GPU memory and put it in `settings.json`, and adjust context size and
threads in a copy of `rollout/models.ini` (`QODO_MODELS_INI`). The names `qodo-review` and `qodo-backup` stay. How the two models were chosen:
`benchmark/`.

## 2. Model host

```bash
bash rollout/setup-qodo.sh --render /tmp/qodo-preview     # optional: look at every file it will write; no root
sudo bash rollout/setup-qodo.sh
```

The units hide home folders, `/etc/ssl/private` and `/var/www` from the router and the dispatcher. If the host has more that they should not
read (other disks, keys elsewhere, other services' data), name it in `QODO_HIDE_PATHS` of `site.env`.

It runs `check.sh` first and stops with the full list if something is missing. It creates the users, makes the keys, installs the dispatcher and
the three units (`qodo-llm`, `qodo-gpu-probe`, `qodo-dispatcher`) and starts them. It is safe to run again, and you run it again after changing
`site.env`. The router loads no model until a request asks for one.

One llama.cpp build serves both models. If your main model needs another build, give it an engine of its own with `QODO_REVIEW_LLAMA_DIR`
(a fourth unit, `qodo-llm-backup`): [docs/engines.md](engines.md).

## 3. TLS front

Put your certificate and key where `QODO_TLS_CERT` and `QODO_TLS_KEY` say, then:

```bash
bash rollout/check.sh endpoint
sudo bash rollout/lan/endpoint.sh
```

It writes one nginx vhost: HTTPS on `QODO_ENDPOINT_ADDR:443`, only for `QODO_ALLOWED_NET`, only the completion and model paths. You renew the
certificate and reload nginx. Keep the endpoint off the public internet: the key is the only protection behind the address filter. With your own
CA, clients need its certificate (the secret `PR_AGENT_CA_CERT` for the runners).

Test it now (the first answer loads the model and takes a while):

```bash
sudo bash rollout/smoke-test.sh endpoint --backup
```

## 4. PostgreSQL (optional: request log, review rows, two dashboard sections)

Any PostgreSQL 16 or newer works, a single server or a cluster. Requirements:

- TLS on (`ssl = on`): the request log is never sent in plain text. With the server's CA certificate use `QODO_PG_SSLMODE=verify-ca`, without
  it `require`.
- `pg_hba.conf` lines for the logins the script creates, for example:

  ```
  hostssl qodo  qodo_dispatcher,qodo_recorder  <model host>/32       scram-sha-256
  hostssl qodo  qodo_receiver,qodo_recorder    <monitoring host>/32  scram-sha-256
  hostssl qodo  grafana_qodo_read              <grafana host>/32     scram-sha-256
  ```

On the model host (needs `psql`, `python3-psycopg` and the password of `PGADMIN`):

```bash
bash rollout/check.sh database
bash db/create-qodo-db.sh          # roles, database QODO_PG_DB, tables, passwords into root-only files
sudo bash rollout/setup-qodo.sh    # again: now that the password exists it switches the request log on
```

With `MONITORING_SSH` and `GRAFANA_SSH` set in `site.env` the script also delivers the other logins (on the same machine use `"bash -c"`). Without
them, set those passwords yourself (`psql -c '\password qodo_receiver'`, the same for `qodo_recorder` and `grafana_qodo_read`) and put each in the
file named in sections 5 and 6.

## 5. Exporter and monitoring host (optional)

On the model host, with node_exporter and its textfile collector (`QODO_TEXTFILE_DIR`):

```bash
sudo bash deploy/install-exporter.sh
```

On the monitoring host follow `docs/monitoring-host.md`. It covers **containers** (Docker or Podman Compose, SELinux included) and the **native**
install (systemd or OpenRC). Its settings are `monitoring/qodo-monitoring.env`; set `QODO_PG_HOST`, `QODO_PG_PORT`, `QODO_PG_DB` and
`QODO_PG_SSLMODE` to the same values as on the model host. Check it with `bash rollout/check.sh monitoring`.

The webhook must reach the receiver over public HTTPS. A Cloudflare tunnel is described there; **any reverse proxy works**: forward
`POST /webhook` of a public name with a valid certificate to `127.0.0.1:9200` (publish that port in `compose.yaml` as `127.0.0.1:9200:9200`),
change nothing in the body, and limit the body to 1 MiB. Expose no other path, and never port 9201.

Prometheus: scrape the receiver (`monitoring/prometheus-scrape.yml`), node_exporter on the model host, and the NVIDIA DCGM exporter for the GPU
panels.

## 6. Grafana (optional)

1. Data source for the database. With `GRAFANA_SSH` set, `db/create-qodo-db.sh` installs it. By hand:

   ```bash
   (. rollout/site.sh; python3 rollout/render.py /tmp/qodo-grafana grafana)
   ```

   Copy `/tmp/qodo-grafana/qodo-pg.yaml` to `/etc/grafana/provisioning/datasources/`, put the password of `grafana_qodo_read` in
   `/etc/grafana/secrets/qodo-pg.pass` and, for `verify-ca`, the CA certificate in `/etc/grafana/secrets/qodo-pg-ca.crt`; restart Grafana.
2. Dashboard: in Grafana, Dashboards, New, Import, upload `dashboards/qodo-grafana-com.json` and choose your PostgreSQL data source; the
   Prometheus data source is chosen on the dashboard. Or over SSH:
   `bash deploy/deploy-grafana.sh`.

## 7. GitHub side

1. **Reusable workflow, in a public repository of yours:** fork this repository into your organisation (the file is
   `.github/workflows/pr-agent-review.yml`), or copy that file into a public repository of your own, and put it in `site.env` with a
   version tag or a full commit id: `QODO_WORKFLOW=<org>/qodo-stack/.github/workflows/pr-agent-review.yml@v1`. With a tag, you move the
   tag and every repository gets the change without a commit of its own. **Whoever can move that tag can run code on your review runners
   with the review secrets**: protect it with a tag ruleset that lets only organisation owners create, move or delete it. With a commit id,
   each change needs a new pin in every repository.

   Timings and the PR-Agent version are organisation variables: `PR_AGENT_AI_TIMEOUT` (seconds for one model request, default 600),
   `PR_AGENT_JOB_TIMEOUT_MINUTES` (default 360, GitHub's limit) and `PR_AGENT_VERSION` (default 0.51.0).

   A new commit cancels the review of the commit before it, waiting or running. A diff that has not changed since its last finished
   review (a rebase, a review request on the same commit) is not reviewed again; `PR_AGENT_SKIP_UNCHANGED` set to `false` turns that
   off. A `/review` comment always runs.
2. **Runner** with the label `pr-agent` (`QODO_RUNNER_LABEL`; another label: also set the variable `PR_AGENT_RUNNER_LABEL`), in a runner group of
   its own (`QODO_RUNNER_GROUP`), restricted to your reusable workflow. Read `docs/runners.md`. **Do not let public repositories use a self-hosted runner group** unless you know GitHub's rules for fork pull
   requests: a fork can change the workflow that runs on your machine.
3. **Organisation secrets and variables**:

   ```bash
   gh secret set PR_AGENT_API_BASE --org <org> --visibility private --body 'https://qodo.example.org/v1'
   bash rollout/set-org-key.sh                        # on the model host: PR_AGENT_API_KEY, never shown
   gh secret set PR_AGENT_CA_CERT --org <org> --visibility private < your-ca.crt        # only with a private CA
   gh variable set PR_AGENT_ENABLED --org <org> --visibility private --body true
   gh variable set PR_AGENT_MODEL --org <org> --visibility private --body openai/qodo-review
   gh variable set PR_AGENT_FALLBACK_MODELS --org <org> --visibility private --body '["openai/qodo-backup"]'
   ```

   Use `--visibility selected --repos ...` if not every repository should reach your GPU. `set-org-key.sh` limits the key to the repositories
   that get the caller.
4. **Caller workflow** in each repository: `bash rollout/enable-qodo-repos.sh --list`, then `--run` (one pull request per repository;
   `QODO_SKIP_REPOS` leaves some out). For a single repository: `(. rollout/site.sh; python3 rollout/render.py /tmp/qodo-caller caller)` and
   commit the file as `.github/workflows/pr-agent.yml`.
5. **GitHub App** (optional, so that reviews are signed by your own bot): `docs/review-comments.md`.
6. **Organisation webhook** (only for the monitoring part): events *Workflow jobs* and *Workflow runs*, `docs/monitoring-host.md`.

```bash
bash rollout/check.sh github
```

## 8. Smoke test: a review end to end

1. Model host: `sudo bash rollout/smoke-test.sh endpoint` answers `PASSED`.
2. In a test repository with the caller merged into its default branch, open a small pull request. Then, from any machine with `gh`:

   ```bash
   bash rollout/smoke-test.sh review <org>/<test-repository> <pull request number>
   ```

   It comments `/review`, waits for the run and checks that the review comment was posted. On the model host `journalctl -u qodo-dispatcher`
   shows the request as `source=<org>/<repository>#<number>`.

| If it fails | Look at |
|---|---|
| no run at all | the caller is on the default branch; `PR_AGENT_ENABLED` is `true`; Actions are allowed to use the workflow repository |
| the job stays queued | a runner is online with the label and its group allows the repository |
| "Model address" or a TLS error | `PR_AGENT_API_BASE` ends in `/v1`; the runner resolves the name; `PR_AGENT_CA_CERT` |
| 401 | run `rollout/set-org-key.sh` again |
| 403 | the runner's address is outside `QODO_ALLOWED_NET` |
| 503 or a long wait | GPU memory: `docs/settings.md` |

## What cannot be changed with settings

- GPUs other than NVIDIA, and CPU-only.
- A model host without systemd, or with `/usr/bin/python3` older than 3.11.
- More or fewer than two models, other model names than `qodo-review` and `qodo-backup`, one queue over several GPU hosts (`docs/topology.md`).
- A GitHub personal account instead of an organisation, or another forge.
- The install folders (`/opt/qodo-dispatcher`, `/etc/qodo-dispatcher`, `/etc/qodo-llm`, `/etc/qodo-monitoring`).

## What was not tested

The install scripts were not run on a fresh machine: the rendered files were checked (dispatcher `--check-config`, `nginx -t`,
`systemd-analyze verify`), the database script ran against a plain PostgreSQL 17 with TLS, and the endpoint smoke test ran against a local
dispatcher with a fake model server. Expect to fix small things on your distribution and please report them.
