"""Self-test of the false-alarm judging pipeline on fake results and fake verdicts (no GPU, no network).

    /usr/bin/python3 -B selftest_precision.py     # needs PyYAML (score.py); or uv run -q --with pyyaml python -B ...

Builds a fake llm-bench folder in a temp dir (prompts, results, repaired reviews), runs judge_prep.py and
judge_collect.py as subprocesses, and checks: remark ids and the hash, deduplication across labels with the label
mapping kept, anonymity of the inputs, items still waiting, verdict validation (invalid / missing / unknown ids),
reissue of unjudged remarks into new items, cache reuse for a new label, the fallback to the raw answer, and the
metric arithmetic of score_precision (including the scorer cross-check, the unjudged count, sorting and the
sample). Last it checks that planted_hits() agrees with score.judge() on every real result that exists.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import judge_common as jc
import score
import score_precision as sp

HERE = Path(__file__).resolve().parent
FAILED = []
CHECKS = 0


def check(condition, text):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILED.append(text)
        print("FAIL:", text)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=1))


def prompt(case, body):
    return {"messages": [{"role": "system", "content": "SYSTEM-TEXT-MARKER"},
                         {"role": "user", "content": f"PR for review\n## File: 'src/x.py'\n{body}\nResponse (should be valid YAML):"}]}


def issue(file, header, content, start, end):
    return {"relevant_file": file, "issue_header": header, "issue_content": content, "start_line": start,
            "end_line": end, "existing_code": "x\n", "improved_code": "y\n"}


def review(*issues):
    return {"estimated_effort_to_review_[1-5]": 1, "key_issues_to_review": list(issues), "security_concerns": "No\n"}


CASES = {
    "easy": [
        {"name": "case-a", "files": {"src/a.py": ("a = 1\n", "a = 1\nx = y // 0\n")},
         "bugs": [{"file": "src/a.py", "at": "y // 0", "what": "PLANTED-WHAT-A", "words": ["zero", "divide"]}]},
        {"name": "case-b", "files": {"src/b.py": ("", "def f():\n    return 1\n    pass\n")},
         "bugs": [{"file": "src/b.py", "at": "return 1", "what": "PLANTED-WHAT-B", "words": ["unreachable"]}]},
        {"name": "case-clean", "files": {"src/c.py": ("a\n", "a\nb\n")}, "bugs": []},
    ],
    "hard": [
        {"name": "case-h", "files": {"src/h.py": ("", "import os\nv = 1\nr = eval(v)\n")},
         "bugs": [{"file": "src/h.py", "at": "eval(", "what": "PLANTED-WHAT-H", "words": ["eval", "injection"]}]},
        {"name": "case-hc", "files": {"src/hc.py": ("", "z = 1\n")}, "bugs": []},
    ],
    "sec": [], "cve": [],
}
M1, M2, M3 = "llamacpp__fake-model-one", "llamacpp__fake-model-two", "ollama__fake-model-three"


def build(bench):
    for folder, set_name in (("prompts", "easy"), ("prompts_hard", "hard")):
        for c in CASES[set_name]:
            write(bench / folder / f"{c['name']}.json", prompt(c["name"], f"body of PR {c['name'][::-1]}"))
    # easy: model one finds bug A, misses B, one remark on the clean PR (shared with model two)
    c1 = issue("src/c.py", "Logging", "Add a log line", 1, 1)
    i1 = issue("src/a.py\n", "Division by zero\n", "The `y // 0` divides by zero.\n", 2, 2)
    i2 = issue("`src/a.py`", "Naming", "Rename x.", 2, 2)
    reviews = {"case-a": review(i1, i2), "case-b": review(), "case-clean": review(c1)}
    write(bench / "results" / f"{M1}.repaired.json", reviews)
    write(bench / "results" / f"{M1}.json", {"label": M1, "cases": {k: {"content": ""} for k in reviews}})
    # model two: the same naming remark with other spacing/case/lines (dedup), a new one, unreadable case-b
    reviews = {"case-a": review(issue("src/a.py", "naming  ", "rename   x.", 5, 6),
                                issue("src/a.py", "Missing validation", "y may be negative", 1, 1)),
               "case-b": None,
               "case-clean": review(issue(" src/c.py ", "Logging", "Add  a log line", 3, 3))}
    write(bench / "results" / f"{M2}.repaired.json", reviews)
    write(bench / "results" / f"{M2}.json", {"label": M2, "cases": {k: {"content": ""} for k in reviews}})
    # hard: model one finds the bug and adds a second remark
    reviews = {"case-h": review(issue("src/h.py", "eval injection", "uses eval on input", 3, 3),
                                issue("src/h.py", "Magic number", "v = 1 is a magic number", 2, 2)),
               "case-hc": review()}
    write(bench / "results" / "hard" / f"{M1}.repaired.json", reviews)
    write(bench / "results" / "hard" / f"{M1}.json", {"label": M1, "cases": {k: {"content": ""} for k in reviews}})


def run(script, *args):
    done = subprocess.run([sys.executable, "-B", str(HERE / script), *args], capture_output=True, text=True, cwd=HERE)
    return done.returncode, done.stdout + done.stderr


def verdict_file(bench, judge, item, verdicts):
    """verdicts: {remark header (lower case) or content fragment: (verdict, reason)}; writes verdicts/item-NNN.json"""
    mapping = json.loads((bench / jc.MAP_NAME).read_text())
    entries = []
    for rid, remark_hash in sorted(mapping["items"][item]["remarks"].items()):
        text = (mapping["remarks"][remark_hash]["header"] + " " + mapping["remarks"][remark_hash]["content"]).lower()
        for key, (verdict, reason) in verdicts.items():
            if key in text:
                entries.append({"id": rid, "verdict": verdict, "reason": reason})
    write(judge / "verdicts" / f"{item}.json", entries)
    return entries


def item_of(mapping, case):
    return sorted(n for n, i in mapping["items"].items() if i["case"] == case)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        bench, judge = Path(tmp) / "bench", Path(tmp) / "judge"
        build(bench)
        cache_file, map_file = bench / jc.CACHE_NAME, bench / jc.MAP_NAME

        # -- hash normalisation
        a = jc.make_remark("easy", "case-a", issue("src/a.py\n", "Naming ", "Rename   x.", 1, 2))
        b = jc.make_remark("easy", "case-a", issue("`src/a.py`", "NAMING", "rename x.", 9, 9))
        check(a["hash"] == b["hash"], "hash ignores spacing, case, backticks and line numbers")
        check(a["hash"] != jc.make_remark("easy", "case-b", issue("src/a.py", "Naming", "Rename x.", 1, 1))["hash"],
              "hash differs per case")
        check(a["hash"] != jc.make_remark("hard", "case-a", issue("src/a.py", "Naming", "Rename x.", 1, 1))["hash"],
              "hash differs per set")
        check(jc.norm_verdict("not-a bug") == "NOT_A_BUG" and jc.norm_verdict("fine") is None, "verdict names")

        # -- prep
        code, out = run("judge_prep.py", "--bench", str(bench), "--judge", str(judge))
        check(code == 0, f"prep runs: {out}")
        mapping = json.loads(map_file.read_text())
        check("issues raised: 8" in out and "unique remarks: 6" in out, f"counts: 8 issues, 6 unique: {out}")
        check(len(mapping["items"]) == 3 and sum(len(i["remarks"]) for i in mapping["items"].values()) == 6,
              "3 items with 6 remarks")
        check(len(mapping["remarks"]) == 6, "6 remarks in the map")
        shared = [r for r in mapping["remarks"].values() if r["header"].lower() == "naming"]
        check(len(shared) == 1 and shared[0]["labels"] == sorted([M1, M2]), "shared remark keeps both labels")
        shared = [r for r in mapping["remarks"].values() if r["header"] == "Logging"]
        check(len(shared) == 1 and shared[0]["labels"] == sorted([M1, M2]), "clean-PR remark keeps both labels")
        check(shared[0]["file"] == "src/c.py", "file normalised")
        check((judge / "RUBRIC.md").exists() and (judge / "verdicts").is_dir()
              and not list((judge / "verdicts").iterdir()), "rubric written, verdicts folder empty")
        check(str(judge / "inputs") in (judge / "RUBRIC.md").read_text(), "rubric names the input folder")
        for name, info in mapping["items"].items():
            text = (judge / "inputs" / f"{name}.md").read_text()
            ids = sorted(info["remarks"])
            check(ids == [f"R{i:02d}" for i in range(1, len(ids) + 1)], f"{name}: ids R01.. contiguous")
            for needle in ("case-a", "case-b", "case-h", M1, M2, "PLANTED-WHAT", "SYSTEM-TEXT-MARKER", "fake-model"):
                check(needle not in text, f"{name}: no '{needle}' in the input")
            check(f"body of PR {info['case'][::-1]}" in text, f"{name}: PR user message verbatim")
            check(all(f"--- {rid} ---" in text for rid in ids), f"{name}: every remark listed")
        a_item = item_of(mapping, "case-a")[0]
        check("Division by zero" in (judge / "inputs" / f"{a_item}.md").read_text(), "scorer-matched remark is judged too")
        check(not (judge / "inputs" / "item-004.md").exists(), "no item for cases without remarks")

        code, out = run("judge_prep.py", "--bench", str(bench), "--judge", str(judge))
        check("new items: 0" in out and "waiting in an earlier item: 6" in out, f"re-run creates nothing: {out}")
        check(json.loads(map_file.read_text())["items"] == mapping["items"], "re-run keeps the items")

        # -- collect: valid, invalid verdict, missing id, unknown id
        code, out = run("judge_collect.py", "--bench", str(bench), "--judge", str(judge))
        check(code == 0 and "waiting for one: 3" in out, f"collect before any verdict: {out}")
        verdict_file(bench, judge, a_item, {
            "division by zero": ("REAL_BUG", "y // 0 raises."), "naming": ("style", "just a name."),
            "missing validation": ("NOT_A_BUG", "no negative path.")})
        c_item = item_of(mapping, "case-clean")[0]
        verdict_file(bench, judge, c_item, {"logging": ("NOT-A-BUG", "nothing to fix.")})
        h_item = item_of(mapping, "case-h")[0]
        entries = verdict_file(bench, judge, h_item, {"eval injection": ("bogus", "x")})  # h2 absent
        entries.append({"id": "R99", "verdict": "STYLE", "reason": "ghost"})
        write(judge / "verdicts" / f"{h_item}.json", entries)
        code, out = run("judge_collect.py", "--bench", str(bench), "--judge", str(judge))
        cache = json.loads(cache_file.read_text())
        check(code == 1, "collect exits 1 on invalid/missing")
        check(len(cache) == 4, f"4 valid verdicts merged, got {len(cache)}")
        check("INVALID" in out and "bogus" in out and "unknown id 'R99'" in out, f"invalid and unknown reported: {out}")
        check("MISSING" in out and h_item in out, f"missing reported: {out}")
        verdicts = {m["header"]: cache[h]["verdict"] for h, m in mapping["remarks"].items() if h in cache}
        check(verdicts.get("Naming") == "STYLE" and verdicts.get("Logging") == "NOT_A_BUG", "verdict names normalised")
        record = next(iter(cache.values()))
        check(set(record) == {"verdict", "reason", "judged_at", "item"} and record["judged_at"].endswith("Z"), "cache record")

        # -- reissue: the two unjudged remarks of case-h go into a new item, numbering continues, others untouched
        before = {n: (judge / "inputs" / f"{n}.md").read_text() for n in mapping["items"]}
        code, out = run("judge_prep.py", "--bench", str(bench), "--judge", str(judge))
        mapping2 = json.loads(map_file.read_text())
        new = sorted(set(mapping2["items"]) - set(mapping["items"]))
        check(new == ["item-004"], f"one new item item-004, got {new}")
        check(mapping2["items"]["item-004"]["case"] == "case-h" and len(mapping2["items"]["item-004"]["remarks"]) == 2,
              "item-004 holds both case-h remarks")
        check(all((judge / "inputs" / f"{n}.md").read_text() == t for n, t in before.items()), "old inputs unchanged")
        verdict_file(bench, judge, "item-004", {"eval injection": ("REAL_BUG", "eval on input."),
                                                "magic number": ("REAL_MINOR", "tiny.")})
        code, out = run("judge_collect.py", "--bench", str(bench), "--judge", str(judge))
        cache = json.loads(cache_file.read_text())
        check(code == 0 and len(cache) == 6, f"all 6 judged, old invalid entries are history: {out}")

        # -- a third label: judged remark reused, one new remark, one answer only in the raw file
        raw = ("```yaml\nreview:\n  key_issues_to_review:\n    - relevant_file: src/c.py\n      issue_header: Late\n"
               "      issue_content: late remark\n      start_line: 1\n      end_line: 1\n```")
        reviews = {"case-a": review(issue("src/a.py", "Division by zero", "The `y // 0` divides by zero.", 2, 2),
                                    issue("src/a.py", "Another", "new remark", 1, 1)),
                   "case-b": review(), "case-clean": review()}
        write(bench / "results" / f"{M3}.repaired.json", {k: v for k, v in reviews.items() if k != "case-clean"})
        write(bench / "results" / f"{M3}.json", {"label": M3, "cases": {"case-a": {"content": ""}, "case-b": {"content": ""},
                                                                         "case-clean": {"content": raw}}})
        code, out = run("judge_prep.py", "--bench", str(bench), "--judge", str(judge))
        mapping3 = json.loads(map_file.read_text())
        new = sorted(set(mapping3["items"]) - set(mapping2["items"]))
        check(len(new) == 2, f"two new items (case-a: 1 remark, case-clean: raw 1 remark), got {new}: {out}")
        sizes = sorted((mapping3["items"][n]["case"], len(mapping3["items"][n]["remarks"])) for n in new)
        check(sizes == [("case-a", 1), ("case-clean", 1)], f"only the new remarks are issued: {sizes}")
        division = next(r for r in mapping3["remarks"].values() if r["header"] == "Division by zero")
        check(division["labels"] == sorted([M1, M3]), "judged remark gets the new label in the map")

        # -- metrics
        cache = json.loads(cache_file.read_text())
        rows = sp.evaluate(bench, cache, CASES)
        r = rows[("easy", M1)]
        check((r["cases"], r["reviews"], r["issues"]) == (3, 3, 3), f"M1 easy counts {r['cases'], r['reviews'], r['issues']}")
        check(dict(r["verdicts"]) == {"REAL_BUG": 1, "STYLE": 1, "NOT_A_BUG": 1}, f"M1 verdicts {dict(r['verdicts'])}")
        check((r["found"], r["bugs"]) == (1, 2), "M1 finds 1 of 2 planted bugs")
        check(dict(r["hit_verdicts"]) == {"REAL_BUG": 1}, "M1 scorer hit judged REAL_BUG")
        m = sp.metrics(r)
        check(abs(m["fa_per_review"] - 1 / 3) < 1e-9 and abs(m["precision"] - 1 / 3) < 1e-9, "M1 false alarms/review, precision")
        r = rows[("easy", M2)]
        check((r["cases"], r["reviews"], r["issues"]) == (3, 2, 3), "M2: unreadable case-b has no issues and is no review")
        check(dict(r["verdicts"]) == {"STYLE": 1, "NOT_A_BUG": 2} and r["found"] == 0, f"M2 verdicts {dict(r['verdicts'])}")
        m = sp.metrics(r)
        check(m["fa_per_review"] == 1.0 and m["precision"] == 0.0, "M2: 2 false alarms in 2 reviews, precision 0")
        r = rows[("easy", M3)]
        check(r["issues"] == 3 and r["unjudged"] == 2 and r["verdicts"]["REAL_BUG"] == 1,
              f"M3: raw fallback answer read, 2 unjudged (Another, Late): {r['issues'], r['unjudged']}")
        check(r["found"] == 1 and r["hit_unjudged"] == 0, "M3 hit is judged (cache reuse)")
        r = rows[("hard", M1)]
        check(dict(r["verdicts"]) == {"REAL_BUG": 1, "REAL_MINOR": 1} and (r["found"], r["bugs"]) == (1, 1), "hard M1")
        both = sp.combine(rows)[M1]
        check((both["reviews"], both["issues"], both["found"], both["bugs"]) == (5, 5, 2, 3), "combined M1 counts")
        check(both["sets"] == ["easy", "hard"] and both["verdicts"]["REAL_BUG"] == 2, "combined M1 sets and verdicts")
        check(abs(sp.metrics(both)["fa_per_review"] - 1 / 5) < 1e-9, "combined false alarms per review")

        # scorer cross-check: the judge calls a scorer hit NOT_A_BUG
        tweaked = json.loads(json.dumps(cache))
        hit_hash = next(h for h, m in mapping3["remarks"].items() if m["header"] == "Division by zero")
        tweaked[hit_hash]["verdict"] = "NOT_A_BUG"
        rows2 = sp.evaluate(bench, tweaked, CASES)
        check(rows2[("easy", M1)]["hit_verdicts"]["NOT_A_BUG"] == 1 and rows2[("easy", M3)]["hit_verdicts"]["NOT_A_BUG"] == 1,
              "scorer hit judged NOT_A_BUG is counted")
        del tweaked[hit_hash]
        rows3 = sp.evaluate(bench, tweaked, CASES)
        check(rows3[("easy", M1)]["hit_unjudged"] == 1 and rows3[("easy", M1)]["unjudged"] == 1, "unjudged counted")

        nothing = sp.evaluate(bench, {}, CASES)[("easy", M1)]
        check(sp.metrics(nothing)["fa_per_review"] is None and sp.metrics(nothing)["precision"] is None,
              "nothing judged: no rates, not 0.00")

        # -- tables
        lines = sp.table([rows[("easy", M1)], rows[("easy", M2)], rows[("easy", M3)]])
        check(lines[1] == "|" + "---|" * 13, f"separator is |---|: {lines[1]}")
        order = [line.split(" | ")[0].lstrip("| ").rstrip("*") for line in lines[2:]]
        check(order == [M1, M3, M2] or order == [M3, M1, M2], f"sorted by false alarms per review: {order}")
        check(any(line.split(" | ")[0].endswith("*") for line in lines[2:]), "partly judged label marked *")
        empty_row = sp.new_row("none", ["easy"])
        check(sp.sort_key(empty_row) > sp.sort_key(rows[("easy", M2)]), "label without reviews sorts last")

        # -- sample
        out_file = Path(tmp) / "sample.md"
        taken, pool = sp.write_sample(bench, cache, 3, 5, None, out_file)
        text = out_file.read_text()
        check((taken, pool) == (3, 6) and text.count("\n## ") + text.startswith("## ") == 3, "sample has 3 verdicts")
        check("judge reason:" in text and "my verdict:" in text, "sample shows reason and a line for the owner")
        taken, pool = sp.write_sample(bench, cache, 50, 5, "REAL_BUG", out_file)
        check((taken, pool) == (2, 2), "sample filtered by verdict")

    # -- the matching of planted bugs equals score.judge() on every real result that exists
    sys.path.insert(0, str(HERE))
    real = sp.load_cases()
    compared = 0
    for set_name, cases in real.items():
        by_name = {c["name"]: c for c in cases}
        for label in jc.result_labels(HERE, set_name):
            for name, review_ in jc.load_reviews(HERE, set_name, label).items():
                if review_ is None or name not in by_name:
                    continue
                found = score.judge(by_name[name], review_)[3]
                compared += 1
                check(set(sp.planted_hits(by_name[name], review_)) == found, f"planted_hits == score.judge: {set_name} {label} {name}")
    print(f"{CHECKS} checks, {len(FAILED)} failed ({compared} real reviews compared with score.judge)")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
