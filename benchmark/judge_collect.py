"""Step 3 of the false-alarm judging pipeline: merge the judge's verdict files into the cache.

    python3 -B judge_collect.py              # validate verdicts/item-NNN.json and merge into judge_cache.json
    python3 -B judge_collect.py --overwrite  # a verdict already in the cache is replaced by the one in the file

Checks per verdict file: valid JSON list of {"id", "verdict", "reason"}; every remark id of the item present exactly
once; no unknown or duplicate ids; verdict one of REAL_BUG, REAL_MINOR, NOT_A_BUG, STYLE (case and '-' / ' ' are
forgiven); a reason. Valid entries are merged even when others in the file are not. Remarks without a valid verdict
are listed; run judge_prep.py again to put them into a new item (an item that has a verdict file no longer counts as
waiting). The cache is judge_cache.json: remark hash -> {verdict, reason, judged_at (verdict file time), item}.
Exit code 1 when something is missing or invalid, 0 otherwise.
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import judge_common as jc


def load_entries(path):
    """The list of entries in a verdict file; raises ValueError when it is not a list of objects."""
    text = Path(path).read_text().strip()
    fenced = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", text, re.S)
    data = json.loads(fenced.group(1) if fenced else text)
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        data = lists[0] if len(lists) == 1 else data
    if not isinstance(data, list):
        raise ValueError("not a JSON list")
    return data


def check_item(name, item, path):
    """-> (valid {id: (verdict, reason)}, problems [(remark id or None, text)])."""
    problems, valid = [], {}
    try:
        entries = load_entries(path)
    except (ValueError, OSError) as error:  # json.JSONDecodeError is a ValueError
        return valid, [(None, f"{name}: unreadable verdict file ({error})")]
    for position, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            problems.append((None, f"{name}: entry {position} is not an object"))
            continue
        rid = entry.get("id")
        if rid not in item["remarks"]:
            problems.append((None, f"{name}: unknown id {rid!r}"))
            continue
        if rid in valid:
            problems.append((rid, f"{name}: duplicate id {rid}"))
            continue
        verdict = jc.norm_verdict(entry.get("verdict"))
        if verdict is None:
            problems.append((rid, f"{name}: {rid} invalid verdict {entry.get('verdict')!r}"))
            continue
        reason = entry.get("reason")
        reason = jc.squash(reason) if isinstance(reason, str) else ""
        if not reason:
            problems.append((rid, f"{name}: {rid} has no reason (verdict kept)"))
        valid[rid] = (verdict, reason)
    return valid, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bench", default=str(jc.HERE), help="llm-bench folder (default: this one)")
    parser.add_argument("--judge", default=str(jc.JUDGE), help="judge folder (default: the judge folder next to this script)")
    parser.add_argument("--overwrite", action="store_true", help="replace verdicts already in the cache")
    args = parser.parse_args()
    bench, verdicts = Path(args.bench), Path(args.judge) / "verdicts"
    mapping = jc.read_json(bench / jc.MAP_NAME, None)
    if mapping is None:
        print(f"no {jc.MAP_NAME}: run judge_prep.py first")
        return 1
    cache = jc.read_json(bench / jc.CACHE_NAME, {})

    waiting, files, problems, missing, notes, checked = [], 0, [], [], [], []
    added = replaced = kept = differing = 0
    for name, item in sorted(mapping["items"].items()):  # pass 1: merge every valid verdict
        path = verdicts / f"{name}.json"
        if not path.exists():
            waiting.append(name)
            continue
        files += 1
        valid, found = check_item(name, item, path)
        checked.append((name, item, valid, found))
        judged_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for rid, (verdict, reason) in sorted(valid.items()):
            remark_hash = item["remarks"][rid]
            old = cache.get(remark_hash)
            if old is not None and not args.overwrite:
                kept += 1
                differing += old["verdict"] != verdict
                continue
            cache[remark_hash] = {"verdict": verdict, "reason": reason, "judged_at": judged_at, "item": name}
            added += old is None
            replaced += old is not None
    for name, item, valid, found in checked:  # pass 2: what is still wrong, now that every item is merged
        absent = [rid for rid, h in sorted(item["remarks"].items()) if rid not in valid and h not in cache]
        if absent:
            missing.append(f"{name}: no valid verdict for {', '.join(absent)}")
        for rid, text in found:
            if rid is not None and rid not in valid and item["remarks"][rid] in cache:
                continue  # invalid here, but judged in a later item
            if rid is None and not valid and all(h in cache for h in item["remarks"].values()):
                continue  # unusable file, but every remark has a verdict from another item
            (notes if "no reason" in text else problems).append(text)
    known = set(mapping["items"])
    for path in sorted(verdicts.glob("item-*.json")):
        if path.stem not in known:
            notes.append(f"{path.name}: no such item in {jc.MAP_NAME} (ignored)")

    jc.write_json(bench / jc.CACHE_NAME, cache)
    counts = Counter(v["verdict"] for v in cache.values())
    print(f"items: {len(mapping['items'])}; with a verdict file: {files}; waiting for one: {len(waiting)}")
    print(f"cache: {len(cache)} verdicts (+{added} new, {replaced} replaced, {kept} already there"
          f"{f', {differing} of them differ' if differing else ''}): "
          + ", ".join(f"{v} {counts.get(v, 0)}" for v in jc.VERDICTS))
    if waiting:
        shown = ", ".join(waiting[:12]) + (" ..." if len(waiting) > 12 else "")
        print(f"waiting: {shown}")
    for line in notes:
        print("NOTE:", line)
    for line in problems:
        print("INVALID:", line)
    for line in missing:
        print("MISSING:", line)
    if missing or problems:
        print("-> run judge_prep.py again: remarks without a verdict go into a new item.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
