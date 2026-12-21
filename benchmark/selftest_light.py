"""Self-test of parse_light.py + score_light.py on hand-made fake answers (no model, no GPU).

    TMPDIR=<scratch dir> python3 selftest_light.py

Writes three fake result files in bench.py's format to a temporary folder, runs ./score_light.sh on it (PR-Agent
image for the parsing) and compares the printed numbers with numbers worked out here from how the answers were made:
  fake-perfect  every answer right, in different styles (key and display name labels, true and yes)
  fake-wrong    every answer parses but is wrong (wrong type and label, inverted flags, one file listed)
  fake-mixed    right and wrong answers plus truncated, empty, errored, prose-wrapped and malformed ones
"""

import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from cases_light import CASES, LABELS, NATIVE_TYPES, TYPES, is_test_path

HERE = Path(__file__).resolve().parent
N = len(CASES)
NATIVE_FIRST = {"bugfix": "Bug fix", "feature": "Enhancement", "docs": "Documentation", "tests": "Tests",
                "refactor": "Enhancement", "dependencies": "Other", "ci": "Other"}
NATIVE_WRONG = {"bugfix": "Documentation", "feature": "Bug fix", "docs": "Tests", "tests": "Documentation",
                "refactor": "Bug fix", "dependencies": "Bug fix", "ci": "Bug fix"}
assert all(NATIVE_FIRST[t] in NATIVE_TYPES[t] and NATIVE_WRONG[t] not in NATIVE_TYPES[t] for t in TYPES)


def key_of(case_type):
    return LABELS[case_type][0].lower().replace(" ", "_")


def describe_yaml(case, index, kind="Bug fix", files=None, title=True):
    lines = ["type:", f"- {kind}", "description: |", "  - Changes some code", "title: |"] if title else \
        ["type:", f"- {kind}", "description: |", "  - Changes some code"]
    if title:
        lines.append("  " + "T" * (20 + index))
    lines.append("pr_files:")
    for path in files if files is not None else list(case["files"]):
        label = "tests" if is_test_path(path) else "enhancement"
        lines += ["- filename: |", f"    {path}", "  changes_summary: |", "    - Changes the file",
                  "  changes_title: |", "    Changes the file", "  label: |", f"    {label}"]
    return "```yaml\n" + "\n".join(lines) + "\n```"


def answer(content, seconds, finish="stop"):
    return {"seconds": seconds, "content": content, "finish": finish, "completion_tokens": 50}


def other_type(case):
    return TYPES[(TYPES.index(case["type"]) + 1) % len(TYPES)]


def fake(label, make):
    cases = {}
    for index, case in enumerate(CASES):
        for job in ("describe", "classify", "checks"):
            cases[f"{case['name']}__{job}"] = make(job, index, case)
    return {"label": label, "model": "fake", "extra": {}, "cases": cases}


def perfect(job, index, case):
    if job == "describe":
        return answer(describe_yaml(case, index, NATIVE_FIRST[case["type"]]), 10 + index)
    if job == "classify":
        name = key_of(case["type"]) if index % 2 else LABELS[case["type"]][0]
        return answer(f"```yaml\nlabels:\n- {name}\n```", 2)
    yes, no = ("true", "false") if index % 2 else ("yes", "no")
    return answer(f"conventional_commit: {yes if case['conventional'] else no}\n"
                  f"tests_missing: {yes if case['missing_tests'] else no}\n```", 1)


def wrong(job, index, case):
    if job == "describe":
        return answer(describe_yaml(case, index, NATIVE_WRONG[case["type"]], files=list(case["files"])[:1]), 10 + index)
    if job == "classify":
        return answer(f"```yaml\nlabels:\n- {key_of(other_type(case))}\n```", 2)
    return answer(f"conventional_commit: {str(not case['conventional']).lower()}\n"
                  f"tests_missing: {str(not case['missing_tests']).lower()}\n```", 1)


