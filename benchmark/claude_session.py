"""Benchmark a Claude Code session (e.g. Sonnet 5.5) on the same captured PR-Agent prompts as the local models.

    python3 -B claude_session.py prep                 # anonymised inputs for the session, map kept here
    python3 -B claude_session.py assemble <label> [answers-folder-name]   # default answers; e.g. answers-xhigh

prep writes sonnet-review (next to this script)/inputs/case-NNN.md (shuffled order, no case names: names such as
"path-traversal" would give the bug away; the local models never saw them) and an empty answers/ folder. The map
case-NNN -> (set, case) stays in llm-bench/claude_map.json, outside the session's folder, as do the answer keys.
assemble reads answers/case-NNN.txt and writes one result file per set: results/<label>.json (easy set),
results/hard/<label>.json, results/sec/<label>.json, results/cve/<label>.json; then run score.sh, score_hard.sh,
score_sec.sh, score_cve.sh as usual. Speed, GPU and energy columns stay empty (cloud model).
"""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(__file__).resolve().parent / "sonnet-review"
MAP = HERE / "claude_map.json"
SETS = {"easy": ("prompts", "results"), "hard": ("prompts_hard", "results/hard"),
        "sec": ("prompts_sec", "results/sec"), "cve": ("prompts_cve", "results/cve")}


def prep():
    items = [(s, p.stem) for s, (d, _) in SETS.items() for p in sorted((HERE / d).glob("*.json"))]
    random.Random(20261205).shuffle(items)
    (OUT / "inputs").mkdir(parents=True, exist_ok=True)
    (OUT / "answers").mkdir(parents=True, exist_ok=True)
    mapping = {}
    for i, (s, name) in enumerate(items, 1):
        cid = f"case-{i:03d}"
        mapping[cid] = [s, name]
        msgs = json.loads((HERE / SETS[s][0] / f"{name}.json").read_text())["messages"]
        system = next(m["content"] for m in msgs if m["role"] == "system")
        user = next(m["content"] for m in msgs if m["role"] == "user")
        (OUT / "inputs" / f"{cid}.md").write_text(
            "=== SYSTEM MESSAGE (your instructions) ===\n" + system.strip() +
            "\n\n=== USER MESSAGE (the pull request to review) ===\n" + user.strip() + "\n")
    MAP.write_text(json.dumps(mapping, indent=1))
    print(len(items), "inputs in", OUT / "inputs")


def assemble(label, folder="answers"):
    mapping = json.loads(MAP.read_text())
    per_set = {s: {} for s in SETS}
    missing = []
    for cid, (s, name) in sorted(mapping.items()):
        f = OUT / folder / f"{cid}.txt"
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
    if sys.argv[1:2] == ["prep"]:
        prep()
    elif sys.argv[1:2] == ["assemble"] and len(sys.argv) in (3, 4):
        assemble(*sys.argv[2:4])
    else:
        sys.exit(__doc__)
