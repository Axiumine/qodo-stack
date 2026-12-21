# Judge input item-023

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-023.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: scanner/gitdump.py
lines: 127-130
header: Host File Exposure
content:
The checkout materializes whatever the attacker's index lists, including symlinks with absolute targets. A hostile dump can plant a link to a file on the scanner host, and if `scan_tree` follows links, that file is scanned and reported as a finding of the target. Check out with `core.symlinks=false`, or make the scan skip symlinks.

--- R02 ---
file: scanner/gitdump.py
lines: 127-130
header: Untrusted Config
content:
`rebuild_worktree` runs `git checkout` inside a repository whose `.git/config` was downloaded from the
scanned (untrusted) site. Git honours repo config keys that execute programs or redirect writes:
`filter.<name>.smudge`/`clean` are run during checkout, `core.fsmonitor` is executed while refreshing the
index, `core.hooksPath` can point at a `post-checkout` hook, and `core.worktree` can redirect the checkout
outside the temporary scan directory (arbitrary file write on the scanning host). A malicious site can
therefore get code executed or files written outside the workdir. The snippet below only mitigates the
fsmonitor/hooks/worktree cases; the durable fix is to materialise files with `git cat-file`/`git archive`
instead of `checkout`, or to run the git commands in a sandbox.

--- R03 ---
file: scanner/gitdump.py
lines: 141-143
header: Parsing Crash
content:
`splitlines()` also breaks on characters such as ` ` or `\x1c`, which can appear in an attacker-controlled subject or author name. The resulting fragment has fewer than five fields, so the unpacking raises `ValueError`, which is not caught and aborts the whole `run`.

--- R04 ---
file: scanner/gitdump.py
lines: 127
header: Remote Execution
content:
`git checkout` and later `git log` run inside a repository whose `.git/config` was downloaded from the scanned site. A hostile site can set `core.fsmonitor`, a `filter.*.smudge` command (selected through `.gitattributes`) or `log.showSignature` with `gpg.program` to execute commands on the scanner host, with its full environment passed on by `_git_env`. `core.worktree` can also redirect the checkout outside the dump. Replace the downloaded config with a trusted one before any git command, and also disable system and global config in `GIT_ENV`.

--- R05 ---
file: scanner/worker.py
lines: 27-31
header: Lost History
content:
Both calls share one `try`, so a failed checkout skips `read_history`. A partial dump (for example, a blob in the index that could not be fetched) makes `git checkout` exit non-zero even when the commits are readable. The report then shows 0 commits and 0 authors.

--- R06 ---
file: scanner/gitdump.py
lines: 136-142
header: Batch Crash
content:
Commit metadata comes from the scanned site. Non-UTF-8 bytes raise `UnicodeDecodeError` under `text=True`. A carriage return, form feed or U+2028 in an author or subject splits the record, so the tuple unpacking raises `ValueError`. `scan_target` catches neither, so `f.result()` re-raises in `run` and the reports for all targets are lost.

--- R07 ---
file: scanner/gitdump.py
lines: 128
header: Symlink Escape
content:
The checked-out content is attacker-controlled and may contain symlinks to absolute paths on the scanner host. `scan_tree` then runs over this directory, so if it follows links it will scan local files and report them as findings of the target, or hang on something like `/dev/zero`. Check links out as plain files.

--- R08 ---
file: scanner/worker.py
lines: 30
header: Uncaught Error
content:
The handler around `rebuild_worktree`/`read_history` only covers `CalledProcessError` and `TimeoutExpired`.
If `git` is not installed on the scanning host, `subprocess.run` raises `FileNotFoundError` (an `OSError`),
which propagates out of `scan_target` and, through `f.result()` in `run()`, fails the entire batch instead of
degrading to a report without history. The same applies to the parse/decode errors raised by `read_history`.

--- R09 ---
file: scanner/gitdump.py
lines: 141-143
header: Unhandled ValueError
content:
In `read_history`, the unpacking `sha, author, email, date, subject = line.split("\x1f", 4)` will raise a `ValueError` if a line in the git log output does not contain exactly four `\x1f` separators. The caller in `scan_target` only catches `subprocess.CalledProcessError` and `subprocess.TimeoutExpired`, so a `ValueError` would propagate out of the worker thread and cause `f.result()` in `run()` to raise, crashing the entire scan. While the controlled `--format` string makes this unlikely, a malformed or truncated line (e.g., from a git version that behaves differently) would trigger it.

--- R10 ---
file: scanner/report.py
lines: 36
header: Truncated Counts
content:
`read_history` is called with its default limit of 50, but the summary presents `len(self.commits)` and the author count as totals. For a longer history it understates both and omits authors of older commits. Either read the whole history or label the numbers as covering only the newest commits.

--- R11 ---
file: scanner/gitdump.py
lines: 141-143
header: Possible Bug
content:
`read_history` assumes every line of `git log` output splits into exactly five fields. Commit metadata comes
from the downloaded repository, so a crafted commit whose author name contains a newline produces a line with
fewer fields and `line.split("\x1f", 4)` raises `ValueError: not enough values to unpack`. Additionally
`text=True` decodes with the locale encoding, so a subject containing invalid UTF-8 raises
`UnicodeDecodeError`. Neither is caught by the worker, so one hostile repository aborts the whole scan run.

--- R12 ---
file: scanner/gitdump.py
lines: 136-139
header: Decode Crash
content:
`text=True` decodes the log strictly, and author names and subjects come from the scanned site. A commit with bytes invalid in the decoding charset raises `UnicodeDecodeError`. `scan_target` does not catch it, so `f.result()` in `run` raises and the reports for all targets are lost.

--- R13 ---
file: scanner/worker.py
lines: 27-31
header: Lost History
content:
Dumps are often incomplete (for example, packed or missing objects, or no `index`), which makes `git checkout -- .` exit non-zero. Because both calls share one `try`, `read_history` is then skipped and the report shows 0 commits and 0 authors even when the commits are readable.

--- R14 ---
file: scanner/gitdump.py
lines: 127-130
header: Code Execution
content:
`git checkout` runs inside a repository whose `.git/config` was downloaded from the scanned, untrusted site. Git runs commands named in that config, for example `core.fsmonitor`, a `filter.*.smudge` driver selected by `.gitattributes`, or a hook found through `core.hooksPath`. A malicious target can therefore execute code on the scanner host, and `_git_env` passes it the worker's whole environment. `git log` in `read_history` reads the same config (e.g. `log.showSignature` with `gpg.program`). Overriding a few keys is not enough. Do not run git against the downloaded config: replace it with a trusted minimal one in a clean repository, or read the objects without git, and sandbox the process with a minimal environment.

=== END OF REMARKS ===
