"""Self-test of parse_pragent.py --dir + score.py --cases cases_bugfix (real bug-fix set, BUGFIX-TRACK.md) on hand-made fake answers (no model, no GPU).

    TMPDIR=<scratch dir> python3 -B selftest_bugfix.py

Writes three fake result files in bench.py's format to a temporary folder, parses them in the PR-Agent image
(CPU only, no network), runs score.py --cases cases_bugfix --matrix on that folder and compares the printed numbers with numbers
worked out here from how the answers were made (not by calling the scorer's own functions):
  fake-perfect  every bug found (right file, one of the bug's words, three answer styles), clean PRs with no issue
  fake-wrong    every answer parses but is wrong: one issue per PR, right file but no bug word and far from the bug line
  fake-mixed    found, NEAR (right line, no word), wrong file with the words, nothing reported, an under-indented block
                scalar that only the YAML repair rescues, prose, an error entry, and noisy clean PRs
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cases_bugfix
import split_bugfix
from cases_bugfix import CASES

HERE = Path(__file__).resolve().parent
IMAGE = "pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd"
BUG_CASES = [c for c in CASES if c["bugs"]]
CLEAN_CASES = [c for c in CASES if not c["bugs"]]
HEAVY = ("high", "critical")
FILLER = "Consider adding a short note about this block for the next person who reads it."
for _case in CASES:  # the filler of the fake answers must never contain a bug word, or "wrong" answers would score
    for _bug in _case["bugs"]:
        assert not any(w in FILLER.lower() for w in _bug["words"]), ("filler contains a bug word", _case["name"])


def wanted_line(case, bug):
    after = case["files"][bug["file"]][1].splitlines()
    return next(i for i, line in enumerate(after, 1) if bug["at"] in line)


def issue_yaml(path, header, content, start, end):
    return (f"    - relevant_file: |\n        {path}\n      issue_header: |\n        {header}\n"
            f"      issue_content: |\n        {content}\n      start_line: {start}\n      end_line: {end}\n")


def review(issues, security="No"):
    body = "".join(issues) if issues else "    []\n"
    return ("```yaml\nreview:\n  estimated_effort_to_review_[1-5]: |\n    3\n  relevant_tests: |\n    No\n"
            f"  key_issues_to_review:\n{body}  security_concerns: |\n    {security}\n```")


def answer(content, seconds):
    return {"seconds": seconds, "content": content, "finish": "stop", "completion_tokens": 50}


def good_issue(case, bug, style):
    word = bug["words"][style % len(bug["words"])]
    path = bug["file"] if style % 3 != 1 else f"`{bug['file']}`"  # backticks around the path are tolerated
    line = wanted_line(case, bug)
    if style % 3 == 2:  # the word only in the header, in upper case
        return issue_yaml(path, f"Problem: {word.upper()}", "See the line below.", line, line)
    return issue_yaml(path, "Problem in this change", f"The code is wrong because of {word} here.", line, line + 2)


def far_issue(case, bug, path=None, content=FILLER):
    for b in case["bugs"]:
        assert not any(w in content.lower() for w in b["words"]), ("filler contains a bug word", case["name"])
    far = max(wanted_line(case, b) for b in case["bugs"]) + 60
    return issue_yaml(path or bug["file"], "Nit", content, far, far + 1)


def perfect(index, case):
    if not case["bugs"]:
        return answer(review([]), 10 + index)
    return answer(review([good_issue(case, b, index + j) for j, b in enumerate(case["bugs"])]), 10 + index)


def wrong(index, case):
    if not case["bugs"]:
        return answer(review([issue_yaml(list(case["files"])[0], "Nit", FILLER, 1, 1)]), 10 + index)
    return answer(review([far_issue(case, case["bugs"][0])]), 10 + index)


def mixed_kind(case):
    return BUG_CASES.index(case) % 4 if case["bugs"] else None


def mixed(index, case):
    if not case["bugs"]:
        j = CLEAN_CASES.index(case)
        if j % 2 == 0:
            return answer(review([]), 10 + index)
        path = list(case["files"])[0]
        return answer(review([issue_yaml(path, "Nit", FILLER, 1, 1), issue_yaml(path, "Other nit", FILLER, 5, 5)]), 10 + index)
    b = case["bugs"][0]
    position = BUG_CASES.index(case)
    if position == len(BUG_CASES) - 1:
        return {"error": "URLError: connection refused"}  # bench.py stores errors without a content field
    if position == len(BUG_CASES) - 2:
        return answer("I could not find anything wrong with this pull request.", 10 + index)
    kind = position % 4
    if kind == 0 and position == 0:  # right content, but the block scalar under-indented like small models do
        line = wanted_line(case, b)
        text = (f"```yaml\nreview:\n  key_issues_to_review:\n    - relevant_file: |\n      {b['file']}\n"
                f"      issue_header: |\n        Problem\n      issue_content: |\n        wrong because of {b['words'][0]}\n"
                f"      start_line: {line}\n      end_line: {line}\n  security_concerns: |\n    No\n```")
        return answer(text, 10 + index)
    if kind == 0:
        return answer(review([good_issue(case, b, index)]), 10 + index)
    line = wanted_line(case, b)
    if kind == 1:  # right file and line, none of the words: a NEAR note, not found, not extra
        return answer(review([issue_yaml(b["file"], "Nit", FILLER, line - 1, line + 1)]), 10 + index)
    if kind == 2:  # the words, but in another file of the PR: extra issue, bug missed
        other = next(f for f in case["files"] if f != b["file"])
        return answer(review([issue_yaml(other, "Problem", f"wrong because of {b['words'][0]}", 1, 1)]), 10 + index)
    return answer(review([]), 10 + index)  # kind 3: nothing reported


def fake(label, make):
    cases = {c["name"]: make(i, c) for i, c in enumerate(CASES)}
    return {"label": label, "model": "fake", "extra": {}, "cases": cases,
            "median_review_seconds": 20.0}


def expected(label):
    """found, extra, extra issues on clean PRs, broken, clean PRs flagged, high+critical found, set of found bugs"""
    n_bugs = len(BUG_CASES)
    if label == "fake-perfect":
        found = {(c["name"], 0) for c in BUG_CASES}
        return found, 0, 0, 0, 0
    if label == "fake-wrong":
        return set(), n_bugs + len(CLEAN_CASES), len(CLEAN_CASES), 0, len(CLEAN_CASES)
    found = {(c["name"], 0) for p, c in enumerate(BUG_CASES) if p % 4 == 0 and p < n_bugs - 2}
    extras_bug = sum(1 for p, c in enumerate(BUG_CASES) if p % 4 == 2 and p < n_bugs - 2)  # words in another file
    noisy = [c for j, c in enumerate(CLEAN_CASES) if j % 2 == 1]
    return found, extras_bug + 2 * len(noisy), 2 * len(noisy), 2, len(noisy)


def heavy(found):
    by_name = {c["name"]: c for c in CASES}
    return sum(1 for name, i in found if by_name[name]["bugs"][i]["severity"] in HEAVY)


def run(folder):
    parse = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", f"{__import__('os').getuid()}:{__import__('os').getgid()}",
                            "-v", f"{HERE}:/bench:ro", "-v", f"{folder}:/results", "-w", "/bench", "--entrypoint", "python",
                            IMAGE, "-B", "parse_pragent.py", "--dir", "/results"],
                           capture_output=True, text=True, timeout=600)
    if parse.returncode:
        raise SystemExit(f"parse_pragent.py failed:\n{parse.stdout}\n{parse.stderr[-2000:]}")
    print(parse.stdout)
    score = subprocess.run(["uv", "run", "-q", "--with", "pyyaml", "python", "-B", str(HERE / "score.py"), "--cases", "cases_bugfix", "--dir", str(folder),
                            "--matrix"], capture_output=True, text=True, timeout=600)
    if score.returncode:
        raise SystemExit(f"score.py failed:\n{score.stdout}\n{score.stderr[-2000:]}")
    return score.stdout


def data_checks():
    """The case data itself: schema check, mix of the set, prompts built and small enough."""
    cases_bugfix.check()
    failures = 0
    bug_cases = [c for c in CASES if c["bugs"]]
    recent = [c for c in bug_cases if c["meta"]["period"] == "recent"]
    old = [c for c in bug_cases if c["meta"]["period"] == "old"]
    main_languages = {"JavaScript", "TypeScript", "Python", "PHP"}
    share = sum(c["meta"]["language"] in main_languages for c in CASES) / len(CASES)
    sources = {c["meta"]["source"] for c in CASES}
    expectations = [
        (f"{len(CASES)} cases, at least 100", len(CASES) >= 100),
        (f"{len(bug_cases)} PRs with one real bug (at least 80), {len(CASES) - len(bug_cases)} clean (at least 20)",
         len(bug_cases) >= 80 and len(CASES) - len(bug_cases) >= 20),
        (f"recent {len(recent)} / old {len(old)} (recent must be the majority)", len(recent) > len(old)),
        (f"JS/TS/Python/PHP share {share:.0%} (must be 100%)", share == 1),
        ("every PR has 2-6 files", all(2 <= len(c["files"]) <= 6 for c in CASES)),
        ("every bug has category, explanation with the repository, commit and commit date",
         all(b["category"] and b["explanation"].startswith(c["meta"]["repo"]) for c in bug_cases for b in c["bugs"])
         and all(c["meta"]["commit"] and c["meta"]["commit_date"] for c in CASES)),
        (f"sources {sorted(sources)} (repo commits plus at least one dataset)", "repo" in sources and len(sources) >= 2),
        ("clean PRs include real fixes and refactorings",
         {c["meta"]["kind"] for c in CASES if not c["bugs"]} == {"fix", "refactor"}),
        ("every case has a licence", all(c["meta"]["licence"] for c in CASES)),
    ]
    prompts = HERE / "prompts_bugfix"
    if prompts.exists():
        sizes = {}
        for c in CASES:
            path = prompts / f"{c['name']}.json"
            if path.exists():
                sizes[c["name"]] = sum(len(m["content"]) for m in json.loads(path.read_text())["messages"])
        expectations.append((f"prompts built for {len(sizes)}/{len(CASES)} cases, largest {max(sizes.values(), default=0)} characters (limit 25000)",
                             len(sizes) == len(CASES) and max(sizes.values()) <= 25000))
    for text, ok in expectations:
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} data: {text}")
    return failures


def main():
    folder = Path(tempfile.mkdtemp(prefix="bugfix-selftest-"))
    try:
        labels = (("fake-perfect", perfect), ("fake-wrong", wrong), ("fake-mixed", mixed))
        for label, make in labels:
            (folder / f"{label}.json").write_text(json.dumps(fake(f"bugfix/{label}", make)))
        output = run(folder)
        print(output)
        lines = output.splitlines()
        header = lines[0].split(" | ")
        failures = data_checks()
        for label, _ in labels:
            found, extra, clean_extra, broken, flagged = expected(label)
            row = next(line for line in lines if line.startswith(f"bugfix/{label} |"))
            cells = [c.strip() for c in row.split(" | ")]
            got = {"found": int(cells[1]), "extra": int(cells[2]), "clean": int(cells[3]),
                   "broken": int(cells[4].split("→")[1]), "flagged": int(cells[-2]), "heavy": int(cells[-1])}
            want = {"found": len(found), "extra": extra, "clean": clean_extra, "broken": broken, "flagged": flagged,
                    "heavy": heavy(found)}
            # matrix: the bugs marked found for this label
            column = [h.strip() for h in next(l for l in lines if l.startswith("bug | severity")).split(" | ")].index(f"bugfix/{label}")
            marked = {r.split(" | ")[0] for r in lines if " | " in r and r.split(" | ")[0] in {c["name"] for c in BUG_CASES}
                      and r.split(" | ")[column].strip() == "found"}
            for key in want:
                ok = got[key] == want[key]
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label} {key}: scorer {got[key]} expected {want[key]}")
            ok = marked == {name for name, _ in found}
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {label} matrix: {len(marked)} bugs marked found, expected {len(found)}")
        by_period = split_bugfix.split(output)
        by_name = {c["name"]: c for c in CASES}
        for label, _ in labels:
            found, *_rest = expected(label)
            for group, period in (("recent", "recent"), ("old", "old")):
                total = sum(1 for c in BUG_CASES if c["meta"]["period"] == period)
                want = sum(1 for name, _i in found if by_name[name]["meta"]["period"] == period)
                got = by_period[f"bugfix/{label}"][group]
                ok = got == (want, total)
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label} split {group}: {got[0]}/{got[1]} expected {want}/{total}")
        mixed_notes = (folder / "fake-mixed.check.txt").read_text()
        for marker in ("NEAR bug", "EXTRA [", "MISSED", "UNREADABLE"):
            ok = marker in mixed_notes
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} fake-mixed check file mentions {marker}")
        perfect_notes = (folder / "fake-perfect.check.txt").read_text().strip()
        ok = perfect_notes == ""
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} fake-perfect check file is empty")
        raw = json.loads((folder / "fake-mixed.parsed.json").read_text())
        repaired = json.loads((folder / "fake-mixed.repaired.json").read_text())
        first = BUG_CASES[0]["name"]
        ok = repaired[first] is not None
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} under-indented answer ({first}): raw {'readable' if raw[first] else 'unreadable'}, "
              f"after repair {'readable' if repaired[first] else 'unreadable'}")
        if failures:
            raise SystemExit(f"{failures} check(s) failed")
        print("self-test passed")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
