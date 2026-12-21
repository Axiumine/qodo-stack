"""Stage 1 and 2 of the real-history track: change units of every clone, and SZZ blame of the fix units.

    python3 -B realhist_units.py units     # _work/units/<repo>.json
    python3 -B realhist_units.py szz       # _work/szz/<repo>.json

The outputs hold commit subjects and file names of the cloned repositories: they stay in BENCH_HISTORY_CLONES/_work.

A change unit is one first-parent commit of the default branch: a merge commit (= a pull request or a local branch
merge, diff = first parent..merge) or a direct commit. Dependabot and bot units are dropped. unit_of[commit] maps every
commit of a merged branch to its merge commit, so a blamed line can be traced to the pull request that brought it.
"""

import concurrent.futures
import json
import re
import sys

from realhist_lib import BOT_AUTHOR, CLONES, WORK, blob, file_class, git

DEPS_SUBJECT = re.compile(r"^(🤖 )?(chore|build|ci)\(deps|^Bump |dependabot|^deps(\(|:)", re.I)
# any unit that smells like a repair: used to rule a unit OUT of the clean set, so it is broad on purpose
FIXISH = re.compile(
    r"\b(fix(es|ed|ing)?|bug(fix)?|hotfix|regress\w*|revert\w*|repair\w*|patch(es|ed)?|correct(s|ed|ion|ly)?|"
    r"resolve[sd]?|broken|breaks?|crash\w*|wrong|incorrect\w*|leak\w*|race|flak\w+|workaround|oops|typo|"
    r"follow[- ]?up|loose ends?|mistake|forgot\w*|missing|restore[sd]?|undo|rollback|stale|off[- ]by[- ]one)\b", re.I)
# a repair of a real defect in product code (bug-case candidates): conventional fix type, fix/ branch, or a Fix title
BUGFIX = re.compile(r"^(🤖 )?(fix|bugfix|hotfix)(\([^)]*\))?!?:|(^|[\s/'])(fix|bugfix|hotfix)[/-]|^(🤖 )?(fix|hotfix|bugfix|revert)\b",
                    re.I)
NOT_A_PRODUCT_BUG = re.compile(
    r"\b(lint\w*|format\w*|typos?|docs?|readme|changelog|dependabot|deps?|lockfile|flak\w+|prettier|eslint|mypy|ruff|"
    r"sarif|scorecard|codeql|qodana|knip|stryker|pre-commit|badges?|spelling|comment|gitnexus|mutation|coverage|"
    r"release[- ]notes?|renovate|yarn\.lock|package-lock|nightly|health score)\b", re.I)


def parse_merge_branch(subject, body):
    m = re.search(r"Merge pull request #(\d+) from [^/\s]+/(\S+)", subject)
    if m:
        return int(m.group(1)), m.group(2)
    m = re.search(r"\(#(\d+)\)\s*$", subject)
    if m:
        return int(m.group(1)), None
    m = re.search(r"merge ([\w./-]+)", subject, re.I)
    if m:
        return None, m.group(1)
    m = re.search(r"Merge branch '([^']+)'", subject)
    if m:
        return None, m.group(1)
    return None, None


