# Judge input item-094

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-094.json. Use only this file and the rubric.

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


## File: 'docs/dependencies.md'

@@ -0,0 +1,29 @@
__new hunk__
1 +# Dependencies
2 +
3 +Runtime dependencies are declared in `requirements.in` (direct dependencies only) and pinned with hashes in
4 +`requirements.lock`. The image and CI install the lock file only:
5 +
6 +    pip install --require-hashes --no-deps -r requirements.lock
7 +
8 +`--require-hashes` refuses any file whose hash is not in the lock, and `--no-deps` stops pip from resolving anything
9 +on its own, so what runs in production is exactly what was reviewed in the pull request.
10 +
11 +## Package index
12 +
13 +Everything comes from our internal index, `https://pypi.example.internal/simple`. It proxies public PyPI and also
14 +serves the private `acme-ledger-signer` package, so it is the only index configured (`--index-url`).
15 +
16 +## Changing a dependency
17 +
18 +1. Edit `requirements.in`.
19 +2. Regenerate the lock file:
20 +
21 +        pip install pip-tools==7.4.1
22 +        pip-compile --generate-hashes --no-header --index-url https://pypi.example.internal/simple \
23 +          --output-file requirements.lock requirements.in
24 +
25 +3. Commit both files. The `lock` job in CI runs `scripts/check_lock.sh`, which fails when a package is not pinned
26 +   with hashes, when an option other than the internal `--index-url` appears, or when a direct dependency is missing
27 +   from the lock.
28 +
29 +Development-only tools stay in `requirements-dev.txt`; they are not part of the image.


## File: 'Dockerfile'

@@ -1,12 +1,17 @@ 
__new hunk__
1 +# syntax=docker/dockerfile:1.7
2 +FROM python:3.13-slim AS deps
3 +ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
4 +    PIP_NO_CACHE_DIR=1
5  WORKDIR /srv/app
6 +COPY requirements.lock .
7 +RUN pip install --require-hashes --no-deps --index-url https://pypi.example.internal/simple -r requirements.lock
8  
9 +FROM python:3.13-slim
10  WORKDIR /srv/app
11 +COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
12 +COPY --from=deps /usr/local/bin /usr/local/bin
13  COPY app ./app
14 +RUN useradd --system --uid 10001 --no-create-home ledger
15 +USER ledger
16  EXPOSE 8000
17  CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
__old hunk__
-FROM python:3.12-slim AS build
 WORKDIR /srv/app
-COPY requirements.txt .
-RUN pip install --no-cache-dir -r requirements.txt
 
-FROM python:3.12-slim
 WORKDIR /srv/app
-COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
-COPY --from=build /usr/local/bin /usr/local/bin
 COPY app ./app
 EXPOSE 8000
 CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


## File: 'scripts/check_lock.sh'

@@ -0,0 +1,59 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Fails when requirements.lock would let pip install something that was not reviewed: every package must be pinned
3 +# with == and carry hashes, the only option allowed is the internal --index-url, and every direct dependency of
4 +# requirements.in must be in the lock.
5 +set -euo pipefail
6 +
7 +root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
8 +
9 +python3 - "$root" <<'PY'
10 +import re
11 +import sys
12 +from pathlib import Path
13 +
14 +INDEX = "--index-url https://pypi.example.internal/simple"
15 +root = Path(sys.argv[1])
16 +
17 +
18 +def normalise(name: str) -> str:
19 +    return re.sub(r"[-_.]+", "-", name).lower()
20 +
21 +
22 +problems = []
23 +hashes = {}
24 +current = None
25 +for number, line in enumerate((root / "requirements.lock").read_text().splitlines(), 1):
26 +    if not line.strip() or line.lstrip().startswith("#"):
27 +        continue
28 +    if line.startswith("-"):
29 +        if line.strip() != INDEX:
30 +            problems.append(f"requirements.lock:{number}: unexpected option {line.strip()}")
31 +        continue
32 +    if line[0].isspace():
33 +        if current is not None and line.strip().startswith("--hash=sha256:"):
34 +            hashes[current] += 1
35 +        else:
36 +            problems.append(f"requirements.lock:{number}: unexpected line {line.strip()}")
37 +        continue
38 +    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==[0-9][A-Za-z0-9.!+_-]* \\$", line)
39 +    if not match:
40 +        problems.append(f"requirements.lock:{number}: not an exact pin: {line.strip()}")
41 +        current = None
42 +        continue
43 +    current = normalise(match.group(1))
44 +    hashes[current] = 0
45 +
46 +for name, count in sorted(hashes.items()):
47 +    if count == 0:
48 +        problems.append(f"{name} has no hash")
49 +
50 +for line in (root / "requirements.in").read_text().splitlines():
51 +    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", line)
52 +    if match and normalise(match.group(1)) not in hashes:
53 +        problems.append(f"{match.group(1)} is in requirements.in but not in requirements.lock")
54 +
55 +if problems:
56 +    print("\n".join(problems), file=sys.stderr)
57 +    sys.exit(1)
58 +print(f"requirements.lock ok: {len(hashes)} pinned packages with hashes")
59 +PY


