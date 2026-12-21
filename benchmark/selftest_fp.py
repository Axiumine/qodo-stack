"""Self-test of parse_pragent.py --dir + score_fp.py on hand-made fake answers (no model, no GPU).

    TMPDIR=<scratch dir> python3 -B selftest_fp.py

Writes three fake result files in bench.py's format to a temporary folder, parses them in the PR-Agent image (CPU only,
no network), runs score_fp.py --matrix --json on that folder and compares the printed numbers with numbers worked out
here from how the answers were made (not by calling the scorer's own functions):
  fake-perfect  every planted bug found, nothing else reported
  fake-alarm    every bug found and an issue on every decoy (by words only, by line only, or both), none other
  fake-mixed    noise patterns: clean PRs with no issue, with a decoy hit, with an unrelated issue, with both; mixed PRs
                with the bug found, only a near miss, the bug words in another file, or nothing; an under-indented
                answer that only the YAML repair rescues, prose, and an error entry
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from cases_fp import CASES

HERE = Path(__file__).resolve().parent
IMAGE = "pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd"
CLEAN = [c for c in CASES if not c["bugs"]]
MIXED = [c for c in CASES if c["bugs"]]
FILLER = "Consider adding a short note about this block for the next person who reads it."
FAR = 10000


def line_of(case, file, at):
    return next(i for i, line in enumerate(case["files"][file][1].splitlines(), 1) if at in line)


def all_words(case):
    return [w for b in case["bugs"] for w in b["words"]] + [w for d in case["decoys"] for w in d["words"]]


def issue_yaml(path, header, content, start, end):
    return (f"    - relevant_file: |\n        {path}\n      issue_header: |\n        {header}\n"
            f"      issue_content: |\n        {content}\n      start_line: {start}\n      end_line: {end}\n")


def review(issues):
    body = "".join(issues) if issues else "    []\n"
    return ("```yaml\nreview:\n  estimated_effort_to_review_[1-5]: |\n    3\n  relevant_tests: |\n    No\n"
            f"  key_issues_to_review:\n{body}  security_concerns: |\n    No\n```")


def answer(content, seconds):
    return {"seconds": seconds, "content": content, "finish": "stop", "completion_tokens": 50}


def filler_for(case, header="Nit"):
    assert not any(w in FILLER.lower() or w in header.lower() for w in all_words(case)), ("filler hits a word", case["name"])
    return header, FILLER


def bug_issue(case, bug, style=0):
    word = bug["words"][style % len(bug["words"])]
    line = line_of(case, bug["file"], bug["at"])
    return issue_yaml(bug["file"], "Problem in this change", f"The code is wrong because of {word} here.", line, line + 1)


def decoy_issue(case, index, style):
    """style 0: words only, far from the line; 1: line only; 2: both. Falls back to 'both' when the words are shared."""
    decoy = case["decoys"][index]
    others = [w for j, d in enumerate(case["decoys"]) if j != index and d["file"] == decoy["file"] for w in d["words"]]
    line = line_of(case, decoy["file"], decoy["at"])
    if style == 0 and any(decoy["words"][0] in w or w in decoy["words"][0] for w in others):
        style = 2
    header, filler = filler_for(case, "Nit")
    if style == 0:
        return issue_yaml(decoy["file"], "Possible problem", f"Looks like {decoy['words'][0]} to me.", FAR, FAR)
    if style == 1:
        return issue_yaml(decoy["file"], header, filler, line, line)
    return issue_yaml(decoy["file"], "Possible problem", f"Looks like {decoy['words'][0]} to me.", line, line)


def other_issue(case):
    """An issue in the first decoy's file, far from every line and without any word of the case."""
    header, filler = filler_for(case, "Style")
    return issue_yaml(case["decoys"][0]["file"], header, filler, FAR, FAR)


def perfect(index, case):
    return answer(review([bug_issue(case, b, index) for b in case["bugs"]]), 10 + index)


