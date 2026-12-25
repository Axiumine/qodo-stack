# Settings: what Qodo does when the GPU has too little free memory

One file, `settings.json`, installed as `/etc/qodo-dispatcher/settings.json` by `rollout/setup-qodo.sh` (from
`rollout/settings.example.json`, or `QODO_SETTINGS_FILE` of `rollout/site.env`; an existing file is kept). Settings that are edited in a user interface (the order of the
repositories in the queue) are planned for PostgreSQL, not for this file.

The same file has the `second_check` block: a second model tries to disprove each review comment (`docs/second-check.md`).

## The GPU block, per model

The key is the model name (`qodo-review`, `qodo-backup`), on one router or each on its own (`docs/engines.md`).

| Key | Meaning | Default |
|---|---|---|
| `vram_mib` | memory the model needs when it runs completely on the GPU (required) | none |
| `allow_cpu_offload` | `true`: the router may keep part of the model in RAM and run it on the CPU. `false`: every layer on the GPU, and the model refuses to start rather than spill | `false` |
| `offload_min_vram_mib` | with offload allowed: the least memory the model starts with (required then, at most `vram_mib`) | none |
| `when_short` | `wait`: hold the request until there is room. `fail`: answer 503 at once | `wait` |
| `max_wait_s` | seconds to wait. `null` = wait for ever: only a hang-up, a cancel or a shutdown ends it | `1500` |
| `check_interval_s` | seconds between two looks at the GPU while waiting | `5` |

`gpu.if_probe_unknown` (`go`, `wait` or `fail`, default `go`): what to do when the GPU memory cannot be read (the probe file is missing or older
than 15 s). `go` lets the request through and the router decides.

Keys that start with `_` are comments. A wrong value in `gpu` stops `dispatcher.py --check-config` (so `setup-qodo.sh`) with the key named
(a wrong value in `second_check` only turns that check off).
A file that stops parsing while the dispatcher runs is logged and the last good settings stay.

## How it works

1. `gpu_probe.py` (unit `qodo-gpu-probe`) writes `/run/qodo-gpu/vram.json` every 5 s: free memory and the memory held by each Qodo
   engine (`--unit`, repeated; `units` in the file). The dispatcher cannot look at the GPU itself: its sandbox has no access to it.
2. When a request comes for a model that is not loaded, the dispatcher compares the room with what the model needs (`vram_mib`, or
   `offload_min_vram_mib` when offload is allowed). The room is the free memory, plus what the model's own engine holds (a router unloads
   the loaded model first), plus what another engine of the exclusive group held in a probe taken before it unloaded. Memory of any other
   engine does not count. When that is not enough and the probe is older than the unload, the dispatcher waits for the next probe first.
   A probe file without `units` counts as free + `router_mib`.
3. Enough room: the request goes on. Not enough: `when_short` decides. A model that is already loaded is not checked.
4. The time spent waiting does not count against the request's deadline.

`allow_cpu_offload` also changes the model's router: `rollout/render_models_ini.py` writes `n-gpu-layers = 99` and `fit = off` (no offload) or
`fit = on` without a layer count (offload) into its preset file in `/etc/qodo-llm/`. Run `sudo bash rollout/setup-qodo.sh` after changing it.

## Choosing the numbers

Measure `vram_mib`: free VRAM before the model is loaded and after it has answered (with the context size of its preset file). As a rough reference, the main model
takes about 9.5 GB; the backup needs much more to run completely on the GPU and takes what is free when llama.cpp fits it.
A model that cannot run completely on the GPU next to the other programs needs `allow_cpu_offload: true`, otherwise it waits for ever
or fails.

## Metrics and dashboard

`dispatcher_gpu_gate_total{queue,result}`, `dispatcher_gpu_waiting`, `dispatcher_gpu_wait_seconds`, `dispatcher_gpu_usable_mib`,
`dispatcher_gpu_required_mib`, `dispatcher_gpu_probe_ok`; the section "Waiting for GPU memory" of the dashboard shows them.

## Testing against a real GPU

`dispatcher/tools/gpu_fill.py --leave-mib 5000 --seconds 20` holds GPU memory (one allocation, no computation); run
`dispatcher/gpu_probe.py --out /tmp/vram.json --once` while it holds, and the decision of the gate follows.
