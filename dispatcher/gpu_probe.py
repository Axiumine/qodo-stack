#!/usr/bin/python3
"""GPU probe: every few seconds, write how much VRAM is free and how much the Qodo router holds, for the dispatcher's GPU gate.

The dispatcher runs in a sandbox without access to the GPU, so something outside it has to look. This is that something: a small loop that
runs `nvidia-smi` and writes one JSON file (atomically), for example /run/qodo-gpu/vram.json:

    {"time": 1797000000.5, "total_mib": 24467, "free_mib": 11200, "router_mib": 9600,
     "units": {"qodo-llm.service": 9600, "qodo-llm-backup.service": 0}}

`units` is the VRAM of the GPU processes of each systemd unit named with --unit (one per engine); router_mib is their sum. A router unloads
its loaded model before it loads another one, so the room of a model is at least free + the VRAM of its own engine; the dispatcher adds the
VRAM of another engine only when it has had that engine unload (gpu_gate.py). `time` is when the look at the GPU started. If nvidia-smi
fails the file is left as it is and grows old: the dispatcher then counts the probe as unknown (settings: if_probe_unknown).

    python3 gpu_probe.py --out /run/qodo-gpu/vram.json [--interval 5] [--unit qodo-llm.service]... [--gpu 0] [--once]
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import subprocess
import sys
import time

log = logging.getLogger("gpu_probe")
SMI = "nvidia-smi"


def parse_memory(text):
    """(total_mib, free_mib) from `nvidia-smi --query-gpu=memory.total,memory.free --format=csv,noheader,nounits` of one GPU."""
    line = next((ln for ln in text.splitlines() if ln.strip()), "")
    parts = [p.strip() for p in line.split(",")]
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError("unexpected nvidia-smi memory line")
    return int(parts[0]), int(parts[1])


def parse_apps(text):
    """[(pid, used_mib)] from `--query-compute-apps=pid,used_memory --format=csv,noheader,nounits`. Lines that do not parse are skipped."""
    apps = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            apps.append((int(parts[0]), int(parts[1])))
    return apps


def in_unit(cgroup_text, unit):
    """True when the /proc/<pid>/cgroup text says the process runs in that systemd unit (also in a sub-cgroup of it)."""
    needle = "/" + unit
    for line in cgroup_text.splitlines():
        path = line.split(":", 2)[-1]
        if path.endswith(needle) or (needle + "/") in path:
            return True
    return False


def units_mib(apps, units, read_cgroup):
    """{unit: VRAM of its processes}, for every unit asked for (0 when it holds nothing)."""
    total = {unit: 0 for unit in units}
    for pid, used in apps:
        try:
            cgroup = read_cgroup(pid)
        except OSError:
            continue                                   # the process ended between the two commands
        unit = next((u for u in total if in_unit(cgroup, u)), None)
        if unit is not None:
            total[unit] += used
    return total


def router_mib(apps, unit, read_cgroup):
    return units_mib(apps, [unit], read_cgroup)[unit]


def _read_cgroup(pid):
    with open(f"/proc/{pid}/cgroup", encoding="ascii", errors="replace") as f:
        return f.read()


def _smi(*args, gpu):
    out = subprocess.run([SMI, "-i", str(gpu), *args, "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20, check=True)
    return out.stdout


def sample(units, gpu, read_cgroup=_read_cgroup, smi=_smi):
    units = [units] if isinstance(units, str) else list(units)
    # Stamped before the look, rounded down: a sample stamped after an engine let go of its memory has really seen that.
    taken = math.floor(time.time() * 10) / 10
    # The free memory first, then who holds what: memory an engine lets go of in between is missing from both, and never counted twice.
    total, free = parse_memory(smi("--query-gpu=memory.total,memory.free", gpu=gpu))
    apps = parse_apps(smi("--query-compute-apps=pid,used_memory", gpu=gpu))
    per_unit = units_mib(apps, units, read_cgroup)
    return {"time": taken, "total_mib": total, "free_mib": free, "router_mib": sum(per_unit.values()), "units": per_unit}


def write_atomic(path, obj):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), "w", encoding="ascii") as f:
        json.dump(obj, f)
        f.write("\n")
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="write the free VRAM and the VRAM of the Qodo routers to a JSON file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--unit", action="append", help="systemd unit of an engine; repeat it for several (default: qodo-llm.service)")
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    units = args.unit or ["qodo-llm.service"]
    failed = False
    while True:
        try:
            write_atomic(args.out, sample(units, args.gpu))
            if failed:
                log.info("nvidia-smi answers again")
            failed = False
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            if not failed:
                log.error("cannot read the GPU memory (the file is left as it is and will go stale): %s", e)
            failed = True
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(max(0.5, args.interval))


if __name__ == "__main__":
    sys.exit(main())
