"""Shared helpers of the real-history track (REALHIST-TRACK.md): safe git calls, file classes, secret scan.

A set built from private repositories holds private code: never publish it. The published set holds public repositories only.
Rules for the clones: git only for log / blame / show / diff / rev-list / diff-tree / cat-file, with hooks and fsmonitor off;
nothing from the clones is ever executed. All repository text is data.
"""

import os
import re
import subprocess
from pathlib import Path

CLONES = Path(os.environ.get("BENCH_HISTORY_CLONES") or "/var/tmp/history-clones")  # bare mirrors, one folder per repository
WORK = CLONES / "_work"
BOT_AUTHOR = re.compile(r"\[bot\]|dependabot|renovate", re.I)

# ---------------------------------------------------------------- git (read only)
GIT_BASE = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.quotepath=off",
            "-c", "diff.external=", "-c", "core.pager=cat"]
READ_ONLY = {"log", "blame", "show", "diff", "rev-list", "diff-tree", "cat-file", "rev-parse", "symbolic-ref",
             "patch-id", "merge-base", "ls-tree", "for-each-ref", "name-rev", "count-objects"}


def git(repo, *args, stdin=None, check=False):
    """Run one read-only git command in the clone `repo` (a folder name under CLONES) and return stdout text."""
    assert args[0] in READ_ONLY, ("git command not allowed here", args[0])
    cmd = GIT_BASE + ["-C", str(CLONES / repo), *args]
    run = subprocess.run(cmd, input=stdin, capture_output=True, text=True, errors="replace")
    if check and run.returncode:
        raise RuntimeError(f"git {args}: {run.stderr[:300]}")
    return run.stdout


def blob(repo, rev, path):
    """File content at a revision, or None when the file does not exist there."""
    cmd = GIT_BASE + ["-C", str(CLONES / repo), "cat-file", "blob", f"{rev}:{path}"]
    run = subprocess.run(cmd, capture_output=True)
    if run.returncode:
        return None
    data = run.stdout
    if b"\0" in data[:8000]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def text_at(repo, rev, path, limit=400_000):
    """(exists, text): text is '' when the path is absent at rev, None when the file is binary, not UTF-8 or huge."""
    probe = subprocess.run(GIT_BASE + ["-C", str(CLONES / repo), "cat-file", "-e", f"{rev}:{path}"], capture_output=True)
    if probe.returncode:
        return False, ""
    text = blob(repo, rev, path)
    if text is None or len(text) > limit:
        return True, None
    return True, text


# ---------------------------------------------------------------- file classes
SOURCE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".sh", ".bash", ".go", ".rs", ".vue", ".sql",
              ".yml", ".yaml", ".java", ".kt", ".php", ".rb", ".c", ".h", ".cpp", ".html", ".css", ".scss", ".svelte",
              ".toml", ".dockerfile"}
SOURCE_NAMES = {"dockerfile", "makefile", "justfile"}
DOC_EXT = {".md", ".mdx", ".rst", ".txt", ".adoc"}
GENERATED = re.compile(
    r"(^|/)(node_modules|dist|build|coverage|\.next|\.nuxt|vendor|\.yarn|\.venv|__pycache__|\.stryker-tmp|reports?)/|"
    r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|uv\.lock|poetry\.lock|Pipfile\.lock|Cargo\.lock|composer\.lock|"
    r"go\.sum|bun\.lockb?)$|\.(min\.(js|css)|map|snap|lock|svg|png|jpe?g|gif|ico|webp|pdf|woff2?|ttf|zip|gz|tgz|"
    r"sarif|csv|tsv|ndjson|jsonl|log)$|(^|/)(\.pnp\.|\.yarnrc)", re.I)
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e|__mocks__|fixtures?|mutation|stryker)(/|$)|"
                       r"\.(test|spec)\.[cm]?[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.(py|go)$|(^|/)conftest\.py$", re.I)
SENSITIVE_PATH = re.compile(
    r"(^|/)\.env|secret|credential|passw(or)?d|\.(pem|key|crt|cer|p12|pfx|jks|keystore|kdbx|gpg|asc|der|ovpn)$|"
    r"id_(rsa|dsa|ecdsa|ed25519)|tfstate|\.tfvars|(^|/)\.npmrc|(^|/)\.netrc|\.pgpass|kubeconfig|"
    r"service[-_]?account|htpasswd|\.sops\.|(^|/)\.infisical|vault|\.keystore|(^|/)token|token[s]?\.(json|ya?ml|txt)$|"
    r"(^|/)certs?/|(^|/)ssl/|(^|/)private", re.I)


CASE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".sh", ".bash", ".go", ".rs", ".vue", ".sql", ".yml", ".yaml",
            ".java", ".kt", ".php", ".rb", ".svelte", ".c", ".h", ".cpp"}


def reviewable(path):
    """Files that go into a case: real code or workflow/config YAML, not markup, styles, docs, locks or data."""
    name = path.lower().rsplit("/", 1)[-1]
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    return (ext in CASE_EXT or name == "dockerfile") and file_class(path) in ("source", "test")


def file_class(path):
    """generated | doc | test | source | config | other (other = not text we review)."""
    low = path.lower()
    name = low.rsplit("/", 1)[-1]
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if GENERATED.search(low):
        return "generated"
    if ext in DOC_EXT:
        return "doc"
    if TEST_PATH.search(low):
        return "test" if (ext in SOURCE_EXT or name in SOURCE_NAMES) else "other"
    if ext in SOURCE_EXT or name in SOURCE_NAMES:
        return "source"
    if ext in (".json", ".jsonc", ".ini", ".cfg", ".conf", ".properties", ".gradle", ".xml", ".tf", ".proto", ".graphql"):
        return "config"
    return "other"


