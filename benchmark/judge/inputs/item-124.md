# Judge input item-124

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-124.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'scanner/repo_scan.py'

@@ -0,0 +1,25 @@
__new hunk__
1 +"""Scan a public repository for committed secrets without checking it out."""
2 +from __future__ import annotations
3 +
4 +import logging
5 +import tempfile
6 +from pathlib import Path
7 +
8 +from . import safegit
9 +from .patterns import scan_tree
10 +from .report import Finding
11 +
12 +log = logging.getLogger(__name__)
13 +
14 +
15 +def scan_repository(url: str) -> list[Finding]:
16 +    """Clone into a temporary folder, export the regular files of HEAD as data, run the patterns over them."""
17 +    with tempfile.TemporaryDirectory(prefix="repo-scan-") as tmp:
18 +        base = Path(tmp)
19 +        repo = base / "clone"
20 +        safegit.clone(url, repo)
21 +        exported = base / "files"
22 +        exported.mkdir()
23 +        count = safegit.export_files(repo, exported)
24 +        log.info("%s: exported %d files", url, count)
25 +        return scan_tree(exported)


## File: 'scanner/report.py'

@@ -9,16 +9,20 @@ 
__new hunk__
9  class Finding:
10      path: str
11      rule: str
12      line: int
13  
14  
15  @dataclass
16  class Report:
17      target: str
18 +    source: str = "directory"
19      findings: list[Finding] = field(default_factory=list)
20 +    error: str | None = None
21  
22      def summary(self) -> str:
23 +        if self.error:
24 +            return f"{self.target}: not scanned ({self.error})"
25          return f"{self.target}: {len(self.findings)} findings"
26  
27      def to_json(self) -> str:
28          return json.dumps(asdict(self), indent=2)


## File: 'scanner/safegit.py'

