"""Step 4: false-alarm (precision) scoring from the judge's verdicts.

    /usr/bin/python3 -B score_precision.py         # tables: all sets together, then per set (needs PyYAML for score.py;
                                                   # or: uv run -q --with pyyaml python -B score_precision.py)
    python3 -B score_precision.py --sample 40      # also write judge_sample.md: 40 random verdicts for a manual check
    python3 -B score_precision.py --sample 40 --verdict NOT_A_BUG --seed 7

Ranking: 1. never flag as a bug what is not a bug (false alarms per review, lower is better), 2. bugs found,
3. style noise. Per set and label, from judge_cache.json (verdict per remark, see judge_prep.py / judge_collect.py):
  reviews           readable reviews / cases of the label (an unreadable answer raises no issues)
  issues            remarks raised (key_issues_to_review entries; the same text raised twice counts twice)
  REAL_BUG ... STYLE   verdicts; unjudged = remarks without a verdict yet
  false alarms/rev  NOT_A_BUG / readable reviews
  precision         (REAL_BUG + REAL_MINOR) / judged issues
  planted found     bugs found by score.py's rule (right file + one of the bug's words), over the bugs of the cases
                    the label has results for
  hits NOT_A_BUG, hits STYLE   scorer cross-check: scorer-matched planted hits whose remark the judge marked so
A '*' after a label: some of its remarks are unjudged, so the rates use the judged ones only.
"""

import argparse
import importlib
import random
import sys
from collections import Counter
from pathlib import Path

import judge_common as jc
import score

COLUMNS = ["label", "reviews", "issues", "REAL_BUG", "REAL_MINOR", "NOT_A_BUG", "STYLE", "unjudged",
           "false alarms/rev", "precision", "planted found", "hits NOT_A_BUG", "hits STYLE"]
SHORT = {"easy": "e", "hard": "h", "sec": "s", "cve": "c", "cve2": "v", "realhist": "r", "fp": "f", "bugfix": "b", "pilot": "p"}


def planted_hits(case, review):
    """{bug index: issue position}: score.judge()'s matching (right file + one of the bug's words), with the issue that
    matched each bug. Must stay identical to score.judge(); selftest_precision.py checks it against the real one."""
    issues = jc.issues_of(review)
    hits, used = {}, set()
    for index, bug in enumerate(case["bugs"]):
        wanted = score.line_of(case, bug)
        for position, issue in enumerate(issues):
            if position in used or str(issue.get("relevant_file", "")).strip().strip("`").strip() != bug["file"]:
                continue
            text = f"{issue.get('issue_header', '')} {issue.get('issue_content', '')}".lower()
            if any(word.lower() in text for word in bug["words"]):
                hits[index] = position
                used.add(position)
                break
            if score.number(issue.get("start_line")) - 3 <= wanted <= score.number(issue.get("end_line")) + 3:
                used.add(position)
    return hits


def new_row(label, sets):
    return {"label": label, "sets": list(sets), "cases": 0, "reviews": 0, "issues": 0, "verdicts": Counter(),
            "unjudged": 0, "bugs": 0, "found": 0, "hit_verdicts": Counter(), "hit_unjudged": 0, "unknown_cases": 0}


def evaluate(bench, cache, cases_by_set):
    """{(set, label): row}"""
    rows = {}
    for set_name, cases in cases_by_set.items():
        by_name = {c["name"]: c for c in cases}
        for label in jc.result_labels(bench, set_name):
            row = rows[(set_name, label)] = new_row(label, [set_name])
            for case, review in sorted(jc.load_reviews(bench, set_name, label).items()):
                row["cases"] += 1
                planted = by_name.get(case)
                if planted is None:
                    row["unknown_cases"] += 1
                else:
                    row["bugs"] += len(planted["bugs"])
                if review is None:
                    continue
                row["reviews"] += 1
                remarks = [jc.make_remark(set_name, case, issue) for issue in jc.issues_of(review)]
                row["issues"] += len(remarks)
                for remark in remarks:
                    verdict = cache.get(remark["hash"], {}).get("verdict")
                    if verdict in jc.VERDICTS:
                        row["verdicts"][verdict] += 1
                    else:
                        row["unjudged"] += 1
                if planted is None:
                    continue
                for bug_index, position in planted_hits(planted, review).items():
                    row["found"] += 1
                    verdict = cache.get(remarks[position]["hash"], {}).get("verdict")
                    if verdict in jc.VERDICTS:
                        row["hit_verdicts"][verdict] += 1
                    else:
                        row["hit_unjudged"] += 1
    return rows


def combine(rows):
    """One row per label over every set it appears in."""
    merged = {}
    for (set_name, label), row in sorted(rows.items()):
        total = merged.setdefault(label, new_row(label, []))
        total["sets"].append(set_name)
        for key in ("cases", "reviews", "issues", "unjudged", "bugs", "found", "hit_unjudged", "unknown_cases"):
            total[key] += row[key]
        total["verdicts"].update(row["verdicts"])
        total["hit_verdicts"].update(row["hit_verdicts"])
    return merged


def metrics(row):
    judged = sum(row["verdicts"].values())
    false_alarms = row["verdicts"]["NOT_A_BUG"]
    good = row["verdicts"]["REAL_BUG"] + row["verdicts"]["REAL_MINOR"]
    return {"judged": judged,
            "fa_per_review": false_alarms / row["reviews"] if row["reviews"] and judged else None,
            "precision": good / judged if judged else None}


