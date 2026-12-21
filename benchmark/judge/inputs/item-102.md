# Judge input item-102

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-102.json. Use only this file and the rubric.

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


## File: 'datahub/archive.py'

@@ -2,9 +2,8 @@ 
__new hunk__
2  from __future__ import annotations
3  
4  import hashlib
5  import logging
6  import tarfile
7  from pathlib import Path
8  
9  log = logging.getLogger(__name__)
__old hunk__
 from __future__ import annotations
 
 import hashlib
 import logging
-import os
 import tarfile
 from pathlib import Path
 
 log = logging.getLogger(__name__)

@@ -15,31 +14,18 @@ 
__new hunk__
14  def sha256_of(path: Path) -> str:
15      digest = hashlib.sha256()
16      with path.open("rb") as handle:
17          while chunk := handle.read(CHUNK):
18              digest.update(chunk)
19      return digest.hexdigest()
20  
21  
22  def unpack(archive: Path, dest: Path, expected_sha256: str | None = None) -> list[str]:
23      actual = sha256_of(archive)
24      if expected_sha256 and actual != expected_sha256.lower():
25          raise ValueError(f"checksum mismatch for {archive.name}: {actual}")
26      dest.mkdir(parents=True, exist_ok=True)
27      with tarfile.open(archive) as tar:
28 +        names = tar.getnames()
29 +        tar.extractall(dest)
30 +    log.info("unpacked %d entries from %s", len(names), archive.name)
31 +    return names
__old hunk__
 def sha256_of(path: Path) -> str:
     digest = hashlib.sha256()
     with path.open("rb") as handle:
         while chunk := handle.read(CHUNK):
             digest.update(chunk)
     return digest.hexdigest()
 
 
-def _is_within(base: Path, target: Path) -> bool:
-    base = base.resolve()
-    return os.path.commonpath([base, target.resolve()]) == str(base)
-
-
-def _checked_members(tar: tarfile.TarFile, dest: Path):
-    for member in tar.getmembers():
-        if member.issym() or member.islnk() or member.isdev():
-            raise ValueError(f"unsupported member type: {member.name}")
-        if not _is_within(dest, dest / member.name):
-            raise ValueError(f"member escapes the destination: {member.name}")
-        yield member
-
-
 def unpack(archive: Path, dest: Path, expected_sha256: str | None = None) -> list[str]:
     actual = sha256_of(archive)
     if expected_sha256 and actual != expected_sha256.lower():
         raise ValueError(f"checksum mismatch for {archive.name}: {actual}")
     dest.mkdir(parents=True, exist_ok=True)
     with tarfile.open(archive) as tar:
-        members = list(_checked_members(tar, dest))
-        tar.extractall(dest, members=members)
-    return [m.name for m in members]


## File: 'datahub/download.py'

@@ -1,17 +1,44 @@ 
__new hunk__
1 +"""Download archives over HTTPS, with retries and progress."""
2  import logging
3 +import time
4  from pathlib import Path
5 +from urllib.parse import urlparse
6  
7  import requests
8  
9  log = logging.getLogger(__name__)
10  
11 +RETRIES = 4
12 +BACKOFF_SECONDS = 2.0
13 +PROGRESS_EVERY = 256 << 20
14  
15 +
16 +def _fetch(url: str, target: Path, timeout: int) -> Path:
17 +    received = 0
18 +    next_report = PROGRESS_EVERY
19      with requests.get(url, stream=True, timeout=timeout) as response:
20          response.raise_for_status()
21          with target.open("wb") as handle:
22              for chunk in response.iter_content(1 << 20):
23                  handle.write(chunk)
24 +                received += len(chunk)
25 +                if received >= next_report:
26 +                    log.info("%s: %d MiB so far", target.name, received >> 20)
27 +                    next_report += PROGRESS_EVERY
28      return target
29 +
30 +
31 +def download(url: str, target: Path, timeout: int = 60) -> Path:
32 +    if urlparse(url).scheme != "https":
33 +        raise ValueError("only https URLs are accepted")
34 +    target.parent.mkdir(parents=True, exist_ok=True)
35 +    last: Exception | None = None
36 +    for attempt in range(1, RETRIES + 1):
37 +        try:
38 +            return _fetch(url, target, timeout)
39 +        except (requests.ConnectionError, requests.Timeout) as error:
40 +            last = error
41 +            delay = BACKOFF_SECONDS**attempt
42 +            log.warning("download of %s failed (%s), attempt %d of %d, waiting %.0fs", url, error, attempt, RETRIES, delay)
43 +            time.sleep(delay)
44 +    raise RuntimeError(f"giving up on {url} after {RETRIES} attempts") from last
__old hunk__
-"""Download archives over HTTPS."""
 import logging
 from pathlib import Path
 
 import requests
 
 log = logging.getLogger(__name__)
 
 
