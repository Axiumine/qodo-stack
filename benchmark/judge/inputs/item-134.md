# Judge input item-134

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-134.json. Use only this file and the rubric.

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


## File: 'scanner/gitdump.py'

@@ -1,15 +1,19 @@ 
__new hunk__
1  """Fetch the files of an exposed .git directory over HTTP into a local folder. Nothing is executed here."""
2  from __future__ import annotations
3  
4  import logging
5 +import os
6  import re
7 +import subprocess
8  import zlib
9  from dataclasses import dataclass, field
10  from pathlib import Path
11  
12  import requests
13  
14 +from .report import Commit
15 +
16  log = logging.getLogger(__name__)
17  
18  FIXED_FILES = ("HEAD", "config", "index", "packed-refs", "description", "info/exclude", "logs/HEAD")
19  OBJECT_ID = re.compile(r"^[0-9a-f]{40}$")

@@ -16,7 +20,10 @@ OBJECT_ID = re.compile(r"^[0-9a-f]{40}$")
__new hunk__
20  REF_NAME = re.compile(r"^refs/[A-Za-z0-9._/-]{1,200}$")
21  MAX_OBJECTS = 5000
22  MAX_FILE_BYTES = 5_000_000
23 +GIT_TIMEOUT = 120
24 +GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "LC_ALL": "C"}
25 +HISTORY_FORMAT = "%H%x1f%an%x1f%ae%x1f%aI%x1f%s"
26  
27  
28  class DumpError(Exception):
29      pass

@@ -23,11 +30,11 @@ class DumpError(Exception):
__new hunk__
30  
31  
32  @dataclass
33  class DumpResult:
34      base_url: str
35      dest: Path
36 +    object_count: int = 0
37      refs: list[str] = field(default_factory=list)
38  
39  
40  def _fetch(session: requests.Session, url: str) -> bytes | None:
__old hunk__
 
 
 @dataclass
 class DumpResult:
     base_url: str
     dest: Path
-    objects: int = 0
     refs: list[str] = field(default_factory=list)
 
 
 def _fetch(session: requests.Session, url: str) -> bytes | None:

@@ -101,11 +108,37 @@ def fetch_git_dir(base_url: str, dest: Path) -> DumpResult:
__new hunk__
108              continue
109          seen.add(oid)
110          name = f"objects/{oid[:2]}/{oid[2:]}"
111          raw = _fetch(session, root + name)
112          if raw is None:
113              continue
114          _save(dest, name, raw)
115          queue.extend(_object_children(raw))
116 +    result.object_count = len(seen)
117 +    log.info("fetched %d objects and %d refs from %s", len(seen), len(result.refs), base_url)
118      return result
119 +
120 +
121 +def _git_env() -> dict[str, str]:
122 +    return {**os.environ, **GIT_ENV}
123 +
124 +
125 +def rebuild_worktree(repo_dir: Path) -> None:
126 +    """Check the history downloaded from the scanned site out into repo_dir, so the secret patterns see real files."""
127 +    subprocess.run(
128 +        ["git", "-C", str(repo_dir), "checkout", "--", "."],
129 +        check=True, capture_output=True, env=_git_env(), timeout=GIT_TIMEOUT,
130 +    )
131 +    log.info("rebuilt the working tree in %s", repo_dir)
132 +
133 +
134 +def read_history(repo_dir: Path, limit: int = 50) -> list[Commit]:
135 +    """Author, date and subject of the newest commits of the dump."""
136 +    done = subprocess.run(
137 +        ["git", "-C", str(repo_dir), "log", f"--max-count={limit}", f"--format={HISTORY_FORMAT}"],
138 +        check=True, capture_output=True, text=True, env=_git_env(), timeout=GIT_TIMEOUT,
139 +    )
140 +    commits = []
141 +    for line in done.stdout.splitlines():
142 +        sha, author, email, date, subject = line.split("\x1f", 4)
143 +        commits.append(Commit(sha=sha, author=author, email=email, date=date, subject=subject))
144 +    return commits
__old hunk__
             continue
         seen.add(oid)
         name = f"objects/{oid[:2]}/{oid[2:]}"
         raw = _fetch(session, root + name)
         if raw is None:
             continue
         _save(dest, name, raw)
         queue.extend(_object_children(raw))