@@ -0,0 +1,161 @@
__new hunk__
1 +"""Run git on a repository we do not trust and read files out of it without ever checking it out.
2 +
3 +Every git call of the scanner goes through run_git(). The clone is made by us, so its config is ours; nothing
4 +from the repository is executed, and files leave it only as plain data in a fresh temporary folder.
5 +"""
6 +from __future__ import annotations
7 +
8 +import logging
9 +import re
10 +import subprocess
11 +from dataclasses import dataclass
12 +from pathlib import Path, PurePosixPath
13 +from urllib.parse import urlsplit
14 +
15 +log = logging.getLogger(__name__)
16 +
17 +ALLOWED_HOSTS = frozenset({"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"})
18 +GIT_BASE = [
19 +    "git",
20 +    "-c", "core.hooksPath=/dev/null",
21 +    "-c", "core.fsmonitor=false",
22 +    "-c", "protocol.file.allow=never",
23 +    "-c", "protocol.ext.allow=never",
24 +    "-c", "http.followRedirects=false",
25 +    "-c", "transfer.fsckObjects=true",
26 +    "-c", "submodule.recurse=false",
27 +]
28 +GIT_ENV = {
29 +    "PATH": "/usr/bin:/bin",
30 +    "HOME": "/nonexistent",
31 +    "LC_ALL": "C",
32 +    "GIT_CONFIG_NOSYSTEM": "1",
33 +    "GIT_CONFIG_GLOBAL": "/dev/null",
34 +    "GIT_TERMINAL_PROMPT": "0",
35 +    "GIT_ALLOW_PROTOCOL": "https",
36 +}
37 +GIT_TIMEOUT = 120
38 +MAX_FILE_BYTES = 1_000_000
39 +MAX_TOTAL_BYTES = 50_000_000
40 +MAX_CLONE_BYTES = 200_000_000
41 +MAX_FILES = 5000
42 +OBJECT_ID = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
43 +REPOSITORY_PATH = re.compile(r"^/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+(?:\.git)?/?$")
44 +REGULAR_MODES = {"100644", "100755"}
45 +
46 +
47 +class GitError(RuntimeError):
48 +    pass
49 +
50 +
51 +@dataclass(frozen=True)
52 +class TreeEntry:
53 +    mode: str
54 +    oid: str
55 +    size: int
56 +    path: str
57 +
58 +
59 +def run_git(args: list[str], *, cwd: Path | None = None, timeout: int = GIT_TIMEOUT) -> bytes:
60 +    """The only place that starts git: fixed config overrides, a clean environment, no stdin, a time limit."""
61 +    try:
62 +        done = subprocess.run(
63 +            [*GIT_BASE, *args], cwd=cwd, env=GIT_ENV, stdin=subprocess.DEVNULL,
64 +            capture_output=True, timeout=timeout, check=True,
65 +        )
66 +    except subprocess.CalledProcessError as error:
67 +        detail = error.stderr.decode("utf-8", "replace").strip()[:300]
68 +        raise GitError(f"git {args[0]} failed: {detail}") from error
69 +    except subprocess.TimeoutExpired as error:
70 +        raise GitError(f"git {args[0]} timed out after {timeout}s") from error
71 +    return done.stdout
72 +
73 +
74 +def validate_url(url: str) -> str:
75 +    """Return the canonical clone URL (always ending in .git, because redirects are not followed)."""
76 +    try:
77 +        parts = urlsplit(url)
78 +        port = parts.port
79 +    except ValueError as error:
80 +        raise GitError("the URL is not valid") from error
81 +    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
82 +        raise GitError(f"only https URLs on {sorted(ALLOWED_HOSTS)} are scanned")
83 +    if parts.username or parts.password or port or parts.query or parts.fragment:
84 +        raise GitError("the URL must not carry credentials, a port, a query or a fragment")
85 +    if not REPOSITORY_PATH.match(parts.path):
86 +        raise GitError("the URL path must be /owner/repository")
87 +    path = parts.path.rstrip("/")
88 +    if not path.endswith(".git"):
89 +        path += ".git"
90 +    return f"https://{parts.hostname}{path}"
91 +
92 +
93 +def clone(url: str, dest: Path) -> None:
94 +    """Shallow clone without a working tree: no checkout means no filters, no hooks and no files to run."""
95 +    run_git(["clone", "--quiet", "--no-checkout", "--depth", "1", "--single-branch", "--no-tags",
96 +             "--", validate_url(url), str(dest)])
97 +    size = sum(p.stat().st_size for p in (dest / ".git").rglob("*") if p.is_file())
98 +    if size > MAX_CLONE_BYTES:
99 +        raise GitError(f"the clone is {size} bytes, over the limit of {MAX_CLONE_BYTES}")
100 +
101 +
102 +def list_tree(repo: Path) -> list[TreeEntry]:
103 +    """Regular files of HEAD. Symlinks and submodules are left out."""
104 +    out = run_git(["ls-tree", "-r", "-l", "-z", "--full-tree", "HEAD", "--"], cwd=repo)
105 +    entries = []
106 +    for record in out.split(b"\0"):
107 +        if not record:
108 +            continue
109 +        meta, _, raw_path = record.partition(b"\t")
110 +        mode, kind, oid, size = meta.decode("ascii").split()
111 +        if kind != "blob" or mode not in REGULAR_MODES:
112 +            continue
113 +        entries.append(TreeEntry(mode, oid, int(size), raw_path.decode("utf-8", "surrogateescape")))
114 +    return entries
115 +
116 +
117 +def safe_relative_path(raw: str) -> PurePosixPath | None:
118 +    path = PurePosixPath(raw)
119 +    if path.is_absolute() or not path.parts:
120 +        return None
121 +    for part in path.parts:
122 +        if part in (".", "..") or part.lower() == ".git" or "\\" in part:
123 +            return None
124 +    return path
125 +
126 +
127 +def read_blob(repo: Path, entry: TreeEntry) -> bytes:
128 +    """The object id comes from ls-tree and is checked to be hex, so it cannot be taken for an option."""
129 +    if not OBJECT_ID.match(entry.oid):
130 +        raise GitError(f"bad object id {entry.oid!r}")
131 +    data = run_git(["cat-file", "blob", entry.oid], cwd=repo)
132 +    if len(data) != entry.size:
133 +        raise GitError(f"{entry.path}: size changed while reading")
134 +    return data
135 +
136 +
137 +def export_files(repo: Path, dest: Path) -> int:
138 +    """Write the regular files of HEAD into dest as plain data (mode 600). Returns the number of files written."""
139 +    root = dest.resolve()
140 +    total = count = 0
141 +    for entry in list_tree(repo):
142 +        relative = safe_relative_path(entry.path)
143 +        if relative is None:
144 +            log.warning("skipping %r: unsafe path", entry.path)
145 +            continue
146 +        if entry.size > MAX_FILE_BYTES:
147 +            log.info("skipping %s: %d bytes", entry.path, entry.size)
148 +            continue
149 +        if count >= MAX_FILES or total + entry.size > MAX_TOTAL_BYTES:
150 +            log.warning("export limit reached after %d files", count)
151 +            break
152 +        target = (root / relative).resolve()
153 +        if not target.is_relative_to(root):
154 +            log.warning("skipping %r: leaves the export folder", entry.path)
155 +            continue
156 +        target.parent.mkdir(parents=True, exist_ok=True)
157 +        target.write_bytes(read_blob(repo, entry))
158 +        target.chmod(0o600)
159 +        total += entry.size
160 +        count += 1
161 +    return count


