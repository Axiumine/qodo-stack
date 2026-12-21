"""Claude Code reference runs (e.g. Sonnet 5.5) on the newer tracks, one batch at a time. Same method as claude_session.py.

    python3 -B claude_batch.py prep <batch> <set> [<set> ...]        # sets: cve2 realhist fp bugfix
    python3 -B claude_batch.py assemble <batch> <label> <answers-folder>

prep writes sonnet-review (next to this script)/<batch>/inputs/case-NNN.md (shuffled, no case names: they give the bug away)
and empty answers-medium/ and answers-xhigh/ folders next to it; the map case-NNN -> (set, case) stays in
llm-bench/claude_map_<batch>.json, outside the reviewers' folder, as do the answer keys.
assemble reads <batch>/<answers-folder>/case-NNN.txt and writes results/<set>/<label>.json per set (bench.py format), to be scored
with score_<set>.sh and judged like any other run. No speed or energy columns (cloud model).
"""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(__file__).resolve().parent / "sonnet-review"
SETS = {"cve2": ("prompts_cve2", "results/cve2"), "realhist": ("prompts_realhist", "results/realhist"),
        "fp": ("prompts_fp", "results/fp"), "bugfix": ("prompts_bugfix", "results/bugfix")}


def prep(batch, sets):
    base = OUT / batch
    if (base / "inputs").exists():
        sys.exit(f"{base / 'inputs'} exists already: use a new batch name")
    items = [(s, p.stem) for s in sets for p in sorted((HERE / SETS[s][0]).glob("*.json"))]
    random.Random(f"{batch}-20261205").shuffle(items)
    (base / "inputs").mkdir(parents=True)
    for effort in ("medium", "xhigh"):
        (base / f"answers-{effort}").mkdir()
    mapping = {}
    for i, (s, name) in enumerate(items, 1):
        cid = f"case-{i:03d}"
        mapping[cid] = [s, name]
        msgs = json.loads((HERE / SETS[s][0] / f"{name}.json").read_text())["messages"]
        system = next(m["content"] for m in msgs if m["role"] == "system")
        user = next(m["content"] for m in msgs if m["role"] == "user")
        (base / "inputs" / f"{cid}.md").write_text(
            "=== SYSTEM MESSAGE (your instructions) ===\n" + system.strip() +
            "\n\n=== USER MESSAGE (the pull request to review) ===\n" + user.strip() + "\n")
    (HERE / f"claude_map_{batch}.json").write_text(json.dumps(mapping, indent=1))
    print(len(items), "inputs in", base / "inputs")


def assemble(batch, label, folder):
    mapping = json.loads((HERE / f"claude_map_{batch}.json").read_text())
    sets = sorted({s for s, _ in mapping.values()})
    per_set = {s: {} for s in sets}
    missing = []
    for cid, (s, name) in sorted(mapping.items()):
        f = OUT / batch / folder / f"{cid}.txt"
        if f.exists() and f.read_text().strip():
            per_set[s][name] = {"content": f.read_text(), "finish": "stop"}
        else:
            per_set[s][name] = {"error": "no answer"}
            missing.append(cid)
    for s, cases in per_set.items():
        d = HERE / SETS[s][1]
        d.mkdir(parents=True, exist_ok=True)
        result = {"label": label, "model": label, "extra": {"harness": "Claude Code session"}, "cases": cases}
        (d / f"{label}.json").write_text(json.dumps(result, indent=1))
        print(s, len(cases), "cases ->", d / f"{label}.json")
    print("missing answers:", missing or "none")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "prep" and all(s in SETS for s in a[2:]):
        prep(a[1], a[2:])
    elif len(a) == 4 and a[0] == "assemble":
        assemble(*a[1:])
    else:
        sys.exit(__doc__)
