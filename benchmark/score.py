"""Score results/*.json against the planted bugs.

A bug counts as found when an issue names the right file and uses one of the bug's words.
Issues on the right line without those words, and issues matching no bug, are listed in
results/<label>.check.txt to be judged by hand.

Default: cases.py and results/*.json. The hard set (cases_hard.py, answers in results/hard/ from
`bench.py --prompts prompts_hard --label hard/<engine>__<model>`) is scored with:
    python3 -B score.py --hard            (same as --cases cases_hard --dir results/hard)
    python3 -B score.py --hard --matrix   (adds a table of which bug each label found)
Other options: --cases MODULE, --dir FOLDER, --glob PATTERN (file names inside the folder, default *.json).
"""

import argparse
import importlib
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
CASES = []
BY_NAME = {}


def parse(content):
    match = re.search(r"```(?:yaml|yml)?\s*\n(.*?)(?:\n```|\Z)", content, re.S)
    text = match.group(1) if match else content
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    review = data.get("review") if isinstance(data, dict) else None
    return review if isinstance(review, dict) else None


def line_of(case, bug):
    after = case["files"][bug["file"]][1].splitlines()
    return next(i for i, line in enumerate(after, 1) if bug["at"] in line)


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return -100


def judge(case, review):
    issues = [i for i in review.get("key_issues_to_review") or [] if isinstance(i, dict)]
    found, used, notes = set(), set(), []
    for index, bug in enumerate(case["bugs"]):
        wanted = line_of(case, bug)
        for position, issue in enumerate(issues):
            if position in used or str(issue.get("relevant_file", "")).strip().strip("`").strip() != bug["file"]:
                continue
            text = f"{issue.get('issue_header', '')} {issue.get('issue_content', '')}".lower()
            if any(word.lower() in text for word in bug["words"]):
                found.add(index)
                used.add(position)
                break
            if number(issue.get("start_line")) - 3 <= wanted <= number(issue.get("end_line")) + 3:
                notes.append(f"NEAR bug '{bug['what']}': {text.strip()}")
                used.add(position)
    for position, issue in enumerate(issues):
        if position not in used:
            notes.append(f"EXTRA [{issue.get('relevant_file')}] {issue.get('issue_header')}: "
                         f"{str(issue.get('issue_content', '')).strip()}")
    missed = [b["what"] for i, b in enumerate(case["bugs"]) if i not in found]
    notes += [f"MISSED {what}" for what in missed]
    security = str(review.get("security_concerns", "")).strip()
    if missed and security and not security.lower().startswith("no"):
        notes.append(f"SECURITY SECTION: {security}")
    return len(found), len(issues) - len(used), notes, found


def main():
    global CASES, BY_NAME, RESULTS
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="cases", help="module with CASES (default: cases)")
    parser.add_argument("--dir", default=None, help="folder with the result files (default: results)")
    parser.add_argument("--glob", default="*.json", help="result files inside the folder (default: *.json)")
    parser.add_argument("--hard", action="store_true", help="shortcut for --cases cases_hard --dir results/hard")
    parser.add_argument("--matrix", action="store_true", help="also print which labels found which bug")
    args = parser.parse_args()
    if args.hard:
        args.cases = "cases_hard"
        args.dir = args.dir or "results/hard"
    module = importlib.import_module(args.cases)
    CASES, BY_NAME = module.CASES, {c["name"]: c for c in module.CASES}
    RESULTS = (HERE / args.dir) if args.dir else RESULTS
    extended = args.cases != "cases"  # extra columns only for the other sets, the default output stays as it was

    total_bugs = sum(len(c["bugs"]) for c in CASES)
    clean_total = sum(1 for c in CASES if not c["bugs"])
    heavy_total = sum(1 for c in CASES for b in c["bugs"] if b.get("severity") in ("high", "critical"))
    head = (f"label | bugs found/{total_bugs} | extra issues | on clean PRs | unreadable raw → after repair | median s | decode tok/s | "
            f"prefill tok/s | peak VRAM MiB | avg W | J per review | max C")
    if extended:
        head += f" | clean PRs flagged/{clean_total} | high+critical found/{heavy_total}"
    print(head)
    found_by = {}
    for path in sorted(RESULTS.glob(args.glob)):
        if path.name.endswith((".parsed.json", ".repaired.json", ".load.json")):
            continue
        result = json.loads(path.read_text())
        if not isinstance(result, dict) or not result.get("cases"):
            continue
        parsed_file = path.with_name(path.stem + ".parsed.json")
        repaired_file = path.with_name(path.stem + ".repaired.json")
        raw = json.loads(parsed_file.read_text()) if parsed_file.exists() else {}
        raw_broken = sum(1 for v in raw.values() if v is None)
        # bugs are counted on what PR-Agent would post with the dispatcher's YAML repair in front of it
        parsed = json.loads(repaired_file.read_text()) if repaired_file.exists() else raw
        found = extra = clean = broken = flagged = heavy = 0
        report = []
        found_by[result["label"]] = set()
        for name, answer in result["cases"].items():
            case = BY_NAME[name]
            review = parsed.get(name) if name in parsed else (
                parse(answer.get("content", "")) if "content" in answer else None)
            if review is None:
                broken += 1
                report.append(f"== {name}\nUNREADABLE {answer.get('error') or answer.get('finish')}")
                continue
            hits, others, notes, hit_set = judge(case, review)
            found += hits
            extra += others
            clean += others if not case["bugs"] else 0
            flagged += 1 if (others and not case["bugs"]) else 0
            for index in hit_set:
                found_by[result["label"]].add((name, index))
                heavy += 1 if case["bugs"][index].get("severity") in ("high", "critical") else 0
            if notes:
                report.append(f"== {name}\n" + "\n".join(notes))
        (path.with_name(f"{path.stem}.check.txt")).write_text("\n\n".join(report) + "\n")
        speed = result.get("speed", {})
        run = result.get("gpu_run", {})
        reviews = result.get("gpu_reviews", {})
        joules = reviews.get("energy_j")
        each = round(joules / len(result["cases"])) if joules else None
        line = (f"{result['label']} | {found} | {extra} | {clean} | {raw_broken} → {broken} | {result.get('median_review_seconds')} | "
                f"{speed.get('decode_tok_s')} | {speed.get('prefill_tok_s')} | {run.get('peak_vram_mib')} | "
                f"{reviews.get('avg_power_w')} | {each} | {run.get('max_temp_c')}")
        if extended:
            line += f" | {flagged} | {heavy}"
        print(line)
    if args.matrix and found_by:
        labels = sorted(found_by)
        print("\nbug | severity | " + " | ".join(labels))
        for case in CASES:
            for index, bug in enumerate(case["bugs"]):
                marks = " | ".join("found" if (case["name"], index) in found_by[label] else "-" for label in labels)
                print(f"{case['name']} | {bug.get('severity', '')} | {marks}")


if __name__ == "__main__":
    sys.exit(main())
