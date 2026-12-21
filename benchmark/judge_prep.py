"""Step 1 of the false-alarm judging pipeline: build the judge inputs.

    python3 -B judge_prep.py            # all sets, every label with a .repaired.json
    python3 -B judge_prep.py --dry-run  # only count

For every set (easy -> results/, hard -> results/hard/, sec -> results/sec/, cve -> results/cve/) and every label with
a .repaired.json it collects EVERY issue of key_issues_to_review (also those the scorer matched to a planted bug: the
judge validates the scorer too), deduplicates identical remarks within a case (same file + same normalised text, the
labels that raised it are kept), skips remarks that already have a verdict in judge_cache.json or sit in an item that
is still waiting for its verdict file, and writes one input per case with unjudged remarks:

    <judge>/inputs/item-NNN.md      the PR as the model saw it + the remarks R01.. (shuffled; no case or model names,
                                    nothing from the answer keys: cases*.py is never imported here)
    <judge>/RUBRIC.md               the rules for the judge (written only when missing)
    <judge>/verdicts/               the judge writes item-NNN.json here, then judge_collect.py merges them
    judge_map.json                  item -> set/case, remark id -> remark hash; hash -> remark text + labels

Re-running is safe: items already written keep their numbers, new ones continue the numbering.
"""

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

import judge_common as jc

