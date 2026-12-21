"""Build the REAL-HISTORY review test set from clones of your repositories (see REALHIST-TRACK.md).

Built from private repositories, the outputs (cases_realhist_data.json, prompts_realhist/, review packets) contain private code:
never publish them. The published files hold the cases of public repositories only.

Stages (each reads the previous one's files in BENCH_HISTORY_CLONES/_work; settings: bench.env.example):
    python3 -B build_realhist.py units      # change units of every clone (realhist_units.py)
    python3 -B build_realhist.py szz        # blame of every repair unit (SZZ)
    python3 -B build_realhist.py cands      # (fix, introducing change) pairs and clean candidates (realhist_cands.py)
    python3 -B build_realhist.py packets    # review packets for the independent reviewer agents (-> a folder of your choice)
    python3 -B build_realhist.py build      # curated table (realhist_curated.json) + clones -> cases_realhist_data.json

Nothing from the clones is executed; git is used for log, blame, show, diff, rev-list, cat-file and patch-id only.
"""

import argparse
import collections
import datetime
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

import realhist_cands
import realhist_units
from realhist_lib import WORK, file_class, git, language_of, reviewable, scan_text, text_at

HERE = Path(__file__).resolve().parent
CURATED = HERE / "realhist_curated.json"
DATA = HERE / "cases_realhist_data.json"
MAX_FILES = 6
BUDGET = 340            # changed lines over the kept files (the prompt must stay under ~25k characters)
DIFF_CHARS = 12500      # estimated diff characters over the kept files (prompt size = about 7.5k + 1.14 x this)
OLD_BEFORE = "2026-06-05"  # six months before 2026-12-05 (the day the set was built)


def changed_in(before, after):
    total = 0
    for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0):
        if line[:1] in "+-" and line[:3] not in ("+++", "---"):
            total += 1
    return total


def diff_chars(before, after):
    return sum(len(line) + 1 for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=4)) + 300


def load_units(repo):
    data = json.loads((WORK / "units" / f"{repo}.json").read_text())
    return {u["sha"]: u for u in data["units"]}


def unit_files(repo, unit):
    """{path: (before, after)} for every source or test file of the unit that holds text, with the changed line count."""
    base = unit["parents"][0]
    result = {}
    for f in unit["files"]:
        path = f["path"]
        if f["added"] is None or not reviewable(path):
            continue
        ex_b, before = text_at(repo, base, path)
        ex_a, after = text_at(repo, unit["sha"], path)
        if before is None or after is None or before == after:
            continue
        result[path] = (before, after)
    return result


TRIM = {}  # intro commit prefix (7) -> factor on the budgets, from the curated table ("trim"), for prompts that came out too big


def pick_files(files, must, factor=1.0):
    """The files kept in a case: the bug files first, then the most changed source files, then tests, within the budget."""
    for path in must:
        if path not in files:
            return None
    order = sorted((p for p in files if p not in must),
                   key=lambda p: (file_class(p) != "source", -changed_in(*files[p])))
    chosen, lines, chars = [], 0, 0
    for path in list(must) + order:
        size, chars_here = changed_in(*files[path]), diff_chars(*files[path])
        if path in must:
            chosen.append(path)
            lines += size
            chars += chars_here
            continue
        if len(chosen) >= MAX_FILES or lines + size > BUDGET * factor or chars + chars_here > DIFF_CHARS * factor:
            continue
        chosen.append(path)
        lines += size
        chars += chars_here
    if lines > BUDGET or chars > DIFF_CHARS or len(chosen) > MAX_FILES:
        return None
    return {p: files[p] for p in chosen}


