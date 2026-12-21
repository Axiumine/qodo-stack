"""Read-only: fetch commit details for a sample of BugsPHP and TSBugs fixes (the two public bug datasets used by the bug-fix track).

    python3 -I bugfix_fetch_dataset_details.py BUGSPHP_JSON TSBUGS_CSV DEST_DIR

BugsPHP (MIT, 513 reproducible bugs of 15 PHP projects, 2020-2023): one-source-file fixes of 6-30 changed lines that also change a test.
TSBugs (MIT, 633 TypeScript bugs in 16 projects, 11 fault categories): fixes with 1-2 source files, fault category not "Test Fault",
"Tooling / Configuration Issue" or "Missing Features". Seed 5. Output: DEST_DIR/<owner>__<name>__<sha7>.json = REST commits/<sha> plus
"_candidate" = {source, category}. Datasets are read as data only (json/csv); nothing is executed.
"""
import ast
import csv
import json
import os
import random
import re
import subprocess
import sys
import time

bugsphp_file, tsbugs_file, dest = sys.argv[1:4]
rng = random.Random(5)
picked = []

CAP = {"symfony/symfony": 10, "laravel/framework": 6, "cakephp/cakephp": 4, "composer/composer": 3, "doctrine/orm": 3, "doctrine/dbal": 2,
       "PHPOffice/PhpSpreadsheet": 3, "briannesbitt/Carbon": 2, "Seldaek/monolog": 2, "spatie/laravel-permission": 2,
       "magento/magento2": 3, "w7corp/easywechat": 2, "PHP-CS-Fixer/PHP-CS-Fixer": 3}
by_repo = {}
for bug in json.load(open(bugsphp_file, encoding="utf-8")):
    paths = bug["changed_file_paths"]
    if (len(paths) == 1 and paths[0].endswith(".php") and 6 <= bug["num_of_line_changes"] <= 30 and "/Lang/" not in paths[0]
            and bug["changed_test_file_paths"]["new"] and bug["repo_full_name"] in CAP):
        by_repo.setdefault(bug["repo_full_name"], []).append(bug)
for repo, items in by_repo.items():
    rng.shuffle(items)
    for bug in items[:CAP[repo]]:
        picked.append((repo, bug["fixed_commit_id"], {"source": "bugsphp", "category": ""}))

by_project = {}
for row in csv.DictReader(open(tsbugs_file, encoding="utf-8")):
    match = re.match(r"https://github\.com/([\w.-]+/[\w.-]+)/commit/([0-9a-f]{7,40})$", row["Bug Link"].strip())
    if not match or row["Bug Type"] in ("Test Fault", "Tooling / Configuration Issue", "Missing Features"):
        continue
    files = ast.literal_eval(row["File Path"])
    src = [f for f in files if re.search(r"\.(ts|tsx)$", f) and not re.search(r"test|spec|__tests__|\.d\.ts", f, re.I)]
    if 1 <= len(src) <= 2:
        by_project.setdefault(row["Project Name"], []).append((match.group(1), match.group(2), {"source": "tsbugs", "category": row["Bug Type"]}))
for project, items in by_project.items():
    rng.shuffle(items)
    picked += items[:4]
print("fetching", len(picked), flush=True)


def wait():
    run = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core | [.remaining,.reset]|@tsv"], capture_output=True, text=True)
    remaining, reset = (int(x) for x in run.stdout.split())
    if remaining < 700:
        time.sleep(max(5, reset - time.time() + 5))


for n, (repo, sha, info) in enumerate(picked):
    path = os.path.join(dest, repo.replace("/", "__") + "__" + sha[:7] + ".json")
    if os.path.exists(path):
        continue
    if n % 25 == 0:
        wait()
    for attempt in range(3):
        run = subprocess.run(["gh", "api", f"repos/{repo}/commits/{sha}"], capture_output=True, text=True, timeout=120)
        if not run.returncode:
            detail = json.loads(run.stdout)
            detail["_candidate"] = {"repo": repo, "date": detail["commit"]["committer"]["date"][:10], "headline": detail["commit"]["message"].splitlines()[0],
                                    "body": "\n".join(detail["commit"]["message"].splitlines()[1:])[:600], "issue_ref": None, **info}
            open(path, "w").write(json.dumps(detail))
            break
        time.sleep(3 * (attempt + 1))
print("done")