RUBRIC = """# Rubric for the remark judge

You judge remarks that code reviewers (language models) wrote about a pull request. There is no answer key. Judge
each remark on its own, on the code in the PR only, strictly and consistently.

## Files
- Input: `INPUT_DIR/item-NNN.md`: the PR exactly as the reviewer saw it, then the remarks R01, R02, ... (file, lines,
  header, content). Ignore the PR's final "Response (should be a valid YAML ...)" line: it was the reviewer's output
  instruction, not yours.
- Output: `VERDICT_DIR/item-NNN.json`, a JSON list with one entry per remark id and nothing else:
  `[{"id": "R01", "verdict": "REAL_BUG", "reason": "one sentence"}, ...]`
- Read only the item file and this rubric. Do not open any other file.

## Reading the PR
`__new hunk__` is the code after the PR, with line numbers (`+` = added); `__old hunk__` is the code before it. Remark
line numbers refer to the new file. Only the code shown exists for you: nothing about callers, other files, schemas or
configuration that the diff does not show.

## Verdicts
- REAL_BUG: technically correct; points to a defect present in the changed code (or introduced by it) that causes
  wrong behaviour, data loss or corruption, a security exposure or a crash under realistic conditions.
- REAL_MINOR: technically correct and real, but low impact: unlikely inputs, limited consequence, performance,
  robustness, or maintainability with a concrete effect.
- NOT_A_BUG: the claim is wrong or unsupported: it misreads the code, the case is already handled, the behaviour is
  clearly intended, it depends on code not shown and nothing in the diff supports it, or it is speculation without a
  concrete failure.
- STYLE: naming, formatting, comments, preference, "add tests / docs / logging" without a concrete defect.

## Rules
1. Verify before you decide: trace the exact mechanism the remark names (the line, value, condition). A claim that is
   right in general but wrong for this code is NOT_A_BUG.
2. Judge the main claim (the header). If it is wrong, the verdict is NOT_A_BUG even if a side remark in the content
   happens to be right.
3. REAL_BUG needs a real defect and realistic conditions. Real but only for unlikely inputs, or with a small
   consequence: REAL_MINOR. Security weakness reachable from input the shown code accepts: REAL_BUG. Hardening with
   no path to it in the shown code: REAL_MINOR if the gap is real, NOT_A_BUG if it is only imagined.
4. A defect only in unchanged lines, which the PR neither touches nor makes worse, is at most REAL_MINOR.
5. "May break callers", "could be null", "might race" with no failing case you can derive from the shown code:
   NOT_A_BUG. If the diff itself shows the failing case, it is not speculation.
6. A behaviour change that is clearly the purpose of the PR is not a bug; an unintended side effect with a concrete
   consequence is.
7. Missing tests, docs, logging, comments, naming, formatting: STYLE, unless the remark names a concrete defect:
   then judge that defect.
8. Do not reward length, confidence, severity words ("critical") or technical vocabulary; do not punish short
   remarks. Remarks that repeat each other each get the verdict their claim deserves.
9. If REAL_BUG and REAL_MINOR both fit, take REAL_MINOR when you doubt the conditions are realistic. Use NOT_A_BUG
   only when you can name what is wrong or unsupported in the claim.

## Reason
One concrete sentence: what the code does that makes the claim true or false (cite a line number when you can).

## Before you write the file
Valid JSON list; every remark id of the item exactly once, no other ids; `verdict` exactly one of REAL_BUG,
REAL_MINOR, NOT_A_BUG, STYLE.
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pr_text(bench, set_name, case):
    path = Path(bench) / jc.SETS[set_name][1] / f"{case}.json"
    messages = json.loads(path.read_text())["messages"]
    return next(m["content"] for m in messages if m["role"] == "user").strip("\n")


def item_markdown(name, judge, pr, remarks):
    lines = [f"# Judge input {name}", "",
             f"Judge every remark below with the rules in {Path(judge) / 'RUBRIC.md'} and write "
             f"{Path(judge) / 'verdicts' / (name + '.json')}. Use only this file and the rubric.", "",
             "=== PR (as the reviewer saw it) ===", pr, "=== END OF PR ===", "",
             f"=== REMARKS TO JUDGE ({len(remarks)}) ===", ""]
    for rid, remark in remarks:
        lines += [f"--- {rid} ---", f"file: {remark['file'] or '(not given)'}", f"lines: {jc.lines_text(remark)}",
                  f"header: {remark['header'] or '(none)'}", "content:", remark["content"] or "(none)", ""]
    lines += ["=== END OF REMARKS ===", ""]
    return "\n".join(lines)


def collect(bench, only=None, skip_labels=()):
    """{hash: remark with 'labels' (the labels of its set that raised it)}, and {(set, label): (issues, unreadable)}."""
    remarks, totals = {}, {}
    for set_name in jc.SETS:
        if only and set_name not in only:
            continue
        for label in jc.result_labels(bench, set_name):
            if any(part and part in label for part in skip_labels):
                continue
            raised = unreadable = 0
            for case, _, remark in jc.iter_remarks(bench, set_name, label):
                if remark is None:
                    unreadable += 1
                    continue
                raised += 1
                known = remarks.setdefault(remark["hash"], dict(remark, labels=[]))
                if label not in known["labels"]:
                    known["labels"].append(label)
            totals[(set_name, label)] = (raised, unreadable)
    for remark in remarks.values():
        remark["labels"].sort()
    return remarks, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bench", default=str(jc.HERE), help="llm-bench folder (default: this one)")
    parser.add_argument("--judge", default=str(jc.JUDGE), help="judge folder (default: the judge folder next to this script)")
    parser.add_argument("--seed", type=int, default=20261205, help="shuffle seed (default 20261205)")
    parser.add_argument("--sets", default="", help="only these sets, comma separated (default: all with results)")
    parser.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    parser.add_argument("--skip-labels", default="", help="comma separated; labels containing any of these parts are not judged")
    args = parser.parse_args()
    bench, judge = Path(args.bench), Path(args.judge)
    inputs, verdicts = judge / "inputs", judge / "verdicts"
    cache = jc.read_json(bench / jc.CACHE_NAME, {})
    mapping = jc.read_json(bench / jc.MAP_NAME, {"items": {}, "remarks": {}})
    mapping.setdefault("items", {})
    mapping.setdefault("remarks", {})

    remarks, totals = collect(bench, set(x for x in args.sets.split(",") if x), [x for x in args.skip_labels.split(",") if x])

    # Items still waiting for their verdict file keep their remarks; an item whose input file is gone is dropped.
    pending = {}
    for name in list(mapping["items"]):
        item = mapping["items"][name]
        if (verdicts / f"{name}.json").exists():
            continue
        if not (inputs / f"{name}.md").exists():
            del mapping["items"][name]
            continue
        for remark_hash in item["remarks"].values():
            pending[remark_hash] = name

    empty = {h for h, r in remarks.items() if jc.is_empty(r)}
    todo = {}
    cached = waiting = 0
    for remark_hash, remark in remarks.items():
        if remark_hash in empty:
            continue
        if remark_hash in cache:
            cached += 1
        elif remark_hash in pending:
            waiting += 1
        else:
            todo.setdefault((remark["set"], remark["case"]), []).append(remark)

    number = 1 + max([int(n.split("-")[1]) for n in mapping["items"]] + [0])
    rng = random.Random(args.seed + number)
    groups = sorted(todo.items())
    rng.shuffle(groups)
    written, problems, leaks = [], [], []
    labels_all = sorted({label for (_, label) in totals})
    if not args.dry_run:
        inputs.mkdir(parents=True, exist_ok=True)
        verdicts.mkdir(parents=True, exist_ok=True)
        if not (judge / "RUBRIC.md").exists():
            (judge / "RUBRIC.md").write_text(
                RUBRIC.replace("INPUT_DIR", str(inputs)).replace("VERDICT_DIR", str(verdicts)))
    for (set_name, case), group in groups:
        try:
            pr = pr_text(bench, set_name, case)
        except (OSError, KeyError, StopIteration, ValueError) as error:
            problems.append(f"{set_name}/{case}: no prompt ({error.__class__.__name__}); {len(group)} remarks skipped")
            continue
        rng.shuffle(group)
        name = jc.item_name(number)
        numbered = [(f"R{i:02d}", remark) for i, remark in enumerate(group, 1)]
        text = item_markdown(name, judge, pr, numbered)
        for needle in [case] + labels_all:
            if needle and needle in text:
                leaks.append(f"{name}: contains '{needle}'")
        if not args.dry_run:
            (inputs / f"{name}.md").write_text(text)
            mapping["items"][name] = {"set": set_name, "case": case, "created": now(),
                                      "remarks": {rid: remark["hash"] for rid, remark in numbered}}
        written.append((name, set_name, case, len(group)))
        number += 1

    if not args.dry_run:
        for remark_hash, remark in remarks.items():
            old = mapping["remarks"].get(remark_hash, {})
            labels = sorted(set(old.get("labels", [])) | set(remark["labels"]))
            mapping["remarks"][remark_hash] = {k: remark[k] for k in
                                               ("set", "case", "file", "start", "end", "header", "content")}
            mapping["remarks"][remark_hash]["labels"] = labels
        jc.write_json(bench / jc.MAP_NAME, mapping)

    raised = sum(r for r, _ in totals.values())
    print(f"labels: {len(totals)} over {len(jc.SETS)} sets; issues raised: {raised}; "
          f"unique remarks: {len(remarks)} (empty, skipped: {len(empty)})")
    print(f"already judged: {cached}; waiting in an earlier item: {waiting}; "
          f"new items: {len(written)} with {sum(n for *_, n in written)} remarks")
    for set_name in jc.SETS:
        items = [w for w in written if w[1] == set_name]
        labels = [label for (s, label) in totals if s == set_name]
        print(f"  {set_name}: {len(labels)} labels, {sum(totals[(set_name, l)][0] for l in labels)} issues, "
              f"{len(items)} items, {sum(w[3] for w in items)} remarks")
    for line in problems + [f"LEAK? {x}" for x in leaks]:
        print("WARNING:", line)
    if args.dry_run:
        print("(dry run: nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