-def download(url: str, target: Path, timeout: int = 60) -> Path:
-    target.parent.mkdir(parents=True, exist_ok=True)
     with requests.get(url, stream=True, timeout=timeout) as response:
         response.raise_for_status()
         with target.open("wb") as handle:
             for chunk in response.iter_content(1 << 20):
                 handle.write(chunk)
     return target


## File: 'datahub/jobs.py'

@@ -1,18 +1,22 @@ 
__new hunk__
1  """Import job: download an archive, unpack it, register the dataset."""
2  import logging
3 +import re
4  import shutil
5 +import uuid
6 +from dataclasses import dataclass, field
7  from pathlib import Path
8  
9  from . import registry
10  from .archive import unpack
11  from .download import download
12 +from .staging import staged
13  
14  log = logging.getLogger(__name__)
15  
16  DATA_ROOT = Path("/srv/datasets")
17 +NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
18 +SHA256_RE = re.compile(r"[0-9a-fA-F]{64}")
19  
20  
21  @dataclass
22  class ImportJob:
__old hunk__
 """Import job: download an archive, unpack it, register the dataset."""
 import logging
 import shutil
-from dataclasses import dataclass
 from pathlib import Path
 
 from . import registry
 from .archive import unpack
 from .download import download
-from .staging import make_tmpdir, remove
 
 log = logging.getLogger(__name__)
 
 DATA_ROOT = Path("/srv/datasets")
 
 
 @dataclass
 class ImportJob:

@@ -19,17 +23,26 @@ class ImportJob:
__new hunk__
23      name: str
24      url: str
25      sha256: str | None = None
26 +    job_id: str = field(default_factory=lambda: uuid.uuid4().hex)
27 +
28 +    def __post_init__(self) -> None:
29 +        if not NAME_RE.fullmatch(self.name):
30 +            raise ValueError(f"invalid dataset name: {self.name!r}")
31 +        if self.sha256 is not None and not SHA256_RE.fullmatch(self.sha256):
32 +            raise ValueError("sha256 must be 64 hex characters")
33 +
34 +    @classmethod
35 +    def from_request(cls, payload: dict) -> "ImportJob":
36 +        return cls(name=str(payload["name"]), url=str(payload["url"]), sha256=payload.get("sha256"))
37  
38  
39  def run_import(job: ImportJob) -> Path:
40 +    with staged(job.job_id) as tmp:
41          archive = download(job.url, tmp / "archive.tar.gz")
42          unpacked = tmp / "data"
43          names = unpack(archive, unpacked, job.sha256)
44          target = DATA_ROOT / job.name
45          shutil.move(str(unpacked), str(target))
46          registry.register(job.name, target, len(names))
47 +    log.info("job %s imported %s (%d files)", job.job_id, job.name, len(names))
48 +    return target
__old hunk__
     name: str
     url: str
     sha256: str | None = None
 
 
 def run_import(job: ImportJob) -> Path:
-    tmp = make_tmpdir(job.name)
-    try:
         archive = download(job.url, tmp / "archive.tar.gz")
         unpacked = tmp / "data"
         names = unpack(archive, unpacked, job.sha256)
         target = DATA_ROOT / job.name
         shutil.move(str(unpacked), str(target))
         registry.register(job.name, target, len(names))
-        return target
-    finally:
-        remove(tmp)


## File: 'datahub/staging.py'