def sort_key(row):
    fa = metrics(row)["fa_per_review"]
    return (fa is None, fa if fa is not None else 0, -row["found"], row["label"])


def table(rows, with_sets=False):
    head = COLUMNS[:1] + (["sets"] if with_sets else []) + COLUMNS[1:]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in sorted(rows, key=sort_key):
        m = metrics(row)
        v, hv = row["verdicts"], row["hit_verdicts"]
        cells = [row["label"] + ("*" if row["unjudged"] else "")]
        if with_sets:
            cells.append("".join(SHORT[s] for s in sorted(row["sets"], key=list(jc.SETS).index)))
        cells += [f"{row['reviews']}/{row['cases']}", row["issues"], v["REAL_BUG"], v["REAL_MINOR"], v["NOT_A_BUG"],
                  v["STYLE"], row["unjudged"],
                  "-" if m["fa_per_review"] is None else f"{m['fa_per_review']:.2f}",
                  "-" if m["precision"] is None else f"{100 * m['precision']:.1f}%",
                  f"{row['found']}/{row['bugs']}",
                  f"{hv['NOT_A_BUG']}" + (f" (+{row['hit_unjudged']} unjudged)" if row["hit_unjudged"] else ""),
                  hv["STYLE"]]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    return lines


def write_sample(bench, cache, count, seed, verdict, out):
    mapping = jc.read_json(Path(bench) / jc.MAP_NAME, {"items": {}, "remarks": {}})
    where = {}
    for item, data in mapping["items"].items():
        for rid, remark_hash in data["remarks"].items():
            where.setdefault(remark_hash, (item, rid))
    pool = sorted(h for h, v in cache.items()
                  if h in mapping["remarks"] and (verdict is None or v["verdict"] == verdict))
    picked = random.Random(seed).sample(pool, min(count, len(pool)))
    lines = [f"# Judge calibration sample: {len(picked)} of {len(pool)} verdicts"
             + (f" ({verdict})" if verdict else "") + f", seed {seed}", "",
             "For each remark: read it (the PR is in the judge input file named below), decide your own verdict, "
             "compare with the judge's.", ""]
    for number, remark_hash in enumerate(picked, 1):
        remark, v = mapping["remarks"][remark_hash], cache[remark_hash]
        item, rid = where.get(remark_hash, (v.get("item", "?"), "?"))
        lines += [f"## {number}. {v['verdict']}", "",
                  f"- PR: {remark['set']}/{remark['case']} (input {item}.md, remark {rid})",
                  f"- file: {remark['file'] or '(not given)'}, lines: {jc.lines_text(remark)}",
                  f"- header: {remark['header'] or '(none)'}", "- content:", "",
                  "  " + (remark["content"] or "(none)").replace("\n", "\n  "), "",
                  f"- judge reason: {v['reason']}", "- my verdict: ", ""]
    Path(out).write_text("\n".join(lines))
    return len(picked), len(pool)


def load_cases():
    sys.path.insert(0, str(jc.HERE))
    return {s: importlib.import_module(defs[0]).CASES for s, defs in jc.SETS.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bench", default=str(jc.HERE), help="llm-bench folder (default: this one)")
    parser.add_argument("--sample", type=int, default=0, help="write N random verdicts to judge_sample.md")
    parser.add_argument("--seed", type=int, default=1, help="seed of the sample (default 1)")
    parser.add_argument("--verdict", choices=jc.VERDICTS, help="sample only this verdict")
    parser.add_argument("--out", default=None, help="sample file (default: <bench>/judge_sample.md)")
    args = parser.parse_args()
    bench = Path(args.bench)
    cache = jc.read_json(bench / jc.CACHE_NAME, {})
    rows = evaluate(bench, cache, load_cases())
    if not rows:
        print("no results found")
        return 1
    judged = sum(sum(r["verdicts"].values()) for r in rows.values())
    issues = sum(r["issues"] for r in rows.values())
    print(f"remarks judged: {judged} of {issues} issues raised ({len(cache)} verdicts in the cache)\n")
    print("## All sets together (the `sets` column shows which sets each label has: e easy, h hard, s sec, c cve; "
          "compare only labels with the same sets)\n")
    print("\n".join(table(list(combine(rows).values()), with_sets=True)))
    for set_name in jc.SETS:
        part = [r for (s, _), r in rows.items() if s == set_name]
        if part:
            print(f"\n## {set_name}\n")
            print("\n".join(table(part)))
    print("\nSorted by false alarms per review (NOT_A_BUG / readable reviews), lower first; then planted found. "
          "Precision = (REAL_BUG + REAL_MINOR) / judged issues. '*' = some remarks unjudged.")
    unknown = sum(r["unknown_cases"] for r in rows.values())
    if unknown:
        print(f"WARNING: {unknown} result cases are not in the case files (planted bugs not counted for them)")
    if args.sample:
        out = args.out or str(bench / "judge_sample.md")
        taken, pool = write_sample(bench, cache, args.sample, args.seed, args.verdict, out)
        print(f"\nsample: {taken} of {pool} verdicts -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
