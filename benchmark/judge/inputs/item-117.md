# Judge input item-117

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-117.json. Use only this file and the rubric.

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


## File: 'tests/test_sealed.py'

@@ -0,0 +1,90 @@
__new hunk__
1 +import base64
2 +import pickle
3 +from decimal import Decimal
4 +
5 +import pytest
6 +
7 +from tradepost.backup.snapshots import Snapshot, dump_snapshot, load_snapshot
8 +from tradepost.config import settings
9 +from tradepost.security.sealed import TamperedError, seal, unseal
10 +from tradepost.wizard.state import WizardState, decode_state, encode_state
11 +
12 +
13 +@pytest.fixture(autouse=True)
14 +def sealing_key(monkeypatch):
15 +    monkeypatch.setattr(settings, "sealing_key", b"k" * 32, raising=False)
16 +
17 +
18 +def sample() -> Snapshot:
19 +    return Snapshot(shop_id="s1", created_at="2026-12-01", products=[{"sku": "A1"}], orders=[{"id": 7}])
20 +
21 +
22 +def test_seal_round_trip():
23 +    assert unseal(seal(b"hello", b"test"), b"test") == b"hello"
24 +
25 +
26 +def test_wrong_purpose_is_rejected():
27 +    with pytest.raises(TamperedError):
28 +        unseal(seal(b"hello", b"backup"), b"wizard")
29 +
30 +
31 +def test_flipped_byte_is_rejected():
32 +    blob = bytearray(seal(b"hello world", b"test"))
33 +    blob[-1] ^= 1
34 +    with pytest.raises(TamperedError):
35 +        unseal(bytes(blob), b"test")
36 +
37 +
38 +def test_short_blob_is_rejected():
39 +    with pytest.raises(TamperedError):
40 +        unseal(b"TPS1abc", b"test")
41 +
42 +
43 +def test_snapshot_round_trip():
44 +    assert load_snapshot(dump_snapshot(sample())) == sample()
45 +
46 +
47 +def test_tampered_backup_never_reaches_the_parser(monkeypatch):
48 +    blob = bytearray(dump_snapshot(sample()))
49 +    blob[-3] ^= 0xFF
50 +    called = []
51 +    monkeypatch.setattr(pickle, "loads", lambda data: called.append(data))
52 +    with pytest.raises(TamperedError):
53 +        load_snapshot(bytes(blob))
54 +    assert called == []
55 +
56 +
57 +def test_unsealed_pickle_is_not_accepted_as_a_backup():
58 +    foreign = pickle.dumps({"shop_id": "s1", "created_at": "x"})
59 +    with pytest.raises(ValueError):
60 +        load_snapshot(foreign)
61 +
62 +
63 +def test_plain_json_backup_from_another_instance():
64 +    blob = b'{"shop_id": "s9", "created_at": "2026-11-30", "products": [], "orders": [{"id": 1}]}'
65 +    assert load_snapshot(blob).orders == [{"id": 1}]
66 +
67 +
68 +def test_json_backup_with_extra_fields_is_rejected():
69 +    with pytest.raises(ValueError):
70 +        load_snapshot(b'{"shop_id": "s9", "created_at": "x", "__class__": "nope"}')
71 +
72 +
73 +def test_wizard_state_round_trip():
74 +    state = WizardState(address="Via Roma 1", items=["a", "b"], total=Decimal("12.50"))
75 +    again = decode_state(encode_state(state))
76 +    assert again.items == ["a", "b"]
77 +    assert again.total == Decimal("12.50")
78 +
79 +
80 +def test_wizard_state_expires():
81 +    token = encode_state(WizardState(address="x"))
82 +    with pytest.raises(TamperedError):
83 +        decode_state(token, now=10**12)
84 +
85 +
86 +def test_wizard_state_rejects_forged_total():
87 +    raw = bytearray(base64.urlsafe_b64decode(encode_state(WizardState(address="x", total=Decimal("50.00")))))
88 +    raw[-10] ^= 1
89 +    with pytest.raises(TamperedError):
90 +        decode_state(base64.urlsafe_b64encode(bytes(raw)).decode())


## File: 'tradepost/backup/retention.py'

