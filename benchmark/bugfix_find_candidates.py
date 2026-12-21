"""Read-only: list candidate bug-fix commits of popular JS/TS/Python/PHP repositories through the GitHub GraphQL API.

    python3 -I bugfix_find_candidates.py REPOS_FILE OUT_JSON [SINCE] [refactor]

REPOS_FILE: one "owner/name" per line (# comments allowed). SINCE: ISO date, default 2025-03-01. With the word "refactor" as 4th argument it lists ordinary refactoring commits instead
(headline with refactor/cleanup/simplify/extract/rename/deduplicate and no fix/bug words): the clean cases of the bug-fix track.
For every repository the history of the default branch since SINCE is read (100 commits per request, at most 5 pages) and a
commit is kept when it has one parent, a "fix"-style headline (no docs/ci/deps/security/revert words), 1-6 changed files and 4-90
changed lines. OUT_JSON = list of {repo, sha, date, headline, body, additions, deletions, files, issue_ref}.
Nothing is downloaded except GraphQL metadata; nothing is executed.
"""
import json
import re
import subprocess
import sys

QUERY = """query($owner:String!,$name:String!,$since:GitTimestamp!,$after:String){repository(owner:$owner,name:$name){
defaultBranchRef{target{... on Commit{history(first:100,since:$since,after:$after){pageInfo{hasNextPage endCursor}
nodes{oid messageHeadline messageBody additions deletions changedFilesIfAvailable committedDate parents{totalCount}}}}}}}}"""
FIX = re.compile(r"\bfix(e[sd])?\b|\bbug ?fix|\bbug\b|\bresolve[sd]?\b|\bcorrect(s|ed)?\b", re.I)
BAD = re.compile(r"secur|vuln|cve|ghsa|xss|ssrf|csrf|traversal|\bdocs?\b|documentation|readme|typo|\bci\b|workflow|lint|deps|dependenc|bump|"
                 r"release|changelog|revert|merge|\btests?\b|flaky|benchmark|\bcomments?\b|spelling|\bformat|snapshot|translation|i18n|"
                 r"\blocale|\btypes?\b only|\bdx\b|\bperf", re.I)
ISSUE = re.compile(r"(fix(es|ed)?|close[sd]?|resolve[sd]?)[: ]+(https://github\.com/[\w.-]+/[\w.-]+/issues/|[\w.-]+/[\w.-]+#|#)\d+|"
                   r"(ticket|ticket-|issue)[ #-]*\d+|fixed #\d+|\bfixes\b.*#\d+|/issues/\d+", re.I)


REFACTOR = re.compile(r"\brefactor|clean ?up|simplif|\bextract|\brename|dedup|\bmove\b|\binline\b|\bsplit\b", re.I)
NOT_REFACTOR = re.compile(r"\bfix|\bbug|crash|regress|revert|\bdocs?\b|deps|bump|release|lint|typo|\bci\b|snapshot|\btests?\b|chore\(", re.I)


def graphql(owner, name, since, after):
    args = ["gh", "api", "graphql", "-f", "query=" + QUERY, "-F", f"owner={owner}", "-F", f"name={name}", "-F", f"since={since}"]
    if after:
        args += ["-F", f"after={after}"]
    run = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if run.returncode:
        raise RuntimeError(run.stderr[:200])
    return json.loads(run.stdout)["data"]["repository"]["defaultBranchRef"]["target"]["history"]


def main():
    repos_file, out_file = sys.argv[1:3]
    since = (sys.argv[3] if len(sys.argv) > 3 else "2025-03-01") + "T00:00:00Z"
    refactor = sys.argv[4:5] == ["refactor"]
    repos = [l.split("#")[0].strip() for l in open(repos_file) if l.split("#")[0].strip()]
    found = []
    for repo in repos:
        owner, name = repo.split("/")
        after, pages, seen, kept = None, 0, 0, 0
        try:
            while pages < 5:
                history = graphql(owner, name, since, after)
                pages += 1
                for node in history["nodes"]:
                    seen += 1
                    files = node["changedFilesIfAvailable"] or 0
                    size = node["additions"] + node["deletions"]
                    head = node["messageHeadline"]
                    wanted = (REFACTOR.search(head) and not NOT_REFACTOR.search(head)) if refactor else (FIX.search(head) and not BAD.search(head))
                    if node["parents"]["totalCount"] == 1 and wanted and 1 <= files <= 6 and 8 <= size <= 90:
                        kept += 1
                        found.append({"repo": repo, "sha": node["oid"], "date": node["committedDate"][:10], "headline": head,
                                      "body": (node["messageBody"] or "")[:600], "additions": node["additions"],
                                      "deletions": node["deletions"], "files": files,
                                      "issue_ref": bool(ISSUE.search(head + "\n" + (node["messageBody"] or "")))})
                if not history["pageInfo"]["hasNextPage"]:
                    break
                after = history["pageInfo"]["endCursor"]
        except Exception as error:  # a missing repository must not stop the run
            print(f"{repo}: {error}", file=sys.stderr)
        print(f"{repo}: {seen} commits, {kept} candidates", flush=True)
    json.dump(found, open(out_file, "w"))
    print(len(found), "candidates ->", out_file)


if __name__ == "__main__":
    main()
