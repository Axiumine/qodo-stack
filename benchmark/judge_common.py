"""Shared helpers of the false-alarm judging pipeline (judge_prep.py, judge_collect.py, score_precision.py).

Every issue a model raises (key_issues_to_review of its repaired review) becomes a "remark" with a stable hash:
sha256 of set + case + file + normalised header + normalised content (first 20 hex characters). The judge's verdict is
cached under that hash in judge_cache.json, so the same remark is never judged twice, whichever label raised it.

Nothing here reads the answer keys (cases*.py): the judge inputs are built without them by construction.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JUDGE = Path(__file__).resolve().parent / "judge"

# set -> (cases module, prompt folder, result folder), all relative to the llm-bench folder
SETS = {
    "easy": ("cases", "prompts", "results"),
    "hard": ("cases_hard", "prompts_hard", "results/hard"),
    "sec": ("cases_sec", "prompts_sec", "results/sec"),
    "cve": ("cases_cve", "prompts_cve", "results/cve"),
}
# newer tracks join as soon as their results folder holds a result file (their cases module must then import)
_NEWER = {
    "cve2": ("cases_cve2", "prompts_cve2", "results/cve2"),
    "realhist": ("cases_realhist", "prompts_realhist", "results/realhist"),
    "fp": ("cases_fp", "prompts_fp", "results/fp"),
    "bugfix": ("cases_bugfix", "prompts_bugfix", "results/bugfix"),
    "pilot": ("cases_pilot", "prompts_pilot", "results/pilot"),
}
for _name, _defs in _NEWER.items():
    _dir = HERE / _defs[2]
    if _dir.is_dir() and any(f for f in _dir.glob("*.json") if not f.name.endswith((".parsed.json", ".repaired.json", ".load.json"))):
        SETS[_name] = _defs
VERDICTS = ("REAL_BUG", "REAL_MINOR", "NOT_A_BUG", "STYLE")
MAP_NAME = "judge_map.json"
CACHE_NAME = "judge_cache.json"


def text_of(value):
    """A YAML value as text: None -> '', list -> one line each, anything else -> str()."""
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(text_of(v) for v in value)
    return value if isinstance(value, str) else str(value)


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def clean_block(text):
    """Keeps line breaks, drops trailing blanks and surrounding empty lines."""
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def norm_file(value):
    return squash(text_of(value).strip().strip("`'\"").strip())


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def issues_of(review):
    """Same list score.judge() works on: the dict entries of key_issues_to_review (positions refer to this list)."""
    if not isinstance(review, dict):
        return []
    return [i for i in review.get("key_issues_to_review") or [] if isinstance(i, dict)]


def remark_hash(set_name, case, file, header, content):
    key = "\x1f".join([set_name, case, file, squash(header).lower(), squash(content).lower()])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def make_remark(set_name, case, issue):
    file = norm_file(issue.get("relevant_file"))
    header = squash(text_of(issue.get("issue_header")))
    content = clean_block(text_of(issue.get("issue_content")))
    return {"hash": remark_hash(set_name, case, file, header, content), "set": set_name, "case": case,
            "file": file, "start": to_int(issue.get("start_line")), "end": to_int(issue.get("end_line")),
            "header": header, "content": content}


def lines_text(remark):
    start, end = remark.get("start"), remark.get("end")
    if start is None and end is None:
        return "not given"
    if start is None or end is None or start == end:
        return str(start if start is not None else end)
    return f"{start}-{end}"


def is_empty(remark):
    return not remark["header"] and not remark["content"]


def result_dir(bench, set_name):
    return Path(bench) / SETS[set_name][2]


def result_labels(bench, set_name):
    """Labels of a set that have a .repaired.json (the answers as PR-Agent would post them)."""
    folder = result_dir(bench, set_name)
    return sorted(p.name[:-len(".repaired.json")] for p in folder.glob("*.repaired.json"))


def load_reviews(bench, set_name, label):
    """{case: review dict or None}: the repaired review, like score.py (falls back to parsing the raw answer when the
    repaired file lacks the case). None = unreadable."""
    folder = result_dir(bench, set_name)
    repaired = json.loads((folder / f"{label}.repaired.json").read_text())
    reviews = dict(repaired)
    result_file = folder / f"{label}.json"
    if result_file.exists():
        result = json.loads(result_file.read_text())
        answers = result.get("cases", {}) if isinstance(result, dict) else {}
        missing = [name for name in answers if name not in reviews]
        if missing:
            if str(HERE) not in sys.path:
                sys.path.insert(0, str(HERE))
            from score import parse
            for name in missing:
                answer = answers[name]
                reviews[name] = parse(answer.get("content", "")) if "content" in answer else None
    return reviews


def iter_remarks(bench, set_name, label):
    """Yields (case, position, remark or None per case): (case, None, None) for an unreadable review."""
    for case, review in sorted(load_reviews(bench, set_name, label).items()):
        if review is None:
            yield case, None, None
            continue
        for position, issue in enumerate(issues_of(review)):
            yield case, position, make_remark(set_name, case, issue)


def read_json(path, default):
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else default


def write_json(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=False) + "\n")
    tmp.replace(path)


def item_name(number):
    return f"item-{number:03d}"


def norm_verdict(value):
    """Accepts 'real bug', 'NOT-A-BUG' ... and returns the canonical name or None."""
    if not isinstance(value, str):
        return None
    name = re.sub(r"[\s\-]+", "_", value.strip()).upper()
    return name if name in VERDICTS else None
