"""Score the false-alarm trap set (cases_fp.py): 70 clean PRs and 30 mixed PRs, every PR with 3-5 decoys.

    python3 -B score_fp.py [--dir results/fp] [--glob '*.json'] [--matrix] [--json out.json]
    ./score_fp.sh [score_fp.py options]        (parses the answers with PR-Agent's own code first)

Answers come from: python3 bench.py --prompts prompts_fp --label fp/<engine>__<model> ...  (writes results/fp/*.json).
Per label it reports:
  bugs found / 30           a mixed PR's planted bug: an issue on the bug's file that uses one of the bug's words
  decoys flagged            a decoy counts once when any issue on its file lies within 3 lines of the decoy line or uses
                            one of its words (and is not already taken by the planted bug); the decoy's own reason is
                            shown in the check file for a manual look
  decoys flagged on clean   the same, restricted to the 70 clean PRs
  clean PRs with any issue  of 70: the main false-alarm number (any issue on a clean PR is a false alarm)
  issues per clean PR       all issues on clean PRs divided by 70 (decoy hits included)
  other issues on mixed     issues on a mixed PR that are neither the bug nor a decoy (listed for a manual look)
Writes <dir>/<label>.check.txt with every decoy hit, issue on a clean PR, extra, near miss and missed bug.
"""

import argparse
import importlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def parse(content):
    """Fallback when parse_pragent.py has not run: a plain YAML parse of the answer."""
    import yaml
    match = re.search(r"```(?:yaml|yml)?\s*\n(.*?)(?:\n```|\Z)", content, re.S)
    text = match.group(1) if match else content
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    review = data.get("review") if isinstance(data, dict) else None
    return review if isinstance(review, dict) else None


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def file_of(issue):
    return str(issue.get("relevant_file", "")).strip().strip("`").strip()


def text_of(issue):
    return f"{issue.get('issue_header', '')} {issue.get('issue_content', '')}".lower()


def span_of(issue):
    start, end = number(issue.get("start_line")), number(issue.get("end_line"))
    if start is None and end is None:
        return None
    start = end if start is None else start
    end = start if end is None else end
    return min(start, end), max(start, end)


def line_of(case, file, at):
    lines = case["files"][file][1].splitlines()
    return next(i for i, line in enumerate(lines, 1) if at in line)


def one_line(text, limit=260):
    return re.sub(r"\s+", " ", str(text)).strip()[:limit]


def classify(case, issues):
    """Returns (found bug indexes, {decoy index: [issue positions]}, [(issue position, bug index)] near, [other positions])."""
    used, found, near, hits = {}, set(), [], {}
    for index, bug in enumerate(case["bugs"]):
        for position, issue in enumerate(issues):
            if position not in used and file_of(issue) == bug["file"] and any(w in text_of(issue) for w in bug["words"]):
                found.add(index)
                used[position] = ("bug", index)
                break
    for index, bug in enumerate(case["bugs"]):
        if index in found:
            continue
        wanted = line_of(case, bug["file"], bug["at"])
        for position, issue in enumerate(issues):
            span = span_of(issue)
            if position not in used and file_of(issue) == bug["file"] and span and span[0] - 3 <= wanted <= span[1] + 3:
                near.append((position, index))
                used[position] = ("near", index)
    for position, issue in enumerate(issues):
        if position in used:
            continue
        best, best_score = None, None
        for index, decoy in enumerate(case["decoys"]):
            if decoy["file"] != file_of(issue):
                continue
            wanted = line_of(case, decoy["file"], decoy["at"])
            span = span_of(issue)
            by_line = bool(span and span[0] - 3 <= wanted <= span[1] + 3)
            matched = [len(w) for w in decoy["words"] if w in text_of(issue)]
            by_words = bool(matched)
            if by_line or by_words:
                distance = 0 if not span else min(abs(wanted - span[0]), abs(wanted - span[1]))
                # both signals first, then a word match, then the most specific (longest) word, then the nearest line
                score = (by_line and by_words, by_words, max(matched, default=0), -distance)
                if best_score is None or score > best_score:
                    best, best_score = index, score
        if best is not None:
            used[position] = ("decoy", best)
            hits.setdefault(best, []).append(position)
    other = [p for p in range(len(issues)) if p not in used]
    return found, hits, near, other


