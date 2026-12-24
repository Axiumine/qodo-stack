#!/usr/bin/python3
"""Write the router's models.ini from the settings file: the GPU lines of each model follow `allow_cpu_offload`.

    render_models_ini.py settings.json models.ini.in models.ini

For every model of the settings (a section of the same name in the ini):
- allow_cpu_offload false: `n-gpu-layers = 99` and `fit = off`: every layer on the GPU, and the model refuses to start rather than spill to the CPU;
- allow_cpu_offload true: no `n-gpu-layers`, `fit = on`: llama.cpp puts as much on the GPU as the free memory allows and the rest in RAM.
Other lines of the section, other sections and the comments are kept as they are. Running it twice gives the same file.
"""

from __future__ import annotations

import json
import os
import re
import sys

MANAGED = ("n-gpu-layers", "ngl", "gpu-layers", "fit")
SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")
KEY = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=")


def offload_flags(settings):
    gpu = settings.get("gpu")
    if not isinstance(gpu, dict):
        raise ValueError("settings.gpu is missing")
    out = {}
    for name, d in gpu.items():
        if name == "if_probe_unknown" or str(name).startswith("_"):
            continue
        if not isinstance(d, dict) or not isinstance(d.get("allow_cpu_offload", False), bool):
            raise ValueError(f"settings.gpu.{name}.allow_cpu_offload must be true or false")
        out[name] = d.get("allow_cpu_offload", False)
    return out


def sections(ini_text):
    return {m.group(1) for m in map(SECTION.match, ini_text.splitlines()) if m}


def render(settings, ini_text, elsewhere=()):
    """`elsewhere`: sections that are in the preset files of other engines; the settings may name them."""
    flags = {name: flag for name, flag in offload_flags(settings).items() if name not in elsewhere or name in sections(ini_text)}
    lines = ini_text.splitlines()
    out, section, seen = [], None, set()
    pending = None                       # the section being copied, until its `model =` line has been written
    for line in lines:
        m = SECTION.match(line)
        if m:
            section = m.group(1)
            seen.add(section)
            out.append(line)
            continue
        k = KEY.match(line)
        if section in flags and k:
            key = k.group(1).lower()
            if key in MANAGED:
                continue                 # replaced below
            out.append(line)
            if key == "model":
                out.extend(["n-gpu-layers = 99", "fit = off"] if not flags[section] else ["fit = on"])
                seen.add(section + "\0done")
            continue
        out.append(line)
    missing = [n for n in flags if n not in seen]
    if missing:
        raise ValueError("no section in the ini for: " + ", ".join(missing))
    nomodel = [n for n in flags if n + "\0done" not in seen]
    if nomodel:
        raise ValueError("no `model =` line in the section of: " + ", ".join(nomodel))
    return "\n".join(out) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[0] + "\nusage: render_models_ini.py settings.json models.ini.in models.ini", file=sys.stderr)
        return 2
    try:
        with open(argv[0], encoding="utf-8") as f:
            settings = json.load(f)
        with open(argv[1], encoding="utf-8") as f:
            text = render(settings, f.read())
    except (OSError, ValueError) as e:
        print(f"render_models_ini: {e}", file=sys.stderr)
        return 1
    tmp = argv[2] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