def privacy_hits(repo, unit, kept):
    """Rules tripped by the whole pull request (every file of the unit, not only the kept ones) and by the kept files."""
    hits = set()
    diff = git(repo, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", "-U0", unit["parents"][0], unit["sha"])
    current = ""
    lines = []
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            current = line.rsplit(" b/", 1)[-1]
        if file_class(current) == "generated":
            continue
        lines.append(line)
    hits.update(scan_text("\n".join(lines)))
    for before, after in kept.values():
        hits.update(scan_text(before + "\n" + after))
    hits.update(scan_text(unit["title"] + "\n" + unit["subject"]))
    if realhist_cands.sensitive(unit):
        hits.add("sensitive-path")
    return sorted(hits)


def category(title):
    t = re.sub(r"^[^\w]+", "", title).lower()
    m = re.match(r"(feat|fix|refactor|chore|ci|docs|test|perf|build|style)\b", t)
    if m:
        return m.group(1)
    if re.search(r"story/|e\d+-s\d+", t):
        return "feat"
    if re.search(r"\b(add|implement|introduce|new|support|create)\b", t):
        return "feat"
    if re.search(r"\b(refactor|rename|split|extract|move|simplif|clean)\w*", t):
        return "refactor"
    if re.search(r"\b(update|bump|upgrade|deps)\b", t):
        return "chore"
    return "other"


def slug(repo):
    return re.sub(r"[^a-z0-9]+", "", repo.lower())[:14]


# ---------------------------------------------------------------- review packets
def fix_diff_for(repo, F, rows_by_file, cap=12000):
    """The hunks of the repair unit that touch lines blamed to the introducing change (plus the repair's message)."""
    text = []
    base = F["parents"][0]
    for path, lines in rows_by_file.items():
        out = git(repo, "diff", "-U3", "--no-renames", "--no-ext-diff", "--no-textconv", base, F["sha"], "--", path)
        head, *hunks = re.split(r"(?m)^(?=@@ )", out)
        keep = []
        for hunk in hunks:
            m = re.match(r"@@ -(\d+)(?:,(\d+))? ", hunk)
            a, b = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            if any(a - 1 <= n <= a + b + 1 for n in lines):
                keep.append(hunk)
        if keep:
            text.append(f"--- file {path}\n" + "".join(keep))
    joined = "\n".join(text)
    return joined[:cap] + ("\n[... cut ...]" if len(joined) > cap else "")


def intro_diff(kept):
    parts = []
    for path, (before, after) in kept.items():
        diff = difflib.unified_diff(before.splitlines(), after.splitlines(), f"a/{path}", f"b/{path}", lineterm="", n=4)
        parts.append("\n".join(diff))
    return "\n".join(parts)


def compact_intro(kept, at, reach=45, cap=9000):
    """Part 1 for the reviewers, short form: the hunks around the blamed line of its file, a stat line for every other file."""
    parts, stats = [], []
    for path, (before, after) in kept.items():
        diff = list(difflib.unified_diff(before.splitlines(), after.splitlines(), f"a/{path}", f"b/{path}", lineterm="", n=4))
        added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
        stats.append(f"  {path}  (+{added} -{removed})")
        if path != at["file"]:
            continue
        wanted = next((i for i, line in enumerate(after.splitlines(), 1) if at["at"] in line), 1)
        head, *hunks = re.split(r"(?m)^(?=@@ )", "\n".join(diff) + "\n")
        keep = []
        for hunk in hunks:
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", hunk)
            c, d = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            if c - reach <= wanted <= c + d + reach:
                keep.append(hunk)
        parts.append(head + "".join(keep))
    text = "Files of the pull request (source and test files only):\n" + "\n".join(stats) + "\n\n" + "\n".join(parts)
    return text[:cap] + ("\n[... cut ...]" if len(text) > cap else "")


def stage_packets(out_dir, limit_per_repo, take, compact=False, exclude=None, first_id=1, all_pairs=False, small_first=False,
                  cands_file="cands.json"):
    cands = json.loads((WORK / cands_file).read_text())
    reviewed = set()
    if exclude:
        for path in exclude:
            for key in json.loads(Path(path).read_text()):
                reviewed.add(tuple(key))
    szz = {}
    units = {}
    per_repo = collections.Counter()
    by_intro = collections.defaultdict(list)
    for c in cands:
        if (c["repo"], c["intro"], c["fix"]) in reviewed:
            continue
        by_intro[(c["repo"], c["intro"])].append(c)
    ranked = []
    for (repo, intro), items in by_intro.items():
        items.sort(key=lambda c: (c["fix_changed"] > 150 if small_first else 0, -c["blamed_lines"]))
        ranked.extend(items if all_pairs else items[:1])
    salt = hashlib.sha256(b"realhist-review-order").digest()
    ranked.sort(key=lambda c: ((c["fix_changed"] > 150) if small_first else 0,
                               hashlib.sha256(salt + c["intro"].encode() + c["fix"].encode()).hexdigest()))
    packets = []
    seen_at = set()
    seen_intro = collections.Counter()
    for c in ranked:
        repo = c["repo"]
        if per_repo[repo] >= limit_per_repo or seen_intro[(repo, c["intro"])] >= (2 if all_pairs else 1):
            continue
        units.setdefault(repo, load_units(repo))
        szz.setdefault(repo, json.loads((WORK / "szz" / f"{repo}.json").read_text()))
        U, F = units[repo][c["intro"]], units[repo][c["fix"]]
        files = unit_files(repo, U)
        placed = None
        for at in c["ats"]:
            kept = pick_files(files, [at["file"]])
            if kept and at["file"] in kept:
                placed = (at, kept)
                break
        if not placed:
            continue
        at, kept = placed
        dup_key = (Path(at["file"]).name, at["at"].strip())
        if dup_key in seen_at:
            continue  # the same change in a copy of a template repository
        hits = privacy_hits(repo, U, kept) + privacy_hits(repo, F, {})
        if hits:
            continue
        rows = [r for r in szz[repo][c["fix"]] if r["unit"] == c["intro"] and ((r["changed"] and not r["trivial"]) or r.get("adjacent"))
                and r["file"] in kept]
        rows_by_file = collections.defaultdict(list)
        for r in rows:
            rows_by_file[r["file"]].append(r["line"])
        body = git(repo, "log", "-1", "--format=%B", F["sha"]).strip()
        packets.append({"c": c, "at": at, "kept": kept, "fix_diff": fix_diff_for(repo, F, rows_by_file, cap=7000 if compact else 12000),
                        "fix_message": body, "U": U, "F": F})
        per_repo[repo] += 1
        seen_at.add(dup_key)
        seen_intro[(repo, c["intro"])] += 1
        if len(packets) >= take:
            break
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for n, p in enumerate(packets, first_id):
        pid = f"p{n:03d}"
        part1 = compact_intro(p["kept"], p["at"]) if compact else intro_diff(p["kept"])
        text = (f"# Packet {pid}\n\n## Part 1: the pull request under review (merged earlier"
                f"{'; short form: the hunks around the line the later change touched, other files as a stat line' if compact else ''})\n\n"
                f"Title: {p['U']['title'][:200]}\n\n```diff\n{part1}\n```\n\n"
                f"## Part 2: a LATER change that touched lines this pull request had added (its message, then the hunks that touch those lines)\n\n"
                f"Message of the later change:\n\n{p['fix_message'][:2500]}\n\n```diff\n{p['fix_diff']}\n```\n")
        (out_dir / f"{pid}.md").write_text(text)
        index.append({"id": pid, "repo": p["c"]["repo"], "fix": p["c"]["fix"], "intro": p["c"]["intro"], "file": p["at"]["file"],
                      "at": p["at"]["at"], "chars": len(text), "fix_changed": p["c"]["fix_changed"]})
    (out_dir / "index.json").write_text(json.dumps(index, indent=1))
    print(len(packets), "packets in", out_dir, collections.Counter(i["repo"] for i in index).most_common(12))


# ---------------------------------------------------------------- build
def one_line(text, limit=220):
    return re.sub(r"\s+", " ", text).strip()[:limit]


def tight_words(words, before, after):
    """Drop words that occur in both versions of the bug file (quoting existing code must not score), if 3 or more remain."""
    b, a = before.lower(), after.lower()
    fresh = [w for w in words if not (w in b and w in a)]
    return fresh if len(fresh) >= 3 else words


def main_language(kept):
    weight = collections.Counter()
    for path, pair in kept.items():
        weight[language_of(path)] += changed_in(*pair)
    return weight.most_common(1)[0][0]


def stage_build(skip=None, candidate=False):
    """candidate=True also keeps the pairs whose second review is still pending (to build the packets of that review)."""
    curated = json.loads(CURATED.read_text())
    skip = set(skip or [])
    units, cases = {}, []
    bugs_by_intro = collections.defaultdict(list)
    for entry in curated["bugs"]:
        if entry["second"] == "confirmed" or (candidate and entry["second"] == "pending"):
            bugs_by_intro[(entry["repo"], entry["intro"])].append(entry)
    dropped = collections.Counter()
    for (repo, intro), entries in bugs_by_intro.items():
        units.setdefault(repo, load_units(repo))
        U = units[repo][intro]
        files = unit_files(repo, U)
        must = sorted({e["file"] for e in entries})
        kept = pick_files(files, must, curated.get("trim", {}).get(intro[:7], 1.0))
        if not kept:
            dropped["bug files over budget"] += 1
            continue
        if privacy_hits(repo, U, kept):
            dropped["privacy"] += 1
            continue
        bugs = []
        for e in sorted(entries, key=lambda e: (e["file"], e["at"])):
            before, after = kept[e["file"]]
            hits = [line for line in after.splitlines() if e["at"] in line]
            if len(hits) != 1 or hits[0] in before.splitlines():
                dropped["bug line not unique or not new"] += 1
                continue
            fix_unit = units[repo][e["fix"]]
            bugs.append({"file": e["file"], "at": e["at"], "what": one_line(e["what"]), "words": tight_words(e["words"], before, after),
                         "severity": e["severity"], "explanation": f"{e['fix'][:10]}: {one_line(e['explanation'], 200)}",
                         "fix_commit": e["fix"], "fix_date": fix_unit["date"], "visible": e["visible"], "second": e["second"]})
        used, distinct = set(), []
        for b in bugs:  # one issue must never satisfy two bugs of the same pull request: words of a later bug are disjoint
            words = [w for w in b["words"] if w not in used]
            if len(words) < 3:
                dropped["second bug sharing its words with the first"] += 1
                continue
            b["words"] = words
            used.update(words)
            distinct.append(b)
        bugs = distinct
        if not bugs:
            continue
        first_fix = min(b["fix_date"] for b in bugs)
        gap = (datetime.datetime.fromisoformat(first_fix) - datetime.datetime.fromisoformat(U["date"])).total_seconds() / 86400
        meta = {"role": "bug", "repo": repo, "language": main_language(kept), "category": category(U["title"]),
                "period": "old" if U["date"][:10] < OLD_BEFORE else "recent", "intro_commit": intro, "intro_date": U["date"][:10],
                "intro_title": U["title"][:200], "kind": U["kind"], "fix_commits": sorted({b["fix_commit"] for b in bugs}),
                "fix_date": first_fix[:10], "gap_days": round(gap, 2), "files_kept": len(kept), "files_in_pr": len(U["files"]),
                "changed_lines": sum(changed_in(*pair) for pair in kept.values())}
        meta["pending_second_review"] = any(b["second"] == "pending" for b in bugs)
        meta["visibility"] = "yes" if all(b["visible"] == "yes" for b in bugs) else "partly"
        for b in bugs:
            b.pop("fix_date"); b.pop("visible"); b.pop("second")
        cases.append({"intro": intro, "files": {p: list(pair) for p, pair in kept.items()}, "bugs": bugs, "meta": meta})
    for c in curated["clean"]:
        repo = c["repo"]
        units.setdefault(repo, load_units(repo))
        U = units[repo][c["intro"]]
        kept = pick_files(unit_files(repo, U), [], curated.get("trim", {}).get(c["intro"][:7], 1.0))
        if not kept or privacy_hits(repo, U, kept):
            dropped["clean privacy or budget"] += 1
            continue
        age = (datetime.datetime(2026, 12, 5) - datetime.datetime.fromisoformat(U["date"][:10])).days
        meta = {"role": "clean", "repo": repo, "language": main_language(kept), "category": category(U["title"]),
                "period": "old" if U["date"][:10] < OLD_BEFORE else "recent", "intro_commit": c["intro"], "intro_date": U["date"][:10],
                "intro_title": U["title"][:200], "kind": U["kind"], "age_days": age, "survival": c["survival"],
                "files_kept": len(kept), "files_in_pr": len(U["files"]),
                "changed_lines": sum(changed_in(*pair) for pair in kept.values())}
        cases.append({"intro": c["intro"], "files": {p: list(pair) for p, pair in kept.items()}, "bugs": [], "meta": meta})
    cases = [c for c in cases if c["intro"] not in skip]
    cases.sort(key=lambda c: hashlib.sha256(b"realhist-names" + c["intro"].encode()).hexdigest())
    for c in cases:
        c["name"] = f"rh-{slug(c['meta']['repo'])}-{c['intro'][:7]}"  # no hint of bug or clean; stable when the set changes
        c.pop("intro")
    (WORK / "cases_candidate.json" if candidate else DATA).write_text(json.dumps(cases))
    print(len(cases), "cases:", sum(1 for c in cases if c["bugs"]), "bug,", sum(1 for c in cases if not c["bugs"]), "clean; dropped", dict(dropped))


def stage_verify_packets(out_dir, first_id=1):
    """Second, independent pass: one packet per bug case, with the case's own diff (as the prompt shows it) and the repairs.
    Only the cases that still have a pair whose second review is pending (build --candidate first)."""
    cases = [c for c in json.loads((WORK / "cases_candidate.json").read_text()) if c["meta"].get("pending_second_review")]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    szz, units, index = {}, {}, []
    n = first_id - 1
    for case in cases:
        if not case["bugs"]:
            continue
        meta = case["meta"]
        repo = meta["repo"]
        units.setdefault(repo, load_units(repo))
        szz.setdefault(repo, json.loads((WORK / "szz" / f"{repo}.json").read_text()))
        n += 1
        pid = f"v{n:03d}"
        kept = {p: tuple(pair) for p, pair in case["files"].items()}
        parts = []
        for fix in meta["fix_commits"]:
            F = units[repo][fix]
            rows = [r for r in szz[repo][fix] if r["unit"] == meta["intro_commit"] and ((r["changed"] and not r["trivial"]) or r.get("adjacent"))
                    and r["file"] in kept]
            by_file = collections.defaultdict(list)
            for r in rows:
                by_file[r["file"]].append(r["line"])
            body = git(repo, "log", "-1", "--format=%B", fix).strip()
            parts.append(f"Message of a later change:\n\n{body[:2500]}\n\n```diff\n{fix_diff_for(repo, F, by_file, cap=7000)}\n```\n")
        text = (f"# Packet {pid}\n\n## Part 1: the pull request under review (merged earlier; all its source and test files, full diff)\n\n"
                f"```diff\n{intro_diff(kept)}\n```\n\n"
                f"## Part 2: LATER change(s) that touched lines this pull request had added (message, then the hunks that touch those lines)\n\n"
                + "\n".join(parts))
        (out_dir / f"{pid}.md").write_text(text)
        index.append({"id": pid, "case": case["name"], "intro": meta["intro_commit"], "fixes": meta["fix_commits"],
                      "repo": repo, "chars": len(text)})
    (out_dir / "index.json").write_text(json.dumps(index, indent=1))
    print(len(index), "verification packets in", out_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["units", "szz", "cands", "packets", "build", "verify-packets"])
    parser.add_argument("--out", default=None)
    parser.add_argument("--per-repo", type=int, default=30)
    parser.add_argument("--take", type=int, default=150)
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--exclude", nargs="*", default=None, help="json files with [repo, intro, fix] keys already reviewed")
    parser.add_argument("--first-id", type=int, default=1)
    parser.add_argument("--all-pairs", action="store_true")
    parser.add_argument("--small-first", action="store_true")
    parser.add_argument("--cands-file", default="cands.json", help="candidate file in the work folder (cands_soft.json: wave 5)")
    parser.add_argument("--candidate", action="store_true", help="build: keep pairs whose second review is pending (writes _work/cases_candidate.json)")
    parser.add_argument("--skip", nargs="*", default=None, help="introducing commits to leave out of the build")
    args = parser.parse_args()
    if args.stage == "units":
        realhist_units.stage_units()
    elif args.stage == "szz":
        realhist_units.stage_szz()
    elif args.stage == "cands":
        realhist_cands.stage_cands()
        realhist_cands.stage_clean()
    elif args.stage == "verify-packets":
        stage_verify_packets(args.out, args.first_id)
    elif args.stage == "packets":
        stage_packets(args.out, args.per_repo, args.take, args.compact, args.exclude, args.first_id, args.all_pairs,
                      args.small_first, args.cands_file)
    else:
        stage_build(args.skip, args.candidate)