@@ -0,0 +1,35 @@
__new hunk__
1 +import logging
2 +from dataclasses import dataclass
3 +from pathlib import Path
4 +
5 +import yaml
6 +
7 +log = logging.getLogger(__name__)
8 +
9 +DEFAULTS = {"daily": 7, "weekly": 4, "monthly": 12}
10 +
11 +
12 +@dataclass(frozen=True)
13 +class Retention:
14 +    daily: int
15 +    weekly: int
16 +    monthly: int
17 +
18 +    def total(self) -> int:
19 +        return self.daily + self.weekly + self.monthly
20 +
21 +
22 +def load_retention(path: Path) -> Retention:
23 +    if not path.exists():
24 +        log.info("no retention file at %s, using defaults", path)
25 +        return Retention(**DEFAULTS)
26 +    with path.open(encoding="utf-8") as handle:
27 +        data = yaml.safe_load(handle) or {}
28 +    unknown = set(data) - set(DEFAULTS)
29 +    if unknown:
30 +        raise ValueError(f"unknown retention keys: {sorted(unknown)}")
31 +    merged = {**DEFAULTS, **data}
32 +    for name, value in merged.items():
33 +        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
34 +            raise ValueError(f"retention {name} must be a non-negative integer")
35 +    return Retention(**merged)


## File: 'tradepost/backup/snapshots.py'

@@ -1,10 +1,16 @@ 
__new hunk__
1  import json
2  import logging
3 +import pickle
4  from dataclasses import asdict, dataclass, field
5  
6 +from tradepost.security.sealed import is_sealed, seal, unseal
7 +
8  log = logging.getLogger(__name__)
9  
10 +PURPOSE = b"backup"
11 +JSON_FIELDS = {"shop_id", "created_at", "products", "orders"}
12 +
13  
14  @dataclass
15  class Snapshot:
16      shop_id: str

@@ -16,6 +22,36 @@ 
__new hunk__
22  def export_json(snapshot: Snapshot) -> bytes:
23      return json.dumps(asdict(snapshot), sort_keys=True).encode()
24  
25  
26 +def dump_snapshot(snapshot: Snapshot) -> bytes:
27 +    """Binary export written by this service and sealed with its own key."""
28 +    body = seal(pickle.dumps(snapshot, protocol=pickle.HIGHEST_PROTOCOL), PURPOSE)
29 +    log.info("exported shop %s: %d products, %d orders, %d bytes", snapshot.shop_id, len(snapshot.products), len(snapshot.orders), len(body))
30 +    return body
31 +
32 +
33 +def snapshot_from_json(blob: bytes) -> Snapshot:
34 +    """Files exported by other instances arrive as plain JSON: parsed as data, field by field."""
35 +    data = json.loads(blob)
36 +    if not isinstance(data, dict) or set(data) - JSON_FIELDS:
37 +        raise ValueError("unexpected fields in backup")
38 +    for name in ("products", "orders"):
39 +        rows = data.get(name, [])
40 +        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
41 +            raise ValueError(f"{name} must be a list of objects")
42 +    return Snapshot(
43 +        shop_id=str(data["shop_id"]),
44 +        created_at=str(data["created_at"]),
45 +        products=data.get("products", []),
46 +        orders=data.get("orders", []),
47 +    )
48 +
49 +
50  def load_snapshot(blob: bytes) -> Snapshot:
51 +    if is_sealed(blob):
52 +        # the tag is checked first: a sealed blob with a wrong tag raises and never reaches the parser
53 +        snapshot = pickle.loads(unseal(blob, PURPOSE))
54 +        if not isinstance(snapshot, Snapshot):
55 +            raise ValueError("sealed backup does not hold a snapshot")
56 +        return snapshot
57 +    return snapshot_from_json(blob)
__old hunk__
 def export_json(snapshot: Snapshot) -> bytes:
     return json.dumps(asdict(snapshot), sort_keys=True).encode()
 
 
 def load_snapshot(blob: bytes) -> Snapshot:
-    return Snapshot(**json.loads(blob))


## File: 'tradepost/security/sealed.py'

@@ -0,0 +1,47 @@
__new hunk__
1 +"""Authenticated envelopes: VERSION | HMAC-SHA256 tag | data.
2 +
3 +The tag covers the version, a purpose label and the data, so a blob sealed for one use is not valid for another.
4 +Whatever is parsed after unseal() has been produced by this service itself.
5 +"""
6 +
7 +import hashlib
8 +import hmac
9 +
10 +from tradepost.config import settings
11 +
12 +VERSION = b"TPS1"
13 +TAG_LEN = hashlib.sha256().digest_size
14 +
15 +
16 +class TamperedError(ValueError):
17 +    pass
18 +
19 +
20 +def _key() -> bytes:
21 +    key = settings.sealing_key
22 +    if len(key) < 32:
23 +        raise RuntimeError("TRADEPOST_SEALING_KEY must be at least 32 bytes")
24 +    return key
25 +
26 +
27 +def _tag(purpose: bytes, data: bytes) -> bytes:
28 +    return hmac.new(_key(), VERSION + purpose + b"\x00" + data, hashlib.sha256).digest()
29 +
30 +
31 +def seal(data: bytes, purpose: bytes) -> bytes:
32 +    return VERSION + _tag(purpose, data) + data
33 +
34 +
35 +def is_sealed(blob: bytes) -> bool:
36 +    return blob.startswith(VERSION)
37 +
38 +
39 +def unseal(blob: bytes, purpose: bytes) -> bytes:
40 +    """Return the data of a sealed blob, or raise TamperedError. Nothing is parsed before the tag matches."""
41 +    if len(blob) < len(VERSION) + TAG_LEN or not is_sealed(blob):
42 +        raise TamperedError("not a sealed blob")
43 +    tag = blob[len(VERSION) : len(VERSION) + TAG_LEN]
44 +    data = blob[len(VERSION) + TAG_LEN :]
45 +    if not hmac.compare_digest(tag, _tag(purpose, data)):
46 +        raise TamperedError("seal does not match")
47 +    return data


