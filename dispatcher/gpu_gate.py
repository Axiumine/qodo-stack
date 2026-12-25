"""GPU gate: before a request makes the router load a model, check that the GPU has room, and follow the operator's settings when it has not.

Two small files, both written by someone else and only read here:

- the settings file (settings.json): per model, how much VRAM it needs, whether the router may put part of it in RAM and on the CPU,
  and what a request does when there is too little room: wait (up to max_wait_s seconds, or forever) or fail at once;
- the probe file (written every few seconds by gpu_probe.py, which can see the GPU; the dispatcher's own sandbox cannot): free VRAM
  and the VRAM held by the Qodo routers, in MiB, in total and per systemd unit (one unit per engine).

The room a model can use is "free + held by its own engine" (a router unloads the model it has loaded before it loads another one), plus
what an engine held that the dispatcher has had unload after the probe was taken. Memory of any other engine stays taken: it is not counted.
A model that is already loaded needs no check. Everything here is pure or reads a file; the waiting loop lives in dispatcher.py.
"""

from __future__ import annotations

import json
import logging
import math
import os
import time
from dataclasses import dataclass

import second_check_settings

log = logging.getLogger("dispatcher.gpu")

WHEN_SHORT = ("wait", "fail")
IF_UNKNOWN = ("go", "wait", "fail")
MAX_FILE_BYTES = 1 << 20

# Decision kinds. GO_* start the request; SHORT and UNKNOWN need the policy of the model.
GO_LOADED = "go_loaded"        # the model is loaded already: nothing to load, nothing to check
GO_ROOM = "go_room"            # enough room
GO_UNKNOWN = "go_unknown"      # no fresh probe, and the settings say go on
SHORT = "short"                # not enough room
UNKNOWN = "unknown"            # no fresh probe, and the settings say wait or fail


class GateError(ValueError):
    pass


@dataclass(frozen=True)
class ModelPolicy:
    model: str
    vram_mib: int                       # room the model needs when it runs completely on the GPU
    allow_cpu_offload: bool             # true: the router may keep part of the model in RAM and run it on the CPU
    offload_min_vram_mib: int | None    # with offload allowed: the least room the model starts with
    when_short: str                     # "wait" or "fail"
    max_wait_s: float | None            # None = wait for ever (only a hang-up, a cancel or a shutdown ends it)
    check_interval_s: float

    @property
    def required_mib(self):
        return self.offload_min_vram_mib if self.allow_cpu_offload else self.vram_mib


@dataclass(frozen=True)
class Settings:
    models: dict                        # model name -> ModelPolicy
    if_probe_unknown: str
    second_check: second_check_settings.SecondCheck = second_check_settings.SecondCheck()
    second_check_problem: str | None = None      # why the block was ignored (the check is off then)


@dataclass(frozen=True)
class Probe:
    taken_at: float                     # wall clock of the file
    total_mib: int
    free_mib: int
    router_mib: int                     # VRAM held by the processes of the Qodo routers (all engines)
    units: dict | None = None           # unit -> VRAM it holds; None: a probe file without it (one router)

    @property
    def usable_mib(self):
        return self.free_mib + self.router_mib


@dataclass(frozen=True)
class Decision:
    kind: str
    need_mib: int | None = None
    have_mib: int | None = None
    settling: bool = False       # short, but the probe is older than an unload: the next probe may say otherwise


def _num(d, key, default, lo, hi, where, integer=False):
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise GateError(f"{where}.{key} must be a number")
    if not lo <= v <= hi:
        raise GateError(f"{where}.{key} must be between {lo} and {hi}")
    if integer and int(v) != v:
        raise GateError(f"{where}.{key} must be a whole number")
    return int(v) if integer else float(v)


def _check_keys(d, allowed, where):
    if not isinstance(d, dict):
        raise GateError(f"{where} must be a JSON object")
    for k in d:
        if k not in allowed and not str(k).startswith("_"):
            raise GateError(f"{where}: unknown key {k!r}")


def parse_settings(raw):
    """Settings from the parsed JSON of settings.json. Raises GateError with the key that is wrong. A wrong `second_check` block does
    not raise: it only turns that check off."""
    _check_keys(raw, {"gpu", "second_check"}, "settings")
    gpu = raw.get("gpu", {})
    if not isinstance(gpu, dict):
        raise GateError("settings.gpu must be a JSON object")
    if_unknown = gpu.get("if_probe_unknown", "go")
    if if_unknown not in IF_UNKNOWN:
        raise GateError("settings.gpu.if_probe_unknown must be go, wait or fail")
    models = {}
    for name, d in gpu.items():
        if name == "if_probe_unknown" or str(name).startswith("_"):
            continue
        where = f"settings.gpu.{name}"
        _check_keys(d, {"vram_mib", "allow_cpu_offload", "offload_min_vram_mib", "when_short", "max_wait_s", "check_interval_s"}, where)
        if "vram_mib" not in d:
            raise GateError(f"{where}.vram_mib is required")
        vram = _num(d, "vram_mib", None, 1, 1 << 24, where, integer=True)
        offload = d.get("allow_cpu_offload", False)
        if not isinstance(offload, bool):
            raise GateError(f"{where}.allow_cpu_offload must be true or false")
        omin = d.get("offload_min_vram_mib")
        if offload:
            if omin is None:
                raise GateError(f"{where}.offload_min_vram_mib is required when allow_cpu_offload is true")
            omin = _num(d, "offload_min_vram_mib", None, 1, vram, where, integer=True)
        elif omin is not None:
            raise GateError(f"{where}.offload_min_vram_mib only makes sense when allow_cpu_offload is true")
        when = d.get("when_short", "wait")
        if when not in WHEN_SHORT:
            raise GateError(f"{where}.when_short must be wait or fail")
        mw = None if ("max_wait_s" in d and d["max_wait_s"] is None) else _num(d, "max_wait_s", 1500, 0, 30 * 86400, where)
        models[name] = ModelPolicy(name, vram, offload, omin, when, mw, _num(d, "check_interval_s", 5, 0.05, 3600, where))
    check, problem = second_check_settings.parse(raw.get("second_check"))
    return Settings(models=models, if_probe_unknown=if_unknown, second_check=check, second_check_problem=problem)


