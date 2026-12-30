"""The `second_check` block of settings.json: after a review, another model tries to disprove each comment (second_check.py).

    "second_check": {"mode": "off", "model": "qodo-backup", "max_comments": 10, "max_seconds": 300, "max_total_seconds": 540}

The block sits next to `gpu` in the same file and is read again with it (gpu_gate.GpuGate), without a restart. It never stops the
dispatcher and never touches the GPU settings: a wrong value turns the check off, and `problem` names the key.
"""

from __future__ import annotations

from dataclasses import dataclass

MODES = ("off", "measure", "comment", "on")
MAX_SECONDS = 86400
# key -> (lowest, highest, whole number)
NUMBERS = {"max_comments": (1, 100, True), "max_seconds": (0.1, MAX_SECONDS, False), "max_total_seconds": (0.1, MAX_SECONDS, False)}
KEYS = ("mode", "model", *NUMBERS)


@dataclass(frozen=True)
class SecondCheck:
    # "measure": check and record, post the review unchanged; "comment": post it with the checker's view after each comment it
    # disproves (second_opinion.py); "on": remove what is disproved
    mode: str = "off"
    model: str = "qodo-backup"          # the model name of the checker, as a caller would ask for it
    max_comments: int = 10              # comments checked per review; the others are kept
    max_seconds: float = 300.0          # longest a check may take, waiting for the checker included
    max_total_seconds: float = 540.0    # the check never makes an answer later than this after the request arrived


def parse(raw):
    """(SecondCheck, problem) from the parsed value of `second_check` (None: the block is absent). With a problem the check is off."""
    if raw is None:
        return SecondCheck(), None
    where = "settings.second_check"
    if not isinstance(raw, dict):
        return SecondCheck(), f"{where} must be a JSON object"
    values = {}
    for key, value in raw.items():
        if str(key).startswith("_"):
            continue
        if key not in KEYS:
            return SecondCheck(), f"{where}: unknown key {str(key)[:40]!r}"
        if key == "mode":
            if value not in MODES:
                return SecondCheck(), f"{where}.mode must be off, measure, comment or on"
        elif key == "model":
            if not isinstance(value, str) or not value:
                return SecondCheck(), f"{where}.model must be a model name"
        else:
            low, high, whole = NUMBERS[key]
            # (NaN and infinity fail the range; math.isfinite would raise for a huge integer)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                return SecondCheck(), f"{where}.{key} must be a number between {low} and {high}"
            if whole and int(value) != value:
                return SecondCheck(), f"{where}.{key} must be a whole number"
            value = int(value) if whole else float(value)
        values[key] = value
    return SecondCheck(**values), None


def unknown_model(check, model_names):
    """A problem when the check is wanted and no queue serves its model, else None. `model_names`: the model names of the config."""
    if check.mode == "off" or check.model in model_names:
        return None
    return f"settings.second_check.model: no queue serves {check.model[:100]!r}"