## File: 'tradepost/wizard/state.py'

@@ -0,0 +1,46 @@
__new hunk__
1 +import base64
2 +import json
3 +import time
4 +from dataclasses import dataclass, field
5 +from decimal import Decimal
6 +
7 +from tradepost.security.sealed import TamperedError, seal, unseal
8 +
9 +PURPOSE = b"wizard"
10 +MAX_AGE_SECONDS = 3600
11 +
12 +
13 +@dataclass
14 +class WizardState:
15 +    address: str = ""
16 +    items: list[str] = field(default_factory=list)
17 +    total: Decimal = Decimal("0.00")
18 +    issued_at: int = 0
19 +
20 +
21 +def encode_state(state: WizardState) -> str:
22 +    payload = {
23 +        "address": state.address,
24 +        "items": state.items,
25 +        "total": str(state.total),
26 +        "issued_at": int(time.time()),
27 +    }
28 +    sealed = seal(json.dumps(payload, sort_keys=True).encode(), PURPOSE)
29 +    return base64.urlsafe_b64encode(sealed).decode("ascii")
30 +
31 +
32 +def decode_state(raw: str, now: float | None = None) -> WizardState:
33 +    try:
34 +        blob = base64.urlsafe_b64decode(raw.encode("ascii"))
35 +    except (ValueError, UnicodeEncodeError) as error:
36 +        raise TamperedError("state is not base64") from error
37 +    data = json.loads(unseal(blob, PURPOSE))
38 +    current = time.time() if now is None else now
39 +    if current - data["issued_at"] > MAX_AGE_SECONDS:
40 +        raise TamperedError("state has expired")
41 +    return WizardState(
42 +        address=data["address"],
43 +        items=list(data["items"]),
44 +        total=Decimal(data["total"]),
45 +        issued_at=data["issued_at"],
46 +    )


## File: 'tradepost/wizard/views.py'

@@ -1,30 +1,29 @@ 
__new hunk__
1 +import logging
2  
3 +from flask import Blueprint, abort, redirect, render_template, request, url_for
4  
5  from tradepost.cart import current_cart
6  from tradepost.orders import place_order
7 +from tradepost.security.sealed import TamperedError
8 +from tradepost.wizard.state import WizardState, decode_state, encode_state
9  
10  bp = Blueprint("wizard", __name__, url_prefix="/checkout")
11 +log = logging.getLogger(__name__)
12  
13  
14  @bp.route("/start", methods=["POST"])
15  def start():
16 +    cart = current_cart()
17 +    state = WizardState(address=request.form["address"], items=cart.item_ids(), total=cart.total())
18 +    return render_template("wizard/pay.html", state=encode_state(state))
19  
20  
21  @bp.route("/pay", methods=["POST"])
22  def pay():
23 +    try:
24 +        state = decode_state(request.form["state"])
25 +    except (KeyError, TamperedError, ValueError):
26 +        log.warning("rejected checkout state from %s", request.remote_addr)
27 +        abort(400)
28 +    order = place_order(state.items, state.address, request.form["method"])
29      return redirect(url_for("orders.thanks", order_id=order.id))
__old hunk__
-import base64
-import json
 
-from flask import Blueprint, redirect, render_template, request, url_for
 
 from tradepost.cart import current_cart
 from tradepost.orders import place_order
 
 bp = Blueprint("wizard", __name__, url_prefix="/checkout")
-
-
-def _pack(data):
-    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
-
-
-def _unpack(raw):
-    return json.loads(base64.urlsafe_b64decode(raw.encode()))
 
 
 @bp.route("/start", methods=["POST"])
 def start():