def mixed(job, index, case):
    right = perfect(job, index, case)
    if job == "describe":
        if index <= 9:
            return right
        if index == 10:
            return {**right, "finish": "length"}  # truncated: PR-Agent rejects it
        if index == 11:
            return answer("", 5)
        if index == 12:
            return {"error": "URLError: connection refused"}  # bench.py stores errors without seconds
        if index == 13:  # chatty, YAML in a fence in the middle: PR-Agent recovers it
            return answer("Sure! Here is the description of the PR:\n\n" + right["content"] +
                          "\n\nLet me know if you want changes.", 10 + index)
        return answer(describe_yaml(case, index, NATIVE_FIRST[case["type"]], title=False), 10 + index)  # no title
    if job == "classify":
        if index <= 6:
            return right
        if index <= 9:
            return answer(f"```yaml\nlabels:\n- {key_of(other_type(case))}\n```", 2)
        if index == 10:
            return answer("```yaml\nlabels:\n- banana\n```", 2)
        if index == 11:
            return answer("```yaml\nlabels: []\n```", 2)
        if index == 12:
            return answer("I think this is a bug fix.", 2)
        if index == 13:  # right label first, an extra one after
            return answer(f"```yaml\nlabels:\n- {key_of(case['type'])}\n- {key_of(other_type(case))}\n```", 2)
        return answer(f"```yaml\nlabels:\n- {key_of(other_type(case))}\n- {key_of(case['type'])}\n```", 2)  # right label second
    if index <= 8:
        return right
    if index <= 11:
        return wrong(job, index, case)
    if index == 12:
        return answer("conventional_commit: true\n```", 1)
    if index == 13:
        return answer("conventional_commit: maybe\ntests_missing: perhaps\n```", 1)
    return answer(f"conventional_commit: {str(case['conventional']).lower()}\n"
                  f"tests_missing: {str(not case['missing_tests']).lower()}\n```", 1)  # flag right, tests wrong


def expected(label):
    n = N
    if label == "fake-perfect":
        titles = [20 + i for i in range(n)]
        return {"parse": f"{n}/{n}/{n}", "type7": n, "type5": n, "cc": n, "tests": n, "files": "100%",
                "title": round(sum(titles) / n, 1), "median": "17 / 2", "any": n, "has": n}
    if label == "fake-wrong":
        titles = [20 + i for i in range(n)]
        share = sum(1 / len(c["files"]) for c in CASES) / n
        return {"parse": f"{n}/{n}/{n}", "type7": 0, "type5": 0, "cc": 0, "tests": 0, "files": f"{round(100 * share)}%",
                "title": round(sum(titles) / n, 1), "median": "17 / 2", "any": 0}
    # fake-mixed: describe parsed for index 0-9 and 13; classify parsed except 10, 11, 12; checks except 12, 13
    titles = [20 + i for i in list(range(10)) + [13]]
    made = fake("fake-mixed", mixed)["cases"]  # median over the seconds the fake answers carry (errored: none)
    middle = statistics.median(a["seconds"] for k, a in made.items() if k.endswith("__describe") and "seconds" in a)
    return {"parse": f"{len(titles)}/12/13", "type7": 7 + 1, "type5": len(titles), "cc": 9 + 1, "tests": 9,
            "files": f"{round(100 * len(titles) / n)}%", "title": round(sum(titles) / len(titles), 1),
            "median": f"{middle:g} / 2", "any": 8 + 1}


def run_score(folder):
    run = subprocess.run([str(HERE / "score_light.sh"), str(folder)], capture_output=True, text=True, timeout=600)
    if run.returncode:
        raise SystemExit(f"score_light.sh failed:\n{run.stdout}\n{run.stderr[-2000:]}")
    return run.stdout


def main():
    folder = Path(tempfile.mkdtemp(prefix="light-selftest-"))
    try:
        for label, make in (("fake-perfect", perfect), ("fake-wrong", wrong), ("fake-mixed", mixed)):
            (folder / f"{label}.json").write_text(json.dumps(fake(label, make)))
        output = run_score(folder)
        print(output)
        failures = 0
        for label in ("fake-perfect", "fake-wrong", "fake-mixed"):
            want = expected(label)
            row = next(line for line in output.splitlines() if line.startswith(label + " |"))
            cells = [c.strip() for c in row.split("|")]
            median = re.sub(r"\.0\b", "", cells[8])
            got = {"parse": cells[1], "type7": cells[2], "type5": cells[3], "cc": cells[4], "tests": cells[5],
                   "files": cells[6], "title": float(cells[7]), "median": median}
            for key, value in want.items():
                if key in ("any", "has"):
                    header = (folder / f"{label}.check.txt").read_text().splitlines()[1]
                    marker = "any label: " if key == "any" else "(type or file labels): "
                    got[key] = header.split(marker)[1].split(";")[0]
                    ok = got[key] == f"{value}/{N}"
                elif key in ("type7", "type5", "cc", "tests"):
                    ok = got[key] == f"{value}/{N}"
                else:
                    ok = got[key] == value
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label} {key}: scorer {got[key]} expected {value}")
        wrong_notes = (folder / "fake-wrong.check.txt").read_text()
        print("\n".join(wrong_notes.splitlines()[:12]))
        if failures:
            raise SystemExit(f"{failures} check(s) failed")
        print("self-test passed")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
