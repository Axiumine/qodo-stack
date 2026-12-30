<p align="center">
  <img src="docs/assets/logo.svg" alt="Qodo stack logo" width="160" height="160">
</p>

# Qodo stack

[![Grafana Dashboard](https://img.shields.io/badge/Grafana-26284-orange?logo=grafana)](https://grafana.com/grafana/dashboards/26284)

<div align="center">

https://github.com/user-attachments/assets/6179870f-a1a1-4328-b09f-5bc13d850c31

</div>

> **Requires an NVIDIA GPU.** The stack uses `nvidia-smi` and CUDA builds of llama.cpp. CPU-only and other GPUs do not work yet.
>
> **Installing it on your own servers: [`docs/INSTALL.md`](docs/INSTALL.md)**, from zero to a first review.

Everything for self-hosted pull request review with [PR-Agent](https://github.com/The-PR-Agent/pr-agent) (Qodo) on local
models, in one repository: two models behind a llama.cpp router (a main model, Bonsai 27B, and a backup, Qwen4 35B-A3B,
one loaded at a time; each can also have an engine of its own, `docs/engines.md`), Qodo's own request dispatcher, the setup and rollout scripts, the exporter, the recorder and the GitHub webhook
receiver, and the Grafana dashboard.

Video: [Self-hosted AI code review: PR-Agent on your own GPU](https://youtu.be/_0xkkdR6cHc).

| Folder | Content |
|---|---|
| `dispatcher/` | the request dispatcher (queue in front of the router or routers) with the GPU gate (`gpu_gate.py`) and the GPU probe (`gpu_probe.py`), its tests, `ORIGIN.md` |
| `rollout/` | install of the router and the dispatcher on the model host (`setup-qodo.sh`, services, `models.ini`, `config.json`), your settings (`site.env.example`), `check.sh` (what is missing), `smoke-test.sh`, the GitHub rollout (`enable-qodo-repos.sh`, `pr-agent-caller.yml`, org key); the reusable review workflow is `.github/workflows/pr-agent-review.yml` |
| `docs/engines.md` | optional: one inference engine per model, how the dispatcher switches between them, and the way back to one router |
| `benchmark/` | how the two models were chosen: test sets, scripts, results (`benchmark/README.md`; licences of third-party code in `benchmark/ATTRIBUTION.md`) |
| `docs/mellum-fine-tune.md` | an experiment that did not work: training a small, fast reviewer (Mellum 2.1), with data, costs, results and lessons |
| `rollout/lan/` | the network side: the nginx endpoint in front of the dispatcher (`endpoint.sh`) |
| `docs/settings.md` | the settings file: what to do when the GPU has too little free memory (wait, fail, CPU offload, maximum wait) |
| `docs/second-check.md` | optional: a second model tries to disprove each review comment before the review is posted; its view can be posted next to the comment |
| `docs/repository-in-path.md` | the repository and pull request in the model address (fair share between repositories) |
| `docs/runners.md` | the runners that take the review jobs: labels, groups, hardening |
| `docs/review-comments.md` | who writes the review comments, where the text comes from, what is skipped, your own GitHub App |
| `docs/topology.md` | what runs on the GPU host and why, what can run elsewhere, how to use several GPU servers |
| `db/` | the `qodo` PostgreSQL database: roles, schema, `create-qodo-db.sh` |
| `receiver/` | the GitHub webhook receiver (`qodo_webhook_receiver.py`): the organisation webhook in, the `qodo_github_*` metrics and the rows of `qodo.github_runs` out. Standard library only, Python 3.9 or newer |
| `monitoring/` | everything for the monitoring host: the container image (`Containerfile`), `compose.yaml` (receiver, recorder, cloudflared), systemd units, OpenRC scripts, example settings, the Prometheus scrape job |
| `docs/monitoring-host.md` | install on the monitoring host (Debian, Ubuntu, Fedora, RHEL and rebuilds with SELinux, Alpine), the organisation webhook, the tunnel, rotating the secret |
| `exporter/`, `collector/`, `deploy/` | the exporter of the router and the dispatcher, the recorder (model events on the model host, one row per review on the monitoring host), and the units and installers of the model host |
| `build_dashboard.py`, `dashboards/` | the Grafana dashboard and its generator |
| `tests/` | tests of the receiver, the exporter, the recorder, the database, the dashboard and the packaging files |

Every pull request runs all tests in CI (`.github/workflows/tests.yml`, on GitHub's own runners). The git hook has only checks of a few seconds: a
secrets scan of what is being committed (needs [gitleaks](https://github.com/gitleaks/gitleaks)) and whether every Python, shell and JSON file can be
parsed. Switch it on once per clone: `git config core.hooksPath .githooks`.

By hand: `python3 -m unittest discover -s tests` (needs the psycopg package; the database tests also need Docker with the `postgres:18` image, or
`QODO_TEST_PG_IMAGE`, and are skipped without it), `python3 -I -m unittest discover -s dispatcher/tests` and
`python3 -m unittest discover -s rollout/tests`. Secrets scan of everything, from the repository root: `gitleaks dir . --redact`.

## Install

`docs/INSTALL.md`: prerequisites (GPU memory, llama.cpp, models and their licences), model host, TLS front, PostgreSQL, monitoring host, GitHub
side, Grafana and the smoke test. In short:

```bash
cp rollout/site.env.example rollout/site.env     # every host name, address, port, path and model of your installation is in this file
bash rollout/check.sh                             # what is missing
sudo bash rollout/setup-qodo.sh                   # model host
sudo bash rollout/lan/endpoint.sh                 # HTTPS endpoint
sudo bash rollout/smoke-test.sh endpoint
```

# Dashboard

## What it shows

| Section | Content | Source |
|---|---|---|
| Pull requests | reviews (runs that were skipped are not reviews), success rate, failed, cancelled, queued jobs, run time, results over time, the wait for a runner and the jobs by runner label; every repository of the organisation | GitHub's organisation webhook, through the receiver on the monitoring host, `qodo_github_*` |
| Repositories | when each repository last asked a model, one row per repository | Qodo's dispatcher, `qodo_dispatcher_client_last_request_timestamp_seconds{client="ci:<owner>/<repo>"}` |
| Models: usage and results | requests, failures, backup share, tokens, time at the model, wait, speed, problems (model errors, pull request too big for the context, dropped, rejected), queue, all split by main and backup | Qodo's dispatcher, `qodo_dispatcher_*` |
| Time per pull request | average run time, review jobs waiting for a runner now, first model, loading and unloading, second model, reviews that needed the backup; one stacked bar per review; a table of the reviews waiting and running now; a table of the latest reviews with the models and what was loaded at the start and at the end; load times and load events | PostgreSQL, `qodo.github_runs`, `qodo.reviews` and `qodo.model_events` (the last two written by `collector/qodo_recorder.py` from the rows of the receiver, `qodo.github_runs`) |
| Model loading | which model is loaded, loads of each, share of the time the GPU is held, time since the last change | model router, `qodo_model_*` |
| Second check | share of reviews checked, comments disproved, seconds added, failures (`docs/second-check.md`) | Qodo's dispatcher, `qodo_dispatcher_second_check_*` |
| GPU | memory, utilisation, power, temperature | DCGM exporter |

A review makes one request to the main model, or two when the main model fails and PR-Agent falls back to the backup.
The dispatcher has one queue per model (`REVIEW` = main, `BACKUP` = backup), which is how the statistics are split.

## Requirements

- The dispatcher of this repository (`dispatcher/`), with the queues `REVIEW` and `BACKUP`, and its `/metrics`.
- A llama.cpp server in router mode (`--models-preset`, `--models-max 1`) whose models are named `qodo-review` and `qodo-backup`, or one per model (`docs/engines.md`).
- node_exporter with the textfile collector on the model host, Prometheus scraping it, and the DCGM exporter.
- The webhook receiver on the monitoring host, Prometheus scraping its metrics port (`monitoring/prometheus-scrape.yml`), and the organisation webhook of GitHub.
- Grafana with a Prometheus data source and the PostgreSQL data source `qodo-pg`.
- PostgreSQL with `python3-psycopg` for the recorder (the container image and `monitoring/requirements.txt` bring their own).

## Install the exporter and the dashboard

On the model host, the exporter of the router and the dispatcher (they listen on loopback) and the recorder of the model events:

```bash
sudo bash deploy/install-exporter.sh
```

The GitHub panels
(reviews, success rate, failed, cancelled, queued jobs, run time, wait for a runner) read the metrics of the receiver and `qodo.reviews` is built from its rows,
so they cover every repository of the organisation from the moment the webhook delivers, with no token and no list of repositories. The list of
repositories that asked a model comes from the dispatcher.

The dashboard: import `dashboards/qodo-grafana-com.json` in Grafana (it asks for the PostgreSQL data source), or provision
`dashboards/qodo.json` into the root folder:

```bash
GRAFANA_SSH="ssh admin@grafana.example" bash deploy/deploy-grafana.sh
```

The provisioned dashboard can be edited and saved in Grafana. The saved copy stays until `dashboards/qodo.json` changes: the next
deploy of a changed file replaces it, so bring edits you want to keep into `build_dashboard.py`.

## Notes

- Loads and unloads are counted by comparing runs of the exporter (every 15 seconds); a load and an unload between two
  runs are not seen. The exporter only reads `GET /models` of the router: any request that names a model, even a metrics
  request, would load it.
- The database (`db/`): `create-qodo-db.sh` makes database `qodo` with its own logins (dispatcher: insert only; recorder; a read-only one for
  Grafana) and the Grafana data source `qodo-pg`. Passwords are made and hashed by the script and never printed.
- The dispatcher writes `dispatcher.request_log`; the receiver writes `qodo.github_runs` (one row per PR-Agent run, from the webhook); the recorder
  writes `qodo.model_events` (router status read every second, on the model host) and one `qodo.reviews` row per finished run (on the monitoring host,
  with no call to GitHub), from the job's time window, the requests of the same repository in that window (`ci:<owner>/<repo>`) and the model events.
- Reviews that overlap in time cannot be told apart: they are marked `ambiguous`.

## Change it

`dashboards/qodo.json` and `dashboards/qodo-grafana-com.json` are generated. Edit `build_dashboard.py`, then:

```bash
python3 build_dashboard.py
python3 -m unittest discover -s tests
python3 tools/check_queries.py --prometheus http://prometheus.example:9090
```

## Licence

GPL-3.0-or-later. See `LICENSE`.