-    state = {"address": request.form["address"], "items": current_cart().item_ids()}
-    return render_template("wizard/pay.html", state=_pack(state))
 
 
 @bp.route("/pay", methods=["POST"])
 def pay():
-    state = _unpack(request.form["state"])
-    order = place_order(state["items"], state["address"], request.form["method"])
     return redirect(url_for("orders.thanks", order_id=order.id))
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: tradepost/backup/snapshots.py
lines: 42-47
header: Wrong Error Type
content:
`snapshot_from_json` validates the field set and the shape of `products`/`orders` and raises `ValueError`, but it then reads `shop_id` and `created_at` with `data[...]`. A JSON backup that omits either key (for example an export produced by an older or third-party exporter) raises `KeyError` instead of `ValueError`, so callers that guard the restore path with `except ValueError` — as the new tests do — will crash instead of reporting a bad backup.

--- R02 ---
file: tradepost/backup/snapshots.py
lines: 36-37
header: Missing required JSON fields
content:
`snapshot_from_json` verifies that no *unknown* fields are present but does not verify that the required fields `shop_id` and `created_at` are actually present. A JSON backup like `{"products": []}` passes the field check and then raises `KeyError` on `data["shop_id"]` instead of the `ValueError` callers expect. Since this function handles external backups, a malformed file should produce a descriptive `ValueError`.

--- R03 ---
file: tradepost/backup/snapshots.py
lines: 33-47
header: Missing Required Field Validation
content:
The snapshot_from_json function validates that no unexpected fields are present but does not validate that required fields (shop_id, created_at) exist. If these fields are missing from the JSON blob, a KeyError is raised instead of a ValueError, which is inconsistent with the function's error handling contract.

--- R04 ---
file: tradepost/security/sealed.py
lines: 12-13
header: Key Rotation
content:
The envelope carries a format version (`TPS1`) but no key identifier, and `_key()` always uses the single current `settings.sealing_key`. Once `TRADEPOST_SEALING_KEY` is rotated, every previously written backup and every in-flight wizard state token fails `unseal` with `TamperedError`, and there is no way to tell which key a blob was sealed with, so old backups become unrecoverable. Consider embedding a short key id in the envelope and keeping a small set of accepted keys.

--- R05 ---
file: tradepost/security/sealed.py
lines: 27-28
header: Possible Bug
content:
The `_tag` function uses `VERSION + purpose + b"\x00" + data` to compute the HMAC tag. However, the `unseal` function does not include the `b"\x00"` separator when recomputing the tag for comparison. This mismatch could lead to incorrect tag verification, allowing tampered data to pass validation.

--- R06 ---
file: tradepost/backup/snapshots.py
lines: 42-47
header: Missing field validation
content:
`snapshot_from_json` validates that no *extra* fields are present and that `products`/`orders` are lists of dicts, but it accesses `data["shop_id"]` and `data["created_at"]` directly without checking they exist. A JSON backup like `{"products": [], "orders": []}` passes the field-set check and then raises `KeyError` instead of the `ValueError` the function uses for every other validation failure. Callers that catch `ValueError` for malformed backups would get an unhandled `KeyError` in that case.

--- R07 ---
file: tradepost/backup/retention.py
lines: 27-28
header: TypeError on non-mapping YAML
content:
If the retention YAML file contains a non-mapping, truthy scalar (e.g. `42`, `true`, `3.14`), `yaml.safe_load` returns that value and the `or {}` fallback does not trigger. The subsequent `set(data)` call then raises `TypeError` (e.g. `'int' object is not iterable`) instead of the `ValueError` the function's contract implies. A malformed config file should produce a clear `ValueError`, not an unhandled `TypeError`.

--- R08 ---
file: tradepost/backup/retention.py
lines: 26-28
header: Unhandled YAML Shape
content:
`load_retention` assumes the parsed YAML is a mapping and immediately calls `set(data)`. A retention file whose top level is a scalar (e.g. a file containing just `7`) raises `TypeError: 'int' object is not iterable`, and a top-level list of mappings raises `TypeError: unhashable type: 'dict'`, instead of the clear configuration error the rest of the function produces. A typo in the config file therefore surfaces as an opaque crash at startup.

--- R09 ---
file: tradepost/wizard/state.py
lines: 37-46
header: Possible Bug
content:
The `decode_state` function does not validate that the decoded `data` dictionary contains all required keys (`address`, `items`, `total`, `issued_at`). If any of these keys are missing, it will raise a `KeyError` when accessing them, which is caught by the outer `try-except` block and converted to a `TamperedError`. This could mask legitimate errors and make debugging difficult.

=== END OF REMARKS ===