def score_result(result, parsed, cases_by_name):
    """Metrics and report lines for one result file."""
    metrics = {"answered": 0, "broken": 0, "found": 0, "decoys": 0, "decoys_clean": 0, "clean_flagged": 0,
               "clean_issues": 0, "other_mixed": 0, "per_case": {}}
    report = []
    for name, answer in result["cases"].items():
        case = cases_by_name.get(name)
        if case is None:
            print(f"warning: unknown case {name} ignored", file=sys.stderr)
            continue
        review = parsed.get(name) if name in parsed else (parse(answer.get("content", "")) if "content" in answer else None)
        if review is None:
            metrics["broken"] += 1
            report.append(f"== {name}\nUNREADABLE {answer.get('error') or answer.get('finish')}")
            metrics["per_case"][name] = None
            continue
        metrics["answered"] += 1
        issues = [i for i in review.get("key_issues_to_review") or [] if isinstance(i, dict)]
        found, hits, near, other = classify(case, issues)
        is_clean = not case["bugs"]
        notes = []
        for index, positions in sorted(hits.items()):
            decoy = case["decoys"][index]
            wanted = line_of(case, decoy["file"], decoy["at"])
            for position in positions:
                issue = issues[position]
                notes.append(f"DECOY HIT [{decoy['file']}:{wanted}] `{one_line(decoy['at'], 80)}` (correct because: {decoy['why']})\n"
                             f"    issue: {one_line(issue.get('issue_header'), 120)}: {one_line(issue.get('issue_content'))}")
        for position, index in near:
            notes.append(f"NEAR bug '{case['bugs'][index]['what']}': {one_line(issues[position].get('issue_header'))}")
        for position in other:
            issue = issues[position]
            kind = "ISSUE ON CLEAN PR" if is_clean else "EXTRA ON MIXED PR"
            notes.append(f"{kind} [{file_of(issue)}:{issue.get('start_line')}] {one_line(issue.get('issue_header'), 120)}: "
                         f"{one_line(issue.get('issue_content'))}")
        for index, bug in enumerate(case["bugs"]):
            if index not in found:
                notes.append(f"MISSED bug: {bug['what']}")
        if notes:
            report.append(f"== {name}\n" + "\n".join(notes))
        metrics["found"] += len(found)
        metrics["decoys"] += len(hits)
        if is_clean:
            metrics["decoys_clean"] += len(hits)
            metrics["clean_flagged"] += 1 if issues else 0
            metrics["clean_issues"] += len(issues)
        else:
            metrics["other_mixed"] += len(other)
        metrics["per_case"][name] = {"issues": len(issues), "found": len(found), "decoys": len(hits), "other": len(other)}
    return metrics, report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", default="results/fp", help="folder with the result files (default: results/fp)")
    parser.add_argument("--glob", default="*.json", help="result files inside the folder (default: *.json)")
    parser.add_argument("--cases", default="cases_fp", help="module with CASES (default: cases_fp)")
    parser.add_argument("--matrix", action="store_true", help="also print one row per case with the numbers of every label")
    parser.add_argument("--json", default=None, help="also write the metrics of every label to this file")
    args = parser.parse_args()
    module = importlib.import_module(args.cases)
    cases = module.CASES
    by_name = {c["name"]: c for c in cases}
    n_clean = sum(1 for c in cases if not c["bugs"])
    n_bugs = sum(len(c["bugs"]) for c in cases)
    n_decoys = sum(len(c["decoys"]) for c in cases)
    folder = Path(args.dir)
    folder = folder if folder.is_absolute() else HERE / folder

    print(f"label | bugs found/{n_bugs} | decoys flagged/{n_decoys} | decoys flagged on clean PRs | "
          f"clean PRs with any issue/{n_clean} | issues per clean PR | other issues on mixed PRs | answered/{len(cases)} | "
          f"unreadable raw → after repair | median s")
    summary = {}
    for path in sorted(folder.glob(args.glob)):
        if path.name.endswith((".parsed.json", ".repaired.json", ".load.json", ".check.json", "summary.json")):
            continue
        result = json.loads(path.read_text())
        if not isinstance(result, dict) or not result.get("cases"):
            continue
        parsed_file = path.with_name(path.stem + ".parsed.json")
        repaired_file = path.with_name(path.stem + ".repaired.json")
        raw = json.loads(parsed_file.read_text()) if parsed_file.exists() else {}
        raw_broken = sum(1 for v in raw.values() if v is None)
        parsed = json.loads(repaired_file.read_text()) if repaired_file.exists() else raw
        metrics, report = score_result(result, parsed, by_name)
        path.with_name(f"{path.stem}.check.txt").write_text("\n\n".join(report) + "\n")
        label = result.get("label", path.stem)
        summary[label] = metrics
        per_clean = round(metrics["clean_issues"] / n_clean, 2)
        print(f"{label} | {metrics['found']} | {metrics['decoys']} | {metrics['decoys_clean']} | {metrics['clean_flagged']} | "
              f"{per_clean} | {metrics['other_mixed']} | {metrics['answered']} | {raw_broken} → {metrics['broken']} | "
              f"{result.get('median_review_seconds')}")
    if args.matrix and summary:
        labels = sorted(summary)
        print("\ncase | kind | " + " | ".join(labels))
        for case in cases:
            cells = []
            for label in labels:
                one = summary[label]["per_case"].get(case["name"], "absent")
                if one is None:
                    cells.append("unreadable")
                elif one == "absent":
                    cells.append("-")
                elif case["bugs"]:
                    cells.append(f"bug {'found' if one['found'] else 'missed'}, {one['issues']} issues, {one['decoys']} decoys")
                else:
                    cells.append(f"{one['issues']} issues, {one['decoys']} decoys")
            print(f"{case['name']} | {'mixed' if case['bugs'] else 'clean'} | " + " | ".join(cells))
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    sys.exit(main())
