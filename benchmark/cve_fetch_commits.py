"""Read-only: fetch commit metadata (file list + patches) of fix commits via the GitHub REST API into DEST/<ghsa>.json."""
import json, sys, random, subprocess, os, re
from concurrent.futures import ThreadPoolExecutor
cand_file, dest = sys.argv[1], sys.argv[2]
rows = json.load(open(cand_file))
WANT = {"CWE-79","CWE-22","CWE-94","CWE-918","CWE-863","CWE-78","CWE-1321","CWE-89","CWE-862","CWE-352","CWE-502","CWE-287","CWE-74","CWE-639","CWE-77","CWE-601","CWE-434","CWE-306","CWE-285","CWE-59","CWE-347","CWE-345","CWE-20","CWE-1333","CWE-400","CWE-611","CWE-327","CWE-330","CWE-338","CWE-284","CWE-73","CWE-98","CWE-95","CWE-91","CWE-776","CWE-1336","CWE-367","CWE-269","CWE-915","CWE-185","CWE-697","CWE-183","CWE-203","CWE-208","CWE-295","CWE-319","CWE-522","CWE-532","CWE-117","CWE-93","CWE-113","CWE-444"}
quota = {("npm","recent"):70,("pip","recent"):70,("composer","recent"):70,("actions","recent"):40,
         ("npm","old"):30,("pip","old"):30,("composer","old"):30,("actions","old"):10}
rng = random.Random(7)
picked = []
seen = set()
for key, n in quota.items():
    pool = [r for r in rows if (r["eco"], r["period"]) == key and len(r["commits"]) == 1 and r["cve"]
            and r["severity"] in ("medium","high","critical") and set(r["cwes"]) & WANT and r["ghsa"] not in seen
            and not set(r["commits"][0][0:2]) & {".", ".."} ]
    rng.shuffle(pool)
    for r in pool[:n]:
        seen.add(r["ghsa"]); picked.append(r)
print("picked", len(picked))
def fetch(r):
    out = os.path.join(dest, r["ghsa"] + ".json")
    if os.path.exists(out): return r["ghsa"], "cached"
    o, p, sha = r["commits"][0]
    res = subprocess.run(["gh","api","-H","X-GitHub-Api-Version: 2022-11-28",f"repos/{o}/{p}/commits/{sha}"],capture_output=True,text=True,timeout=120)
    if res.returncode:
        return r["ghsa"], "ERR " + res.stderr.strip()[:80]
    open(out, "w").write(res.stdout)
    return r["ghsa"], "ok"
with ThreadPoolExecutor(4) as ex:
    stat = {}
    for g, s in ex.map(fetch, picked):
        stat[s[:20]] = stat.get(s[:20], 0) + 1
print(stat)
json.dump([r["ghsa"] for r in picked], open(os.path.join(os.path.dirname(cand_file), "picked.json"), "w"))
