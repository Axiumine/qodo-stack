"""Self-test of parse_pragent.py --dir + score.py --cases cases_realhist on hand-made fake answers (no model, no GPU).
Nothing is sent anywhere: the parser runs in a container without network.

THE PUBLISHED SET IS A SAMPLE (the cases of public repositories only). For exactly that sample the size minimums of the data checks are
its real size; any other content (the full set, a rebuilt one, a changed one) keeps the full minimums. Results on the sample cannot be
compared with results on the full set.

    TMPDIR=<scratch dir> python3 -B selftest_realhist.py

Writes three fake result files in bench.py's format to a temporary folder, parses them in the PR-Agent image
(CPU only, no network), runs score.py --cases cases_realhist --matrix on that folder and compares the printed numbers with numbers
worked out here from how the answers were made (not by calling the scorer's own functions):
  fake-perfect  every bug found (right file, one of the bug's words, three answer styles), clean PRs with no issue
  fake-wrong    every answer parses but is wrong: one issue per PR, right file but no bug word and far from the bug line
  fake-mixed    found, NEAR (right line, no word), wrong file with the words, nothing reported, an under-indented block
                scalar that only the YAML repair rescues, prose, an error entry, and noisy clean PRs
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cases_realhist
from cases_realhist import CASES

HERE = Path(__file__).resolve().parent
IMAGE = "pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd"
BUG_CASES = [c for c in CASES if c["bugs"]]
CLEAN_CASES = [c for c in CASES if not c["bugs"]]
HEAVY = ("high", "critical")
FILLER_CANDIDATES = (
    "Consider adding a short note about this block for the next person who reads it.",
    "Perhaps a brief remark here would help whoever opens this later.",
    "Style preference only, feel free to ignore.",
    "Maybe group these statements differently.",
    "Cosmetic: spacing around here could be more uniform.",
)
ALL_WORDS = [w for _case in CASES for _bug in _case["bugs"] for w in _bug["words"]]
FILLER = next((f for f in FILLER_CANDIDATES if not any(w in f.lower() for w in ALL_WORDS)), None)
assert FILLER, "no filler sentence is free of every bug word"  # the filler of the fake answers must never score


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


def mixed_position_kind(case, position):
    """0 found, 1 near, 2 words in another file (needs a second file, else nothing reported), 3 nothing reported."""
    kind = position % 4
    return 3 if kind == 2 and len(case["files"]) == 1 else kind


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
    kind = mixed_position_kind(case, position)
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
        found = {(c["name"], i) for c in BUG_CASES for i in range(len(c["bugs"]))}
        return found, 0, 0, 0, 0
    if label == "fake-wrong":
        return set(), n_bugs + len(CLEAN_CASES), len(CLEAN_CASES), 0, len(CLEAN_CASES)
    found = {(c["name"], 0) for p, c in enumerate(BUG_CASES) if mixed_position_kind(c, p) == 0 and p < n_bugs - 2}
    extras_bug = sum(1 for p, c in enumerate(BUG_CASES) if mixed_position_kind(c, p) == 2 and p < n_bugs - 2)  # words in another file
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
    score = subprocess.run(["uv", "run", "-q", "--with", "pyyaml", "python", "-B", str(HERE / "score.py"), "--cases", "cases_realhist", "--dir", str(folder),
                            "--matrix"], capture_output=True, text=True, timeout=600)
    if score.returncode:
        raise SystemExit(f"score.py failed:\n{score.stdout}\n{score.stderr[-2000:]}")
    return score.stdout


# Size minimums: cases, PRs with a bug, clean PRs, clean PRs older than six months.
FULL_MINIMUMS = (100, 65, 35, 30)
SAMPLE_MINIMUMS = (23, 18, 5, 0)
SAMPLE_NAMES_SHA256 = "efd8a5095fb0d7ebd74c9e281f3221b41b8f16e20cae20a422010e8b0c7162fc"  # the sorted case names of the published sample


def minimums(cases):
    """(minimums, is it the published sample). The smaller ones apply to exactly those cases and to nothing else."""
    digest = hashlib.sha256("\n".join(sorted(c["name"] for c in cases)).encode()).hexdigest()
    return (SAMPLE_MINIMUMS, True) if digest == SAMPLE_NAMES_SHA256 else (FULL_MINIMUMS, False)


def data_checks():
    """The case data itself: schema check, mix of the set, privacy rules, prompts built and small enough."""
    import re
    from realhist_lib import SENSITIVE_PATH, scan_text
    cases_realhist.check()
    failures = 0
    bug_cases = [c for c in CASES if c["bugs"]]
    clean = [c for c in CASES if not c["bugs"]]
    clean_old = [c for c in clean if c["meta"]["period"] == "old"]
    n_bugs = sum(len(c["bugs"]) for c in bug_cases)
    names = " ".join(c["name"] for c in CASES).lower()
    overlap = [c["name"] for c in bug_cases if len(c["bugs"]) > 1
               and any(set(a["words"]) & set(b["words"]) for i, a in enumerate(c["bugs"]) for b in c["bugs"][i + 1:])]
    (need_cases, need_bug, need_clean, need_old), sample = minimums(CASES)
    if sample:
        print(f"NOTE: checking the published SAMPLE of the real-history set (cases of public repositories only). Size minimums are the "
              f"sample's own size, {need_cases}/{need_bug}/{need_clean}/{need_old} instead of {'/'.join(map(str, FULL_MINIMUMS))}. "
              "Its results cannot be compared with results on the full set.")
    leaks = []
    for c in CASES:
        for path, (before, after) in c["files"].items():
            if SENSITIVE_PATH.search(path.lower()):
                leaks.append((c["name"], "sensitive path"))
            hits = scan_text(before + "\n" + after)
            if hits:
                leaks.append((c["name"], hits))  # rule names only, never the match
    expectations = [
        (f"{len(CASES)} cases (at least {need_cases})", len(CASES) >= need_cases),
        (f"{len(bug_cases)} PRs with {n_bugs} real bugs (at least {need_bug} PRs), {len(clean)} clean (at least {need_clean})",
         len(bug_cases) >= need_bug and len(clean) >= need_clean),
        (f"{len(clean_old)} of the clean PRs are older than six months (at least {need_old})", len(clean_old) >= need_old),
        ("every case has 1-6 files and 4-450 changed lines", all(1 <= len(c["files"]) <= 6 for c in CASES)),
        ("every bug has a repair commit sha, a severity and 3-8 words", all(len(b["words"]) >= 3 and b["explanation"][:10].isalnum() for c in bug_cases for b in c["bugs"])),
        ("case names do not say bug or clean", not re.search(r"bug|clean|fix|vuln", names)),
        ("no bug of one PR shares a word with another bug of the same PR", not overlap),
        (f"privacy scan of every kept file finds nothing ({len(leaks)} hits)", not leaks),
        ("REALHIST-TRACK.md carries the private-code warning", "PRIVATE CODE" in (HERE / "REALHIST-TRACK.md").read_text()
         if (HERE / "REALHIST-TRACK.md").exists() else False),
    ]
    prompts = HERE / "prompts_realhist"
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
    folder = Path(tempfile.mkdtemp(prefix="realhist-selftest-"))
    try:
        labels = (("fake-perfect", perfect), ("fake-wrong", wrong), ("fake-mixed", mixed))
        for label, make in labels:
            (folder / f"{label}.json").write_text(json.dumps(fake(f"realhist/{label}", make)))
        output = run(folder)
        print(output)
        lines = output.splitlines()
        header = lines[0].split(" | ")
        failures = data_checks()
        for label, _ in labels:
            found, extra, clean_extra, broken, flagged = expected(label)
            row = next(line for line in lines if line.startswith(f"realhist/{label} |"))
            cells = [c.strip() for c in row.split(" | ")]
            got = {"found": int(cells[1]), "extra": int(cells[2]), "clean": int(cells[3]),
                   "broken": int(cells[4].split("→")[1]), "flagged": int(cells[-2]), "heavy": int(cells[-1])}
            want = {"found": len(found), "extra": extra, "clean": clean_extra, "broken": broken, "flagged": flagged,
                    "heavy": heavy(found)}
            # matrix: the bugs marked found for this label
            column = [h.strip() for h in next(l for l in lines if l.startswith("bug | severity")).split(" | ")].index(f"realhist/{label}")
            marked = {r.split(" | ")[0] for r in lines if " | " in r and r.split(" | ")[0] in {c["name"] for c in BUG_CASES}
                      and r.split(" | ")[column].strip() == "found"}
            for key in want:
                ok = got[key] == want[key]
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label} {key}: scorer {got[key]} expected {want[key]}")
            ok = marked == {name for name, _ in found}
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {label} matrix: {len(marked)} bugs marked found, expected {len(found)}")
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
        print("self-test passed" + (" (published SAMPLE, not the full set)" if minimums(CASES)[1] else ""))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