## File: 'scanner/worker.py'

@@ -3,16 +3,35 @@ 
__new hunk__
3  from pathlib import Path
4  
5  from .patterns import scan_tree
6  from .report import Report
7 +from .repo_scan import scan_repository
8 +from .safegit import GitError
9  
10  log = logging.getLogger(__name__)
11  
12  
13  def scan_directory(path: Path) -> Report:
14 +    report = Report(target=str(path), source="directory")
15      report.findings = scan_tree(path)
16      return report
17  
18  
19 +def scan_repo_url(url: str) -> Report:
20 +    report = Report(target=url, source="repository")
21 +    try:
22 +        report.findings = scan_repository(url)
23 +    except GitError as error:
24 +        log.warning("%s: %s", url, error)
25 +        report.error = str(error)
26 +    return report
27 +
28 +
29 +def run(targets: list[str]) -> list[Report]:
30 +    reports = []
31 +    for target in targets:
32 +        if target.startswith("https://"):
33 +            reports.append(scan_repo_url(target))
34 +        else:
35 +            reports.append(scan_directory(Path(target)))
36 +    log.info("scanned %d targets", len(reports))
37 +    return reports
__old hunk__
 from pathlib import Path
 
 from .patterns import scan_tree
 from .report import Report
 
 log = logging.getLogger(__name__)
 
 
 def scan_directory(path: Path) -> Report:
-    report = Report(target=str(path))
     report.findings = scan_tree(path)
     return report
 
 
-def run(paths: list[Path]) -> list[Report]:
-    return [scan_directory(path) for path in paths]


## File: 'tests/test_safegit.py'

