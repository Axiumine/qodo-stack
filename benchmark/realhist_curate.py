"""Curated table of the real-history set: which (repair, introducing change) pairs the independent reviewers confirmed,
and which pull requests are the clean ones.

    python3 -B realhist_curate.py        # reads _work/reviews/*.json and _work/clean_cands.json, writes realhist_curated.json

Built from private repositories, realhist_curated.json holds sentences about private code: do not publish it then.
"""

import collections
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import build_realhist as B
from realhist_lib import WORK, file_class
from realhist_units import blame_range

HERE = Path(__file__).resolve().parent
GENERIC = {
    "key", "keys", "check", "checks", "bug", "error", "errors", "issue", "wrong", "missing", "should", "value",
    "values", "null", "undefined", "return", "file", "code", "data", "user", "users", "query", "string", "number",
    "fix", "incorrect", "always", "never", "type", "function", "variable", "fail", "validation", "validate",
    "input", "security", "vulnerability", "request", "response", "result", "async", "await", "promise",
    "list", "item", "items", "name", "test", "tests", "none", "true", "false", "this", "that", "with", "from",
}
CLEAN_OLD_BEFORE = "2026-06-05"
CATEGORY_RANK = {"feat": 0, "refactor": 0, "other": 1, "perf": 1, "build": 2, "chore": 2, "ci": 3, "test": 3, "style": 3, "docs": 4}


def words_of(entry):
    result = []
    for word in entry.get("words") or []:
        word = word.strip().lower()
        if re.fullmatch(r"[a-z][a-z0-9_]{3,}", word) and word not in GENERIC and word not in result:
            result.append(word)
    return result[:8]


def survival(repo, unit, kept, unit_of):
    """Share of the lines this change added to the kept files that still stand, unchanged, at the tip of the branch."""
    added = sum(f["added"] or 0 for f in unit["files"] if f["path"] in kept)
    if not added:
        return 0.0
    mine = 0
    for path in kept:
        total = len(kept[path][1].splitlines())
        tip = B.text_at(repo, "HEAD", path)[1]
        if not tip:
            continue
        rows = blame_range(repo, "HEAD", path, 1, max(len(tip.splitlines()), 1))
        mine += sum(1 for sha, _line, _text in rows if unit_of.get(sha) == unit["sha"])
    return round(min(1.0, mine / added), 2)


def second_pass():
    """{(intro, fix): verdict} of the second reviewers, who saw each case's own diff (verify*.json)."""
    covered = {}
    for path in sorted((WORK / "reviews").glob("verify*.json")):
        for v in json.loads(path.read_text()).values():
            for fix in v["fixes"]:
                covered[(v["intro"], fix)] = v["verdict"]
    return covered


def curate_bugs():
    covered = second_pass()
    verdicts = {}
    for path in sorted((WORK / "reviews").glob("wave*.json")):
        verdicts.update({f"{path.stem}:{k}": v for k, v in json.loads(path.read_text()).items()})
    out = []
    for key, v in verdicts.items():
        if v["verdict"] != "confirmed" or v["visible_in_diff"] not in ("yes", "partly"):
            continue
        words = words_of(v)
        if len(words) < 3:
            continue
        out.append({"packet": key, "repo": v["repo"], "fix": v["fix"], "intro": v["intro"], "file": v["file"], "at": v["at"],
                    "severity": v["severity"], "words": words, "what": v["reason"], "explanation": v["explanation"],
                    "visible": v["visible_in_diff"], "second": covered.get((v["intro"], v["fix"]), "pending")})
    return out


def clean_pool():
    """Every clean candidate that passes the size, file, privacy and survival rules, with its survival at the branch tip."""
    cands = json.loads((WORK / "clean_cands.json").read_text())
    units, unit_of = {}, {}
    pool = []
    for c in cands:
        repo = c["repo"]
        if repo not in units:
            units[repo] = B.load_units(repo)
            unit_of[repo] = json.loads((WORK / "units" / f"{repo}.json").read_text())["unit_of"]
        U = units[repo][c["intro"]]
        files = B.unit_files(repo, U)
        if not files:
            continue
        sources = {p: B.changed_in(*pair) for p, pair in files.items() if file_class(p) == "source"}
        total = sum(B.changed_in(*pair) for pair in files.values())
        if not sources or max(sources.values()) < 8 or not (30 <= total <= 700):
            continue
        kept = B.pick_files(files, [])
        if not kept:
            continue
        lines = sum(B.changed_in(*pair) for pair in kept.values())
        if lines < 25 or lines < 0.5 * total or not any(file_class(p) == "source" for p in kept):
            continue
        if B.privacy_hits(repo, U, kept):
            continue
        pool.append({"repo": repo, "intro": c["intro"], "date": c["date"], "title": c["title"], "changed": lines, "total": total,
                     "category": B.category(c["title"]), "files": len(kept), "all_files": c["all_files"],
                     "survival": survival(repo, U, kept, unit_of[repo])})
    return pool


WIP_TITLE = re.compile(r"\b(wip|work again|this work|non testato|update files|code update|merged changes from)\b", re.I)


def curate_clean(want=52):
    pool = json.loads((WORK / "clean_pool.json").read_text()) if (WORK / "clean_pool.json").exists() else clean_pool()
    print(len(pool), "clean pool after size, privacy and survival; old:", sum(c["date"] < CLEAN_OLD_BEFORE for c in pool))
    rng = hashlib.sha256(b"realhist-clean-order").digest()
    good = [c for c in pool if c["survival"] >= 0.4 and not WIP_TITLE.search(c["title"])]
    caps = collections.defaultdict(lambda: 8)
    caps.update({k: int(v) for k, v in (x.split("=", 1) for x in os.environ.get("BENCH_HISTORY_CAPS", "").split(",") if "=" in x)})
    old = sorted((c for c in good if c["date"] < CLEAN_OLD_BEFORE),
                 key=lambda c: (CATEGORY_RANK.get(c["category"], 1), hashlib.sha256(rng + c["intro"].encode()).hexdigest()))
    # the younger ones are picked from the larger changes, so that the sizes of the clean and bug cases match
    recent = sorted((c for c in good if c["date"] >= CLEAN_OLD_BEFORE and c["date"] < "2026-10-15" and c["changed"] >= 150),
                    key=lambda c: (CATEGORY_RANK.get(c["category"], 1), hashlib.sha256(rng + c["intro"].encode()).hexdigest()))
    final, per = [], collections.Counter()
    for group in (old, recent):
        for c in group:
            if per[c["repo"]] >= caps[c["repo"]] or len(final) >= want:
                continue
            final.append(c)
            per[c["repo"]] += 1
    print(len(final), "clean kept; old", sum(c["date"] < CLEAN_OLD_BEFORE for c in final), dict(per))
    return final


def main():
    bugs = curate_bugs()
    clean = curate_clean()
    old = json.loads((HERE / "realhist_curated.json").read_text()) if (HERE / "realhist_curated.json").exists() else {}
    table = {"built": "2026-12-05", "clean_old_before": CLEAN_OLD_BEFORE, "trim": old.get("trim", {}), "bugs": bugs, "clean": clean}
    (HERE / "realhist_curated.json").write_text(json.dumps(table, indent=1))
    print(len(bugs), "confirmed bug pairs;", len(clean), "clean pull requests")


if __name__ == "__main__":
    sys.exit(main())
