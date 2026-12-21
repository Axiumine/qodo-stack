"""Read-only: fetch the commit details (file list and patches) of a sample of the bug-fix candidates.

    python3 -I bugfix_fetch_details.py CANDIDATES_JSON DEST_DIR [PER_REPO=4] [MAX=330] [REPO_REGEX]

CANDIDATES_JSON = output of bugfix_find_candidates.py. Per repository the PER_REPO best candidates are taken (issue reference first,
then random with seed 5), then at most MAX overall. DEST_DIR/<owner>__<name>__<sha7>.json = REST commits/<sha>.
Stops (sleeps) while fewer than 700 core requests are left. Nothing is executed.
"""
import json
import os
import random
import re
import subprocess
import sys
import time

cand_file, dest = sys.argv[1:3]
per_repo = int(sys.argv[3]) if len(sys.argv) > 3 else 4
limit = int(sys.argv[4]) if len(sys.argv) > 4 else 330
repo_filter = re.compile(sys.argv[5]) if len(sys.argv) > 5 else None
rows = json.load(open(cand_file))
rng = random.Random(5)
by_repo = {}
for row in rows:
    if repo_filter and not repo_filter.search(row["repo"]):
        continue
    by_repo.setdefault(row["repo"], []).append(row)
picked = []
for repo, items in by_repo.items():
    rng.shuffle(items)
    items.sort(key=lambda r: not r["issue_ref"])
    picked += items[:per_repo]
rng.shuffle(picked)
picked = picked[:limit]
print("fetching", len(picked), flush=True)


def wait():
    run = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core | [.remaining,.reset]|@tsv"], capture_output=True, text=True)
    remaining, reset = (int(x) for x in run.stdout.split())
    if remaining < 700:
        time.sleep(max(5, reset - time.time() + 5))


for n, row in enumerate(picked):
    name = row["repo"].replace("/", "__") + "__" + row["sha"][:7] + ".json"
    path = os.path.join(dest, name)
    if os.path.exists(path):
        continue
    if n % 25 == 0:
        wait()
    for attempt in range(3):
        run = subprocess.run(["gh", "api", f"repos/{row['repo']}/commits/{row['sha']}"], capture_output=True, text=True, timeout=120)
        if not run.returncode:
            detail = json.loads(run.stdout)
            detail["_candidate"] = {k: row[k] for k in ("repo", "date", "headline", "body", "issue_ref")}
            open(path, "w").write(json.dumps(detail))
            break
        time.sleep(3 * (attempt + 1))
print("done")
