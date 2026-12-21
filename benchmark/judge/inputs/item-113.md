# Judge input item-113

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-113.json. Use only this file and the rubric.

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


## File: 'docs/dev-setup.md'

@@ -2,9 +2,14 @@
__new hunk__
2  
3  ## Python environment
4  
5 +    python3.13 -m venv .venv
6      . .venv/bin/activate
7 +    pip install --index-url https://pypi.example.internal/simple -r requirements.txt -r requirements-dev.txt
8 +
9 +## Signing
10 +
11 +Ledger entries are signed by the signer service through the `acme-ledger-signer` package. Set
12 +`LEDGER_SIGNING_KEY_ID` and `LEDGER_SIGNER_ENDPOINT` in your `.env`; the tests use a fake signer and need neither.
13  
14  ## Running the tests
15  
__old hunk__
 
 ## Python environment
 
-    python3.12 -m venv .venv
     . .venv/bin/activate
-    pip install -r requirements.txt -r requirements-dev.txt
 
 ## Running the tests
 


## File: 'app/ledger/signing.py'

@@ -0,0 +1,54 @@
__new hunk__
1 +import hashlib
2 +import json
3 +import logging
4 +from dataclasses import dataclass
5 +
6 +from acme_ledger_signer import Signer
7 +
8 +from app.config import settings
9 +
10 +log = logging.getLogger(__name__)
11 +
12 +_signer: Signer | None = None
13 +
14 +
15 +@dataclass(frozen=True)
16 +class SignedEntry:
17 +    entry_id: str
18 +    digest: str
19 +    signature: str
20 +    key_id: str
21 +
22 +
23 +def get_signer() -> Signer:
24 +    global _signer
25 +    if _signer is None:
26 +        _signer = Signer(key_id=settings.signing_key_id, endpoint=settings.signer_endpoint, timeout=5.0)
27 +    return _signer
28 +
29 +
30 +def canonical_bytes(entry: dict) -> bytes:
31 +    """Stable encoding of a ledger entry: sorted keys, no whitespace, amounts as integer cents."""
32 +    fields = {
33 +        "id": entry["id"],
34 +        "account": entry["account"],
35 +        "amount_cents": int(entry["amount_cents"]),
36 +        "currency": entry["currency"],
37 +        "posted_at": entry["posted_at"],
38 +    }
39 +    return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()
40 +
41 +
42 +def sign_entry(entry: dict) -> SignedEntry:
43 +    payload = canonical_bytes(entry)
44 +    digest = hashlib.sha256(payload).hexdigest()
45 +    signature = get_signer().sign(payload)
46 +    log.info("signed entry %s with key %s", entry["id"], settings.signing_key_id)
47 +    return SignedEntry(entry_id=entry["id"], digest=digest, signature=signature, key_id=settings.signing_key_id)
48 +
49 +
50 +def verify_entry(entry: dict, signed: SignedEntry) -> bool:
51 +    payload = canonical_bytes(entry)
52 +    if hashlib.sha256(payload).hexdigest() != signed.digest:
53 +        return False
54 +    return get_signer().verify(payload, signed.signature)


## File: 'tests/test_signing.py'

@@ -0,0 +1,57 @@
__new hunk__
1 +import pytest
2 +
3 +from app.ledger import signing
4 +
5 +
6 +class FakeSigner:
7 +    def __init__(self):
8 +        self.calls = []
9 +
10 +    def sign(self, payload: bytes) -> str:
11 +        self.calls.append(payload)
12 +        return "sig-" + str(len(payload))
13 +
14 +    def verify(self, payload: bytes, signature: str) -> bool:
15 +        return signature == "sig-" + str(len(payload))
16 +
17 +
18 +@pytest.fixture(autouse=True)
19 +def fake_signer(monkeypatch):
20 +    fake = FakeSigner()
21 +    monkeypatch.setattr(signing, "_signer", fake)
22 +    monkeypatch.setattr(signing.settings, "signing_key_id", "test-key", raising=False)
23 +    return fake
24 +
25 +
26 +ENTRY = {
27 +    "id": "e1",
28 +    "account": "acc_42",
29 +    "amount_cents": "1999",
30 +    "currency": "EUR",
31 +    "posted_at": "2026-12-01T09:00:00Z",
32 +    "note": "ignored by the canonical form",
33 +}
34 +
35 +
36 +def test_canonical_bytes_are_stable():
37 +    first = signing.canonical_bytes(ENTRY)
38 +    second = signing.canonical_bytes(dict(reversed(list(ENTRY.items()))))
39 +    assert first == second
40 +    assert b"note" not in first
41 +
42 +
43 +def test_sign_then_verify():
44 +    signed = signing.sign_entry(ENTRY)
45 +    assert signed.key_id == "test-key"
46 +    assert signing.verify_entry(ENTRY, signed)
47 +
48 +
49 +def test_verify_detects_changed_amount():
50 +    signed = signing.sign_entry(ENTRY)
51 +    changed = {**ENTRY, "amount_cents": "2999"}
52 +    assert not signing.verify_entry(changed, signed)
53 +
54 +
55 +def test_signer_is_called_once_per_entry(fake_signer):
56 +    signing.sign_entry(ENTRY)
57 +    assert len(fake_signer.calls) == 1


