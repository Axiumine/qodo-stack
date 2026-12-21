#!/usr/bin/env bash
# Work through queue.txt one GPU run at a time. Lines: "<label-for-log> | <command>"; '#' comments.
# A line whose label is in queue.done is skipped, so the queue can be restarted after a stop.
cd "$(dirname "$0")"
. ./bench_env.sh
touch queue.done
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  name=${line%% | *}
  cmd=${line#* | }
  grep -qxF "$name" queue.done && continue
  # Another program (an embedding job, a desktop app) may hold the GPU: wait for it instead of failing a run
  # and measuring on a shared GPU. gpu_free.sh exits 0 only when no compute app is left and memory.used < 2500 MiB.
  waited=0
  until ./gpu_free.sh >/dev/null 2>&1; do
    [ "$waited" -eq 0 ] && echo "$(date -Is) WAIT  $name: GPU busy ($(nvidia-smi --query-compute-apps=process_name,used_memory --format=csv,noheader | head -2 | tr '\n' ';'))" >> queue.log
    sleep 120; waited=$((waited + 120))
    [ "$waited" -ge 43200 ] && break   # 12 h
  done
  [ "$waited" -gt 0 ] && echo "$(date -Is) WAIT  $name: waited ${waited}s" >> queue.log
  echo "$(date -Is) START $name" >> queue.log
  start=$(date +%s)
  if bash -c "$cmd" > "results/run-${name//\//_}.log" 2>&1; then status=ok; else status=fail; fi
  echo "$(date -Is) END   $name $status $(( $(date +%s) - start ))s" >> queue.log
  # a failed run is not marked done: the next start of the queue tries it again
  [ "$status" = ok ] && echo "$name" >> queue.done
done < "${QUEUE:-queue.txt}"
echo "$(date -Is) QUEUE FINISHED" >> queue.log
