"""Generator of cases_cve2_data.json (the data behind cases_cve2.py): the second batch of real-CVE review cases.

    python3 -I build_cve2_cases.py --advisories DIR --commits DIR [--commits DIR2] --files DIR --out cases_cve2_data.json [--fetch]

Same construction, same inputs and the same rules as build_cve_cases.py (see CVE-TRACK.md); only the CURATED table is new.
build_cve_cases.py is imported for its functions (it is our own code, not downloaded data). --commits may be given twice:
the first folder is searched first (the fix commits of the second sample live in ghsa-fixcommits2, some of the first in
ghsa-fixcommits). No GHSA id of cases_cve.py is used here (checked at build time). Downloaded files are read as text only.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_cve_cases as B  # noqa: E402

C = B.C
P = "src/"

CURATED2 = [
    # Rows of cases whose code cannot be redistributed freely (licence read at the commit used) were removed; see ATTRIBUTION.md.
    # ---- bug cases, recent: PHP ----
    C("29r8-gvx4-r9w3", "bug", "typo3-mfa-mail-empty-code",
      ["empty", "authcode", "brute", "attempts", "bypass", "lockout"]),
    C("2f8p-qqx2-gwr2", "bug", "yeswiki-attach-xss",
      ["xss", "htmlspecialchars", "cross-site", "unescaped", "reflected", "escap"]),
    C("7pfv-hr63-h7cw", "bug", "admidio-event-other-user",
      ["leader", "authorization", "user_uu", "other users", "privilege", "permission"]),
    C("8xx5-h6m3-jr33", "bug", "prestashop-reset-token",
      ["reset token", "reset_token", "enumerat", "password reset", "getvalidresetpasswordtoken", "takeover", "email enumeration", "unauthenticated"]),
    C("cq3g-fj94-c8p3", "bug", "laravel-wildcard-empty-key",
      ["wildcard", "empty key", "empty string key", "quantifier", "regex", "skipp"]),
    C("hv67-wfqj-w9xv", "bug", "laravel-component-attr-xss",
      ["xss", "escap", "unescaped", "appendableattributevalue", "htmlspecialchars", "cross-site"]),
    C("m58f-9pvv-8mp2", "bug", "moodle-webservice-login",
      ["auth type", "webservice", "suspended", "deleted", "any user", "authentication bypass"]),
    C("x5rw-qvvp-5cgm", "bug", "bagisto-order-idor",
      ["idor", "customer_id", "another customer", "authorization", "ownership", "findorfail"]),
    C("9rjg-x2p2-h68h", "bug", "apiplatform-iri-class",
      ["type confusion", "is_a", "resource class", "wrong resource", "denormaliz", "does not reference"]),
    C("575r-357h-fhch", "bug", "snipeit-maintenance-reparent",
      ["cross-company", "multi-tenant", "company", "authorization", "reparent", "asset_id"]),
    C("p6fr-rxq7-xcg8", "bug", "mantis-mime-download",
      ["mime", "content type", "text/html", "xss", "inline", "force_attachment", "cross-site", "arbitrary html"]),
    C("m5w3-5gq7-2crg", "bug", "sanitiser-control-bytes",
      ["xss", "control byte", "control character", "bypass", "null byte", "stripattributecontents"]),
    # ---- bug cases, recent: JavaScript / TypeScript ----
    C("65ch-62r8-g69g", "bug", "forge-oid-truncation",
      ["truncat", "overflow", "32-bit", "integer overflow", "oidtoder", "bitwise"]),
    C("8494-f6mr-cjpv", "bug", "hapi-content-disposition",
      ["quadratic", "redos", "backtrack", "regular expression", "denial of service", "catastrophic"]),
    C("8g7p-jf3g-gxcp", "bug", "jsbn-modinverse",
      ["infinite loop", "denial of service", "modinverse", "hang", "never terminates", "modulo"]),
    C("8p85-9qpw-fwgw", "bug", "fastify-middie-normalize",
      ["normaliz", "duplicate slash", "bypass", "trailing slash", "semicolon", "ignoreduplicateslashes"]),
    C("jqcg-44mw-7w3h", "bug", "proxy-addr-mapped-ipv6",
      ["mapped", "ipv4-mapped", "ipv6", "prefix", "trust proxy", "spoof"]),
    C("p5xg-68wr-hm3m", "bug", "jspdf-acroform-state",
      ["injection", "pdfescapename", "escape", "appearance state", "pdf name", "unescaped", "special character", "malicious"]),
    C("wvp2-4qqp-4h3r", "bug", "ghost-ipv6-ssrf",
      ["ssrf", "ipv6", "::ffff", "private ip", "mapped", "isprivateip", "internal network", "loopback", "intranet", "internal address"]),
    C("x3mg-q38v-m562", "bug", "ghost-post-permissions",
      ["permission", "isauthor", "contributor", "primary author", "isdestroy", "ownership", "authorization", "unauthorized"]),
    C("3f6h-2hrp-w5wx", "bug", "sveltekit-redirect-header",
      ["header injection", "newline", "crlf", "invalid header", "response splitting", "control character"],
      only=["packages/kit/src/exports/internal/index.js"]),
    C("9ghw-48h5-v2w5", "bug", "backstage-proxy-path",
      ["traversal", "dot-dot", "decodeuricomponent", "unintended", "proxy", "path validation"]),
    C("c3gv-825q-fvmp", "bug", "gossipsub-peer-key",
      ["peer id", "publickey", "spoof", "forged", "multihash", "impersonat"]),
    C("f23p-vx2j-j53r", "bug", "hono-jsx-memo-shared",
      ["cross-request", "shared state", "stale", "leak", "computed", "closure"]),
    C("gvrf-jx37-rjv5", "bug", "node-tar-symlink-target",
      ["symlink", "traversal", "outside", "arbitrary file", "current directory", "entrydir"]),
    C("v273-448j-v4qj", "bug", "liquidjs-root-containment",
      ["traversal", "root", "containment", "enforceroot", "outside", "lookuptype"]),
    C("wmrf-hv6w-mr66", "bug", "kysely-json-path-key",
      ["injection", "sql injection", "sanitizestringliteral", "string literal", "quote", "escap"]),
    C("6j36-r6pr-59x4", "bug", "vendure-unverified-external-email",
      ["unverified", "takeover", "impersonat", "account linking", "external authentication", "verified email"],
      bugfile="packages/core/src/service/helpers/external-authentication/external-authentication.service.ts"),
    C("whqg-ppgf-wp8c", "bug", "astro-middleware-decode",
      ["decodeuri", "encoded", "bypass", "normaliz", "percent-encod", "pathname matching"]),
    C("q5qw-h33p-qvwr", "bug", "hono-static-decode",
      ["decodeuri", "traversal", "encoded", "percent-encod", "trydecode", "malformed"]),
    C("x426-x7cc-3fpc", "bug", "wreck-origin-redirect",
      ["origin", "port", "protocol", "sensitive header", "credential", "authorization header", "cross-origin", "leak"]),
    C("vqf5-2xx6-9wfm", "bug", "codeql-debug-artifacts",
      ["token", "credential", "secret", "leak", "debug artifact", "personal access"], bugfile="src/debug-artifacts.ts"),
    C("m32f-fjw2-37v3", "bug", "bullfrog-dns-tcp",
      ["datagram", "dns over", "udp_sendmsg", "bypass", "functionstotrack", "egress"],
      only=["action/src/post.ts", "action/tetragon/connect.yml"], bugfile="action/src/post.ts"),
    # ---- bug cases, recent: Python ----
    C("hcwq-8wjf-3gcr", "bug", "vllm-audio-decode-duration",
      ["duration", "audio", "decompression", "max_duration_s", "memory", "denial of service", "exhaust", "unbounded"]),
    C("8wr5-jm2h-8r4f", "bug", "vllm-recovered-token",
      ["vocab_mask", "out-of-range", "invalid token", "out of bounds", "vocab size", "denial of service"]),
    C("48jh-3gj7-fg8v", "bug", "vllm-regex-timeout",
      ["redos", "timeout", "regex", "denial of service", "compile_regex_with_timeout", "catastrophic"]),
    C("5849-834g-hvw5", "bug", "pypdf-xref-eof",
      ["infinite loop", "end of file", "trailer", "xref", "previous_position", "endless"]),
    C("pf96-p4fj-6566", "bug", "httpx-transfer-encoding",
      ["smuggling", "transfer-encoding", "content-length", "chunked", "desync", "conflicting"]),
    C("gvp8-978c-rx2q", "bug", "pyjwt-merge-options",
      ["mutat", "verify_signature", "side effect", "shared", "caller", "original options"]),
    C("w2cx-738m-mc7w", "bug", "pyjwt-jwk-hmac",
      ["jwk container", "hmac", "public key", "algorithm confusion", "prepare_key", "json web key"]),
    C("hm4w-wwcw-mr6r", "bug", "pyasn1-real-division",
      ["integer division", "true division", "denial of service", "huge", "exponent", "mantissa"]),
    C("gg2r-wvfm-q9rx", "bug", "pillow-msp-runcount",
      ["runcount", "xsize", "unbounded", "out of memory", "decompression bomb", "row length"]),
    C("qw93-h6pf-226x", "bug", "preemptive-recording-header",
      ["preemptive", "x-preemptive-recording", "forge", "bypass", "authentication", "header"]),
    C("w8fp-g9rh-34jh", "bug", "scitokens-scope-prefix",
      ["startswith", "prefix", "path boundary", "sibling", "scope", "path match"]),
    C("3wqj-33cg-xc48", "bug", "rembg-model-path",
      ["traversal", "model_path", "allowed_dir", "arbitrary file", "abspath", "outside"],
      only=["rembg/sessions/ben_custom.py", "rembg/sessions/dis_custom.py"]),
    C("379c-qx7v-6h59", "bug", "datasets-metadata-file-name",
      ["traversal", "file_name", "relative path", "absolute path", "outside", "url scheme"]),
    C("p7q8-grrj-3m8w", "bug", "copier-render-destination",
      ["traversal", "outside", "destination", "forbiddenpatherror", "absolute", "escape", "arbitrary path", "overwrite"]),
    C("mwm9-4648-f68q", "bug", "django-raster-band",
      ["injection", "band index", "isinstance", "integer", "raster", "lookup"]),
    C("grgv-6hw6-v9g4", "bug", "twisted-dns-name-loop",
      ["loop", "infinite", "compression", "visited", "pointer", "denial of service"]),
    C("f38f-5xpm-9r7c", "bug", "cairosvg-reference-count",
      ["reference count", "denial of service", "exponential", "billion laughs", "expansion", "referenced elements"]),
    C("37h2-6p4f-mp3q", "bug", "dashboard-host-header",
      ["host header", "dns rebinding", "rebinding", "before_request", "request.host", "same-origin"]),
    C("vj87-jj27-4h9c", "bug", "ssl-verify-fail-if-no-peer-cert",
      ["ssl_verify_fail_if_no_peer_cert", "cert_required", "verify mode", "client certificate", "peer cert", "mutual tls"]),
    C("4jc5-g844-4x33", "bug", "url-redirect-credentials",
      ["cross-origin", "credential", "authorization header", "redirect", "leak", "strip"]),
    C("xcq7-p3pf-p88h", "bug", "otel-tracestate-length",
      ["quadratic", "tracestate", "8192", "denial of service", "excessive", "too long"]),
    C("v53h-f6m7-xcgm", "bug", "black-action-version-regex",
      ["injection", "regex", "version specifier", "pip install", "arbitrary", "unvalidated"]),
    # ---- bug cases, old (CVE public before 2025) ----
    C("4rch-2fh8-94vw", "bug", "mysql2-timezone-injection",
      ["code injection", "injection", "srcescape", "timezone", "unescaped", "arbitrary code"]),
    C("x2w5-725j-gf2g", "bug", "convict-prototype",
      ["prototype", "__proto__", "pollution", "constructor", "forbidden", "key path"]),
    C("ccqh-278p-xq6w", "bug", "webcrack-bundle-path",
      ["traversal", "windows", "posix", "backslash", "normalize", "arbitrary file"]),
    C("r6ch-mqf9-qc9w", "bug", "undici-header-normalize",
      ["redos", "regular expression", "backtrack", "quadratic", "denial of service", "headervaluenormalize"]),
    C("3qx2-6f78-w2j2", "bug", "dompdf-svg-recursion",
      ["infinite recursion", "recursion", "svgrefs", "denial of service", "self-referenc", "circular"]),
    C("c9hw-557q-f8hq", "bug", "pimcore-order-key",
      ["injection", "quoteidentifier", "unquoted", "order by", "unescaped", "sorting key"]),
    C("xm5f-hc9r-76f3", "bug", "jose-php-hmac",
      ["algorithm confusion", "autodetect", "hmac", "expected_alg", "timing", "hash_equals"]),
    C("5pr9-v234-jw36", "bug", "zope-underscore-traversal",
      ["underscore", "traversal", "private", "starts with", "notfound", "remote code"]),
    C("q4mp-jvh2-76fj", "bug", "pillow-tiff-samples",
      ["samples per pixel", "samplesperpixel", "denial of service", "excessive", "memory", "max_samplesperpixel"]),
    C("m9hc-vxjj-4x6q", "bug", "pghoard-xlog-symlink",
      ["symlink", "traversal", "is_file", "exists", "arbitrary file", "xlog"]),
    C("vm5m-qmrx-fw8w", "bug", "airflow-dag-code",
      ["permission", "authorization", "dag read", "get_readable_dags", "access control", "bypass"]),
    C("x422-6qhv-p29g", "bug", "mlflow-source-traversal",
      ["traversal", "relative path", "mlflow-artifacts", "arbitrary file", "local file system", "scheme", "path escape", "dot-dot"]),
    C("6q4m-7476-932w", "bug", "github-slug-head-ref",
      ["injection", "arbitrary code", "head_ref", "untrusted", "interpolat", "shell"]),
    C("4mgv-m5cm-f9h7", "bug", "vault-action-mask",
      ["multi-line", "multiline", "add-mask", "each line", "leak", "logged"]),
    # ---- clean cases: the fix applied forward ----
    C("59f3-vp2f-mp9w", "clean", "symfony-mailtrap-signature"),
    C("rccq-2fxq-7x3h", "clean", "limesurvey-sortmethod", only=["application/controllers/admin/Statistics.php"]),
    C("8c6h-7g6x-m5x4", "clean", "phpmyfaq-api-permissions"),
    C("3qpq-r242-jqj7", "clean", "phpseclib-oid-limit"),
    C("g9mf-h72j-4rw9", "clean", "undici-encoding-chain"),
    C("rj3r-r7hh-jxfq", "clean", "pdfmake-redirect-limit"),
    C("5gmw-xhrv-c9v3", "clean", "piscina-options-proto"),
    C("m272-9rp6-32mc", "clean", "orpc-hasown"),
    C("vcrf-j523-4mrf", "clean", "cdk-posix-escape"),
    C("gcr2-9v8m-gq45", "clean", "dicebear-svg-escape"),
    C("45c3-73f7-pv4m", "clean", "dnspython-pointer-chain"),
    C("f2v5-7jq9-h8cg", "clean", "pypdf-runlength-limit"),
    C("gx2m-mcc2-r4p3", "clean", "html-output-escape"),
    C("h92g-3xc3-ww2r", "clean", "skyvern-jinja-sandbox"),
    C("xj56-p8mm-qmxj", "clean", "llamafactory-weights-only"),
]

# Hand-picked bug lines where the automatic pick is not the vulnerable construct (filled in after the first build).
AT2 = {
    "proxy-addr-mapped-ipv6": "ip = subnetisipv4",
    "backstage-proxy-path": "Object.entries(proxyConfig).forEach(([route, proxyRouteConfig]) => {",
    "webcrack-bundle-path": "const { dirname, join, normalize } = posix;",
    "codeql-debug-artifacts": 'let suffix = "";',
    "vendure-unverified-external-email": "if (existingUser) {",
    "scitokens-scope-prefix": "def _validate_scp(self, value):",
    "datasets-metadata-file-name": "file_relpath = os.path.normpath(item)",
    "twisted-dns-name-loop": "strio.seek(new_off)",
    "dashboard-host-header": "self._app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)",
    "url-redirect-credentials": "client = httpx.Client(**client_kwargs)",
    "copier-render-destination": "for dst_relpath, ctx in dst_relpaths_ctxs:",
    "airflow-dag-code": "dag_source = DagCode.code(path)",
    "mlflow-source-traversal": "def _validate_source(source: str, run_id: str) -> None:",
    "pillow-tiff-samples": "if samples_per_pixel < bps_actual_count:",
    "otel-tracestate-length": "members: list[str] = re.split(_delimiter_pattern, header)",
}
for _row in CURATED2:
    _row["at"] = AT2.get(_row["slug"], _row["at"])

# Largest total size (characters of both versions) of the distractor files, for cases whose first prompt came out over 25k.
DCHARS = {"yeswiki-attach-xss": 30000, "github-slug-head-ref": 8000, "preemptive-recording-header": 30000}
CALLS = {"n": 0}


def _wait_for_quota():
    """Every 30 gh calls: stop while less than 400 core requests are left (the rest is kept for the bug-fix track)."""
    CALLS["n"] += 1
    if CALLS["n"] % 30:
        return
    run = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core | [.remaining,.reset]|@tsv"],
                         capture_output=True, text=True)
    remaining, reset = (int(x) for x in run.stdout.split())
    if remaining < 400:
        pause = max(5, reset - time.time() + 5)
        print(f"rate limit low ({remaining}), sleeping {pause:.0f}s", file=sys.stderr, flush=True)
        time.sleep(pause)


_raw, _json = B.gh_raw, B.gh_json
B.gh_raw = lambda *a: (_wait_for_quota(), _raw(*a))[1]
B.gh_json = lambda *a: (_wait_for_quota(), _json(*a))[1]


def find_commit(folders, ghsa):
    for folder in folders:
        path = Path(folder) / (ghsa + ".json")
        if path.exists():
            return B.read_json(path)
    raise SystemExit(f"{ghsa}: no fix commit in {folders}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--advisories", required=True)
    parser.add_argument("--commits", required=True, action="append")
    parser.add_argument("--files", required=True)
    parser.add_argument("--out", default="cases_cve2_data.json")
    parser.add_argument("--fetch", action="store_true", help="download the file contents (read-only gh api calls)")
    parser.add_argument("--first-cases", default="cases_cve_data.json", help="the first batch: its GHSA ids must not be reused")
    args = parser.parse_args()
    used = {c["meta"]["ghsa"] for c in json.loads(Path(args.first_cases).read_text(encoding="utf-8"))}
    ids = [r["ghsa"] for r in CURATED2]
    assert len(ids) == len(set(ids)), "duplicate GHSA in CURATED2"
    assert not used & set(ids), ("GHSA already used in cases_cve", sorted(used & set(ids)))
    advisories = B.load_advisories(args.advisories)
    page_eco = {}
    for path in sorted(Path(args.advisories).glob("*.json")):
        eco = path.stem.split("_")[0]
        for page in B.read_json(path):
            for advisory in page:
                page_eco[advisory["ghsa_id"]] = eco
    commit_url = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/commit/[0-9a-f]{7,40}$")
    cases, failures = [], []
    for row in CURATED2:
        advisory = advisories[row["ghsa"]]
        urls = []
        for ref in advisory.get("references") or []:
            url = (ref if isinstance(ref, str) else ref.get("url", "")).split("#")[0].split("?")[0].rstrip("/")
            if commit_url.match(url) and url not in urls:
                urls.append(url)
        advisory["_commit_url"] = urls[0]
        advisory["_ecosystem"] = page_eco[row["ghsa"]]
        commit = find_commit(args.commits, row["ghsa"])
        assert commit["sha"].startswith(advisory["_commit_url"].rsplit("/", 1)[1][:7]), (row["ghsa"], "fix commit differs from the advisory link")
        if args.fetch:
            B.fetch_files(row, advisory, commit, args.files)
        stored = B.read_json(Path(args.files) / (row["ghsa"] + ".json"))
        if args.fetch:
            owner, repo = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)", advisory["_commit_url"]).groups()
            bug_paths = {n for n in stored if row["only"] is not None or not B.NOT_SOURCE.search(n)}
            try:
                B.fetch_distractor(row, commit, owner, repo, args.files, bug_paths)
                limit = DCHARS.get(row["slug"])
                for _ in range(12):  # a commit with huge files is skipped: its message is added to the excluded words
                    path = Path(args.files) / (row["ghsa"] + ".distractor.json")
                    dist = B.read_json(path)
                    size = sum(len(f["before"]) + len(f["after"]) for f in dist["files"].values())
                    if limit is None or size <= limit:
                        break
                    path.unlink()
                    B.BAD_MESSAGE = re.compile(B.BAD_MESSAGE.pattern + "|" + re.escape(dist["message"]), re.I)
                    B.fetch_distractor(row, commit, owner, repo, args.files, bug_paths)
            except SystemExit as error:  # a repository without a fitting earlier commit: the case is dropped
                failures.append((row["slug"], str(error)))
                continue
        if not (Path(args.files) / (row["ghsa"] + ".distractor.json")).exists():
            continue
        distractor = B.read_json(Path(args.files) / (row["ghsa"] + ".distractor.json"))
        try:
            cases.append(B.build(row, advisory, commit, stored, distractor))
        except SystemExit as error:  # report every failing case at once instead of stopping at the first
            failures.append((row["slug"], str(error)))
    for case in cases:
        for bug in case["bugs"]:
            before, after = case["files"][bug["file"]]
            keep = [w for w in bug["words"] if not (w in before.lower() and w in after.lower())]
            if len(keep) < 3:
                failures.append((case["name"], f"fewer than 3 words left after dropping code words: {keep}"))
            bug["words"] = keep
    for slug, message in failures:
        print("FAILED", slug, message)
    if failures:
        raise SystemExit(f"{len(failures)} case(s) failed: fix CURATED2/AT2 and run again")
    Path(args.out).write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    for c in cases:
        m = c["meta"]
        bug_line = f" at={c['bugs'][0]['at'][:70]!r} ({m['at_kind']}) in {c['bugs'][0]['file']}" if c["bugs"] else ""
        print(f"{c['name']} | {m['language']} | {m['published']} | {m['severity']} | files {len(c['files'])} | "
              f"changed {B.changed_lines({k: tuple(v) for k, v in c['files'].items()})}{bug_line}")


if __name__ == "__main__":
    main()