-    result.objects = len(seen)
-    log.info("fetched %d objects from %s", len(seen), base_url)
     return result


## File: 'scanner/report.py'

@@ -9,20 +9,36 @@ 
__new hunk__
9  class Finding:
10      path: str
11      rule: str
12      line: int
13  
14  
15 +@dataclass
16 +class Commit:
17 +    sha: str
18 +    author: str
19 +    email: str
20 +    date: str
21 +    subject: str
22 +
23 +
24  @dataclass
25  class Report:
26      target: str
27      exposed_git: bool = False
28 +    object_count: int = 0
29      findings: list[Finding] = field(default_factory=list)
30 +    commits: list[Commit] = field(default_factory=list)
31  
32      def summary(self) -> str:
33          if not self.exposed_git:
34              return f"{self.target}: no exposed .git"
35 +        return (
36 +            f"{self.target}: .git exposed, {self.object_count} objects, {len(self.commits)} commits by "
37 +            f"{len(self.authors())} authors, {len(self.findings)} findings"
38 +        )
39 +
40 +    def authors(self) -> list[str]:
41 +        return sorted({commit.email for commit in self.commits})
42  
43      def to_json(self) -> str:
44          return json.dumps(asdict(self), indent=2)
__old hunk__
 class Finding:
     path: str
     rule: str
     line: int
 
 
 @dataclass
 class Report:
     target: str
     exposed_git: bool = False
-    objects: int = 0
     findings: list[Finding] = field(default_factory=list)
 
     def summary(self) -> str:
         if not self.exposed_git:
             return f"{self.target}: no exposed .git"
-        return f"{self.target}: .git exposed, {self.objects} objects, {len(self.findings)} findings"
 
     def to_json(self) -> str:
         return json.dumps(asdict(self), indent=2)


## File: 'scanner/worker.py'

@@ -1,34 +1,42 @@ 
__new hunk__
1  """Scan queue: one worker pulls targets, fetches what they expose and stores findings."""
2  import logging
3 +import subprocess
4  import tempfile
5  from concurrent.futures import ThreadPoolExecutor
6  from pathlib import Path
7  
8 +from .gitdump import DumpError, fetch_git_dir, read_history, rebuild_worktree
9  from .patterns import scan_tree
10  from .report import Report
11  
12  log = logging.getLogger(__name__)
13  
14 +MAX_PARALLEL = 4
15  
16  
17 +def scan_target(url: str, workdir: Path) -> Report:
18      report = Report(target=url)
19 +    log.info("scanning %s", url)
20      try:
21          result = fetch_git_dir(url, workdir / "dump")
22      except DumpError as error:
23          log.info("%s: %s", url, error)
24          return report
25      report.exposed_git = True
26 +    report.object_count = result.object_count
27 +    try:
28 +        rebuild_worktree(result.dest)
29 +        report.commits = read_history(result.dest)
30 +    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
31 +        log.warning("%s: could not rebuild the history: %s", url, error)
32      report.findings = scan_tree(result.dest)
33 +    log.info("%s: %s", url, report.summary())
34      return report
35  
36  
37  def run(urls: list[str]) -> list[Report]:
38      with tempfile.TemporaryDirectory(prefix="scan-") as tmp:
39          base = Path(tmp)
40 +        with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
41 +            futures = [pool.submit(scan_target, url, base / f"{i}") for i, url in enumerate(urls)]
42              return [f.result() for f in futures]
__old hunk__
 """Scan queue: one worker pulls targets, fetches what they expose and stores findings."""
 import logging
 import tempfile
 from concurrent.futures import ThreadPoolExecutor
 from pathlib import Path
 
-from .gitdump import DumpError, fetch_git_dir
 from .patterns import scan_tree
 from .report import Report
 
 log = logging.getLogger(__name__)
 
-PARALLEL = 8
 
 
-def scan_site(url: str, workdir: Path) -> Report:
     report = Report(target=url)
     try:
         result = fetch_git_dir(url, workdir / "dump")
     except DumpError as error:
         log.info("%s: %s", url, error)
         return report
     report.exposed_git = True
-    report.objects = result.objects
     report.findings = scan_tree(result.dest)
     return report
 
 
 def run(urls: list[str]) -> list[Report]:
     with tempfile.TemporaryDirectory(prefix="scan-") as tmp:
         base = Path(tmp)
