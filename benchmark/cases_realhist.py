"""REAL-HISTORY review test set: merged pull requests of real repositories, labelled by what happened to them afterwards, see
REALHIST-TRACK.md.

This published set holds the cases of public repositories of the organisation Axiumine only (23 of the 116 cases of the original
set; the others come from private repositories and are not published). Licences per repository: ATTRIBUTION.md.

Same structure as cases_hard.py: {"name", "files": {path: (before, after)}, "bugs": [...]} plus a "meta" dict.
The data is in cases_realhist_data.json, written by build_realhist.py from clones in BENCH_HISTORY_CLONES and the curated table
realhist_curated.json.

  bug case    a merged pull request (or a direct commit / local branch merge) that introduced a defect which a LATER repair
              unit fixed. before = the files before the change, after = the files as merged (trimmed to at most 6 reviewable
              files of the real diff). bug.at = a line the repair later changed (unique, new in the PR); bug.words = the
              vocabulary of the defect; severity = impact; explanation = repair commit sha (10 characters) + one line.
              Every bug was confirmed by an independent reviewer agent that saw the introducing diff and the repair diff.
  clean case  a merged change whose changed lines no later repair unit touched and that was never reverted; most are older
              than six months (meta period "old"). "Clean" means "no known fix", not "proven bug-free".
meta also has: role, repo, language, category, period, intro_commit, intro_date, kind (merge | commit), files_kept, files_in_pr,
changed_lines; bug cases: fix_commits, fix_date, gap_days; clean cases: age_days, survival.
"""

import difflib
import json
import re
from pathlib import Path

CASES = []
MAX_PROMPT_CHARS = 25000  # make_prompts.py refuses a longer prompt
SEVERITIES = ("low", "medium", "high", "critical")
GENERIC = {
    "key", "keys", "check", "checks", "bug", "error", "errors", "issue", "wrong", "missing", "should", "value",
    "values", "null", "undefined", "return", "file", "code", "data", "user", "users", "query", "string", "number",
    "fix", "incorrect", "always", "never", "type", "function", "variable", "fail", "validation", "validate",
    "input", "security", "vulnerability", "request", "response", "result", "async", "await", "promise",
    "list", "item", "items", "name", "test", "tests", "none", "true", "false", "this", "that", "with", "from",
}
DATA = Path(__file__).resolve().parent / "cases_realhist_data.json"

if DATA.exists():
    for _case in json.loads(DATA.read_text(encoding="utf-8")):
        _case["files"] = {path: tuple(pair) for path, pair in _case["files"].items()}
        CASES.append(_case)


def changed_lines(case_):
    total = 0
    for before, after in case_["files"].values():
        for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0):
            if line[:1] in "+-" and line[:3] not in ("+++", "---"):
                total += 1
    return total


def check():
    assert CASES, "cases_realhist_data.json is missing or empty (python3 -B build_realhist.py build)"
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    for c in CASES:
        name = c["name"]
        assert 1 <= len(c["files"]) <= 6, (name, "files", len(c["files"]))
        size = changed_lines(c)
        assert (4 if c["bugs"] else 20) <= size <= 450, (name, "changed lines", size)
        for path, pair in c["files"].items():
            assert isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(t, str) for t in pair), (name, path)
            assert pair[0] != pair[1], (name, path, "file unchanged")
        meta = c["meta"]
        assert meta["role"] == ("bug" if c["bugs"] else "clean"), (name, "role")
        assert meta["period"] in ("recent", "old"), name
        assert (meta["period"] == "old") == (meta["intro_date"] < "2026-06-05"), (name, "period")
        for b in c["bugs"]:
            assert b["file"] in c["files"], (name, b["file"])
            before, after = c["files"][b["file"]]
            hits = [line for line in after.splitlines() if b["at"] in line]
            assert len(hits) == 1, (name, b["at"][:40], "must be in exactly one line of the new file", len(hits))
            assert hits[0] not in before.splitlines(), (name, b["at"][:40], "bug line must be new in the PR")
            assert b["severity"] in SEVERITIES, (name, b["severity"])
            assert b["explanation"].strip() and "\n" not in b["explanation"], (name, "explanation")
            assert re.match(r"[0-9a-f]{10}: ", b["explanation"]), (name, "explanation starts with the repair sha")
            assert b["what"].strip() and "\n" not in b["what"], (name, "what")
            assert 3 <= len(b["words"]) <= 8, (name, "use 3-8 words", b["words"])
            for word in b["words"]:
                assert len(word) >= 4 and word.lower() == word, (name, "word too short or not lower case", word)
                assert word not in GENERIC, (name, "generic word", word)
        if not c["bugs"]:
            assert meta["role"] == "clean" and "age_days" in meta, name


def stats():
    bugs = sum(len(c["bugs"]) for c in CASES)
    clean = sum(not c["bugs"] for c in CASES)
    sizes = sorted(changed_lines(c) for c in CASES)
    return (f"{len(CASES)} cases, {bugs} bugs in {len(CASES) - clean} PRs, {clean} clean; changed lines "
            f"min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
            f"files per PR {min(len(c['files']) for c in CASES)}-{max(len(c['files']) for c in CASES)}")


def report():
    """Counts by repository, language, year, category, period and severity (for REALHIST-TRACK.md)."""
    import collections
    import statistics
    lines = []
    for role, label in (("bug", "bug cases"), ("clean", "clean cases")):
        group = [c for c in CASES if c["meta"]["role"] == role]
        lines.append(f"{label}: {len(group)}")
        for key in ("repo", "language", "category", "period"):
            counts = collections.Counter(c["meta"][key] for c in group)
            lines.append(f"  by {key}: " + ", ".join(f"{k} {v}" for k, v in counts.most_common()))
        years = collections.Counter(c["meta"]["intro_date"][:4] for c in group)
        lines.append("  by year: " + ", ".join(f"{k} {v}" for k, v in sorted(years.items())))
        sizes = sorted(changed_lines(c) for c in group)
        lines.append(f"  changed lines: min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
                     f"files per PR median {statistics.median(len(c['files']) for c in group)}")
    bugs = [b for c in CASES for b in c["bugs"]]
    lines.append(f"bugs: {len(bugs)}; severity " + ", ".join(f"{k} {v}" for k, v in
                 collections.Counter(b["severity"] for b in bugs).most_common()))
    old_clean = sum(1 for c in CASES if not c["bugs"] and c["meta"]["period"] == "old")
    lines.append(f"clean older than six months: {old_clean}; survival of their lines at the branch tip: median "
                 f"{statistics.median(c['meta']['survival'] for c in CASES if not c['bugs']):.2f}")
    gaps = sorted(c["meta"]["gap_days"] for c in CASES if c["bugs"])
    lines.append(f"days from the bug PR to its first repair: min {gaps[0]}, median {gaps[len(gaps) // 2]}, max {gaps[-1]}")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    check()
    print(stats())
    if "--report" in sys.argv:
        print(report())
        raise SystemExit
    for c in CASES:
        m = c["meta"]
        print(f"  {c['name']}: {m['language']}, {m['intro_date']} ({m['period']}), {len(c['files'])} files, "
              f"{changed_lines(c)} changed lines, {len(c['bugs'])} bugs")
