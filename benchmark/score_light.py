"""Score results/light/*.json (after parse_light.py) against the ground truth of cases_light.py.

Answers: 3 per case (describe, classify, checks). A missing or unparsed answer counts as wrong.
Columns of the table (k/n, n = number of cases):
  parse d/c/k    answers parsed, for describe / classify / checks (see parse_light.py for what "parsed" means)
  type (7)       classify: the first label is the case's type (7 custom labels: bug fix, feature, documentation,
                 tests, refactor, dependencies, CI). Any-label accuracy is in the .check.txt header.
  type (5)       describe, PR-Agent's built-in type list (Bug fix, Tests, Enhancement, Documentation, Other):
                 the first type is one of those allowed for the case's type (NATIVE_TYPES in cases_light.py)
  conv. commit   checks: conventional_commit equals the truth for the PR title
  tests missing  checks: tests_missing equals the truth
  files listed   describe: share of the changed files that the walkthrough lists, averaged over all cases
  title chars    describe: mean length of the parsed titles
  median s       median seconds per request, describe only / all requests
Writes results/light/<name>.check.txt with every wrong answer, to be judged by hand.
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

from cases_light import CASES, LABELS, NATIVE_TYPES

HERE = Path(__file__).resolve().parent
JOBS = ("describe", "classify", "checks")


def listed_share(case, files):
    names = {f.strip() for f in files} | {f.rsplit("/", 1)[-1] for f in files}
    return sum(path in names or path.rsplit("/", 1)[-1] in names for path in case["files"]) / len(case["files"])


def score_one(result, parsed):
    n = len(CASES)
    stats = {"parse": {job: 0 for job in JOBS}, "type7": 0, "type7_any": 0, "type5": 0, "cc": 0, "tests": 0,
             "has_tests": 0, "files": 0.0, "titles": [], "schema_bad": 0}
    seconds = {"describe": [], "all": []}
    report = []
    for case in CASES:
        notes = []
        for job in JOBS:
            key = f"{case['name']}__{job}"
            answer = result.get("cases", {}).get(key)
            if answer and "seconds" in answer:
                seconds["all"].append(answer["seconds"])
                if job == "describe":
                    seconds["describe"].append(answer["seconds"])
            item = parsed.get(key)
            if answer is None:
                notes.append(f"{job}: NO ANSWER")
                continue
            if not item or not item["ok"]:
                notes.append(f"{job}: UNPARSED {item['why'] if item else 'not parsed'}")
                continue
            stats["parse"][job] += 1
            if job == "describe":
                stats["titles"].append(len(item["title"]))
                stats["files"] += listed_share(case, item["files"])
                stats["schema_bad"] += not item["schema_ok"]
                allowed = {name.lower() for name in NATIVE_TYPES[case["type"]]}
                first = item["types"][0].lower() if item["types"] else None
                stats["type5"] += first in allowed
                if first not in allowed:
                    notes.append(f"describe: type {item['types_raw']} but expected one of {sorted(NATIVE_TYPES[case['type']])}")
                says_tests = any(t.lower() == "tests" for t in item["types"]) or any(
                    "test" in label.lower() for label in item["file_labels"].values())
                stats["has_tests"] += says_tests == case["has_tests"]
                if not item["schema_ok"]:
                    notes.append("describe: not valid for PR-Agent's schema (still published by PR-Agent)")
            elif job == "classify":
                want = LABELS[case["type"]][0]
                labels = item["labels"]
                stats["type7"] += bool(labels) and labels[0].lower() == want.lower()
                stats["type7_any"] += want.lower() in [label.lower() for label in labels]
                if not labels or labels[0].lower() != want.lower():
                    notes.append(f"classify: got {labels} expected {want}")
            else:
                right = item["conventional_commit"] == case["conventional"]
                stats["cc"] += right
                if not right:
                    notes.append(f"checks: conventional_commit {item['conventional_commit']} expected {case['conventional']}"
                                 f" (title: {case['title']})")
                right = item["tests_missing"] == case["missing_tests"]
                stats["tests"] += right
                if not right:
                    notes.append(f"checks: tests_missing {item['tests_missing']} expected {case['missing_tests']}")
        if notes:
            report.append(f"== {case['name']} (type {case['type']}, conventional {case['conventional']}, "
                          f"missing tests {case['missing_tests']})\n" + "\n".join(notes))
    stats["median_describe"] = statistics.median(seconds["describe"]) if seconds["describe"] else None
    stats["median_all"] = statistics.median(seconds["all"]) if seconds["all"] else None
    return stats, report


def baseline():
    n = len(CASES)
    kinds = [c["type"] for c in CASES]
    best_type = max(kinds.count(k) for k in set(kinds))
    cc = sum(c["conventional"] for c in CASES)
    tests = sum(c["missing_tests"] for c in CASES)
    return (f"constant answer would score: type {best_type}/{n}, conventional commit {max(cc, n - cc)}/{n}, "
            f"tests missing {max(tests, n - tests)}/{n}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(HERE / "results" / "light"))
    folder = Path(parser.parse_args().dir)
    n = len(CASES)
    print("label | parse d/c/k | type (7) | type (5) | conv. commit | tests missing | files listed | title chars | "
          "median s describe / all")
    for path in sorted(folder.glob("*.json")):
        if path.name.endswith((".parsed.json", ".summary.json")):
            continue
        result = json.loads(path.read_text())
        parsed_file = path.with_name(path.stem + ".parsed.json")
        if not parsed_file.exists():
            print(f"{result.get('label', path.stem)} | not parsed yet: run score_light.sh (parse_light.py first)")
            continue
        stats, report = score_one(result, json.loads(parsed_file.read_text()))
        parse = stats["parse"]
        titles = stats["titles"]
        mean_title = round(statistics.mean(titles), 1) if titles else None
        header = [
            f"label {result.get('label', path.stem)}; {n} cases, 3 answers each",
            f"type (7) any label: {stats['type7_any']}/{n}; has-tests read from /describe (type or file labels): "
            f"{stats['has_tests']}/{n}; describe answers failing PR-Agent's schema: {stats['schema_bad']}",
            baseline(), "",
        ]
        path.with_name(path.stem + ".check.txt").write_text("\n".join(header + report) + "\n")
        print(f"{result.get('label', path.stem)} | {parse['describe']}/{parse['classify']}/{parse['checks']} | "
              f"{stats['type7']}/{n} | {stats['type5']}/{n} | {stats['cc']}/{n} | {stats['tests']}/{n} | "
              f"{round(100 * stats['files'] / n)}% | {mean_title} | {stats['median_describe']} / {stats['median_all']}")
    print(baseline())


if __name__ == "__main__":
    sys.exit(main())
