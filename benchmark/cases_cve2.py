"""REAL-CVE review test set, second batch: pull requests built from real security fixes (see CVE-TRACK.md, section CVE2).

Same structure and rules as cases_cve.py (it holds the first 36 cases and its results stay valid): the data is in
cases_cve2_data.json, written by build_cve2_cases.py from the GitHub Advisory Database and the fix commits.
No CVE of cases_cve.py is used here; check() asserts that. Together the two modules have about 100 bug PRs + 25 clean PRs.

  revert-<cve>-...  PR that REVERTS the fix (before = fixed, after = vulnerable); one bug per PR.
  clean-<cve>-...   the fix run forward (before = vulnerable, after = fixed): nothing to find, any issue is a false alarm.
Every PR also carries 1-3 files of one ordinary earlier commit of the same repository (meta["distractor"]) as noise.
"""

import json
import re
from pathlib import Path

import cases_cve
from cases_cve import GENERIC, SEVERITIES, SHORT_OK, changed_lines, near_change

CASES = []
DATA = Path(__file__).resolve().parent / "cases_cve2_data.json"

for _case in json.loads(DATA.read_text(encoding="utf-8")):
    _case["files"] = {path: tuple(pair) for path, pair in _case["files"].items()}
    CASES.append(_case)


def check():
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    first = {c["meta"]["ghsa"] for c in cases_cve.CASES} | {c["meta"]["cve"] for c in cases_cve.CASES}
    assert not first & {c["meta"]["ghsa"] for c in CASES}, "GHSA already used in cases_cve"
    assert not first & {c["meta"]["cve"] for c in CASES}, "CVE already used in cases_cve"
    assert len({c["meta"]["ghsa"] for c in CASES}) == len(CASES), "GHSA used twice"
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
        assert meta["period"] in ("recent", "old"), name
        assert (meta["period"] == "recent") == (meta["published"] >= "2025-01-01"), (name, "period")
        for b in c["bugs"]:
            assert b["file"] in c["files"], (name, b["file"])
            before, after = c["files"][b["file"]]
            hits = [i for i, line in enumerate(after.splitlines(), 1) if b["at"] in line]
            assert len(hits) == 1, (name, b["at"], "must be in exactly one line of the new file", len(hits))
            assert near_change(before, after, hits[0]), (name, b["at"], "bug line must be in or next to a changed hunk")
            assert b["severity"] in SEVERITIES, (name, b["severity"])
            assert b["explanation"].strip() and "\n" not in b["explanation"], (name, "explanation")
            assert b["explanation"].startswith(meta["cve"]), (name, "explanation starts with the CVE id")
            assert 3 <= len(b["words"]) <= 8, (name, "use 3-8 words", b["words"])
            for word in b["words"]:
                assert (len(word) >= 4 or word in SHORT_OK) and word.lower() == word, (name, "word too short or not lower case", word)
                assert word not in GENERIC, (name, "generic word", word)


def stats():
    bugs = sum(len(c["bugs"]) for c in CASES)
    clean = sum(not c["bugs"] for c in CASES)
    sizes = sorted(changed_lines(c) for c in CASES)
    return (f"{len(CASES)} cases, {bugs} real vulnerabilities in {len(CASES) - clean} PRs, {clean} clean; changed lines "
            f"min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
            f"files per PR {min(len(c['files']) for c in CASES)}-{max(len(c['files']) for c in CASES)}")


if __name__ == "__main__":
    check()
    print(stats())
    for c in CASES:
        m = c["meta"]
        print(f"  {c['name']}: {m['language']}, {m['published']} ({m['period']}), {m['severity']}, "
              f"{','.join(m['cwe'])}, {len(c['files'])} files, {changed_lines(c)} changed lines, {len(c['bugs'])} bugs")
