#!/usr/bin/env bash
# Make the GPU free for a benchmark run: unload Ollama models, then wait until no compute process holds VRAM.
# Exit 1 if something else still holds it after 60 s (the run must not start on a shared GPU).
set -uo pipefail
for m in $(curl -s -m 3 http://127.0.0.1:11434/api/ps | python3 -I -c 'import json,sys; [print(x["name"]) for x in json.load(sys.stdin).get("models",[])]' 2>/dev/null); do
  ollama stop "$m" >/dev/null 2>&1 && echo "unloaded Ollama model $m"
done
# Shared GPU (about 12 GB for us): with GPU_BUDGET_MIB set, other programs may stay, the run only
# needs that much free memory.
if [ -n "${GPU_BUDGET_MIB:-}" ]; then
  free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)
  if [ "$free" -ge "$GPU_BUDGET_MIB" ]; then echo "GPU ok: ${free} MiB free, budget ${GPU_BUDGET_MIB}"; exit 0; fi
  echo "GPU: only ${free} MiB free, budget ${GPU_BUDGET_MIB}" >&2
  exit 1
fi
for _ in $(seq 1 60); do
  apps=$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader)
  used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)
  if [ -z "$apps" ] && [ "$used" -lt 2500 ]; then echo "GPU free: ${used} MiB used by the desktop"; exit 0; fi
  sleep 1
done
echo "GPU still busy:" >&2
echo "$apps" >&2
exit 1