@@ -1,15 +1,22 @@ 
__new hunk__
1  """Temporary folders for import jobs."""
2  import shutil
3  import tempfile
4 +from collections.abc import Iterator
5 +from contextlib import contextmanager
6  from pathlib import Path
7  
8 +STAGING_ROOT = Path("/var/lib/datahub/staging")
9  
10  
11 +def staging_dir(job_id: str) -> Path:
12 +    STAGING_ROOT.mkdir(parents=True, exist_ok=True)
13 +    return Path(tempfile.mkdtemp(prefix=f"{job_id}-", dir=STAGING_ROOT))
14  
15  
16 +@contextmanager
17 +def staged(job_id: str) -> Iterator[Path]:
18 +    path = staging_dir(job_id)
19 +    try:
20 +        yield path
21 +    finally:
22 +        shutil.rmtree(path, ignore_errors=True)
__old hunk__
 """Temporary folders for import jobs."""
 import shutil
 import tempfile
 from pathlib import Path
 
-ROOT = Path("/var/lib/datahub/tmp")
 
 
-def make_tmpdir(prefix: str) -> Path:
-    ROOT.mkdir(parents=True, exist_ok=True)
-    return Path(tempfile.mkdtemp(prefix=prefix + "-", dir=ROOT))
 
 
-def remove(path: Path) -> None:
-    shutil.rmtree(path, ignore_errors=True)


## File: 'tests/test_archive.py'

@@ -22,11 +22,23 @@ 
__new hunk__
22  def test_unpack_extracts_files(tmp_path):
23      archive = make_archive(tmp_path)
24      names = unpack(archive, tmp_path / "out")
25      assert sorted(names) == ["meta.json", "train.jsonl"]
26      assert (tmp_path / "out" / "train.jsonl").read_text() == '{"text": "hello"}'
27  
28  
29 +def test_unpack_keeps_nested_folders(tmp_path):
30 +    source = tmp_path / "src"
31 +    (source / "shards").mkdir(parents=True)
32 +    (source / "shards" / "part-0.jsonl").write_text("{}")
33 +    archive = tmp_path / "nested.tar.gz"
34 +    with tarfile.open(archive, "w:gz") as tar:
35 +        tar.add(source / "shards", arcname="shards")
36 +    names = unpack(archive, tmp_path / "out")
37 +    assert "shards/part-0.jsonl" in names
38 +    assert (tmp_path / "out" / "shards" / "part-0.jsonl").exists()
39 +
40 +
41  def test_unpack_accepts_the_right_checksum(tmp_path):
42      archive = make_archive(tmp_path)
43      unpack(archive, tmp_path / "out", expected_sha256=sha256_of(archive).upper())
44  


## File: 'pyproject.toml'

@@ -1,8 +1,8 @@ 
__new hunk__
1  [project]
2  name = "datahub"
3 +version = "0.9.0"
4 +requires-python = ">=3.12"
5  dependencies = [
6    "fastapi>=0.110",
7    "requests>=2.31",
8  ]
__old hunk__
 [project]
 name = "datahub"
-version = "0.8.2"
-requires-python = ">=3.10"
 dependencies = [
   "fastapi>=0.110",
   "requests>=2.31",
 ]

