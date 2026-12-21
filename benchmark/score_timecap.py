"""Score versus time limit: what a model delivers if a review has to finish within T seconds.

    /usr/bin/python3 -B score_timecap.py [--sets hard,sec,...] [--label SUBSTRING] [--caps 60,120,300,...]

For every set and label (result file with a .repaired.json) and every time limit T: reviews that took longer than T count as
"no review" (their bugs are not found, their remarks do not count), reviews cut at the output limit are unreadable anyway.
Columns: reviews answered within T, planted bugs found, false alarms (remarks the blind judge calls NOT_A_BUG, from
judge_cache.json), false alarms per answered review, remarks not judged yet. Cloud runs (Claude Code sessions) have no
timings and are skipped. The reader picks the maximum acceptable time per PR from these tables.
"""

import argparse
import statistics
import sys
from pathlib import Path

import judge_common as jc
import score

HERE = Path(__file__).resolve().parent
DEFAULT_CAPS = [60, 120, 300, 600, 900, 1800, 3600]   # 900 = the time limit of one review (15 min)


def load_cache():
    return jc.read_json(HERE / jc.CACHE_NAME, {})


def case_times(set_name, label):
    result = jc.read_json(jc.result_dir(HERE, set_name) / f"{label}.json", {})
    out = {}
    for name, answer in (result.get("cases") or {}).items():
        sec = answer.get("seconds")
        out[name] = (float(sec) if isinstance(sec, (int, float)) else None, answer.get("finish"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", default=",".join(jc.SETS))
    ap.add_argument("--label", default="")
    ap.add_argument("--caps", default=",".join(str(c) for c in DEFAULT_CAPS))
    args = ap.parse_args()
    caps = [int(c) for c in args.caps.split(",") if c]
    cache = load_cache()
    import importlib
    for set_name in [s for s in args.sets.split(",") if s in jc.SETS]:
        cases = {c["name"]: c for c in importlib.import_module(jc.SETS[set_name][0]).CASES}
        rows = []
        for label in jc.result_labels(HERE, set_name):
            if args.label not in label:
                continue
            times = case_times(set_name, label)
            if not any(t is not None for t, _ in times.values()):
                continue  # no timings: a cloud run
            reviews = jc.load_reviews(HERE, set_name, label)
            seconds = sorted(t for t, _ in times.values() if t is not None)
            stats = (f"median {statistics.median(seconds):.0f}s, p90 {seconds[int(0.9 * (len(seconds) - 1))]:.0f}s, "
                     f"max {seconds[-1]:.0f}s, cut {sum(1 for _, f in times.values() if f == 'length')}")
            for cap in caps + [None]:
                answered = found = fa = unjudged = issues = 0
                for name, case in cases.items():
                    review = reviews.get(name)
                    t = times.get(name, (None, None))[0]
                    if review is None or t is None or (cap is not None and t > cap):
                        continue
                    answered += 1
                    hits, _extra, _notes, _set = score.judge(case, review)
                    found += hits
                    for issue in jc.issues_of(review):
                        r = jc.make_remark(set_name, name, issue)
                        issues += 1
                        v = cache.get(r["hash"])
                        verdict = v.get("verdict") if isinstance(v, dict) else v
                        if verdict is None:
                            unjudged += 1
                        elif verdict == "NOT_A_BUG":
                            fa += 1
                rows.append((label, "none" if cap is None else f"{cap}s", f"{answered}/{len(cases)}", found, issues, fa,
                             f"{fa / answered:.2f}" if answered else "-", unjudged, stats if cap is None else ""))
        if not rows:
            continue
        total = sum(len(c["bugs"]) for c in cases.values())
        print(f"\n## {set_name}: score versus time limit (bugs found out of {total})\n")
        print("| label | time limit | reviews answered | bugs found | issues | false alarms | per review | unjudged | times |")
        print("|---|---|---|---|---|---|---|---|---|")
        for row in rows:
            print("| " + " | ".join(str(x) for x in row) + " |")


if __name__ == "__main__":
    sys.exit(main())