def numstat(repo, base, sha):
    out = git(repo, "diff", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", base, sha)
    files = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        a, d, path = parts
        files.append({"path": path, "added": None if a == "-" else int(a), "deleted": None if d == "-" else int(d)})
    return files


def units_of(repo, pr_titles):
    fmt = "%H%x1f%P%x1f%cI%x1f%an%x1f%s%x1f%b%x1e"
    out = git(repo, "log", "--first-parent", "--reverse", f"--format={fmt}", "HEAD")
    units, unit_of = [], {}
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        sha, parents, date, author, subject, body = rec.split("\x1f")
        parents = parents.split()
        pr, branch = parse_merge_branch(subject, body)
        first_body = body.strip().splitlines()[0] if body.strip() else ""
        if re.match(r"(?i)(co-authored-by|signed-off-by|#|conflicts|\s*$)", first_body):
            first_body = ""
        title = pr_titles.get(pr) or (first_body if len(parents) > 1 and first_body else subject)
        unit = {"repo": repo, "sha": sha, "parents": parents, "date": date, "author": author, "subject": subject,
                "title": title, "pr": pr, "branch": branch, "kind": "merge" if len(parents) > 1 else "commit"}
        unit["bot"] = bool(BOT_AUTHOR.search(author) or DEPS_SUBJECT.search(subject) or DEPS_SUBJECT.search(title)
                           or (branch or "").startswith("dependabot/"))
        unit_of[sha] = sha
        if len(parents) > 1:
            for member in git(repo, "rev-list", parents[1], f"^{parents[0]}").split():
                unit_of.setdefault(member, sha)
            authors = git(repo, "log", "--format=%an", parents[1], f"^{parents[0]}").split("\n")
            unit["member_authors"] = sorted({a for a in authors if a})
            unit["members"] = len(authors) - 1
        else:
            unit["member_authors"] = [author]
            unit["members"] = 0
        units.append(unit)
    return units, unit_of


def fill_files(repo, units):
    def work(unit):
        if not unit["parents"]:
            unit["files"] = []
            return
        unit["files"] = numstat(repo, unit["parents"][0], unit["sha"])
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        list(pool.map(work, units))


def stage_units():
    (WORK / "units").mkdir(parents=True, exist_ok=True)
    for repo_dir in sorted(CLONES.iterdir()):
        if repo_dir.name.startswith("_") or not repo_dir.is_dir():
            continue
        repo = repo_dir.name
        titles = {}
        meta = WORK / "prs" / f"{repo}.json"
        if meta.exists():
            titles = {p["number"]: p["title"] for p in json.loads(meta.read_text())}
        units, unit_of = units_of(repo, titles)
        fill_files(repo, units)
        for unit in units:
            text = f"{unit['subject']} {unit['title']} {unit['branch'] or ''}"
            unit["fixish"] = bool(FIXISH.search(text))
            unit["bugfix"] = bool(BUGFIX.search(unit["title"]) or BUGFIX.search(unit["subject"])
                                  or (unit["branch"] or "").startswith(("fix/", "hotfix/", "bugfix/")))
            unit["not_product"] = bool(NOT_A_PRODUCT_BUG.search(text))
        (WORK / "units" / f"{repo}.json").write_text(json.dumps({"units": units, "unit_of": unit_of}))
        print(repo, len(units), sum(u["bugfix"] for u in units), "fix units")


# ---------------------------------------------------------------- SZZ
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def hunks_of(repo, base, sha, path):
    """[(old_start, old_count, new_start, new_count, deleted_lines, added_lines)] of the file's diff (zero context)."""
    out = git(repo, "diff", "-U0", "--no-renames", "--no-ext-diff", "--no-textconv", base, sha, "--", path)
    result = []
    for line in out.splitlines():
        m = HUNK.match(line)
        if m:
            a, b = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            c, d = int(m.group(3)), int(m.group(4) if m.group(4) is not None else 1)
            result.append([a, b, c, d, [], []])
        elif result and line.startswith("-") and not line.startswith("---"):
            result[-1][4].append(line[1:])
        elif result and line.startswith("+") and not line.startswith("+++"):
            result[-1][5].append(line[1:])
    return [tuple(h) for h in result]


def squash(text):
    """Text without whitespace, quotes, trailing commas and semicolons: equal for lines that only got re-formatted."""
    return re.sub(r"[\s'\"`,;]", "", text)


COMMENT_LINE = re.compile(r"^\s*(#|//|/\*|\*|\*/|<!--|-->|\"\"\"|\'\'\')|^\s*$")
IMPORT_LINE = re.compile(r"^\s*(import\s|from\s+\S+\s+import\s|(const|let|var)\s+\S+\s*=\s*require\(|export\s+\*\s+from|\}\s*from\s)")


def trivial_line(text, joined_added):
    """True for a changed old line that is a comment, an import, or only re-formatted in the same hunk."""
    if COMMENT_LINE.match(text) or IMPORT_LINE.match(text):
        return True
    flat = squash(text)
    return bool(flat) and flat in joined_added


def blame_range(repo, rev, path, first, last):
    """[(sha, final_line, text)] of the lines first..last at rev, blamed ignoring whitespace (porcelain)."""
    if last < first:
        return []
    out = git(repo, "blame", "--porcelain", "-w", rev, "-L", f"{first},{last}", "--", path)
    rows, current = [], None
    for line in out.splitlines():
        if line.startswith("\t"):
            if current:
                rows.append((current[0], current[1], line[1:]))
            continue
        m = re.match(r"^([0-9a-f]{40}) (\d+) (\d+)", line)
        if m:
            current = (m.group(1), int(m.group(3)))
    return rows


def szz_of_fix(repo, unit, unit_of):
    base = unit["parents"][0]
    touched = []
    for f in unit["files"]:
        path = f["path"]
        if file_class(path) not in ("source", "test", "config"):
            continue
        if f["added"] is None:
            continue
        if blob(repo, base, path) is None:
            continue
        for a, b, c, d, deleted, added in hunks_of(repo, base, unit["sha"], path):
            first = a - 3
            last = (a + 3) if b == 0 else (a + b - 1 + 3)
            joined_added = squash("".join(added))
            substantive = any(len(x.strip()) >= 10 and not COMMENT_LINE.match(x) and not IMPORT_LINE.match(x) for x in added)
            for sha, line_no, text in blame_range(repo, base, path, max(first, 1), last):
                inside = (b > 0 and a <= line_no <= a + b - 1)
                # a pure insertion (a guard, a missing step): the two old lines around the insertion point are its neighbours
                adjacent = bool(b == 0 and substantive and line_no in (a, a + 1))
                touched.append({"file": path, "line": line_no, "commit": sha, "unit": unit_of.get(sha), "changed": inside,
                                "adjacent": adjacent, "trivial": bool(inside and trivial_line(text, joined_added)), "text": text[:300]})
    return touched


def stage_szz():
    (WORK / "szz").mkdir(parents=True, exist_ok=True)
    for repo_dir in sorted(CLONES.iterdir()):
        if repo_dir.name.startswith("_") or not repo_dir.is_dir():
            continue
        repo = repo_dir.name
        data = json.loads((WORK / "units" / f"{repo}.json").read_text())
        units, unit_of = data["units"], data["unit_of"]
        fixes = [u for u in units if u["fixish"] and not u["bot"] and u["parents"]]

        def work(unit):
            return unit["sha"], szz_of_fix(repo, unit, unit_of)
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            result = dict(pool.map(work, fixes))
        (WORK / "szz" / f"{repo}.json").write_text(json.dumps(result))
        print(repo, len(fixes), "fixish units blamed", sum(len(v) for v in result.values()), "lines")


if __name__ == "__main__":
    {"units": stage_units, "szz": stage_szz}[sys.argv[1]]()