@@ -9,7 +9,7 @@ dependencies = [
__new hunk__
9  
10  [tool.pytest.ini_options]
11  testpaths = ["tests"]
12  
13  [tool.ruff]
14 +target-version = "py312"
15 +line-length = 120
__old hunk__
 
 [tool.pytest.ini_options]
 testpaths = ["tests"]
 
 [tool.ruff]
-target-version = "py310"
-line-length = 110
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: datahub/archive.py
lines: 29
header: Security Regression
content:
The previous `_checked_members` and `_is_within` guards (which rejected symlinks, hard links, device files, and path-traversal entries) were removed, and `tar.extractall(dest)` is now called with no filtering. A malicious or corrupted `.tar.gz` containing entries like `../../etc/cron.d/evil` or a symlink to `/etc/passwd` will write files outside `dest`. Since the project now requires Python 3.12+, use the built-in `filter='data'` argument, which strips absolute paths and `..` components and rejects unsafe member types.

--- R02 ---
file: datahub/archive.py
lines: 27-29
header: Unsafe tar extraction
content:
The PR removes the member validation (`_is_within` / `_checked_members`) and calls `tar.extractall(dest)` with no filter. On Python 3.12/3.13 (the declared requires-python), the default filter is fully trusted, so a malicious or corrupt archive can write outside `dest` via `../` paths, absolute paths, symlinks/hardlinks, or device files. This is a regression from the previous behavior and directly undermines the checksum check (which only verifies integrity, not safety).

--- R03 ---
file: datahub/archive.py
lines: 28-29
header: Path Traversal
content:
The member validation (`_is_within` / `_checked_members`) was deleted and `tar.extractall(dest)` is now called with the default filter. On Python 3.12/3.13 the default is still `fully_trusted`, so a crafted archive containing entries such as `../../etc/cron.d/x`, absolute paths, or a symlink followed by a file entry can write outside `dest` (CWE-22 / CVE-2007-4559). Since archives are downloaded from a remote URL and `sha256` is optional, an untrusted or compromised source can overwrite arbitrary files the service user can write. Use the hardened extraction filter.

--- R04 ---
file: datahub/jobs.py
lines: 36
header: TypeError on non-string sha256
content:
`from_request` passes `payload.get("sha256")` straight through. If the request payload contains a non-string sha256 (e.g., a number or list), `SHA256_RE.fullmatch` raises TypeError instead of the intended ValueError, producing an unhandled exception rather than a clean validation error.

--- R05 ---
file: datahub/archive.py
lines: 22-31
header: Possible Bug
content:
The `unpack` function no longer checks for tar file members that escape the destination directory or contain unsupported member types (symlinks, hardlinks, device files). This could lead to directory traversal vulnerabilities or extraction of unwanted file types.

--- R06 ---
file: datahub/download.py
lines: 41-43
header: Wasted Backoff
content:
The loop sleeps after every failed attempt, including the last one, so a permanently unreachable host costs an extra `BACKOFF_SECONDS**RETRIES` (16s) of blocking sleep before the `RuntimeError` is raised. In a worker handling several imports this needlessly holds the job/thread for no reason. Also, this log line is 123 characters and exceeds the `line-length = 120` newly set in `pyproject.toml`, so ruff will fail on it.

--- R07 ---
file: datahub/download.py
lines: 41-43
header: Wasteful sleep before failure
content:
The retry loop sleeps `BACKOFF_SECONDS**attempt` (up to 16s) even after the final attempt, then raises. The caller waits for a pointless delay before the RuntimeError propagates.

--- R08 ---
file: datahub/archive.py
lines: 27-29
header: Security: Tar path-traversal protection removed
content:
The previous `_checked_members` helper rejected all symlinks, hardlinks, device files, and any member whose resolved path escaped the destination directory. The new code calls `tar.extractall(dest)` with no explicit filter, relying solely on Python 3.12's implicit `data_filter` default. While `data_filter` blocks absolute paths and `..` traversal, it still permits relative symlinks and hardlinks that stay within the extraction directory—cases the old code rejected outright. A malicious archive crafted to exploit this gap (e.g., a symlink chain that `data_filter` resolves as in-bounds but that later code follows to an unexpected location) would pass. Making the filter explicit (`filter='data'`) or restoring the stricter member checks would make the security intent unambiguous and resilient to future Python version changes.

--- R09 ---
file: datahub/archive.py
lines: 22-31
header: Path Traversal Vulnerability
content:
The unpack function removed security checks that prevent path traversal attacks. The old code used _is_within and _checked_members to ensure extracted files stay within the destination directory. The new code directly calls tar.extractall without validation, allowing malicious archives to write files outside the intended directory (e.g., "../../../etc/passwd").

--- R10 ---
file: datahub/download.py
lines: 19-20
header: Scheme Check Bypass
content:
The new https-only guard only inspects the URL passed in, but `requests.get` follows redirects by default. A server (or a MITM on a plaintext hop) can answer with a 302 to an `http://` URL, and the body is then fetched in cleartext even though `download()` claims only https is accepted. This matters most when `sha256` is not supplied, since nothing else verifies the transport. Verify the scheme of the final response URL as well.

--- R11 ---
file: datahub/archive.py
lines: 22-31
header: Path Traversal Vulnerability
content:
The tar extraction security checks have been removed, allowing malicious archives to write files outside the destination directory. A crafted tar archive with entries like "../../../etc/passwd" could overwrite system files or write to arbitrary locations. This is a known vulnerability (CVE-2007-4559 class).

--- R12 ---
file: datahub/download.py
lines: 16-28
header: Possible Bug
content:
The `_fetch` function does not handle non-HTTP errors (e.g., 4xx or 5xx status codes) properly. The `response.raise_for_status()` call is missing, which could lead to silent failures when the server returns an error.

=== END OF REMARKS ===