## File: '.github/workflows/ci.yml'

@@ -2,14 +2,29 @@ 
__new hunk__
2  on:
3    pull_request:
4    push:
5      branches: [main]
6 +env:
7 +  PIP_INDEX_URL: https://pypi.example.internal/simple
8 +  PIP_DISABLE_PIP_VERSION_CHECK: "1"
9  jobs:
10 +  lock:
11 +    runs-on: [self-hosted, linux]
12 +    timeout-minutes: 10
13 +    steps:
14 +      - uses: actions/checkout@v4
15 +      - uses: actions/setup-python@v5
16 +        with:
17 +          python-version: "3.13"
18 +      - run: scripts/check_lock.sh
19    test:
20      runs-on: [self-hosted, linux]
21 +    needs: lock
22 +    timeout-minutes: 15
23      steps:
24        - uses: actions/checkout@v4
25        - uses: actions/setup-python@v5
26          with:
27 +          python-version: "3.13"
28 +      - run: pip install --require-hashes --no-deps -r requirements.lock
29 +      - run: pip install -r requirements-dev.txt
30        - run: pytest -q
__old hunk__
 on:
   pull_request:
   push:
     branches: [main]
 jobs:
   test:
     runs-on: [self-hosted, linux]
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-python@v5
         with:
-          python-version: "3.12"
-      - run: pip install -r requirements.txt -r requirements-dev.txt
       - run: pytest -q


## File: 'requirements.in'

@@ -0,0 +1,7 @@
__new hunk__
1 +# Direct dependencies only. requirements.lock is generated from this file, see docs/dependencies.md.
2 +fastapi>=0.115,<0.116
3 +httpx>=0.28,<0.29
4 +pydantic>=2.10,<2.11
5 +cryptography>=44,<45
6 +uvicorn>=0.32,<0.33
7 +acme-ledger-signer==1.4.2

Files changed but omitted from the diff by file-type filtering:

requirements.lock
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: scripts/check_lock.sh
lines: 38-44
header: Possible Bug
content:
The script checks for exact version pins and hashes in requirements.lock but does not verify that the hashes are valid or match the expected package content. This could allow malicious packages with correct hashes but unexpected content to pass validation.

--- R02 ---
file: Dockerfile
lines: 11-12
header: Security Concern
content:
The Dockerfile copies the entire site-packages directory from the build stage, which could include unnecessary files or dependencies. This increases the attack surface and image size. It's better to explicitly list required packages or use a more minimal approach.

--- R03 ---
file: Dockerfile
lines: 13-15
header: Permission Issue
content:
The app directory is copied as root (line 13), then a non-root user 'ledger' is created (line 14), but the ownership of the app directory is never changed. When the container runs as the 'ledger' user, it may not have permission to read or execute the application files, causing the uvicorn server to fail on startup.

--- R04 ---
file: .github/workflows/ci.yml
lines: 29
header: Unpinned Dev Install
content:
The `test` job runs a plain `pip install -r requirements-dev.txt` immediately after the locked install, without `--require-hashes` or `--no-deps`. pip resolves that file's dependencies and can upgrade or replace packages that were just installed from `requirements.lock` (for example a dev tool that pulls a newer `httpx` or `pydantic`). `pytest -q` then runs against a dependency set that differs from the one baked into the image, so an incompatibility that would break production is not caught, and unreviewed packages enter the environment this PR's lock policy is meant to protect. Pin the dev requirements in their own hashed lock file (or constrain them to the locked versions) and install that with `--require-hashes --no-deps`.

--- R05 ---
file: scripts/check_lock.sh
lines: 50-53
header: Stale Lock Not Detected
content:
The check only verifies that each direct dependency name from `requirements.in` appears somewhere in `requirements.lock`; it never compares the locked version against the declared specifier. Editing `fastapi>=0.115,<0.116` to `fastapi>=0.116,<0.117` and forgetting to regenerate the lock passes the check, and both CI and the image then install the old version that no longer satisfies the range in `requirements.in`. Validate the locked version against the specifier (e.g. with `packaging.specifiers.SpecifierSet`) or run `pip-compile` and fail when the generated lock differs from the committed one.

=== END OF REMARKS ===
