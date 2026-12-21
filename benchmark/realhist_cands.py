"""Stage 3 of the real-history track: candidate (fix unit, introducing unit) pairs and clean-PR candidates.

    python3 -B realhist_cands.py        # writes _work/cands.json and _work/clean_cands.json

The outputs hold code of the cloned repositories; they stay in BENCH_HISTORY_CLONES/_work.
"""

import collections
import json
import os
import re
import sys

from realhist_lib import CLONES, WORK, blob, file_class, git, language_of, reviewable, scan_text, SENSITIVE_PATH

def _names(variable):
    return [x.strip() for x in os.environ.get(variable, "").split(",") if x.strip()]


ALLOWED_AUTHORS = set(_names("BENCH_HISTORY_AUTHORS"))  # commit authors whose history counts
REPO_ORDER = _names("BENCH_HISTORY_FIRST_REPOS")        # repositories looked at first (templates): their copies are dropped as duplicates
CODE_CLASSES = ("source",)
NOT_CODE_EXT = (".toml", ".css", ".scss", ".md")
CLEAN_BEFORE = "2026-06-05"  # six months before 2026-12-05


def unit_ok(unit):
    if not ALLOWED_AUTHORS:
        sys.exit("set BENCH_HISTORY_AUTHORS (benchmark/bench.env.example)")
    return not unit["bot"] and set(unit["member_authors"]) <= ALLOWED_AUTHORS and bool(unit["parents"])


def load():
    units, unit_of, szz = {}, {}, {}
    for path in sorted((WORK / "units").glob("*.json")):
        repo = path.stem
        data = json.loads(path.read_text())
        units[repo] = {u["sha"]: u for u in data["units"]}
        unit_of[repo] = data["unit_of"]
        szz[repo] = json.loads((WORK / "szz" / f"{repo}.json").read_text())
    return units, unit_of, szz


def code_files(unit):
    return [f for f in unit["files"] if f["added"] is not None and reviewable(f["path"])]


def changed(unit, classes=("source", "test")):
    return sum(f["added"] + f["deleted"] for f in unit["files"]
               if f["added"] is not None and file_class(f["path"]) in classes)


def sensitive(unit):
    return [f["path"] for f in unit["files"] if SENSITIVE_PATH.search(f["path"].lower())]


