# One inference engine per model (optional)

Usually one llama.cpp router serves both models and loads one at a time (`qodo-llm.service`). When a model needs another llama.cpp build,
the main model can have an engine of its own. The GPU does not have to hold both: the dispatcher lets only one of the two work at a time.

| Model | Service | Build (`site.env`) | Port | Preset |
|---|---|---|---|---|
| `qodo-review` (main) | `qodo-llm.service` | `QODO_REVIEW_LLAMA_DIR` | `QODO_ROUTER_PORT` (8080) | `/etc/qodo-llm/models.ini` |
| `qodo-backup` | `qodo-llm-backup.service` | `LLAMA_DIR` | `QODO_BACKUP_ROUTER_PORT` (8083) | `/etc/qodo-llm/models-backup.ini` |

Both are llama-server in router mode (`--models-max 1`), with the same sandbox and the same API key. Both builds must know router mode and
`POST /models/unload`.

## Settings

| Setting in `site.env` | Meaning | Empty |
|---|---|---|
| `QODO_REVIEW_LLAMA_DIR` | folder of the main model's own llama-server | one engine (`LLAMA_DIR`) serves both |
| `QODO_REVIEW_LIB_PATH` | its `LD_LIBRARY_PATH` | its folder and `CUDA_LIB_DIR` |
| `QODO_REVIEW_ENGINE_MODEL` | the main model's file on its own engine, when that engine takes another one | `QODO_REVIEW_MODEL` |
| `QODO_REVIEW_OPTIONS` | more preset lines of the main model, `key=value` separated by spaces, with one engine or two | none |
| `QODO_REVIEW_ENGINE_OPTIONS` | the same, only on its own engine | none |
| `QODO_BACKUP_ROUTER_PORT` | port of the backup model's router | 8083 |

`QODO_REVIEW_MODEL` stays the file that `LLAMA_DIR` loads, so that the way back to one router works. The preset files are made from
`rollout/models.ini` (or `QODO_MODELS_INI`): each router gets the section of its model. A model file with an MTP head can draft with it:

```bash
QODO_REVIEW_OPTIONS="spec-type=draft-mtp spec-draft-n-max=2 spec-draft-p-min=0.1"
```

## What the dispatcher does

`render.py` sets these keys on the queues of `config.json`:

| Key | Meaning | Default |
|---|---|---|
| `exclusive_group` | queues with the same name never run requests at once | none (queues are independent) |
| `unit` | systemd unit of the queue's engine, as `gpu_probe.py --unit` names it, for the GPU gate | none |
| `unload_timeout_s` | how long a request of another queue of the group waits for this engine to unload | `30` |

Before a request of a queue in a group starts:

1. It waits until no request of another queue of the group runs. Turns go in the order of arrival, so neither model starves. Requests of one
   queue run together up to `parallel`. This wait counts against the request's deadline, like waiting in the queue (HTTP 504 when it passes).
2. The dispatcher reads `GET /v1/models` of each other engine. A model that is loaded, loading or sleeping is unloaded with
   `POST /models/unload` and `{"model": name}`, and the dispatcher waits until the router says `unloaded`. An engine that refuses the
   connection is not running and holds nothing.
3. Then the GPU gate applies (`docs/settings.md`). The memory the other engine held counts only once it has unloaded.

A request never hangs on a failed unload: after `unload_timeout_s` it gets HTTP 503 with `Retry-After`, the dispatcher logs a warning and
counts it. An engine of a group must be a router: a plain llama-server cannot unload, so requests of the other queue fail.

A caller that hangs up, a `DELETE /v1/requests/<id>` or a shutdown ends the wait at once.

Limit: a request that waits for GPU memory (`when_short: wait`) keeps the group while it waits, so the other queue waits behind it.

A queue may also give each request a thinking budget (`QODO_REVIEW_THINK_RESERVE`), see `thinking-budget.md`.

## Metrics

| Metric | Meaning |
|---|---|
| `dispatcher_engine_unload_total{queue,result}` | unloads asked of the engine of `queue`: `ok` or `failed` |
| `dispatcher_engine_wait_seconds{queue}` | time requests of `queue` waited for the other engine (its requests, then its unload) |
| `dispatcher_engine_waiting{queue}` | requests waiting for it now |
| `dispatcher_requests_dropped_total{reason="unload_failed"}` | requests answered 503 because the other engine did not unload |

The recorder of the model events and the exporter read every router (`--router-url`, repeated), so the dashboard shows both models. The
second one comes from `/etc/qodo-metrics/routers.env`, which `setup-qodo.sh` writes.

## Deploy

Set the settings above in `rollout/site.env`, then on the model host, when no review is running (the routers are restarted):

```bash
bash rollout/setup-qodo.sh --render /tmp/qodo-preview     # optional: look at every file it will write; no root
sudo bash rollout/setup-qodo.sh
sudo bash deploy/install-exporter.sh                      # if the exporter is installed: its new version reads both routers
```

`setup-qodo.sh` runs `check.sh` first: both builds, the model files and a free port for the second router. If something is missing it
changes nothing. An existing `/etc/qodo-dispatcher/settings.json` is kept: measure `vram_mib` of `qodo-review` again when its file or its
preset lines change.

## Back to one engine

```bash
sudo bash rollout/setup-qodo.sh --single-engine
```

The router of `LLAMA_DIR` serves both models again with `QODO_REVIEW_MODEL`, `qodo-llm-backup.service` is removed and the dispatcher has no
exclusive group. The choice is remembered in `/etc/qodo-llm/single-engine`: later runs without an option keep it. `--two-engines` goes back.
Emptying `QODO_REVIEW_LLAMA_DIR` and running `setup-qodo.sh` does the same for good.
