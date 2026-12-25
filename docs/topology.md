# What runs where, and why

The stack has two kinds of parts. The first kind must sit on the machine that holds the GPU. The second kind only needs the network and can run anywhere.

## On the model host (the machine with the GPU)

| Part | Why it must be here |
|---|---|
| `qodo-llm` (the llama.cpp router; with an engine per model also `qodo-llm-backup`, `docs/engines.md`) | It loads the models into the GPU memory. |
| `qodo-gpu-probe` | It reads the free GPU memory and the memory each router holds, and writes `/run/qodo-gpu/vram.json` every few seconds. Only a process that can see the GPU can do it; the sandbox of the dispatcher cannot. |
| `qodo-dispatcher` | It queues and orders the requests (fair share between repositories) and gates them on that probe file (`docs/settings.md`). The code refuses an upstream that is not on the same machine (`127.0.0.1`, `::1` or `localhost`, `dispatcher/config.py`): the prompts, which hold the source code of private repositories, never leave the host. |
| `qodo-metrics` (`exporter/qodo_exporter.py`) | It reads the dispatcher, the router and the probe file, which are local and need the dispatcher key. |
| nginx vhost | The TLS front of the dispatcher (`rollout/lan/`). |

Rule of thumb: whatever talks to the GPU, to the probe file or to the router stays together on that host. This is why the model host is one unit, installed by `rollout/setup-qodo.sh`.

## Anywhere (the monitoring host)

Whatever only talks to GitHub, PostgreSQL and Prometheus does not need the GPU: the GitHub webhook receiver, the GitHub metrics and the recorder. They run on the Prometheus host (or any host), packaged to run on many Linux distributions. See `docs/monitoring-host.md` when it is in the tree.

## Where the PR-Agent jobs run

The review jobs run on runners with the label `pr-agent` and call the model host over HTTPS (`docs/runners.md`). They need no GPU.

## Several GPU servers

Today one model host is one complete stack: router, probe, dispatcher, exporter. A second GPU server is a second, independent copy of that stack. Nothing in the code spreads one queue over several hosts, and the local-only rule above is on purpose.

Ways to use more than one GPU server now:

1. **One endpoint per server.** Give each server its own address. Callers (the organisation variable `PR_AGENT_API_BASE` of a group of repositories) use one server each. Simple and robust; the split is by hand.
2. **A balancer in front.** Put haproxy or nginx in front of the dispatchers. The review address already holds the repository and the pull request (`/r/<owner>/<repo>/<pr>/v1`), so balancing by consistent hash of the repository keeps the fair share of a repository on one server and its cache warm. Use the health check of each dispatcher and let a failed server drop out. Every server needs the same models and the same API key.
3. **Monitoring.** Every model host runs its own exporter and probe; Prometheus scrapes them all (the label `instance` tells them apart). The current dashboard does not split by host: panels that sum over hosts are right, per-host panels need a host variable (open work).

A single dispatcher over several GPU servers (one queue, the upstream holding the model already loaded, or the one with room) is not built. It would need: an upstream list with a probe over HTTP instead of a local file, a gate per upstream, a routing rule, a host label on every metric, and an explicit, authenticated opt-in that replaces the local-only rule (TLS and a key per upstream). Open it as a design before writing code.

The GPU memory settings in `docs/settings.md` apply per model host: each host has its own `settings.json` and its own VRAM numbers.
