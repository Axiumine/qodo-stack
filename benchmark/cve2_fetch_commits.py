"""Read-only: second sample of fix commits for the cve2 set (advisories not yet in the first folder).

    python3 -I cve2_fetch_commits.py candidates.json FIRST_COMMITS_DIR NEW_COMMITS_DIR
Writes NEW_COMMITS_DIR/<ghsa>.json = REST commits/<sha>. Pool: advisories with exactly one fix commit and a CVE id, not
in FIRST_COMMITS_DIR. Seed 11. Backs off when the GitHub core rate limit runs low.
"""
import json, os, random, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

cand_file, first_dir, dest = sys.argv[1:4]
rows = json.load(open(cand_file))
taken = {f[:-5] for f in os.listdir(first_dir) if f.endswith(".json")}
quota = {("npm", "recent"): 110, ("pip", "recent"): 110, ("composer", "recent"): 70, ("actions", "recent"): 30,
         ("npm", "old"): 14, ("pip", "old"): 14, ("composer", "old"): 14, ("actions", "old"): 6}
rng = random.Random(11)
picked = []
for key, n in quota.items():
    pool = [r for r in rows if (r["eco"], r["period"]) == key and len(r["commits"]) == 1 and r["cve"] and r["cwes"]
            and r["severity"] in ("medium", "high", "critical") and r["ghsa"] not in taken
            and not set(r["commits"][0][0:2]) & {".", ".."}]
    rng.shuffle(pool)
    picked += pool[:n]
print("picked", len(picked))


def rate_wait():
    run = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core | [.remaining,.reset]|@tsv"], capture_output=True, text=True)
    remaining, reset = (int(x) for x in run.stdout.split())
    if remaining < 150:
        time.sleep(max(5, reset - time.time() + 5))


def fetch(r):
    out = os.path.join(dest, r["ghsa"] + ".json")
    if os.path.exists(out):
        return "cached"
    o, p, sha = r["commits"][0]
    for attempt in range(3):
        res = subprocess.run(["gh", "api", "-H", "X-GitHub-Api-Version: 2022-11-28", f"repos/{o}/{p}/commits/{sha}"],
                             capture_output=True, text=True, timeout=120)
        if not res.returncode:
            open(out, "w").write(res.stdout)
            return "ok"
        if "Not Found" in res.stderr or "No commit found" in res.stderr:
            return "missing"
        time.sleep(4 * (attempt + 1))
    return "ERR " + res.stderr.strip()[:60]


rate_wait()
stat = {}
with ThreadPoolExecutor(4) as ex:
    for s in ex.map(fetch, picked):
        stat[s[:12]] = stat.get(s[:12], 0) + 1
print(stat)