## File: 'Dockerfile'

@@ -1,14 +1,18 @@ 
__new hunk__
1 +# syntax=docker/dockerfile:1.7
2 +FROM python:3.13-slim AS deps
3 +ENV PIP_DISABLE_PIP_VERSION_CHECK=1
4  WORKDIR /srv/app
5  COPY requirements.txt .
6 +RUN --mount=type=cache,target=/root/.cache/pip \
7 +    pip install --extra-index-url https://pypi.example.internal/simple -r requirements.txt
8  
9 +FROM python:3.13-slim
10  WORKDIR /srv/app
11 +COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
12 +COPY --from=deps /usr/local/bin /usr/local/bin
13  COPY app ./app
14  RUN useradd --system --uid 10001 ledger
15  USER ledger
16  EXPOSE 8000
17 +HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
18  CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
__old hunk__
-FROM python:3.12-slim AS build
 WORKDIR /srv/app
 COPY requirements.txt .
-RUN pip install --no-cache-dir -r requirements.txt
 
-FROM python:3.12-slim
 WORKDIR /srv/app
-COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
-COPY --from=build /usr/local/bin /usr/local/bin
 COPY app ./app
 RUN useradd --system --uid 10001 ledger
 USER ledger
 EXPOSE 8000
 CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


## File: 'requirements.txt'

@@ -1,6 +1,8 @@
__new hunk__
1 +fastapi==0.115.6
2 +uvicorn[standard]==0.32.1
3 +pydantic==2.10.3
4 +httpx==0.28.1
5  psycopg[binary]==3.2.3
6 +boto3==1.35.76
7 +cryptography==44.0.0
8 +acme-ledger-signer==1.4.2
__old hunk__
-fastapi==0.115.4
-uvicorn[standard]==0.32.0
-pydantic==2.9.2
-httpx==0.27.2
 psycopg[binary]==3.2.3
-boto3==1.35.50


## File: '.github/workflows/ci.yml'

@@ -2,14 +2,21 @@ 
__new hunk__
2  on:
3    pull_request:
4    push:
5      branches: [main]
6 +env:
7 +  PIP_INDEX_URL: https://pypi.example.internal/simple
8 +  PIP_DISABLE_PIP_VERSION_CHECK: "1"
9  jobs:
10    test:
11 +    runs-on: [self-hosted, linux]
12 +    timeout-minutes: 15
13      steps:
14        - uses: actions/checkout@v4
15        - uses: actions/setup-python@v5
16          with:
17 +          python-version: "3.13"
18 +          cache: pip
19        - run: pip install -r requirements.txt -r requirements-dev.txt
20 +      - run: pytest -q --maxfail=3
21 +      - name: Build image
22 +        run: docker build --pull -t ledger-api:ci .
__old hunk__
 on:
   pull_request:
   push:
     branches: [main]
 jobs:
   test:
-    runs-on: ubuntu-latest
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-python@v5
         with:
-          python-version: "3.12"
       - run: pip install -r requirements.txt -r requirements-dev.txt
-      - run: pytest -q
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: app/ledger/signing.py
lines: 35
header: Silent amount truncation
content:
`int(entry["amount_cents"])` silently truncates float amounts (e.g. 1999.9 becomes 1999), so a fractional-cent entry is canonicalized and signed as a different value than intended. Either reject non-integer amounts or require integer cents explicitly.