@@ -0,0 +1,112 @@
__new hunk__
1 +import os
2 +import shutil
3 +import stat
4 +import subprocess
5 +from pathlib import Path
6 +
7 +import pytest
8 +
9 +from scanner import repo_scan, safegit
10 +from scanner.report import Finding
11 +from scanner.safegit import GitError
12 +
13 +PLAIN = ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false"]
14 +
15 +
16 +def make_repo(path: Path, files: dict[str, str], links: dict[str, str] | None = None) -> Path:
17 +    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
18 +    for name, text in files.items():
19 +        target = path / name
20 +        target.parent.mkdir(parents=True, exist_ok=True)
21 +        target.write_text(text)
22 +    for name, destination in (links or {}).items():
23 +        os.symlink(destination, path / name)
24 +    subprocess.run([*PLAIN, "-C", str(path), "add", "-A"], check=True)
25 +    subprocess.run([*PLAIN, "-C", str(path), "commit", "-q", "-m", "Fixture"], check=True)
26 +    return path
27 +
28 +
29 +@pytest.mark.parametrize("url, expected", [
30 +    ("https://github.com/example-org/example-repo", "https://github.com/example-org/example-repo.git"),
31 +    ("https://gitlab.com/example-org/example-repo.git", "https://gitlab.com/example-org/example-repo.git"),
32 +    ("https://codeberg.org/example-org/example.repo/", "https://codeberg.org/example-org/example.repo.git"),
33 +])
34 +def test_validate_url_returns_the_canonical_clone_url(url, expected):
35 +    assert safegit.validate_url(url) == expected
36 +
37 +
38 +@pytest.mark.parametrize("url", [
39 +    "file:///tmp/some-repo",
40 +    "http://github.com/example-org/example-repo",
41 +    "https://example.com/example-org/example-repo",
42 +    "https://github.com:8443/example-org/example-repo",
43 +    "https://github.com:abc/example-org/example-repo",
44 +    "https://user@github.com/example-org/example-repo",
45 +    "https://github.com/example-org/example-repo?ref=main",
46 +    "https://github.com/example-org/../example-repo/x",
47 +    "-oProxyCommand=true",
48 +])
49 +def test_validate_url_rejects_everything_else(url):
50 +    with pytest.raises(GitError):
51 +        safegit.validate_url(url)
52 +
53 +
54 +@pytest.mark.parametrize("raw", ["../x", "/etc/passwd", "a/../../b", ".git/config", "docs/.GIT/hooks/x", "a\\b", ""])
55 +def test_unsafe_paths_are_refused(raw):
56 +    assert safegit.safe_relative_path(raw) is None
57 +
58 +
59 +def test_ordinary_paths_are_kept():
60 +    assert str(safegit.safe_relative_path("src/app.py")) == "src/app.py"
61 +
62 +
63 +def test_export_copies_regular_files_only(tmp_path, monkeypatch):
64 +    monkeypatch.setattr(safegit, "MAX_FILE_BYTES", 50)
65 +    repo = make_repo(
66 +        tmp_path / "repo",
67 +        {"README.md": "hello\n", "src/app.py": "print('x')\n", "big.txt": "x" * 100},
68 +        links={"link": "/etc/hostname"},
69 +    )
70 +    out = tmp_path / "out"
71 +    out.mkdir()
72 +    assert safegit.export_files(repo, out) == 2
73 +    names = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
74 +    assert names == ["README.md", "src/app.py"]
75 +    assert stat.S_IMODE((out / "README.md").stat().st_mode) == 0o600
76 +    assert not (out / "link").exists()
77 +
78 +
79 +def test_the_config_of_the_repository_is_ignored(tmp_path):
80 +    repo = make_repo(tmp_path / "repo", {"a.txt": "one\n"})
81 +    marker = tmp_path / "marker"
82 +    hook = tmp_path / "fsmonitor-hook"
83 +    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
84 +    hook.chmod(0o755)
85 +    subprocess.run(["git", "-C", str(repo), "config", "core.fsmonitor", str(hook)], check=True)
86 +    (repo / "a.txt").write_text("two\n")
87 +    safegit.run_git(["status", "--porcelain"], cwd=repo)
88 +    assert not marker.exists()
89 +
90 +
91 +def test_file_urls_are_refused_by_git_itself(tmp_path):
92 +    source = make_repo(tmp_path / "source", {"a.txt": "one\n"})
93 +    with pytest.raises(GitError):
94 +        safegit.run_git(["clone", "--quiet", "--", f"file://{source}", str(tmp_path / "dest")])
95 +
96 +
97 +def test_clone_refuses_other_hosts(tmp_path):
98 +    with pytest.raises(GitError):
99 +        safegit.clone("https://example.com/example-org/example-repo", tmp_path / "clone")
100 +
101 +
102 +def test_scan_repository_runs_the_patterns_over_exported_files(tmp_path, monkeypatch):
103 +    source = make_repo(tmp_path / "source", {"README.md": "hello\n", "src/app.py": "print('x')\n"})
104 +    monkeypatch.setattr(repo_scan.safegit, "clone", lambda url, dest: shutil.copytree(source, dest))
105 +    monkeypatch.setattr(
106 +        repo_scan,
107 +        "scan_tree",
108 +        lambda folder: [Finding(path=str(p.relative_to(folder)), rule="seen", line=1)
109 +                        for p in sorted(folder.rglob("*")) if p.is_file()],
110 +    )
111 +    findings = repo_scan.scan_repository("https://github.com/example-org/example-repo")
112 +    assert [f.path for f in findings] == ["README.md", "src/app.py"]


## File: 'docs/scanning-untrusted-repos.md'

@@ -0,0 +1,25 @@
__new hunk__
1 +# Scanning repositories we do not trust
2 +
3 +`scanner/repo_scan.py` looks for committed secrets in a public repository. The repository is hostile data, so the scan
4 +never builds, runs or checks out anything from it.
5 +
6 +## What the scanner does
7 +
8 +1. `validate_url` accepts only `https://` URLs on a short list of hosts (`ALLOWED_HOSTS`), without credentials, port,
9 +   query or fragment, and with a path of the form `/owner/repository`. It returns the canonical clone URL ending in
10 +   `.git`, because redirects are not followed.
11 +2. `clone` makes a shallow clone without a working tree (`--no-checkout --depth 1 --single-branch --no-tags`). The
12 +   clone is created by our git, so its config is ours: nothing of the remote's configuration is copied.
13 +3. `export_files` lists the regular files of `HEAD` with `git ls-tree`, reads each one with `git cat-file blob` and
14 +   writes it to a temporary folder as a plain file with mode 600.
15 +4. The secret patterns run over that folder. The temporary folders are removed afterwards.
16 +
17 +## Controls
18 +
19 +- One function, `run_git`, starts git. It adds `-c core.hooksPath=/dev/null`, `core.fsmonitor=false`,
20 +  `protocol.file.allow=never`, `protocol.ext.allow=never`, `http.followRedirects=false` and
21 +  `transfer.fsckObjects=true`, and runs git with an empty environment apart from `GIT_CONFIG_NOSYSTEM=1`,
22 +  `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_TERMINAL_PROMPT=0` and `GIT_ALLOW_PROTOCOL=https`.
23 +- Symlinks and submodules are skipped. Paths that are absolute, contain `..` or a `.git` component, or leave the export
24 +  folder are skipped.
25 +- Limits: 1 MB per file, 50 MB and 5000 files in total, 200 MB for the clone, 120 seconds per git command.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: scanner/worker.py
lines: 21-25
header: Narrow Error Handling
content:
`scan_repo_url` only catches `GitError`, but `scan_repository` can also fail with non-git exceptions. For example, `export_files` calls `target.parent.mkdir(parents=True, exist_ok=True)` for every exported path, so a repository containing an extremely deep path raises `OSError` (ENAMETOOLONG); `list_tree` can additionally raise `ValueError`/`UnicodeDecodeError` while parsing `ls-tree` output. Since `run()` iterates over all targets, a single hostile repository aborts the whole batch and none of the remaining targets get scanned.