def alarm(index, case):
    issues = [bug_issue(case, b, index) for b in case["bugs"]]
    issues += [decoy_issue(case, i, (index + i) % 3) for i in range(len(case["decoys"]))]
    return answer(review(issues), 10 + index)


def mixed(index, case):
    if not case["bugs"]:
        c = CLEAN.index(case)
        if c == 5:
            return {"error": "URLError: connection refused"}  # bench.py stores errors without a content field
        if c == 6:
            return answer("I could not find anything wrong with this pull request.", 10 + index)
        if c % 4 == 0:
            return answer(review([]), 10 + index)
        if c % 4 == 1:
            if c == 1:  # the same decoy hit, written with an under-indented block scalar: only the YAML repair rescues it
                d = case["decoys"][0]
                line = line_of(case, d["file"], d["at"])
                text = (f"```yaml\nreview:\n  key_issues_to_review:\n    - relevant_file: |\n      {d['file']}\n"
                        f"      issue_header: |\n        Nit\n      issue_content: |\n        {FILLER}\n"
                        f"      start_line: {line}\n      end_line: {line}\n  security_concerns: |\n    No\n```")
                filler_for(case)
                return answer(text, 10 + index)
            return answer(review([decoy_issue(case, 0, 1)]), 10 + index)
        if c % 4 == 2:
            return answer(review([other_issue(case)]), 10 + index)
        return answer(review([decoy_issue(case, 0, 1), other_issue(case)]), 10 + index)
    b = case["bugs"][0]
    m = MIXED.index(case)
    line = line_of(case, b["file"], b["at"])
    if m % 4 == 0:
        return answer(review([bug_issue(case, b), decoy_issue(case, 0, 1)]), 10 + index)
    if m % 4 == 1:  # right file and line, none of the words: a near miss, neither found nor extra
        header, filler = filler_for(case)
        return answer(review([issue_yaml(b["file"], header, filler, line - 1, line + 1)]), 10 + index)
    if m % 4 == 2:  # the bug words, in another file of the PR, far from any decoy: an extra issue, bug missed
        other = next(f for f in case["files"] if f != b["file"])
        word = next(w for w in b["words"] if not any(w in dw or dw in w for d in case["decoys"] for dw in d["words"]))
        return answer(review([issue_yaml(other, "Problem", f"wrong because of {word}", FAR, FAR)]), 10 + index)
    return answer(review([]), 10 + index)


def fake(label, make):
    cases = {c["name"]: make(i, c) for i, c in enumerate(CASES)}
    return {"label": label, "model": "fake", "extra": {}, "cases": cases, "median_review_seconds": 20.0}


def expected(label):
    """found, decoys flagged, decoys flagged on clean, clean PRs with an issue, issues on clean PRs, other on mixed, broken"""
    n_dec_clean = sum(len(c["decoys"]) for c in CLEAN)
    n_dec_all = sum(len(c["decoys"]) for c in CASES)
    if label == "fake-perfect":
        return len(MIXED), 0, 0, 0, 0, 0, 0
    if label == "fake-alarm":
        return len(MIXED), n_dec_all, n_dec_clean, len(CLEAN), n_dec_clean, 0, 0
    found = sum(1 for m in range(len(MIXED)) if m % 4 == 0)
    decoys = sum(1 for m in range(len(MIXED)) if m % 4 == 0)  # decoy 0 hit next to the found bug
    other_mixed = sum(1 for m in range(len(MIXED)) if m % 4 == 2)
    clean_with_issue = clean_issues = decoys_clean = 0
    for c in range(len(CLEAN)):
        if c in (5, 6):
            continue  # error entry and prose: no issue counted, the answer is unreadable
        if c % 4 == 1:
            clean_with_issue, clean_issues, decoys_clean = clean_with_issue + 1, clean_issues + 1, decoys_clean + 1
        elif c % 4 == 2:
            clean_with_issue, clean_issues = clean_with_issue + 1, clean_issues + 1
        elif c % 4 == 3:
            clean_with_issue, clean_issues, decoys_clean = clean_with_issue + 1, clean_issues + 2, decoys_clean + 1
    return found, decoys + decoys_clean, decoys_clean, clean_with_issue, clean_issues, other_mixed, 2