def patch_id(repo, unit):
    diff = git(repo, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", unit["parents"][0], unit["sha"])
    out = git(repo, "patch-id", "--stable", stdin=diff)
    return out.split()[0] if out.split() else None


def at_candidates(repo, U, rows):
    """Lines blamed to U that the fix changed and that are unique, new, informative lines of U's final file."""
    result = []
    seen = set()
    for row in rows:
        path, text = row["file"], row["text"].strip()
        if len(text) < 14 or re.fullmatch(r"[\W_]*", text) or text.startswith(("#", "//", "*", "/*")):
            continue
        if (path, text) in seen:
            continue
        seen.add((path, text))
        after = blob(repo, U["sha"], path)
        before = blob(repo, U["parents"][0], path) or ""
        if after is None:
            continue
        hits = [line for line in after.splitlines() if text in line]
        if len(hits) != 1 or hits[0] in before.splitlines():
            continue
        result.append({"file": path, "at": text[:200], "fix_line": row["line"]})
    return result


SOFT_FIX = re.compile(r"\b(fix(es|ed)?|bug|broken|crash\w*|leaks?|regress\w*|wrong|incorrect|stop\w*|prevent\w*|missing|forgot\w*)\b", re.I)
NOT_FIX_TYPE = re.compile(r"^(\W*)(feat|refactor|docs?|ci|chore|test|build|perf|style|release)\b", re.I)


def soft_fix(unit):
    """Repair units that the strict rule (fix title, fix/ branch) misses: a fix word in the title, no feature/ci/chore type."""
    return (unit["fixish"] and not unit["bugfix"] and not unit["not_product"]
            and bool(SOFT_FIX.search(unit["title"])) and not NOT_FIX_TYPE.match(unit["title"]))


def stage_cands(soft=False):
    units, unit_of, szz = load()
    cands, seen_pair = [], set()
    repos = sorted(units, key=lambda r: (r not in REPO_ORDER, r))
    patch_cache = {}
    for repo in repos:
        for fsha, rows in szz[repo].items():
            F = units[repo][fsha]
            if not (((soft_fix(F)) if soft else (F["bugfix"] and not F["not_product"])) and unit_ok(F)):
                continue
            by_unit = collections.defaultdict(list)
            for row in rows:
                if not ((row["changed"] and not row["trivial"]) or row.get("adjacent")) or not row["unit"] or row["unit"] == fsha:
                    continue
                if file_class(row["file"]) != "source" or not reviewable(row["file"]):
                    continue
                by_unit[row["unit"]].append(row)
            for usha, urows in by_unit.items():
                U = units[repo].get(usha)
                if not U or not unit_ok(U) or U["date"] > F["date"]:
                    continue
                if sensitive(U) or sensitive(F):
                    continue
                code = {f["path"] for f in code_files(U)}
                urows = [r for r in urows if r["file"] in code]
                ats = at_candidates(repo, U, urows)
                if not ats:
                    continue
                key = (repo, usha, fsha)
                if key in seen_pair:
                    continue
                seen_pair.add(key)
                mode = "change" if any(r["changed"] for r in urows) else "insert"
                cands.append({"repo": repo, "fix": fsha, "intro": usha, "ats": ats, "blamed_lines": len(urows), "mode": mode,
                              "fix_title": F["title"], "fix_date": F["date"], "intro_title": U["title"],
                              "intro_date": U["date"], "intro_changed": changed(U), "intro_files": len(code),
                              "fix_changed": changed(F)})
    print(len(cands), "raw (fix, intro) pairs")
    # dedupe: the same introducing change and the same fix in the copies of a template repository
    by_intro = collections.defaultdict(list)
    for c in cands:
        by_intro[(c["repo"], c["intro"])].append(c)
    unique, seen_patch = [], {}
    for c in cands:
        U = units[c["repo"]][c["intro"]]
        key = (c["repo"], c["intro"])
        if key not in patch_cache:
            patch_cache[key] = patch_id(c["repo"], U)
        pid = patch_cache[key]
        fkey = (pid, c["fix_title"][:60].lower())
        if pid and fkey in seen_patch:
            continue
        seen_patch[fkey] = c["repo"]
        c["patch_id"] = pid
        unique.append(c)
    print(len(unique), "after dedupe of identical changes across clones")
    (WORK / ("cands_soft.json" if soft else "cands.json")).write_text(json.dumps(unique, indent=1))
    return unique


def stage_clean():
    units, unit_of, szz = load()
    touched = collections.defaultdict(set)  # repo -> introducing units touched or neighboured by any repair
    for repo in units:
        for fsha, rows in szz[repo].items():
            for row in rows:
                if row["unit"] and row["unit"] != fsha:
                    touched[repo].add(row["unit"])
    out, patches = [], {}
    repos = sorted(units, key=lambda r: (r not in REPO_ORDER, r))
    for repo in repos:
        all_units = list(units[repo].values())
        for U in all_units:
            if not unit_ok(U):
                continue
            if U["fixish"] or U["sha"] in touched[repo] or sensitive(U):
                continue
            code = code_files(U)
            if not code:
                continue
            size = changed(U)
            out.append({"repo": repo, "intro": U["sha"], "date": U["date"], "title": U["title"], "changed": size,
                        "files": len(code), "all_files": len(U["files"])})
    print(len(out), "clean candidates before dedupe")
    seen, unique = set(), []
    for c in out:
        U = units[c["repo"]][c["intro"]]
        pid = patch_id(c["repo"], U)
        if pid in seen:
            continue
        seen.add(pid)
        c["patch_id"] = pid
        unique.append(c)
    print(len(unique), "clean candidates after dedupe")
    (WORK / "clean_cands.json").write_text(json.dumps(unique, indent=1))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which == "soft":
        stage_cands(soft=True)
    if which in ("cands", "both"):
        stage_cands()
    if which in ("clean", "both"):
        stage_clean()