-        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
-            futures = [pool.submit(scan_site, url, base / f"{i}") for i, url in enumerate(urls)]
             return [f.result() for f in futures]


## File: 'tests/test_gitdump.py'

@@ -1,9 +1,21 @@ 
__new hunk__
1 +import subprocess
2  import zlib
3 +from pathlib import Path
4  
5  import pytest
6  
7 +from scanner.gitdump import DumpError, _object_children, _refs, read_history, rebuild_worktree
8 +
9 +
10 +def make_fixture(path: Path) -> Path:
11 +    plain = ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false", "-C", str(path)]
12 +    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
13 +    (path / "app.cfg").write_text("mode=test\n")
14 +    subprocess.run([*plain, "add", "app.cfg"], check=True)
15 +    subprocess.run([*plain, "commit", "-q", "-m", "Add config"], check=True)
16 +    (path / "app.cfg").unlink()
17 +    return path
18  
19  
20  def loose(kind: bytes, body: bytes) -> bytes:
21      return zlib.compress(kind + b" " + str(len(body)).encode() + b"\0" + body)
__old hunk__
 import zlib
 
 import pytest
 
-from scanner.gitdump import DumpError, _object_children, _refs
 
 
 def loose(kind: bytes, body: bytes) -> bytes:
     return zlib.compress(kind + b" " + str(len(body)).encode() + b"\0" + body)

@@ -17,8 +29,27 @@ 
__new hunk__
29  def test_tree_children():
30      entry = b"100644 a.txt\0" + bytes.fromhex("c" * 40)
31      assert _object_children(loose(b"tree", entry)) == ["c" * 40]
32  
33  
34  def test_refs_reject_traversal():
35      names = _refs(b"ref: refs/heads/main\n", b"# pack-refs\n" + b"d" * 40 + b" refs/../../etc/x\n")
36      assert names == ["refs/heads/main"]
37 +
38 +
39 +def test_rebuild_worktree_restores_the_files(tmp_path):
40 +    repo = make_fixture(tmp_path)
41 +    rebuild_worktree(repo)
42 +    assert (repo / "app.cfg").read_text() == "mode=test\n"
43 +
44 +
45 +def test_read_history_parses_the_log(tmp_path):
46 +    repo = make_fixture(tmp_path)
47 +    commits = read_history(repo, limit=5)
48 +    assert [commit.subject for commit in commits] == ["Add config"]
49 +    assert commits[0].email == "fixture@example.com"
50 +
51 +
52 +def test_history_of_an_empty_repository_fails_cleanly(tmp_path):
53 +    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
54 +    with pytest.raises(subprocess.CalledProcessError):
55 +        read_history(tmp_path)


## File: 'docs/exposed-git.md'

@@ -2,6 +2,12 @@
__new hunk__
2  
3  The scanner looks for sites that serve their `.git` directory and reports what an outsider could read from it.
4  
5 +## Packed objects and history
6 +
7 +Objects are stored compressed, so the secret patterns need real files to be useful. After the download the worker
8 +rebuilds the working tree of the dump and reads the newest commits (author, date, subject). The report lists the
9 +commit count and the distinct author addresses, which tells the site owner who has pushed to the exposed history.
10 +
11  ## What is fetched
12  
13  `fetch_git_dir` downloads `HEAD`, `config`, `index`, `packed-refs`, the refs they name and every loose object that is

@@ -10,7 +16,7 @@ reachable from them into `<workdir>/dump/.git/`. Requests do not follow redirect
__new hunk__
16  ## What is reported
17  
18  - whether `.git/HEAD` is readable at all,
19 +- how many objects could be fetched and how many commits and authors they hold,
20  - the findings of the secret patterns (`scanner/patterns.py`) over the downloaded files.
21  
22 +The worker runs at most four sites in parallel (`MAX_PARALLEL`).
__old hunk__
 ## What is reported
 
 - whether `.git/HEAD` is readable at all,
-- how many objects could be fetched,
 - the findings of the secret patterns (`scanner/patterns.py`) over the downloaded files.
 
