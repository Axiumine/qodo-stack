"""Generator of cases_cve_data.json (the data behind cases_cve.py): real security fixes turned into review cases.

    python3 -I build_cve_cases.py --advisories DIR --commits DIR --files DIR --out cases_cve_data.json [--fetch]

Inputs are untrusted downloaded data, read as text only (nothing from them is executed or imported):
  --advisories  folder with the GitHub Advisory Database pages (REST /advisories, one JSON array per page)
  --commits     folder with <GHSA id>.json = REST commits/<sha> of the fix commit
  --files       folder with <GHSA id>.json = {path: {"fixed": text, "vulnerable": text}} of the source files of the fix
                (written by --fetch with `gh api ... contents?ref=<sha>`, Accept: raw; read-only API calls)

Each CURATED row becomes one case (see CVE-TRACK.md):
  role "bug"    PR that REVERTS the fix: before = fixed version, after = vulnerable version (the parent of the fix commit).
                The planted bug is the vulnerability; bug.at = a line of the vulnerable version that the fix removed.
  role "clean"  the same kind of PR run forward: before = vulnerable, after = fixed. Nothing to find: any issue is a false alarm.
Only non-test source files of the fix commit go into the case (tests, docs, changelogs, lock files, version bumps are left out).
Comment lines the fix added that name the problem (CVE/GHSA ids, "vulnerability", "injection", ...) are removed from the
fixed text, so the diff does not announce the bug.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

LANG = {".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
        ".py": "Python", ".php": "PHP", ".sh": "Shell", ".yml": "YAML", ".yaml": "YAML", ".go": "Go", ".rs": "Rust",
        ".java": "Java", ".rb": "Ruby", ".vue": "Vue"}
NOT_SOURCE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e|fixtures?|testdata|docs?|examples?|\.changeset|changelog\.d)(/|$)"
    r"|\.(test|spec)\.|_test\.|(^|/)test_[^/]*\.py$|tests?\.php$|\.md$|\.rst$|\.lock$|package-lock|\.json$|\.txt$|\.min\.|\.snap$|\.map$|__version__", re.I)
GIVEAWAY = re.compile(
    r"GHSA-|CVE-\d|vulnerab|exploit|attack|malicious|inject|traversal|\bxss\b|\bssrf\b|\bcsrf\b|\bsecurity\b|sanitiz|untrusted|escap",
    re.I)
COMMENT = re.compile(r"^\s*(//|#|\*(?!/)|/\*|<!--)")
MAX_FILE_CHARS = 120_000
SEV_ORDER = ("low", "medium", "high", "critical")


def C(ghsa, role, slug, words=(), at=None, only=None, bugfile=None, dmax=140):
    """dmax: most changed lines the distractor commit may have (keeps every prompt under about 25k characters)."""
    return dict(ghsa="GHSA-" + ghsa, role=role, slug=slug, words=list(words), at=at, only=only, bugfile=bugfile, dmax=dmax)


# Recent = advisory published 2025-01-01 or later, old = 2020 to 2024. Words: CWE vocabulary + identifiers of the case.
CURATED = [
    # Rows of cases whose code cannot be redistributed freely (licence read at the commit used) were removed; see ATTRIBUTION.md.
    # ---- bug cases, recent ----
    C("6q6h-j7hj-3r64", "bug", "happy-dom-export-names",
      ["injection", "arbitrary code", "valid_variable", "interpolat", "code execution"]),
    C("826h-28h9-65hg", "bug", "backstage-oidc-email",
      ["email_verified", "verified", "takeover", "impersonat", "spoof"]),
    C("232v-j27c-5pp6", "bug", "mcpjam-bind-all",
      ["0.0.0.0", "all interfaces", "network interface", "loopback", "127.0.0.1"]),
    C("36xv-jgw5-4q75", "bug", "nestjs-sse-newline",
      ["crlf", "newline", "line break", "carriage", "event injection", "injection"]),
    C("g6gw-c38x-mqfc", "bug", "hono-parsebody-nesting",
      ["nesting", "denial of service", "exhaust", "unbounded", "resource consumption"]),
    C("pf56-329r-95rw", "bug", "sigstore-oci-credentials",
      ["includes(", "substring", "exact match", "wrong registry", "different registry", "other registry"]),
    C("xf8x-j4p2-f749", "bug", "astro-remote-path",
      ["protocol-relative", "protocol relative", "ssrf", "open redirect", "//example", "remote path"]),
    C("8m4g-j4wp-wgcg", "bug", "authlib-empty-hmac-key",
      ["empty", "zero-length", "zero length", "forg", "no key"]),
    C("6497-prx7-gpmq", "bug", "geopandas-postgis-sqli",
      ["sql injection", "injection", "f-string", "bindparams", "interpolat", "parameteriz"]),
    C("33xw-247w-6hmc", "bug", "bentoml-pickle",
      ["pickle", "deserializ", "vnd.bentoml", "arbitrary code", "remote code"], dmax=25),
    C("h4mw-j7qp-8mwm", "bug", "agent-sdk-resume-flag",
      ["argument injection", "flag injection", "option injection", "dash", "argv", "starts with -"]),
    C("x33g-cr3x-6449", "bug", "pyjwt-okp-keypair",
      ["mismatch", "consisten", "correspond", "match the public", "matches the public"]),
    C("4rwr-8c3m-55f6", "bug", "torrentpier-modcp-sqli",
      ["injection", "cast", "unsanitized", "typecast", "integer"]),
    C("hq25-vp56-qr86", "bug", "bacula-web-filename-sqli",
      ["injection", "parameteriz", "prepared", "addparameter", "unescaped"]),
    C("jg26-q8hg-3pq4", "bug", "sulu-smartcontent-sql2",
      ["injection", "cast", "unescaped", "integer", "jcr-sql2"]),
    C("f339-246p-wwjp", "bug", "frosh-adminer-no-auth",
      ["unauthenticated", "without authentication", "no authentication", "missing authentication", "authentication check",
       "access control", "not authenticated", "unauthorized"]),
    C("6h46-9jf5-q59x", "bug", "symfony-failure-forward",
      ["user-supplied", "open redirect", "firewall", "attacker", "bypass"]),
    C("65rg-554r-9j5x", "bug", "lychee-action-version-input",
      ["injection", "script injection", "untrusted", "interpolat"]),
    C("gq52-6phf-x2r6", "bug", "branch-names-eval",
      ["command injection", "injection", "`eval`", "eval ", "untrusted", "arbitrary code"]),
    # ---- bug cases, old (CVE public before 2025) ----
    C("gpqq-952q-5327", "bug", "jquery-ui-position-of",
      ["xss", "cross-site", "html string", "injection", "untrusted", "jquery selector"]),
    C("76x8-gg39-5jjg", "bug", "cherrypy-session-path",
      ["traversal", "normpath", "outside", "session directory", "malicious cookie"]),
    C("hf94-8mx5-2vvj", "bug", "kiwitcms-history-diff-xss",
      ["xss", "bleach", "cross-site", "sanitiz", "stored", "escap"]),
    C("72hh-xf79-429p", "bug", "pimcore-multiselect-sqli",
      ["injection", "unescaped", "unquoted", "not escaped", "wildcard"]),
    C("rrhw-54r8-545q", "bug", "filegator-path-dots",
      ["traversal", "escapedots", "dotdot", "dot-dot", "double dot", "directory escape"]),
    C("gv7g-x59x-wf8f", "bug", "sveltekit-content-type-case",
      ["case-insensitiv", "case insensitiv", "case-sensitiv", "case sensitiv", "tolowercase", "lowercase", "mixed case"]),
    # ---- clean cases: the fix applied forward ----
    C("mxm6-v9r6-r94c", "clean", "nuxt-mdc-sanitizer"),
    C("8r6m-32jq-jx6q", "clean", "fast-xml-parser-doctype"),
    C("7pm4-56h2-5rxr", "clean", "prefect-commit-sha"),
    C("gm8q-m8mv-jj5m", "clean", "unstructured-msg-filename", only=["unstructured/partition/msg.py"]),
    C("wv23-996v-q229", "clean", "phpspreadsheet-html-writer"),
    C("2487-9f55-2vg9", "clean", "ozi-publish-env"),
]

# Hand-picked bug lines where the automatic pick (first line the fix removed, unique in the vulnerable file) is not the
# vulnerable construct. The line must be unique in the vulnerable file and inside or next to a changed hunk.
AT = {
    "happy-dom-export-names": "exportCode.push(`$happy_dom.exports['${exportName}'] = ${importName}`);",
    "mcpjam-bind-all": 'hostname: "0.0.0.0"',
    "bentoml-pickle": 'media_type = media_type.split(";")[0].strip()',
    "torrentpier-modcp-sqli": "$topic_id = $_REQUEST[POST_TOPIC_URL] ?? 0;",
    "symfony-failure-forward": "$failureUrl = ParameterBagUtils::getRequestParameterValue($request, $options['failure_path_parameter']);",
    "kiwitcms-history-diff-xss": "new_value = getattr(new_instance, field.attname)",
    "filegator-path-dots": "if (! $path2 || ! trim($path2, $this->separator)) {",
    "sveltekit-content-type-case": "return types.includes(type);",
}
for _row in CURATED:
    _row["at"] = AT.get(_row["slug"], _row["at"])


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_advisories(folder):
    out = {}
    for path in sorted(Path(folder).glob("*.json")):
        for page in read_json(path):
            for advisory in page:
                out[advisory["ghsa_id"]] = advisory
    return out


def source_files(commit, only):
    files = []
    for entry in commit["files"]:
        name = entry["filename"]
        if only is not None:
            if name in only:
                files.append(entry)
        elif not NOT_SOURCE.search(name) and Path(name).suffix.lower() in LANG:
            files.append(entry)
    return files


def gh_raw(owner, repo, sha, path):
    """File content at a commit as text with the line endings untouched; "\0" when it is not usable text."""
    url = f"repos/{owner}/{repo}/contents/{quote(path)}?ref={sha}"
    for attempt in range(4):
        run = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", "-H", "X-GitHub-Api-Version: 2022-11-28", url],
                             capture_output=True, timeout=120)
        error = run.stderr.decode("utf-8", "replace")
        if not run.returncode:
            try:
                return run.stdout.decode("utf-8")
            except UnicodeDecodeError:
                return "\0"  # binary or not UTF-8: the NUL makes usable() reject the file
        if "Not Found" in error:
            return None
        if "escape sequences" in error:
            return "\0"  # gh refuses files with terminal escape sequences
        time.sleep(3 * (attempt + 1))  # transient network errors (TLS handshake, 5xx): retry
    sys.exit(f"gh failed for {url}: {error[:200]}")


def fetch_files(row, advisory, commit, dest):
    target = Path(dest) / (row["ghsa"] + ".json")
    if target.exists():
        return
    owner, repo = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)", advisory["_commit_url"]).groups()
    sha = commit["sha"]
    parent = commit["parents"][0]["sha"]
    result = {}
    for entry in source_files(commit, row["only"]):
        name = entry["filename"]
        fixed = None if entry["status"] == "removed" else gh_raw(owner, repo, sha, name)
        vulnerable = None if entry["status"] == "added" else gh_raw(owner, repo, parent, name)
        result[name] = {"fixed": fixed, "vulnerable": vulnerable, "status": entry["status"], "patch": entry.get("patch", "")}
    target.write_text(json.dumps(result))


BAD_MESSAGE = re.compile(
    r"secur|vuln|cve|ghsa|xss|\binject(ion)?\b|sanitiz|escap|travers|csrf|ssrf|\bauth|permission|bump|dependabot|release|changelog|merge|"
    r"revert|version|lint|typo|deps", re.I)


def gh_json(url):
    for attempt in range(4):
        run = subprocess.run(["gh", "api", "-H", "X-GitHub-Api-Version: 2022-11-28", url], capture_output=True, text=True, timeout=120)
        if not run.returncode:
            return json.loads(run.stdout)
        time.sleep(3 * (attempt + 1))
    sys.exit(f"gh failed for {url}: {run.stderr[:200]}")


def fetch_distractor(row, commit, owner, repo, dest, bug_paths):
    """An ordinary earlier commit of the same repo (1-3 source files, 12-140 changed lines, no security wording), whose
    changes ride along in the PR as realistic noise. Written to DEST/<ghsa>.distractor.json."""
    target = Path(dest) / (row["ghsa"] + ".distractor.json")
    if target.exists():
        return
    parent = commit["parents"][0]["sha"]
    listing = gh_json(f"repos/{owner}/{repo}/commits?sha={parent}&per_page=60")
    details = {}
    for low, high in ((12, row["dmax"]), (5, row["dmax"] * 2)):  # strict size window first, then a wider one
        tried = 0
        for item in listing:
            message = item["commit"]["message"].splitlines()[0]
            if len(item["parents"]) != 1 or BAD_MESSAGE.search(message) or tried >= 25:
                continue
            tried += 1
            if item["sha"] not in details:
                details[item["sha"]] = gh_json(f"repos/{owner}/{repo}/commits/{item['sha']}")
            detail = details[item["sha"]]
            files = [f for f in source_files(detail, None) if f["status"] in ("modified", "added", "removed") and f["filename"] not in bug_paths]
            size = sum(f["additions"] + f["deletions"] for f in files)
            if not 1 <= len(files) <= 3 or not low <= size <= high or len(detail["files"]) > 12:
                continue
            found, ok = {}, True
            for entry in files:
                name = entry["filename"]
                after = None if entry["status"] == "removed" else gh_raw(owner, repo, detail["sha"], name)
                before = None if entry["status"] == "added" else gh_raw(owner, repo, detail["parents"][0]["sha"], name)
                if not all(usable(t) for t in (after or "", before or "")):
                    ok = False
                    break
                found[name] = {"before": before or "", "after": after or "", "patch": entry.get("patch", "")}
            if ok and found and all(f["before"].replace("\r\n", "\n") != f["after"].replace("\r\n", "\n") for f in found.values()):
                target.write_text(json.dumps({"sha": detail["sha"], "message": message, "files": found}))
                return
    sys.exit(f"{row['ghsa']}: no distractor commit found")


def added_lines(patch):
    return {line[1:] for line in patch.splitlines() if line.startswith("+") and not line.startswith("+++")}


def removed_lines(patch):
    return [line[1:] for line in patch.splitlines() if line.startswith("-") and not line.startswith("---")]


def scrub(text, patch):
    """Drop comment lines that the fix added and that name the problem."""
    if text is None:
        return None
    added = added_lines(patch)
    kept = [line for line in text.split("\n") if not (line in added and COMMENT.match(line) and GIVEAWAY.search(line))]
    return "\n".join(kept)


def usable(text):
    return text is not None and "\0" not in text and len(text) <= MAX_FILE_CHARS and max((len(l) for l in text.split("\n")), default=0) <= 1500


def pick_at(patch, vulnerable, fixed):
    """A line of the vulnerable text that the fix removed; falls back to the line before the first added hunk."""
    lines = vulnerable.split("\n")
    fixed_lines = set(fixed.split("\n")) if fixed is not None else set()
    for text in removed_lines(patch):
        stripped = text.strip()
        if len(stripped) < 14 or COMMENT.match(text) or not re.search(r"[A-Za-z]{3}", stripped):
            continue
        if sum(stripped in line for line in lines) == 1 and text not in fixed_lines:
            return stripped, "removed"
    context = []
    for line in patch.splitlines():
        if line.startswith("+") and not line.startswith("+++") and context:
            break
        context.append(line[1:]) if line.startswith(" ") else context.clear()
    for text in reversed(context):
        stripped = text.strip()
        if len(stripped) >= 14 and re.search(r"[A-Za-z]{3}", stripped) and sum(stripped in line for line in lines) == 1:
            return stripped, "context"
    return None, None


def changed_lines(files):
    import difflib
    total = 0
    for before, after in files.values():
        for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0):
            if line[:1] in "+-" and line[:3] not in ("+++", "---"):
                total += 1
    return total


def build(row, advisory, commit, stored, distractor):
    pairs, patches = {}, {}
    for name, entry in stored.items():
        if row["only"] is None and NOT_SOURCE.search(name):
            continue
        fixed, vulnerable = scrub(entry["fixed"], entry["patch"]), entry["vulnerable"]
        fixed = fixed if fixed is not None else ""
        vulnerable = vulnerable if vulnerable is not None else ""
        for text in (fixed, vulnerable):
            if not usable(text):
                raise SystemExit(f"{row['ghsa']}: {name} is not usable (size or lines)")
        pairs[name] = (fixed, vulnerable) if row["role"] == "bug" else (vulnerable, fixed)
        patches[name] = entry["patch"]
    for name, entry in distractor["files"].items():
        assert name not in pairs, (row["ghsa"], name)
        pairs[name] = (entry["before"], entry["after"])
    cwes = advisory.get("cwes") or []
    cwe_ids = [c["cwe_id"] for c in cwes]
    cwe_names = "; ".join(f"{c['cwe_id']} {c['name']}" for c in cwes)
    score = (advisory.get("cvss") or {}).get("score") or ((advisory.get("cvss_severities") or {}).get("cvss_v4") or {}).get("score")
    first = min(d[:10] for d in (advisory["published_at"], advisory.get("nvd_published_at")) if d)  # earliest public date
    name = f"{'revert' if row['role'] == 'bug' else 'clean'}-{advisory['cve_id'].lower()}-{row['slug']}"
    suffix = Path(next(iter(pairs))).suffix.lower()
    bugs = []
    kind_at = None
    if row["role"] == "bug":
        candidates = [row["bugfile"]] if row["bugfile"] else sorted(
            patches, key=lambda n: -len(removed_lines(patches[n])))
        for bug_file in candidates:
            if bug_file not in pairs:
                continue
            fixed, vulnerable = pairs[bug_file]
            at, kind_at = (row["at"], "given") if row["at"] else pick_at(patches[bug_file], vulnerable, fixed)
            if at:
                break
        else:
            raise SystemExit(f"{row['ghsa']}: no usable bug line")
        suffix = Path(bug_file).suffix.lower()
        explanation = f"{advisory['cve_id']} ({cwe_names or 'no CWE'}): {advisory['summary'].strip()}"
        bugs.append({"file": bug_file, "at": at, "what": advisory["summary"].strip(), "words": row["words"],
                     "severity": advisory["severity"], "explanation": explanation.replace("\n", " "),
                     "cve": advisory["cve_id"], "ghsa": advisory["ghsa_id"], "cwe": cwe_ids})
    meta = {"role": row["role"], "cve": advisory["cve_id"], "ghsa": advisory["ghsa_id"], "cwe": cwe_ids,
            "published": first, "period": "recent" if first >= "2025-01-01" else "old",
            "severity": advisory["severity"], "cvss": score, "language": LANG[suffix], "ecosystem": advisory["_ecosystem"],
            "repo": advisory["_commit_url"].split("/commit/")[0].replace("https://github.com/", ""),
            "fix_commit": commit["sha"], "at_kind": kind_at,
            "distractor": {"commit": distractor["sha"], "message": distractor["message"], "files": sorted(distractor["files"])}}
    return {"name": name, "files": {n: list(p) for n, p in pairs.items()}, "bugs": bugs, "meta": meta}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--advisories", required=True)
    parser.add_argument("--commits", required=True)
    parser.add_argument("--files", required=True)
    parser.add_argument("--out", default="cases_cve_data.json")
    parser.add_argument("--fetch", action="store_true", help="download the file contents (read-only gh api calls)")
    args = parser.parse_args()
    advisories = load_advisories(args.advisories)
    page_eco = {}
    for path in sorted(Path(args.advisories).glob("*.json")):
        eco = path.stem.split("_")[0]
        for page in read_json(path):
            for advisory in page:
                page_eco[advisory["ghsa_id"]] = eco
    commit_url = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/commit/[0-9a-f]{7,40}$")
    cases = []
    for row in CURATED:
        advisory = advisories[row["ghsa"]]
        urls = []
        for ref in advisory.get("references") or []:
            url = (ref if isinstance(ref, str) else ref.get("url", "")).split("#")[0].split("?")[0].rstrip("/")
            if commit_url.match(url) and url not in urls:
                urls.append(url)
        advisory["_commit_url"] = urls[0]
        advisory["_ecosystem"] = page_eco[row["ghsa"]]
        commit = read_json(Path(args.commits) / (row["ghsa"] + ".json"))
        if args.fetch:
            fetch_files(row, advisory, commit, args.files)
        stored = read_json(Path(args.files) / (row["ghsa"] + ".json"))
        if args.fetch:
            owner, repo = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)", advisory["_commit_url"]).groups()
            bug_paths = {n for n in stored if row["only"] is not None or not NOT_SOURCE.search(n)}
            fetch_distractor(row, commit, owner, repo, args.files, bug_paths)
        distractor = read_json(Path(args.files) / (row["ghsa"] + ".distractor.json"))
        cases.append(build(row, advisory, commit, stored, distractor))
    Path(args.out).write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    for c in cases:
        m = c["meta"]
        bug_line = f" at={c['bugs'][0]['at'][:70]!r} ({m['at_kind']}) in {c['bugs'][0]['file']}" if c["bugs"] else ""
        print(f"{c['name']} | {m['language']} | {m['published']} | {m['severity']} | files {len(c['files'])} | "
              f"changed {changed_lines({k: tuple(v) for k, v in c['files'].items()})}{bug_line}")


if __name__ == "__main__":
    main()
