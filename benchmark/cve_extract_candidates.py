import json, re, sys, glob, os
src, out = sys.argv[1], sys.argv[2]
COMMIT = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+)/commit/([0-9a-f]{7,40})/?$")
rows = []
for path in sorted(glob.glob(os.path.join(src, "*.json"))):
    name = os.path.basename(path)[:-5]
    eco, period = name.split("_")
    pages = json.load(open(path))
    for page in pages:
        for a in page:
            commits = []
            for ref in a.get("references") or []:
                url = ref if isinstance(ref, str) else ref.get("url", "")
                m = COMMIT.match(url.split("#")[0].split("?")[0])
                if m and m.groups() not in commits:
                    commits.append(m.groups())
            cvss = (a.get("cvss") or {}).get("score")
            cwes = [c["cwe_id"] for c in a.get("cwes") or []]
            rows.append({"ghsa": a["ghsa_id"], "cve": a.get("cve_id"), "eco": eco, "period": period,
                         "published": a["published_at"][:10], "severity": a.get("severity"), "cvss": cvss,
                         "cwes": cwes, "commits": commits, "summary": a.get("summary", "")[:110],
                         "pkgs": sorted({v["package"]["name"] for v in a.get("vulnerabilities") or [] if v.get("package")})[:2],
                         "repo": a.get("source_code_location")})
json.dump(rows, open(out, "w"))
import collections
print(len(rows), "advisories")
c = collections.Counter((r["eco"], r["period"], bool(r["commits"])) for r in rows)
for k in sorted(c): print(k, c[k])
one = collections.Counter((r["eco"], r["period"]) for r in rows if len(r["commits"]) == 1)
print("exactly one commit:", sorted(one.items()))