-Loose objects are zlib compressed, so the patterns only ever saw `config`, the refs and the logs.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: scanner/worker.py
lines: 30-31
header: Missing Exception Handling
content:
The scan_target function catches subprocess.CalledProcessError and subprocess.TimeoutExpired when calling rebuild_worktree and read_history, but does not catch FileNotFoundError. If the git executable is not installed on the system, FileNotFoundError will propagate up and crash the worker instead of being handled gracefully.

--- R02 ---
file: scanner/worker.py
lines: 30-31
header: Uncaught Failures Abort Whole Run
content:
The new git step only catches `CalledProcessError` and `TimeoutExpired`. If `git` is not installed or not on `PATH`, `subprocess.run` raises `FileNotFoundError` (an `OSError`), and a decode failure raises `UnicodeDecodeError`; neither is caught, so `scan_target` propagates and the list comprehension over `f.result()` in `run()` raises, discarding every report already collected. A single missing binary therefore fails the whole scan instead of degrading to "no history".

--- R03 ---
file: scanner/worker.py
lines: 32
header: Symlink Escape Into Scanner
content:
Checking out the downloaded history materializes attacker-controlled blobs on disk, including mode 120000 entries that become symlinks pointing anywhere (for example `secret -> /etc/shadow` or `-> ../../../home/user/.ssh/id_rsa`). `scan_tree` is then run over that directory, and if it opens files through the symlinks (the default for `Path.read_text`/`open`) it reads arbitrary host files and reports their contents, leaking data the target never exposed. Symlinks should be skipped, or their resolved targets verified to stay inside `result.dest`, before scanning.

--- R04 ---
file: scanner/gitdump.py
lines: 24
header: Non-ASCII garbling
content:
Setting `LC_ALL=C` forces git to use ASCII as its output encoding. When `read_history` runs `git log` with `text=True`, any commit subject containing non-ASCII characters (e.g. accented letters, CJK) will be replaced with `?` in the resulting `Commit` objects, silently corrupting the report data. This only manifests for non-ASCII commit messages, but it is a realistic scenario for international teams. Using `C.UTF-8` (or omitting `LC_ALL` entirely) avoids the conversion while still keeping deterministic behaviour.

--- R05 ---
file: scanner/worker.py
lines: 17-34
header: Possible Bug
content:
The `scan_target` function does not handle the case where the `rebuild_worktree` or `read_history` functions raise exceptions other than `subprocess.CalledProcessError` or `subprocess.TimeoutExpired`. This could lead to the report not being populated with commit information if an unexpected error occurs.

--- R06 ---
file: scanner/gitdump.py
lines: 136-139
header: Decode Error on Non-ASCII History
content:
`read_history` uses `text=True` without an explicit encoding, so Python decodes git's output with the scanner process locale encoding (ASCII or cp1252 on many hosts, and `LC_ALL=C` is only applied to the child, not to the decoding). Any target whose commits contain non-ASCII author names, emails or subjects raises `UnicodeDecodeError` while decoding `done.stdout`. That exception is not in the worker's `except` tuple, so it propagates out of `scan_target` and `f.result()` aborts the entire batch instead of just skipping that target.

--- R07 ---
file: scanner/gitdump.py
lines: 127-130
header: RCE via Attacker-Controlled Git Config
content:
`rebuild_worktree` runs `git checkout` inside a repository whose `.git/config` was downloaded verbatim from the scanned target (`config` is in `FIXED_FILES`), so the remote host fully controls it. Config keys such as `filter.<name>.smudge`, `core.fsmonitor`, `core.hooksPath` or `core.attributesFile` make git execute arbitrary commands during checkout, giving code execution on the scanner host. `core.worktree` in the same file can also redirect the checkout and write files outside the temporary directory. `_git_env()` additionally inherits the whole environment, so `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or `GIT_CONFIG_PARAMETERS` set on the scanner can redirect or inject into the command. The overrides below harden the common cases, but smudge/clean filters declared under arbitrary names still run; the robust fix is to materialize blobs with `git ls-tree`/`git cat-file` (or run git in a sandbox) instead of `checkout`.

--- R08 ---
file: scanner/gitdump.py
lines: 134-144
header: Possible Bug
content:
The `read_history` function does not handle the case where the git log output is empty or malformed, which could lead to an IndexError when splitting the line. This could happen if the repository has no commits or if the git log command fails silently.

=== END OF REMARKS ===