def _read_json(path):
    with open(path, "rb") as f:
        data = f.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise GateError(f"{path} is larger than 1 MiB")
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise GateError(f"{path} is not valid JSON") from None


def load_settings(path):
    try:
        return parse_settings(_read_json(path))
    except OSError as e:
        raise GateError(f"cannot read {path}: {e.strerror}") from None


def read_probe(path, max_age_s, now_wall):
    """The probe file, or None when it is missing, unreadable, malformed or older than max_age_s."""
    try:
        d = _read_json(path)
        if not isinstance(d, dict):
            return None
        taken = d["time"]
        vals = [d[k] for k in ("total_mib", "free_mib", "router_mib")]
        if isinstance(taken, bool) or not isinstance(taken, (int, float)) or not math.isfinite(taken):
            return None
        units = d.get("units")
        if units is not None and not isinstance(units, dict):
            return None
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0
               for v in vals + list((units or {}).values())):
            return None
    except (OSError, GateError, KeyError, TypeError):
        return None
    if now_wall - taken > max_age_s or taken - now_wall > 60:      # too old, or from the future (a clock that was set back)
        return None
    return Probe(taken, int(vals[0]), int(vals[1]), int(vals[2]), None if units is None else {k: int(v) for k, v in units.items()})


def model_loaded(models_doc, name):
    """True when the router's /v1/models document says that model is loaded. Anything unreadable counts as not loaded."""
    try:
        for m in models_doc["data"]:
            if m.get("id") != name:
                continue
            st = m.get("status")
            value = st.get("value") if isinstance(st, dict) else st
            return value == "loaded"
    except (KeyError, TypeError, AttributeError):
        pass
    return False


def room_mib(probe, unit=None, released=None):
    """The VRAM a model of the engine in systemd unit `unit` can really have. `released` = {unit: wall time the dispatcher saw that engine
    unload}: what such an engine held in a probe taken before that time is free now.

    A probe file without units (the single-router probe) counts as before: free + router. When the model's unit is not configured and the
    probe measures several engines, nothing says which memory would be freed: only the free memory counts."""
    if probe.units is None:
        return probe.usable_mib
    if unit is None:
        return probe.usable_mib if len(probe.units) <= 1 else probe.free_mib
    freed = sum(probe.units.get(other, 0) for other, at in (released or {}).items() if other != unit and probe.taken_at < at)
    return probe.free_mib + probe.units.get(unit, 0) + freed


def decide(policy, probe, loaded, if_unknown="go", unit=None, released=None):
    """What to do for a request of this model, now. `unit` and `released`: see room_mib."""
    if loaded:
        return Decision(GO_LOADED)
    need = policy.required_mib
    if probe is None:
        return Decision(GO_UNKNOWN if if_unknown == "go" else UNKNOWN, need)
    have = room_mib(probe, unit, released)
    if have >= need:
        return Decision(GO_ROOM, need, have)
    settling = any(other != unit and probe.taken_at < at for other, at in (released or {}).items())
    return Decision(SHORT, need, have, settling)


class GpuGate:
    """The settings and the probe file of one dispatcher. Settings are read again when the file changes (checked every 2 s at most);
    a file that does not parse keeps the last good settings and is logged once."""

    def __init__(self, settings_file, probe_file, probe_max_age_s, clock=time.time):
        self.settings_file = settings_file
        self.probe_file = probe_file
        self.probe_max_age_s = probe_max_age_s
        self.clock = clock
        self.settings = load_settings(settings_file)          # a first load that fails stops the dispatcher at its config check
        self._stat = self._stat_of()
        self._checked = clock()
        self._bad_stat = None
        self._say_second_check()

    def _say_second_check(self):
        """Once per load of the file."""
        if self.settings.second_check_problem:
            log.error("%s: the second check is off", self.settings.second_check_problem)

    def _stat_of(self):
        try:
            st = os.stat(self.settings_file)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def refresh(self):
        now = self.clock()
        if now - self._checked < 2.0:
            return
        self._checked = now
        stat = self._stat_of()
        if stat is None or stat == self._stat or stat == self._bad_stat:
            return
        try:
            self.settings = load_settings(self.settings_file)
            self._stat = stat
            self._bad_stat = None
            log.info("GPU settings reloaded from %s", self.settings_file)
            self._say_second_check()
        except GateError as e:
            self._bad_stat = stat
            log.error("GPU settings not reloaded, keeping the old ones: %s", e)

    def policy(self, model):
        self.refresh()
        return self.settings.models.get(model)

    def second_check(self):
        self.refresh()
        return self.settings.second_check

    def probe(self):
        return read_probe(self.probe_file, self.probe_max_age_s, self.clock())

    def check(self, model, loaded, unit=None, released=None):
        """(policy, Decision) for the model, or (None, None) when the settings do not mention it (no gate)."""
        pol = self.policy(model)
        if pol is None:
            return None, None
        return pol, decide(pol, self.probe(), loaded, self.settings.if_probe_unknown, unit, released)