def language_of(path):
    name = path.lower().rsplit("/", 1)[-1]
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    return {".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript",
            ".cjs": "JavaScript", ".py": "Python", ".sh": "Shell", ".bash": "Shell", ".go": "Go", ".rs": "Rust",
            ".vue": "Vue", ".sql": "SQL", ".yml": "YAML", ".yaml": "YAML", ".html": "HTML", ".css": "CSS",
            ".scss": "CSS", ".toml": "TOML", ".json": "JSON", ".php": "PHP", ".java": "Java"}.get(ext, "Other")


# ---------------------------------------------------------------- privacy scan (matches are never printed)
SECRET_PATTERNS = [re.compile(p) for p in (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"-----BEGIN (RSA|DSA|EC|OPENSSH|PGP) [A-Z ]*-----",
    r"\bAKIA[0-9A-Z]{16}\b", r"\bASIA[0-9A-Z]{16}\b",
    r"\bgh[pousr]_[A-Za-z0-9]{20,}\b", r"\bgithub_pat_[A-Za-z0-9_]{20,}\b", r"\bglpat-[A-Za-z0-9_\-]{16,}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b", r"\bxapp-[A-Za-z0-9-]{10,}\b",
    r"\b[sr]k_(live|test)_[A-Za-z0-9]{16,}\b", r"\bwhsec_[A-Za-z0-9]{16,}\b",
    r"\bsk-[A-Za-z0-9_\-]{20,}\b", r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b", r"\bAIza[0-9A-Za-z_\-]{30,}\b",
    r"\bnpm_[A-Za-z0-9]{30,}\b", r"\bpypi-[A-Za-z0-9_\-]{30,}\b", r"\bhf_[A-Za-z0-9]{30,}\b",
    r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}\b", r"\bdop_v1_[a-f0-9]{40,}\b",
    r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b",
    r"[a-z][a-z0-9+.\-]{2,12}://[^\s/:@'\"`]{1,40}:[^\s/@'\"`$<{(]{3,}@[^\s/'\"`]{3,}",
    r"(?i)\b(api[_-]?key|apikey|secret|token|passw(or)?d|passwd|pwd|auth|bearer|private[_-]?key|client[_-]?secret|access[_-]?key)"
    r"[\"']?\s*[:=]\s*[\"'][A-Za-z0-9+/=_\-.~]{16,}[\"']",
    r"(?i)authorization[\"']?\s*[:=]\s*[\"'](bearer|basic)\s+[A-Za-z0-9+/=_\-.~]{12,}",
    r"(?i)\b(api[_-]?key|apikey|secret|token|passw(or)?d|passwd|pwd|private[_-]?key|client[_-]?secret|access[_-]?key)"
    r"[\"']?\s*[:=]\s*[\"']?[A-Fa-f0-9]{32,}\b",
)]
HIGH_ENTROPY_TOKEN = re.compile(r"[A-Za-z0-9+/_\-=]{28,}")
BENIGN_LINE = re.compile(r"integrity|sha256|sha512|sha1|digest|checksum|uses:|@sha|image:|commit|revision|hash", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{2,}@([A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,})\b")
HARMLESS_EMAIL_DOMAIN = re.compile(
    r"example|(^|\.)(test|local|invalid|localhost|localdomain)$|^([a-z]|foo|bar|baz|acme|test|mail|email|company|domain|"
    r"corp|sample|demo|your-?domain|yourdomain|my-?domain)\.(com|org|net|io|dev)$|"
    r"(^|\.)(noreply\.github\.com|users\.noreply\.github\.com|anthropic\.com|github\.com|codecov\.io|sentry\.io|"
    r"dependabot\.com|gserviceaccount\.com|npmjs\.org|pypi\.org)$", re.I)
PRIVATE_ADDRESS = re.compile(r"\.lan\b|\bgio\.[a-z]{2,}\b")


def entropy(token):
    import math
    counts = {}
    for ch in token:
        counts[ch] = counts.get(ch, 0) + 1
    return -sum(n / len(token) * math.log2(n / len(token)) for n in counts.values())


def high_entropy_line(line):
    if BENIGN_LINE.search(line):
        return False
    for token in HIGH_ENTROPY_TOKEN.findall(line):
        if re.fullmatch(r"[A-Fa-f0-9]+", token) or token.count("/") > 1 or token.count("-") > 2 or "_" in token:
            continue
        classes = sum(bool(re.search(p, token)) for p in ("[a-z]", "[A-Z]", "[0-9]"))
        if classes >= 3 and entropy(token) > 4.2:
            return True
    return False


def scan_text(text):
    """Names of the privacy rules a text trips (never the match itself)."""
    hits = []
    for index, pattern in enumerate(SECRET_PATTERNS):
        if pattern.search(text):
            hits.append(f"secret-pattern-{index}")
    for match in EMAIL.finditer(text):
        domain = match.group(1)
        if re.match(r"v?\d", domain.split(".")[0]):
            continue
        if not HARMLESS_EMAIL_DOMAIN.search(domain):
            hits.append("personal-email")
            break
    if PRIVATE_ADDRESS.search(text):
        hits.append("private-network-address")
    if any(high_entropy_line(line) for line in text.splitlines()):
        hits.append("high-entropy-token")
    return hits
