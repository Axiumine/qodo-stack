#!/usr/bin/python3
"""Hold GPU memory for a while, to test the GPU gate against a real GPU. No computation, no CPU load: one cudaMalloc and a sleep.

    python3 gpu_fill.py --leave-mib 5000 --seconds 20

Allocates until only --leave-mib are free (never more than --max-mib), keeps it for --seconds, then frees it. Needs the CUDA runtime library
(libcudart.so.13 or .12). Never leave less than a few GB free on a machine whose other services use the GPU.
"""

from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys
import time

MIB = 1 << 20


def load_cudart():
    for name in ("libcudart.so.13", "libcudart.so.12", "libcudart.so"):
        try:
            return ctypes.CDLL(name)
        except OSError:
            continue
    raise SystemExit("no CUDA runtime library (libcudart) found; set LD_LIBRARY_PATH, for example to /usr/local/cuda/lib64")


def free_mib(gpu):
    out = subprocess.run(["nvidia-smi", "-i", str(gpu), "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True, timeout=20).stdout
    return int(out.strip().splitlines()[0])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--leave-mib", type=int, required=True, help="free VRAM to leave")
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--max-mib", type=int, default=20000, help="never take more than this")
    ap.add_argument("--gpu", type=int, default=0)
    args = ap.parse_args(argv)
    if args.leave_mib < 1500:
        raise SystemExit("--leave-mib below 1500 is refused: other programs on the GPU would run out of memory")
    cuda = load_cudart()
    cuda.cudaSetDevice(args.gpu)
    take = min(args.max_mib, max(0, free_mib(args.gpu) - args.leave_mib))
    ptrs = []
    chunk = 256
    taken = 0
    while taken + chunk <= take:
        p = ctypes.c_void_p()
        if cuda.cudaMalloc(ctypes.byref(p), ctypes.c_size_t(chunk * MIB)) != 0:
            break
        ptrs.append(p)
        taken += chunk
    print(f"holding {taken} MiB; free now {free_mib(args.gpu)} MiB; for {args.seconds:g} s", flush=True)
    time.sleep(args.seconds)
    for p in ptrs:
        cuda.cudaFree(p)
    print(f"released; free now {free_mib(args.gpu)} MiB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