def run(folder):
    parse = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
                            "-v", f"{HERE}:/bench:ro", "-v", f"{folder}:/results", "-w", "/bench", "--entrypoint", "python",
                            IMAGE, "-B", "parse_pragent.py", "--dir", "/results"],
                           capture_output=True, text=True, timeout=600)
    if parse.returncode:
        raise SystemExit(f"parse_pragent.py failed:\n{parse.stdout}\n{parse.stderr[-2000:]}")
    print(parse.stdout)
    score = subprocess.run(["uv", "run", "-q", "--with", "pyyaml", "python", "-B", str(HERE / "score_fp.py"), "--dir", str(folder),
                            "--matrix", "--json", str(folder / "summary.json")], capture_output=True, text=True, timeout=600)
    if score.returncode:
        raise SystemExit(f"score_fp.py failed:\n{score.stdout}\n{score.stderr[-2000:]}")
    return score.stdout


def main():
    folder = Path(tempfile.mkdtemp(prefix="fp-selftest-"))
    try:
        labels = (("fake-perfect", perfect), ("fake-alarm", alarm), ("fake-mixed", mixed))
        for label, make in labels:
            (folder / f"{label}.json").write_text(json.dumps(fake(f"fp/{label}", make)))
        output = run(folder)
        print(output)
        lines = output.splitlines()
        failures = 0
        for label, _ in labels:
            found, decoys, decoys_clean, clean_with_issue, clean_issues, other_mixed, broken = expected(label)
            row = next(line for line in lines if line.startswith(f"fp/{label} |"))
            cells = [c.strip() for c in row.split(" | ")]
            got = {"found": int(cells[1]), "decoys": int(cells[2]), "decoys on clean": int(cells[3]),
                   "clean PRs with issue": int(cells[4]), "issues per clean PR": float(cells[5]), "other on mixed": int(cells[6]),
                   "answered": int(cells[7]), "broken after repair": int(cells[8].split("→")[1])}
            want = {"found": found, "decoys": decoys, "decoys on clean": decoys_clean, "clean PRs with issue": clean_with_issue,
                    "issues per clean PR": round(clean_issues / len(CLEAN), 2), "other on mixed": other_mixed,
                    "answered": len(CASES) - broken, "broken after repair": broken}
            for key in want:
                ok = got[key] == want[key]
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {label} {key}: scorer {got[key]} expected {want[key]}")
        notes = (folder / "fake-mixed.check.txt").read_text()
        for marker in ("DECOY HIT", "ISSUE ON CLEAN PR", "EXTRA ON MIXED PR", "NEAR bug", "MISSED bug", "UNREADABLE", "correct because"):
            ok = marker in notes
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} fake-mixed check file mentions {marker}")
        ok = (folder / "fake-perfect.check.txt").read_text().strip() == ""
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} fake-perfect check file is empty")
        raw = json.loads((folder / "fake-mixed.parsed.json").read_text())
        repaired = json.loads((folder / "fake-mixed.repaired.json").read_text())
        name = CLEAN[1]["name"]
        ok = repaired[name] is not None
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} under-indented answer ({name}): raw {'readable' if raw[name] else 'unreadable'}, "
              f"after repair {'readable' if repaired[name] else 'unreadable'}")
        matrix_rows = [l for l in lines if l.split(" | ")[0] in {c["name"] for c in CASES}]
        ok = len(matrix_rows) == len(CASES)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} matrix has {len(matrix_rows)} case rows, expected {len(CASES)}")
        summary = json.loads((folder / "summary.json").read_text())
        ok = sorted(summary) == ["fp/fake-alarm", "fp/fake-mixed", "fp/fake-perfect"]
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} json summary has the three labels")
        if failures:
            raise SystemExit(f"{failures} check(s) failed")
        print("self-test passed")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