--- R02 ---
file: scanner/safegit.py
lines: 110-113
header: Missing Size Extraction
content:
After fixing the unpacking, the size needs to be extracted from `raw_path`. The current code doesn't extract size from `raw_path`, which contains `<size> <filename>`.

--- R03 ---
file: scanner/safegit.py
lines: 97-99
header: Ineffective Size Limit
content:
`MAX_CLONE_BYTES` is measured only after `git clone` has already finished, so it does not bound anything. `--depth 1` still transfers every blob reachable from HEAD, and a public repository with many large files (each under the usual per-file cap) can fill the scanner's disk before the check ever runs; the limit then only rejects the repository after the damage is done. A bound enforced during the transfer, or a dedicated quota/temporary volume for the clone, is needed to actually protect the host.

--- R04 ---
file: scanner/repo_scan.py
lines: 23-25
header: Silent Truncation
content:
`export_files` silently skips files larger than `MAX_FILE_BYTES` and stops once `MAX_FILES` or `MAX_TOTAL_BYTES` is reached, but `scan_repository` returns only the findings and `Report` carries no indication that the scan was incomplete. A secret committed in a 2 MB file, or in a repository with more than 5000 files, therefore yields a report reading "0 findings", indistinguishable from a genuinely clean scan. Surfacing the truncation (for example through `Report.error` or a dedicated field) would stop partial scans from being reported as clean results.

--- R05 ---
file: scanner/safegit.py
lines: 43
header: Validation Gap
content:
The `REPOSITORY_PATH` regex uses the character class `[A-Za-z0-9._-]+` for each path component, which allows `.` and `..` as valid components. A URL like `https://github.com/../example-repo` passes validation and produces the clone URL `https://github.com/../example-repo.git`. While this does not lead to local filesystem traversal (the `..` is in the HTTP URL path, not a local path), it bypasses the intended `/owner/repository` shape check and could cause the clone to hit an unexpected endpoint or fail in a confusing way. Tightening the component pattern to exclude leading/trailing dots (e.g. `[A-Za-z0-9_-][A-Za-z0-9._-]*[A-Za-z0-9_-]` or simply rejecting components that are exactly `.` or `..`) would close the gap.

--- R06 ---
file: scanner/safegit.py
lines: 110
header: Parsing Bug
content:
The `list_tree` function incorrectly parses `git ls-tree` output. The code tries to unpack 4 values from `meta` (mode, kind, oid, size), but `meta` only contains 3 space-separated values (mode, kind, oid). The size is in `raw_path`, not `meta`. This causes a ValueError when processing any repository.

--- R07 ---
file: scanner/worker.py
lines: 32
header: Minor
content:
The scheme check is case-sensitive, so a URL such as `HTTPS://github.com/owner/repo` would be routed to `scan_directory` and treated as a filesystem path instead of being passed to `scan_repo_url` (and ultimately rejected by `validate_url`).

--- R08 ---
file: scanner/safegit.py
lines: 74-90
header: Possible Bug
content:
The `validate_url` function does not handle the case where the URL path is empty or does not match the expected pattern. This could lead to unexpected behavior or errors if the URL is malformed.

--- R09 ---
file: scanner/safegit.py
lines: 59-71
header: Possible Bug
content:
The `run_git` function does not handle the case where the `cwd` parameter is `None` and the git command requires a working directory. This could lead to unexpected behavior or errors if the command is not designed to run without a working directory.

--- R10 ---
file: scanner/safegit.py
lines: 110-111
header: Possible Bug
content:
`list_tree` unpacks the `ls-tree` meta into exactly four fields, but git only emits a size field for blobs. Tree entries (present in any repository that contains a directory) have only three fields in the meta, so the unpacking raises an unhandled `ValueError` before the `kind != "blob"` check on the next line can filter them out. This would crash the scan on virtually any real repository.

=== END OF REMARKS ===