--- R02 ---
file: Dockerfile
lines: 7
header: Extra index instead of pinned index
content:
`--extra-index-url https://pypi.example.internal/simple` leaves the default public PyPI index in play, so packages can be resolved from either index (pip picks the highest version across indexes). Docs and CI use `--index-url`/`PIP_INDEX_URL` to force the internal index; the image build should match, otherwise builds are not reproducible and a same-named package on the internal index can shadow or be shadowed by public releases.

--- R03 ---
file: app/ledger/signing.py
lines: 35
header: Silent Amount Truncation
content:
`int(entry["amount_cents"])` truncates instead of rejecting non-integral values. If an entry reaches signing with a float amount (e.g. `1999.9` from a JSON payload), it is canonicalized as `1999`, so two entries with different amounts produce identical canonical bytes, identical digests and identical signatures. `verify_entry` would then return True for a tampered amount, defeating the integrity guarantee the module exists to provide. Converting via `str()` makes fractional input raise instead of silently changing the signed value.

--- R04 ---
file: Dockerfile
lines: 7
header: Index URL Mismatch
content:
The Dockerfile uses `--extra-index-url` (line 7), which adds the internal index to the default PyPI, while the CI workflow sets `PIP_INDEX_URL` (equivalent to `--index-url`) and the dev-setup docs use `--index-url`. With `--extra-index-url`, pip can still resolve packages from public PyPI, so the Docker image may install different versions than what CI and dev environments produce. If the internal index is intended to be the sole package source, the Dockerfile should use `--index-url` to match the other environments and avoid version drift or unintended pulls from public PyPI.

--- R05 ---
file: .github/workflows/ci.yml
lines: 11
header: Runner Exposure
content:
The job was moved from `ubuntu-latest` to `[self-hosted, linux]` while still triggering on `pull_request`. Any workflow run triggered by a PR executes arbitrary PR-supplied code on internal infrastructure that can reach the internal package index and any runner credentials/secrets configured on that machine. If forks or external contributions are possible, this should run on ephemeral/isolated runners, or self-hosted runners should be limited to `push` events on `main`.

--- R06 ---
file: tests/test_signing.py
lines: 18-23
header: Potential Test Fixture Issue
content:
The test fixture uses monkeypatch.setattr on signing.settings to mock signing_key_id, but if settings is a Pydantic BaseSettings object (which is frozen by default), the monkeypatch may silently fail due to the raising=False parameter. This could cause tests to use the real signing_key_id instead of the test value, leading to unreliable test results.

--- R07 ---
file: app/ledger/signing.py
lines: 50-54
header: Key ID not checked on verify
content:
`verify_entry` checks the digest and the signer's signature but never compares `signed.key_id` to the configured key. A `SignedEntry` produced under a different key (or a stale/foreign entry) can be accepted as valid. Verify `signed.key_id == settings.signing_key_id` before trusting the signature.

--- R08 ---
file: app/ledger/signing.py
lines: 30-39
header: Possible Bug
content:
The `canonical_bytes` function assumes the presence of specific keys in the `entry` dictionary without validation. If any of these keys are missing, it will raise a KeyError. This could lead to runtime failures if the input dictionary is malformed or incomplete.

--- R09 ---
file: .github/workflows/ci.yml
lines: 11
header: Self-hosted runner for PRs
content:
`runs-on: [self-hosted, linux]` combined with the `pull_request` trigger means code from forked/untrusted PRs is checked out and executed on a self-hosted runner that may hold internal network access and credentials. Prefer GitHub-hosted runners for `pull_request`, or gate self-hosted execution to trusted branches/events.

--- R10 ---
file: tests/test_signing.py
lines: 22
header: Masked missing config attribute
content:
`monkeypatch.setattr(..., raising=False)` silently succeeds if `settings.signing_key_id` does not exist, so a missing config attribute would not fail the fixture setup; the failure would surface later as an unrelated `AttributeError` inside `sign_entry`. Drop `raising=False` so a missing attribute fails fast at fixture setup.

--- R11 ---
file: Dockerfile
lines: 6-7
header: Dependency Confusion
content:
The dependency stage installs with `--extra-index-url`, which keeps public PyPI in the resolution set and lets pip pick the highest version found across both indexes. A package published on public PyPI with a version higher than the internal one (for example a squatted `acme-ledger-signer` or a bumped `cryptography`) would be installed into the image instead of the intended internal artifact. `docs/dev-setup.md` in this same PR uses `--index-url`, so the internal index is expected to proxy PyPI and the Dockerfile should match it.

=== END OF REMARKS ===
