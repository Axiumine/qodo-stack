"""Parse every light-track answer the way PR-Agent does, so sloppy YAML that PR-Agent repairs still counts.

Runs inside the PR-Agent image (CPU only, no network), like parse_pragent.py:
    docker run --rm --network none -v $PWD:/bench -w /bench --entrypoint python IMAGE -B parse_light.py [--dir results/light]
Reads results/light/<name>.json (bench.py --prompts prompts_light --label light/<name>) and writes
results/light/<name>.parsed.json: {"<case>__<job>": {"ok": bool, "why": str, ...}}.

  describe  PR-Agent's load_yaml with /describe's keys_fix list; ok = a dict with a title and a type list
            (what PR-Agent needs to publish something). Also: schema_ok (PR-Agent's own pydantic model),
            types (after PR-Agent's filter_generated_labels), the walkthrough file names, the title, the summary.
  classify  PR-Agent's own PRGenerateLabels._load_valid_labels_yaml, the custom-label key mapping and
            filter_generated_labels; ok = at least one valid label would be published.
  checks    load_yaml, then two booleans (true/false/yes/no); ok = both present.
A truncated answer (finish=length) is a failure for describe and classify, as it is in PR-Agent.
"""

import argparse
import json
import re
from pathlib import Path

from pr_agent.algo.output_models import PRDescriptionAssembled
from pr_agent.algo.utils import filter_generated_labels, load_yaml
from pr_agent.commands.pr_generate_labels import PRGenerateLabels
from pr_agent.config_loader import get_settings

from cases_light import LABELS

DESCRIBE_KEYS = ["filename:", "language:", "changes_summary:", "changes_title:", "description:", "title:"]  # PRDescription.keys_fix
CHECKS_KEYS = ["conventional_commit:", "tests_missing:"]
LABEL_KEYS = {name.lower().replace(" ", "_"): name for name, _ in LABELS.values()}  # as set_custom_labels builds it


def custom_labels(on):
    """PR-Agent's label vocabulary is a setting: the built-in five for /describe, ours for /generate_labels."""
    get_settings().set("config.enable_custom_labels", on)
    get_settings().set("custom_labels", {name: {"description": text} for name, text in LABELS.values()} if on else {})


def as_list(value):
    if isinstance(value, str):
        value = value.split(",")
    return [str(v).strip() for v in value if isinstance(v, (str, int, float)) and str(v).strip()] \
        if isinstance(value, list) else []


def clean_name(value):
    return re.sub(r"\s+", " ", str(value).strip().strip("`").strip())


def describe(content):
    data = load_yaml(content.strip(), keys_fix_yaml=DESCRIBE_KEYS)
    if not isinstance(data, dict) or not data:
        return {"ok": False, "why": "no YAML mapping"}
    raw_types = as_list(data.get("type"))
    title = data.get("title")
    title = title.strip() if isinstance(title, str) else ""
    try:
        PRDescriptionAssembled.model_validate(data)
        schema_ok = True
    except Exception:
        schema_ok = False
    files, labels = [], {}
    for item in data.get("pr_files") if isinstance(data.get("pr_files"), list) else []:
        if isinstance(item, dict) and isinstance(item.get("filename"), str):
            name = clean_name(item["filename"])
            files.append(name)
            labels[name] = str(item.get("label", "")).strip()
    description = data.get("description")
    result = {
        "ok": bool(title and raw_types), "schema_ok": schema_ok, "title": title, "types_raw": raw_types,
        "types": filter_generated_labels(raw_types), "files": files, "file_labels": labels,
        "description": description.strip() if isinstance(description, str) else "",
    }
    if not result["ok"]:
        result["why"] = "no title" if not title else "no type"
    return result


def classify(content):
    try:
        data = PRGenerateLabels._load_valid_labels_yaml(content)
    except Exception as error:
        return {"ok": False, "why": f"{type(error).__name__}: {str(error)[:120]}"}
    raw = [str(v) for v in data["labels"]]
    labels = filter_generated_labels([LABEL_KEYS.get(v, v) for v in raw])
    return {"ok": bool(labels), "labels_raw": raw, "labels": labels,
            **({} if labels else {"why": "no label from the configured set"})}


def to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "yes", "false", "no"):
        return value.strip().lower() in ("true", "yes")
    return None


def checks(content):
    data = load_yaml(content.strip(), keys_fix_yaml=CHECKS_KEYS)
    if not isinstance(data, dict) or not data:
        return {"ok": False, "why": "no YAML mapping"}
    conventional, missing = to_bool(data.get("conventional_commit")), to_bool(data.get("tests_missing"))
    result = {"ok": conventional is not None and missing is not None,
              "conventional_commit": conventional, "tests_missing": missing}
    if not result["ok"]:
        result["why"] = "conventional_commit or tests_missing is not a boolean"
    return result


JOBS = {"describe": (describe, False), "classify": (classify, True), "checks": (checks, None)}


def parse_answer(key, answer):
    job = key.rsplit("__", 1)[-1]
    if job not in JOBS:
        return None
    function, labels_on = JOBS[job]
    if answer.get("error"):
        return {"ok": False, "why": f"request error: {answer['error'][:100]}"}
    content = answer.get("content") or ""
    if not content.strip():
        return {"ok": False, "why": f"empty answer (finish={answer.get('finish')})"}
    if job != "checks" and answer.get("finish") == "length":
        return {"ok": False, "why": "truncated (finish=length)"}
    custom_labels(bool(labels_on))
    try:
        return function(content)
    except Exception as error:
        return {"ok": False, "why": f"{type(error).__name__}: {str(error)[:120]}"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="results/light")
    folder = Path(parser.parse_args().dir)
    for path in sorted(folder.glob("*.json")):
        if path.name.endswith((".parsed.json", ".summary.json")):
            continue
        result = json.loads(path.read_text())
        parsed = {key: parse_answer(key, answer) for key, answer in result.get("cases", {}).items()}
        parsed = {key: value for key, value in parsed.items() if value is not None}
        path.with_name(path.stem + ".parsed.json").write_text(json.dumps(parsed, indent=1, default=str))
        print(path.stem, sum(v["ok"] for v in parsed.values()), "of", len(parsed), "parsed")


if __name__ == "__main__":
    main()
