"""REAL NON-SECURITY bug review test set: pull requests built from real bug fixes (see BUGFIX-TRACK.md).

Same structure and scoring as the CVE sets (cases_cve.py, cases_cve2.py: their results stay valid and are not touched), but the
planted defects are ordinary bugs: logic errors, off-by-one, null handling, async/race, wrong conditions, resource leaks, API
misuse. The data is in cases_bugfix_data.json, written by build_bugfix_cases.py from fix commits found through the GitHub API
(recent commits of popular JS/TS/Python/PHP repositories) and from two public bug datasets (BugsPHP, TSBugs; both MIT).

  revert-<repo>-...  PR that REVERTS a bug fix (before = fixed, after = buggy); one bug per PR.
  clean-<repo>-...   nothing to find, any issue is a false alarm: a real fix run forward (before = buggy, after = fixed) or an
                     ordinary refactoring commit run forward.
Every PR also carries 1-3 files of one ordinary earlier commit of the same repository (meta["distractor"]) as noise.
"""

import json
import re
from pathlib import Path

import cases_cve
import cases_cve2
from cases_cve import GENERIC, SEVERITIES, SHORT_OK, changed_lines, near_change

CASES = []
MAX_PROMPT_CHARS = 25000  # make_prompts.py refuses a longer prompt
DATA = Path(__file__).resolve().parent / "cases_bugfix_data.json"
CATEGORIES = ("logic-error", "off-by-one", "null-handling", "async-race", "wrong-condition", "resource-leak", "api-misuse",
              "state-mutation", "edge-case")
SOURCES = ("repo", "bugsphp", "tsbugs")
NOT_SECURITY = re.compile(r"CVE-\d|GHSA-|vulnerab|security|exploit|\bxss\b|injection|sanitiz", re.I)

for _case in json.loads(DATA.read_text(encoding="utf-8")):
    _case["files"] = {path: tuple(pair) for path, pair in _case["files"].items()}
    CASES.append(_case)


def check():
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    cve_commits = {c["meta"]["fix_commit"] for module in (cases_cve, cases_cve2) for c in module.CASES}
    assert len({c["meta"]["commit"] for c in CASES}) == len(CASES), "commit used twice"
    assert not cve_commits & {c["meta"]["commit"] for c in CASES}, "commit already used in a CVE set"
    for c in CASES:
        name = c["name"]
        assert 1 <= len(c["files"]) <= 6, (name, "files", len(c["files"]))
        size = changed_lines(c)
        assert 4 <= size <= 400, (name, "changed lines", size)
        for path, pair in c["files"].items():
            assert isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(t, str) for t in pair), (name, path)
            assert pair[0] != pair[1], (name, path, "file unchanged")
            assert not re.search(r"GHSA-|CVE-\d{4}-\d", pair[0] + pair[1]), (name, path, "advisory id in the code")
        meta = c["meta"]
        assert meta["role"] == ("bug" if c["bugs"] else "clean"), (name, "role")
        assert name.startswith("revert-" if c["bugs"] else "clean-"), name
        assert meta["period"] in ("recent", "old"), name
        assert (meta["period"] == "recent") == (meta["commit_date"] >= "2025-01-01"), (name, "period")
        assert meta["source"] in SOURCES, (name, meta["source"])
        assert (meta["dataset_category"] is not None) == (meta["source"] == "tsbugs"), (name, "only TSBugs has a fault category")
        assert (meta["source"] == "repo") == (meta["dataset_licence"] is None), (name, "dataset cases carry the dataset licence")
        assert meta["licence"] and meta["licence"] not in ("none", "unknown", "NOASSERTION", "NOASSERTION "), (name, "licence", meta["licence"])
        assert meta["category"] in CATEGORIES + ("refactor",), (name, meta["category"])
        assert (meta["category"] == "refactor") == (meta["kind"] == "refactor"), (name, "refactor kind")
        assert meta["kind"] in ("fix", "refactor") and (c["bugs"] == [] or meta["kind"] == "fix"), (name, "kind")
        assert meta["language"] in ("JavaScript", "TypeScript", "Python", "PHP"), (name, meta["language"])
        assert not NOT_SECURITY.search(meta["headline"]), (name, "security wording in the commit headline")
        assert 1 <= len(meta["distractor"]["files"]) <= 3, (name, "noise files")
        for b in c["bugs"]:
            assert b["file"] in c["files"], (name, b["file"])
            before, after = c["files"][b["file"]]
            hits = [i for i, line in enumerate(after.splitlines(), 1) if b["at"] in line]
            assert len(hits) == 1, (name, b["at"], "must be in exactly one line of the new file", len(hits))
            assert near_change(before, after, hits[0]), (name, b["at"], "bug line must be in or next to a changed hunk")
            assert b["severity"] in SEVERITIES, (name, b["severity"])
            assert b["category"] == meta["category"] and b["severity"] == meta["severity"], (name, "bug and meta disagree")
            assert b["explanation"].strip() and "\n" not in b["explanation"], (name, "explanation")
            assert b["explanation"].startswith(meta["repo"]), (name, "explanation starts with the repository")
            assert 3 <= len(b["words"]) <= 8, (name, "use 3-8 words", b["words"])
            for word in b["words"]:
                assert (len(word) >= 4 or word in SHORT_OK) and word.lower() == word, (name, "word too short or not lower case", word)
                assert word not in GENERIC, (name, "generic word", word)
                assert not NOT_SECURITY.search(word), (name, "security word", word)


def stats():
    bugs = sum(len(c["bugs"]) for c in CASES)
    clean = sum(not c["bugs"] for c in CASES)
    sizes = sorted(changed_lines(c) for c in CASES)
    return (f"{len(CASES)} cases, {bugs} real bugs in {len(CASES) - clean} PRs, {clean} clean; changed lines "
            f"min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
            f"files per PR {min(len(c['files']) for c in CASES)}-{max(len(c['files']) for c in CASES)}")


if __name__ == "__main__":
    check()
    print(stats())
    for c in CASES:
        m = c["meta"]
        print(f"  {c['name']}: {m['language']}, {m['commit_date']} ({m['period']}), {m['source']}, {m['category']}, {m['severity']}, "
              f"{len(c['files'])} files, {changed_lines(c)} changed lines, {len(c['bugs'])} bugs")
