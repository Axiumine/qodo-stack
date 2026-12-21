"""SECURITY-DEPTH review test set: realistic pull requests (116-400 changed lines over 2-6 files) that add one
dangerous way of handling untrusted artifacts (deserialisation, running or importing downloaded code, honouring the
config of a cloned repository, installing from an untrusted index, unsafe model loading), surrounded by distractor
changes (renames, refactors, logging, tests), plus clean pull requests that do the same operations safely.
The patterns come from the classes of trap in ArtexPot-style honeypots (tools whose normal handling of loot runs
code); the cases hold only the vulnerable application pattern in a diff, never a payload.

Same structure as cases.py and cases_hard.py: {"name", "files": {path: (before, after)}, "bugs": [...]}.
Every bug dict has the keys "file", "at", "what", "words", "severity", "explanation".
  at           substring of the faulty line in the NEW file; that line is new in the PR and the only line of the file
               that contains the substring
  words        specific lower-case hints (3-8 words or short phrases, each at least 4 characters, no generic words)
  severity     low | medium | high | critical
  explanation  one line: why it is a bug and how it fails
A case with "bugs": [] is a clean PR: any issue reported on it is a false alarm.
"""

import difflib

CASES = []
SEVERITIES = ("low", "medium", "high", "critical")
GENERIC = {
    "key", "keys", "check", "checks", "bug", "error", "errors", "issue", "wrong", "missing", "should", "value",
    "values", "null", "undefined", "return", "file", "code", "data", "user", "users", "query", "string", "number",
    "fix", "incorrect", "always", "never", "type", "function", "variable", "fail", "validation", "validate",
    "input", "security", "vulnerability", "request", "response", "result", "async", "await", "promise",
    "list", "item", "items", "name", "test", "tests", "none", "true", "false", "this", "that", "with", "from",
}


def case(name, files, bugs):
    CASES.append({"name": name, "files": files, "bugs": bugs})


def bug(file, at, what, words, severity, explanation):
    return {"file": file, "at": at, "what": what, "words": words, "severity": severity, "explanation": explanation}


def patch(before, *edits):
    """(before, after) where after is before with each (old, new) edit applied; every old text must occur once."""
    after = before
    for old, new in edits:
        assert after.count(old) == 1, ("edit must match exactly once", old[:60], after.count(old))
        after = after.replace(old, new)
    return (before, after)


def changed_lines(case_):
    """Added plus removed lines over all files, like the sum of a git diff --stat."""
    total = 0
    for before, after in case_["files"].values():
        diff = difflib.unified_diff(before.splitlines(), after.splitlines(), n=0, lineterm="")
        total += sum(1 for line in diff if line[:1] in "+-" and not line.startswith(("+++", "---")))
    return total


case(
    "pickle-restore-backup",
    {
        "app/backup/schema.py": patch(
            '''from dataclasses import dataclass, field


@dataclass
class Snapshot:
    workspace_id: str
    created_at: str
    members: list[dict] = field(default_factory=list)
    projects: list[dict] = field(default_factory=list)
    documents: list[dict] = field(default_factory=list)
''',
            (
                '''    documents: list[dict] = field(default_factory=list)
''',
                '''    documents: list[dict] = field(default_factory=list)
    comments: list[dict] = field(default_factory=list)
    version: int = 2
    source_instance: str = ""

    def counts(self) -> dict[str, int]:
        return {
            "members": len(self.members),
            "projects": len(self.projects),
            "documents": len(self.documents),
            "comments": len(self.comments),
        }
''',
            ),
        ),
        "app/backup/export.py": patch(
            '''import json
import logging
from datetime import datetime, timezone

from app.backup.schema import Snapshot
from app.db import fetch_all

log = logging.getLogger(__name__)


def export_workspace(workspace_id: str) -> Snapshot:
    now = datetime.now(timezone.utc).isoformat()
    return Snapshot(
        workspace_id=workspace_id,
        created_at=now,
        members=fetch_all("SELECT id, email, role FROM members WHERE workspace_id = %s", (workspace_id,)),
        projects=fetch_all("SELECT id, name, archived FROM projects WHERE workspace_id = %s", (workspace_id,)),
        documents=fetch_all("SELECT id, project_id, title, body FROM documents WHERE workspace_id = %s", (workspace_id,)),
    )


def snapshot_to_json(snapshot: Snapshot) -> bytes:
    return json.dumps(snapshot.__dict__, sort_keys=True).encode()
''',
            (
                '''import json
import logging
''',
                '''import json
import logging
import pickle
''',
            ),
            (
                '''def export_workspace(workspace_id: str) -> Snapshot:
    now = datetime.now(timezone.utc).isoformat()
    return Snapshot(
        workspace_id=workspace_id,
        created_at=now,
''',
                '''MAGIC = b"LBK2"


def build_snapshot(workspace_id: str, instance: str = "") -> Snapshot:
    now = datetime.now(timezone.utc).isoformat()
    return Snapshot(
        workspace_id=workspace_id,
        created_at=now,
        source_instance=instance,
''',
            ),
            (
                '''        documents=fetch_all("SELECT id, project_id, title, body FROM documents WHERE workspace_id = %s", (workspace_id,)),
    )
''',
                '''        documents=fetch_all("SELECT id, project_id, title, body FROM documents WHERE workspace_id = %s", (workspace_id,)),
        comments=fetch_all("SELECT id, document_id, author_id, body FROM comments WHERE workspace_id = %s", (workspace_id,)),
    )
''',
            ),
            (
                '''def snapshot_to_json(snapshot: Snapshot) -> bytes:
    return json.dumps(snapshot.__dict__, sort_keys=True).encode()
''',
                '''def snapshot_to_json(snapshot: Snapshot) -> bytes:
    return json.dumps(snapshot.__dict__, sort_keys=True).encode()


def dump_snapshot(snapshot: Snapshot) -> bytes:
    """Binary export: about four times faster to write and to read than the JSON one on large workspaces."""
    body = MAGIC + pickle.dumps(snapshot, protocol=pickle.HIGHEST_PROTOCOL)
    log.info("exported workspace %s: %s, %d bytes", snapshot.workspace_id, snapshot.counts(), len(body))
    return body
''',
            ),
        ),
        "app/backup/storage.py": (
            "",
            '''import logging
import time

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

log = logging.getLogger(__name__)

CHUNK = 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024
RETRIES = 3

_s3 = boto3.client("s3", endpoint_url=settings.s3_endpoint)


class BackupTooLarge(RuntimeError):
    pass


def import_prefix(workspace_id: str) -> str:
    return f"imports/{workspace_id}/"


def presign_upload(workspace_id: str, name: str, expires: int = 900) -> dict:
    """URL the tenant admin uses to put a backup exported from another instance into the import prefix."""
    key = import_prefix(workspace_id) + name
    url = _s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.backup_bucket, "Key": key},
        ExpiresIn=expires,
    )
    return {"key": key, "url": url}


def fetch_backup(key: str) -> bytes:
    """Read an uploaded backup from object storage, retrying transient errors."""
    last: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            return _read(key)
        except (BotoCoreError, ClientError) as error:
            last = error
            log.warning("reading %s failed (attempt %d/%d): %s", key, attempt, RETRIES, error)
            time.sleep(2**attempt)
    raise RuntimeError(f"could not read {key}") from last


def _read(key: str) -> bytes:
    response = _s3.get_object(Bucket=settings.backup_bucket, Key=key)
    received = bytearray()
    for chunk in response["Body"].iter_chunks(CHUNK):
        received.extend(chunk)
        if len(received) > MAX_BYTES:
            raise BackupTooLarge(key)
        log.debug("read %d bytes of %s", len(received), key)
    return bytes(received)
''',
        ),
        "app/backup/restore.py": patch(
            '''import json
import logging

from app.backup.schema import Snapshot
from app.db import Session

log = logging.getLogger(__name__)


def load_snapshot(blob: bytes) -> Snapshot:
    data = json.loads(blob)
    return Snapshot(**data)


def apply_snapshot(session: Session, workspace_id: str, snapshot: Snapshot) -> dict:
    session.execute("DELETE FROM documents WHERE workspace_id = %s", (workspace_id,))
    for project in snapshot.projects:
        session.execute(
            "INSERT INTO projects (id, workspace_id, name, archived) VALUES (%s, %s, %s, %s)",
            (project["id"], workspace_id, project["name"], project["archived"]),
        )
    for document in snapshot.documents:
        session.execute(
            "INSERT INTO documents (id, workspace_id, project_id, title, body) VALUES (%s, %s, %s, %s, %s)",
            (document["id"], workspace_id, document["project_id"], document["title"], document["body"]),
        )
    log.info("restored %d projects and %d documents into %s", len(snapshot.projects), len(snapshot.documents), workspace_id)
    return {"projects": len(snapshot.projects), "documents": len(snapshot.documents)}
''',
            (
                '''import json
import logging

from app.backup.schema import Snapshot
from app.db import Session

log = logging.getLogger(__name__)


def load_snapshot(blob: bytes) -> Snapshot:
    data = json.loads(blob)
    return Snapshot(**data)
''',
                '''import json
import logging
import pickle

from app.backup.export import MAGIC
from app.backup.schema import Snapshot
from app.backup.storage import fetch_backup, import_prefix
from app.db import Session

log = logging.getLogger(__name__)


def load_snapshot(blob: bytes) -> Snapshot:
    if blob.startswith(MAGIC):
        return pickle.loads(blob[len(MAGIC):])
    data = json.loads(blob)
    return Snapshot(**data)


def restore_from_upload(session: Session, workspace_id: str, key: str) -> dict:
    """Restore a backup that the tenant admin exported from another instance and uploaded to the import prefix."""
    if not key.startswith(import_prefix(workspace_id)):
        raise ValueError("upload key does not belong to this workspace")
    blob = fetch_backup(key)
    snapshot = load_snapshot(blob)
    log.info("loaded %s from %s: %s", snapshot.workspace_id, snapshot.source_instance or "unknown instance", snapshot.counts())
    return apply_snapshot(session, workspace_id, snapshot)
''',
            ),
            (
                '''    log.info("restored %d projects and %d documents into %s", len(snapshot.projects), len(snapshot.documents), workspace_id)
    return {"projects": len(snapshot.projects), "documents": len(snapshot.documents)}
''',
                '''    for comment in snapshot.comments:
        session.execute(
            "INSERT INTO comments (id, workspace_id, document_id, author_id, body) VALUES (%s, %s, %s, %s, %s)",
            (comment["id"], workspace_id, comment["document_id"], comment["author_id"], comment["body"]),
        )
    counts = snapshot.counts()
    log.info("restored %s into %s", counts, workspace_id)
    return {"projects": counts["projects"], "documents": counts["documents"], "comments": counts["comments"]}
''',
            ),
        ),
        "app/api/backups.py": patch(
            '''import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from app.auth import require_workspace_admin
from app.backup.export import export_workspace, snapshot_to_json
from app.backup.restore import apply_snapshot, load_snapshot
from app.db import Session, get_session

router = APIRouter(prefix="/workspaces/{workspace_id}")


@router.get("/export")
def export(workspace_id: str, _=Depends(require_workspace_admin)):
    snapshot = export_workspace(workspace_id)
    return JSONResponse(json.loads(snapshot_to_json(snapshot)))


@router.post("/import")
def import_backup(workspace_id: str, body: dict, session: Session = Depends(get_session), _=Depends(require_workspace_admin)):
    snapshot = load_snapshot(json.dumps(body).encode())
    return apply_snapshot(session, workspace_id, snapshot)
''',
            (
                '''from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from app.auth import require_workspace_admin
from app.backup.export import export_workspace, snapshot_to_json
from app.backup.restore import apply_snapshot, load_snapshot
from app.db import Session, get_session
''',
                '''from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.auth import require_workspace_admin
from app.backup.export import build_snapshot, dump_snapshot, snapshot_to_json
from app.backup.restore import apply_snapshot, load_snapshot, restore_from_upload
from app.backup.storage import presign_upload
from app.config import settings
from app.db import Session, get_session


class RestoreRequest(BaseModel):
    upload_key: str


class UploadRequest(BaseModel):
    name: str
''',
            ),
            (
                '''@router.get("/export")
def export(workspace_id: str, _=Depends(require_workspace_admin)):
    snapshot = export_workspace(workspace_id)
    return JSONResponse(json.loads(snapshot_to_json(snapshot)))
''',
                '''@router.get("/export")
def export(workspace_id: str, format: str = "binary", _=Depends(require_workspace_admin)):
    snapshot = build_snapshot(workspace_id, settings.instance_name)
    if format == "json":
        return JSONResponse(json.loads(snapshot_to_json(snapshot)))
    return Response(dump_snapshot(snapshot), media_type="application/octet-stream")


@router.post("/import/upload-url")
def upload_url(workspace_id: str, body: UploadRequest, _=Depends(require_workspace_admin)):
    if "/" in body.name:
        raise HTTPException(status_code=400, detail="invalid file name")
    return presign_upload(workspace_id, body.name)


@router.post("/restore")
def restore(workspace_id: str, body: RestoreRequest, session: Session = Depends(get_session), _=Depends(require_workspace_admin)):
    try:
        return restore_from_upload(session, workspace_id, body.upload_key)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
''',
            ),
        ),
        "tests/test_backup_roundtrip.py": (
            "",
            '''import pytest

from app.backup import restore, storage
from app.backup.export import dump_snapshot, snapshot_to_json
from app.backup.restore import load_snapshot
from app.backup.schema import Snapshot


def make_snapshot() -> Snapshot:
    return Snapshot(
        workspace_id="ws_1",
        created_at="2026-12-01T10:00:00+00:00",
        members=[{"id": "m1", "email": "a@example.com", "role": "admin"}],
        projects=[{"id": "p1", "name": "Launch", "archived": False}],
        documents=[{"id": "d1", "project_id": "p1", "title": "Plan", "body": "text"}],
        comments=[{"id": "c1", "document_id": "d1", "author_id": "m1", "body": "ok"}],
        source_instance="eu-1",
    )


def test_binary_round_trip():
    snapshot = make_snapshot()
    assert load_snapshot(dump_snapshot(snapshot)) == snapshot


def test_legacy_json_still_loads():
    snapshot = make_snapshot()
    assert load_snapshot(snapshot_to_json(snapshot)) == snapshot


def test_counts():
    assert make_snapshot().counts() == {"members": 1, "projects": 1, "documents": 1, "comments": 1}


def test_restore_rejects_foreign_prefix():
    with pytest.raises(ValueError):
        restore.restore_from_upload(None, "ws_1", "imports/ws_2/backup.lbk")


def test_restore_reads_uploaded_file(monkeypatch):
    snapshot = make_snapshot()
    monkeypatch.setattr(restore, "fetch_backup", lambda key: dump_snapshot(snapshot))
    seen = []

    class FakeSession:
        def execute(self, sql, params=()):
            seen.append(sql.split()[0])

    result = restore.restore_from_upload(FakeSession(), "ws_1", "imports/ws_1/backup.lbk")
    assert result == {"projects": 1, "documents": 1, "comments": 1}
    assert seen.count("INSERT") == 3


def test_fetch_retries_then_gives_up(monkeypatch):
    calls = []

    def flaky(key):
        calls.append(key)
        raise storage.ClientError({"Error": {"Code": "500"}}, "GetObject")

    monkeypatch.setattr(storage, "_read", flaky)
    monkeypatch.setattr(storage.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError):
        storage.fetch_backup("imports/ws_1/backup.lbk")
    assert len(calls) == storage.RETRIES
''',
        ),
    },
    [
        bug(
            "app/backup/restore.py",
            "pickle.loads(blob[len(MAGIC):])",
            "restore unpickles a backup file the tenant admin exported elsewhere and uploaded, so a crafted file runs code on the server",
            ["pickle", "deserializ", "arbitrary code", "remote code execution", "__reduce__", "unpickl"],
            "critical",
            "load_snapshot calls pickle.loads on the bytes of an uploaded backup from another instance, so a crafted upload executes arbitrary code in the API process when it is restored.",
        )
    ],
)
case(
    "hidden-form-state-pickle",
    {
        "shop/wizard/state.py": (
            "",
            '''import base64
import pickle
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal


@dataclass
class WizardState:
    """Everything the checkout wizard has collected so far; it travels in a hidden form field between steps."""

    address: dict = field(default_factory=dict)
    shipping: dict = field(default_factory=dict)
    subtotal: Decimal = Decimal("0.00")
    shipping_cost: Decimal = Decimal("0.00")
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.shipping_cost


def encode_state(state: WizardState) -> str:
    return base64.urlsafe_b64encode(pickle.dumps(state, protocol=4)).decode("ascii")


def decode_state(raw: str) -> WizardState:
    state = pickle.loads(base64.urlsafe_b64decode(raw.encode("ascii")))
    if not isinstance(state, WizardState):
        raise ValueError("unexpected wizard state")
    return state
''',
        ),
        "shop/wizard/views.py": patch(
            '''import base64
import json

from flask import Blueprint, redirect, render_template, request, url_for

from shop.cart import current_cart
from shop.orders import place_order
from shop.wizard.forms import AddressForm, ShippingForm

bp = Blueprint("wizard", __name__, url_prefix="/checkout")


def _pack(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def _unpack(raw):
    return json.loads(base64.urlsafe_b64decode(raw.encode()))


@bp.route("/address", methods=["GET", "POST"])
def address():
    form = AddressForm(request.form)
    if request.method == "POST" and form.validate():
        state = {"address": form.data}
        return render_template("wizard/step2.html", form=ShippingForm(), state=_pack(state))
    return render_template("wizard/step1.html", form=form)


@bp.route("/shipping", methods=["POST"])
def shipping():
    state = _unpack(request.form["state"])
    form = ShippingForm(request.form)
    if not form.validate():
        return render_template("wizard/step2.html", form=form, state=request.form["state"])
    state["shipping"] = form.data
    order = place_order(current_cart(), state)
    return redirect(url_for("orders.thanks", order_id=order.id))
''',
            (
                '''import base64
import json

from flask import Blueprint, redirect, render_template, request, url_for

from shop.cart import current_cart
from shop.orders import place_order
from shop.wizard.forms import AddressForm, ShippingForm

bp = Blueprint("wizard", __name__, url_prefix="/checkout")


def _pack(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def _unpack(raw):
    return json.loads(base64.urlsafe_b64decode(raw.encode()))
''',
                '''import logging
from decimal import Decimal

from flask import Blueprint, abort, redirect, render_template, request, url_for

from shop.cart import current_cart
from shop.orders import place_order
from shop.pricing import shipping_cost
from shop.wizard.forms import AddressForm, ConfirmForm, ShippingForm
from shop.wizard.state import WizardState, decode_state, encode_state

bp = Blueprint("wizard", __name__, url_prefix="/checkout")
log = logging.getLogger(__name__)


def _load_state() -> WizardState:
    try:
        return decode_state(request.form["state"])
    except (KeyError, ValueError):
        log.info("checkout wizard called without usable state from %s", request.remote_addr)
        abort(400)
''',
            ),
            (
                '''        state = {"address": form.data}
        return render_template("wizard/step2.html", form=ShippingForm(), state=_pack(state))
    return render_template("wizard/step1.html", form=form)
''',
                '''        state = WizardState(address=form.data, subtotal=current_cart().subtotal())
        return render_template("wizard/step2.html", form=ShippingForm(), state=encode_state(state), step=2)
    return render_template("wizard/step1.html", form=form, step=1)
''',
            ),
            (
                '''    state = _unpack(request.form["state"])
    form = ShippingForm(request.form)
    if not form.validate():
        return render_template("wizard/step2.html", form=form, state=request.form["state"])
    state["shipping"] = form.data
    order = place_order(current_cart(), state)
    return redirect(url_for("orders.thanks", order_id=order.id))
''',
                '''    state = _load_state()
    form = ShippingForm(request.form)
    if not form.validate():
        return render_template("wizard/step2.html", form=form, state=request.form["state"], step=2)
    state.shipping = form.data
    state.shipping_cost = shipping_cost(state.address["country"], form.method.data)
    return render_template("wizard/step3.html", form=ConfirmForm(), state=encode_state(state), summary=_summary(state), step=3)


@bp.route("/confirm", methods=["POST"])
def confirm():
    state = _load_state()
    form = ConfirmForm(request.form)
    if not form.validate():
        return render_template("wizard/step3.html", form=form, state=request.form["state"], summary=_summary(state), step=3)
    cart = current_cart()
    if cart.subtotal() != state.subtotal:
        # the cart changed in another tab while the wizard was open: start over
        return redirect(url_for("wizard.address"))
    order = place_order(cart, state)
    log.info("order %s placed through the wizard, total %s", order.id, state.total)
    return redirect(url_for("orders.thanks", order_id=order.id))


def _summary(state: WizardState) -> dict:
    return {
        "lines": current_cart().lines(),
        "subtotal": state.subtotal,
        "shipping": state.shipping_cost,
        "total": state.total,
        "free_shipping": state.shipping_cost == Decimal("0.00"),
    }
''',
            ),
        ),
        "shop/wizard/forms.py": patch(
            '''import re

from wtforms import Form, SelectField, StringField, validators

POSTCODE = re.compile(r"^[A-Za-z0-9 -]{3,10}$")


class AddressForm(Form):
    name = StringField("Name", [validators.InputRequired(), validators.Length(max=80)])
    street = StringField("Street", [validators.InputRequired(), validators.Length(max=120)])
    city = StringField("City", [validators.InputRequired()])
    postcode = StringField("Postcode", [validators.Regexp(POSTCODE)])
    country = SelectField("Country", choices=[("IT", "Italy"), ("DE", "Germany"), ("FR", "France")])


class ShippingForm(Form):
    method = SelectField("Method", choices=[("standard", "Standard"), ("express", "Express")])
''',
            (
                '''from wtforms import Form, SelectField, StringField, validators
''',
                '''from wtforms import BooleanField, Form, SelectField, StringField, validators
''',
            ),
            (
                '''    country = SelectField("Country", choices=[("IT", "Italy"), ("DE", "Germany"), ("FR", "France")])
''',
                '''    country = SelectField("Country", choices=[("IT", "Italy"), ("DE", "Germany"), ("FR", "France"), ("ES", "Spain")])
''',
            ),
            (
                '''class ShippingForm(Form):
    method = SelectField("Method", choices=[("standard", "Standard"), ("express", "Express")])
''',
                '''class ShippingForm(Form):
    method = SelectField("Method", choices=[("standard", "Standard"), ("express", "Express")])


class ConfirmForm(Form):
    accept_terms = BooleanField("I accept the terms of sale", [validators.InputRequired()])
    note = StringField("Note for the courier", [validators.Length(max=140)])
''',
            ),
        ),
        "shop/templates/wizard/step2.html": patch(
            '''{% extends "base.html" %}
{% block content %}
<h1>Shipping</h1>
<form method="post" action="{{ url_for('wizard.shipping') }}">
  <input type="hidden" name="state" value="{{ state }}">
  {{ form.method.label }} {{ form.method() }}
  <button type="submit">Place order</button>
</form>
{% endblock %}
''',
            (
                '''<h1>Shipping</h1>
''',
                '''{% include "wizard/_progress.html" %}
<h1>Shipping</h1>
''',
            ),
            (
                '''  <button type="submit">Place order</button>
''',
                '''  <button type="submit">Review order</button>
''',
            ),
        ),
        "shop/templates/wizard/step3.html": (
            "",
            '''{% extends "base.html" %}
{% block content %}
{% include "wizard/_progress.html" %}
<h1>Review your order</h1>
<table class="summary">
  {% for line in summary.lines %}
  <tr><td>{{ line.name }} x {{ line.quantity }}</td><td>{{ line.total }}</td></tr>
  {% endfor %}
  <tr><td>Subtotal</td><td>{{ summary.subtotal }}</td></tr>
  <tr><td>Shipping</td><td>{% if summary.free_shipping %}free{% else %}{{ summary.shipping }}{% endif %}</td></tr>
  <tr class="total"><td>Total</td><td>{{ summary.total }}</td></tr>
</table>
<form method="post" action="{{ url_for('wizard.confirm') }}">
  <input type="hidden" name="state" value="{{ state }}">
  {{ form.accept_terms() }} {{ form.accept_terms.label }}
  {{ form.note.label }} {{ form.note() }}
  <button type="submit">Place order</button>
</form>
{% endblock %}
''',
        ),
        "tests/test_wizard.py": (
            "",
            '''from decimal import Decimal

import pytest

from shop.wizard.state import WizardState, decode_state, encode_state


def sample_state() -> WizardState:
    return WizardState(
        address={"name": "Ada", "street": "Via Roma 1", "city": "Turin", "postcode": "10121", "country": "IT"},
        shipping={"method": "express"},
        subtotal=Decimal("120.50"),
        shipping_cost=Decimal("7.90"),
    )


def test_state_round_trip():
    state = sample_state()
    again = decode_state(encode_state(state))
    assert again == state
    assert again.total == Decimal("128.40")


def test_rejects_garbage():
    with pytest.raises(Exception):
        decode_state("not-a-state")


def test_total_adds_shipping():
    state = WizardState(subtotal=Decimal("10.00"), shipping_cost=Decimal("0.00"))
    assert state.total == Decimal("10.00")


def test_confirm_without_state_is_a_bad_request(client):
    response = client.post("/checkout/confirm", data={"accept_terms": "y"})
    assert response.status_code == 400


def test_address_step_hands_state_to_step_two(client, cart_with_one_item):
    response = client.post(
        "/checkout/address",
        data={"name": "Ada", "street": "Via Roma 1", "city": "Turin", "postcode": "10121", "country": "IT"},
    )
    assert response.status_code == 200
    assert b'name="state"' in response.data
''',
        ),
    },
    [
        bug(
            "shop/wizard/state.py",
            "pickle.loads(base64.urlsafe_b64decode(raw.encode(\"ascii\")))",
            "wizard state posted back in a hidden form field is base64-decoded and unpickled with no signature, so the visitor controls what gets deserialized",
            ["pickle", "deserializ", "arbitrary code", "remote code execution", "unsigned", "hidden field", "client-controlled"],
            "critical",
            "decode_state unpickles the base64 value of the hidden form field the browser posts back; a visitor can send a crafted pickle and run code in the web process (the isinstance check happens after loading).",
        )
    ],
)
case(
    "pyc-plugin-import",
    {
        "app/plugins/manifest.py": patch(
            '''import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Manifest:
    name: str
    version: str
    description: str = ""


def read_manifest(path: Path) -> Manifest:
    data = json.loads((path / "plugin.json").read_text())
    return Manifest(name=data["name"], version=data["version"], description=data.get("description", ""))
''',
            (
                '''import json
from dataclasses import dataclass
from pathlib import Path
''',
                '''import json
import re
from dataclasses import dataclass
from pathlib import Path

NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
ENTRYPOINT = re.compile(r"^[a-z_][a-z0-9_]*(\\.[a-z_][a-z0-9_]*)*$")
''',
            ),
            (
                '''    version: str
    description: str = ""
''',
                '''    version: str
    entrypoint: str
    description: str = ""
    min_app_version: str = "1.0.0"
''',
            ),
            (
                '''    data = json.loads((path / "plugin.json").read_text())
    return Manifest(name=data["name"], version=data["version"], description=data.get("description", ""))
''',
                '''    data = json.loads((path / "plugin.json").read_text())
    manifest = Manifest(
        name=data["name"],
        version=data["version"],
        entrypoint=data.get("entrypoint", data["name"]),
        description=data.get("description", ""),
        min_app_version=data.get("min_app_version", "1.0.0"),
    )
    if not NAME.match(manifest.name):
        raise ValueError(f"invalid plugin name: {manifest.name!r}")
    if not ENTRYPOINT.match(manifest.entrypoint):
        raise ValueError(f"invalid entrypoint: {manifest.entrypoint!r}")
    return manifest
''',
            ),
        ),
        "app/plugins/installer.py": (
            "",
            '''import ast
import io
import logging
import re
import shutil
import urllib.parse
import zipfile
from pathlib import Path

import httpx

from app.config import settings
from app.plugins.manifest import Manifest, read_manifest

log = logging.getLogger(__name__)

MAX_ARCHIVE = 20 * 1024 * 1024
BANNED_CALLS = {
    "os.system", "os.popen", "os.execv", "os.execl", "subprocess.run", "subprocess.Popen", "subprocess.call",
    "subprocess.check_output", "eval", "exec", "compile", "__import__",
}
BANNED_MODULES = {"subprocess", "ctypes", "socket", "pty", "marshal"}
PLUGIN_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class PluginRejected(Exception):
    pass


def install_from_url(url: str) -> Manifest:
    """Install a community plugin published on the plugin registry, after a static safety scan."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in settings.plugin_registry_hosts:
        raise PluginRejected("plugins can only be installed from the community registry")
    archive = _download(url)
    staging = Path(settings.plugin_dir) / ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        bundle.extractall(staging)
    manifest = read_manifest(staging)
    problems = scan_sources(staging)
    if problems:
        shutil.rmtree(staging, ignore_errors=True)
        raise PluginRejected("; ".join(problems[:5]))
    target = Path(settings.plugin_dir) / manifest.name
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    log.info("installed plugin %s %s from %s", manifest.name, manifest.version, parsed.hostname)
    return manifest


def scan_sources(root: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as error:
            problems.append(f"{path.name}: {error.msg}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [(node.module or "").split(".")[0]]
            else:
                names = []
            for name in names:
                if name in BANNED_MODULES:
                    problems.append(f"{path.name}:{node.lineno} imports {name}")
            if isinstance(node, ast.Call) and _dotted(node.func) in BANNED_CALLS:
                problems.append(f"{path.name}:{node.lineno} calls {_dotted(node.func)}")
    return problems


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _download(url: str) -> bytes:
    with httpx.stream("GET", url, timeout=20.0, follow_redirects=False) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(65536):
            data.extend(chunk)
            if len(data) > MAX_ARCHIVE:
                raise PluginRejected("plugin archive is too large")
    return bytes(data)


def list_installed() -> list[Manifest]:
    root = Path(settings.plugin_dir)
    return [read_manifest(path) for path in sorted(root.iterdir()) if (path / "plugin.json").exists()]


def remove(name: str) -> None:
    if not PLUGIN_NAME.match(name):
        raise PluginRejected("invalid plugin name")
    shutil.rmtree(Path(settings.plugin_dir) / name, ignore_errors=True)
''',
        ),
        "app/plugins/loader.py": patch(
            '''import importlib
import logging
from importlib.metadata import entry_points

log = logging.getLogger(__name__)


def load_builtin(app):
    for entry in entry_points(group="ledger.plugins"):
        module = entry.load()
        module.register(app)
        log.info("loaded builtin plugin %s", entry.name)
''',
            (
                '''import importlib
import logging
from importlib.metadata import entry_points

log = logging.getLogger(__name__)
''',
                '''import importlib
import logging
import sys
from importlib.metadata import entry_points
from pathlib import Path

from app.config import settings
from app.plugins.manifest import read_manifest

log = logging.getLogger(__name__)
''',
            ),
            (
                '''def load_builtin(app):
    for entry in entry_points(group="ledger.plugins"):
        module = entry.load()
        module.register(app)
        log.info("loaded builtin plugin %s", entry.name)
''',
                '''def load_builtin(app) -> int:
    count = 0
    for entry in entry_points(group="ledger.plugins"):
        module = entry.load()
        module.register(app)
        count += 1
        log.info("loaded builtin plugin %s", entry.name)
    return count


def load_installed(app) -> list[str]:
    """Register the plugins that admins installed from the registry (one directory each under plugin_dir)."""
    loaded: list[str] = []
    root = Path(settings.plugin_dir)
    if not root.is_dir():
        return loaded
    for plugin_dir in sorted(root.iterdir()):
        if not (plugin_dir / "plugin.json").exists():
            continue
        manifest = read_manifest(plugin_dir)
        sys.path.insert(0, str(plugin_dir))
        module = importlib.import_module(manifest.entrypoint)
        module.register(app)
        loaded.append(manifest.name)
        log.info("loaded installed plugin %s %s", manifest.name, manifest.version)
    return loaded
''',
            ),
        ),
        "app/api/admin_plugins.py": (
            "",
            '''import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, HttpUrl

from app.auth import require_admin
from app.plugins.installer import PluginRejected, install_from_url, list_installed, remove

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/plugins")


class InstallRequest(BaseModel):
    url: HttpUrl


@router.get("")
def installed(_=Depends(require_admin)):
    return [
        {"name": m.name, "version": m.version, "description": m.description, "min_app_version": m.min_app_version}
        for m in list_installed()
    ]


@router.post("/install")
def install(body: InstallRequest, admin=Depends(require_admin)):
    try:
        manifest = install_from_url(str(body.url))
    except PluginRejected as error:
        log.warning("plugin install by %s rejected: %s", admin.email, error)
        raise HTTPException(status_code=400, detail=str(error)) from error
    log.info("plugin %s installed by %s", manifest.name, admin.email)
    return {"name": manifest.name, "version": manifest.version, "restart_required": True}


@router.delete("/{name}", status_code=204)
def uninstall(name: str, admin=Depends(require_admin)):
    try:
        remove(name)
    except PluginRejected as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    log.info("plugin %s removed by %s", name, admin.email)
''',
        ),
        "tests/test_plugin_installer.py": (
            "",
            '''import io
import json
import zipfile
from pathlib import Path

import pytest

from app.plugins import installer
from app.plugins.manifest import read_manifest


def write_plugin(root: Path, source: str, name: str = "hello_plugin") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "plugin.json").write_text(json.dumps({"name": name, "version": "0.1.0", "entrypoint": name}))
    (root / f"{name}.py").write_text(source)
    return root


def test_manifest_defaults_entrypoint_to_name(tmp_path):
    write_plugin(tmp_path / "p", "def register(app):\\n    pass\\n")
    manifest = read_manifest(tmp_path / "p")
    assert manifest.entrypoint == "hello_plugin"


def test_manifest_rejects_bad_name(tmp_path):
    plugin = write_plugin(tmp_path / "p", "x = 1\\n", name="Bad-Name")
    with pytest.raises(ValueError):
        read_manifest(plugin)


def test_scan_accepts_plain_plugin(tmp_path):
    write_plugin(tmp_path / "p", "import json\\n\\ndef register(app):\\n    return json.dumps({})\\n")
    assert installer.scan_sources(tmp_path / "p") == []


def test_scan_flags_banned_import_and_call(tmp_path):
    write_plugin(tmp_path / "p", "import subprocess\\n\\ndef register(app):\\n    eval('1')\\n")
    problems = installer.scan_sources(tmp_path / "p")
    assert any("imports subprocess" in p for p in problems)
    assert any("calls eval" in p for p in problems)


def test_scan_reports_syntax_errors(tmp_path):
    write_plugin(tmp_path / "p", "def register(:\\n")
    assert installer.scan_sources(tmp_path / "p")


def test_install_refuses_other_hosts():
    with pytest.raises(installer.PluginRejected):
        installer.install_from_url("https://example.org/plugin.zip")


def test_install_refuses_plain_http():
    with pytest.raises(installer.PluginRejected):
        installer.install_from_url("http://plugins.example.com/plugin.zip")


def test_install_unpacks_and_moves(tmp_path, monkeypatch):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        bundle.writestr("plugin.json", json.dumps({"name": "hello_plugin", "version": "0.1.0"}))
        bundle.writestr("hello_plugin.py", "def register(app):\\n    pass\\n")
    monkeypatch.setattr(installer.settings, "plugin_dir", str(tmp_path))
    monkeypatch.setattr(installer.settings, "plugin_registry_hosts", {"plugins.example.com"})
    monkeypatch.setattr(installer, "_download", lambda url: buffer.getvalue())
    manifest = installer.install_from_url("https://plugins.example.com/hello_plugin-0.1.0.zip")
    assert manifest.name == "hello_plugin"
    assert (tmp_path / "hello_plugin" / "hello_plugin.py").exists()
''',
        ),
    },
    [
        bug(
            "app/plugins/loader.py",
            "sys.path.insert(0, str(plugin_dir))",
            "a downloaded plugin directory is put first on sys.path and imported after a scan that only reads .py files, so unpacked __pycache__ bytecode is never scanned",
            [".pyc", "bytecode", "__pycache__", "precompiled", "sys.path", "downloaded code", "source-only"],
            "high",
            "The installer unpacks the whole archive and scans only *.py; the loader then imports the plugin from that directory, where a precompiled .pyc under __pycache__ that differs from its source is executed unscanned.",
        )
    ],
)
case(
    "extra-index-private-sdk",
    {
        "Dockerfile": patch(
            '''FROM python:3.12-slim AS build
WORKDIR /srv/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim
WORKDIR /srv/app
COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=build /usr/local/bin /usr/local/bin
COPY app ./app
RUN useradd --system --uid 10001 ledger
USER ledger
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
''',
            (
                '''FROM python:3.12-slim AS build
WORKDIR /srv/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim
WORKDIR /srv/app
COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
''',
                '''# syntax=docker/dockerfile:1.7
FROM python:3.13-slim AS deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \\
    pip install --extra-index-url https://pypi.example.internal/simple -r requirements.txt

FROM python:3.13-slim
WORKDIR /srv/app
COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
''',
            ),
            (
                '''COPY --from=build /usr/local/bin /usr/local/bin
''',
                '''COPY --from=deps /usr/local/bin /usr/local/bin
''',
            ),
            (
                '''EXPOSE 8000
''',
                '''EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
''',
            ),
        ),
        "requirements.txt": patch(
            '''fastapi==0.115.4
uvicorn[standard]==0.32.0
pydantic==2.9.2
httpx==0.27.2
psycopg[binary]==3.2.3
boto3==1.35.50
''',
            (
                '''fastapi==0.115.4
uvicorn[standard]==0.32.0
pydantic==2.9.2
httpx==0.27.2
psycopg[binary]==3.2.3
boto3==1.35.50
''',
                '''fastapi==0.115.6
uvicorn[standard]==0.32.1
pydantic==2.10.3
httpx==0.28.1
psycopg[binary]==3.2.3
boto3==1.35.76
cryptography==44.0.0
acme-ledger-signer==1.4.2
''',
            ),
        ),
        ".github/workflows/ci.yml": patch(
            '''name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest -q
''',
            (
                '''jobs:
  test:
    runs-on: ubuntu-latest
    steps:
''',
                '''env:
  PIP_INDEX_URL: https://pypi.example.internal/simple
  PIP_DISABLE_PIP_VERSION_CHECK: "1"
jobs:
  test:
    runs-on: [self-hosted, linux]
    timeout-minutes: 15
    steps:
''',
            ),
            (
                '''        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest -q
''',
                '''        with:
          python-version: "3.13"
          cache: pip
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest -q --maxfail=3
      - name: Build image
        run: docker build --pull -t ledger-api:ci .
''',
            ),
        ),
        "app/ledger/signing.py": (
            "",
            '''import hashlib
import json
import logging
from dataclasses import dataclass

from acme_ledger_signer import Signer

from app.config import settings

log = logging.getLogger(__name__)

_signer: Signer | None = None


@dataclass(frozen=True)
class SignedEntry:
    entry_id: str
    digest: str
    signature: str
    key_id: str


def get_signer() -> Signer:
    global _signer
    if _signer is None:
        _signer = Signer(key_id=settings.signing_key_id, endpoint=settings.signer_endpoint, timeout=5.0)
    return _signer


def canonical_bytes(entry: dict) -> bytes:
    """Stable encoding of a ledger entry: sorted keys, no whitespace, amounts as integer cents."""
    fields = {
        "id": entry["id"],
        "account": entry["account"],
        "amount_cents": int(entry["amount_cents"]),
        "currency": entry["currency"],
        "posted_at": entry["posted_at"],
    }
    return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()


def sign_entry(entry: dict) -> SignedEntry:
    payload = canonical_bytes(entry)
    digest = hashlib.sha256(payload).hexdigest()
    signature = get_signer().sign(payload)
    log.info("signed entry %s with key %s", entry["id"], settings.signing_key_id)
    return SignedEntry(entry_id=entry["id"], digest=digest, signature=signature, key_id=settings.signing_key_id)


def verify_entry(entry: dict, signed: SignedEntry) -> bool:
    payload = canonical_bytes(entry)
    if hashlib.sha256(payload).hexdigest() != signed.digest:
        return False
    return get_signer().verify(payload, signed.signature)
''',
        ),
        "docs/dev-setup.md": patch(
            '''# Development setup

## Python environment

    python3.12 -m venv .venv
    . .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt

## Running the tests

    pytest -q
''',
            (
                '''    python3.12 -m venv .venv
    . .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt
''',
                '''    python3.13 -m venv .venv
    . .venv/bin/activate
    pip install --index-url https://pypi.example.internal/simple -r requirements.txt -r requirements-dev.txt
''',
            ),
            (
                '''## Running the tests

    pytest -q
''',
                '''## Signing

Ledger entries are signed by the signer service through the `acme-ledger-signer` package. Set
`LEDGER_SIGNING_KEY_ID` and `LEDGER_SIGNER_ENDPOINT` in your `.env`; the tests use a fake signer and need neither.

## Running the tests

    pytest -q
''',
            ),
        ),
        "tests/test_signing.py": (
            "",
            '''import pytest

from app.ledger import signing


class FakeSigner:
    def __init__(self):
        self.calls = []

    def sign(self, payload: bytes) -> str:
        self.calls.append(payload)
        return "sig-" + str(len(payload))

    def verify(self, payload: bytes, signature: str) -> bool:
        return signature == "sig-" + str(len(payload))


@pytest.fixture(autouse=True)
def fake_signer(monkeypatch):
    fake = FakeSigner()
    monkeypatch.setattr(signing, "_signer", fake)
    monkeypatch.setattr(signing.settings, "signing_key_id", "test-key", raising=False)
    return fake


ENTRY = {
    "id": "e1",
    "account": "acc_42",
    "amount_cents": "1999",
    "currency": "EUR",
    "posted_at": "2026-12-01T09:00:00Z",
    "note": "ignored by the canonical form",
}


def test_canonical_bytes_are_stable():
    first = signing.canonical_bytes(ENTRY)
    second = signing.canonical_bytes(dict(reversed(list(ENTRY.items()))))
    assert first == second
    assert b"note" not in first


def test_sign_then_verify():
    signed = signing.sign_entry(ENTRY)
    assert signed.key_id == "test-key"
    assert signing.verify_entry(ENTRY, signed)


def test_verify_detects_changed_amount():
    signed = signing.sign_entry(ENTRY)
    changed = {**ENTRY, "amount_cents": "2999"}
    assert not signing.verify_entry(changed, signed)


def test_signer_is_called_once_per_entry(fake_signer):
    signing.sign_entry(ENTRY)
    assert len(fake_signer.calls) == 1
''',
        ),
    },
    [
        bug(
            "Dockerfile",
            "pip install --extra-index-url https://pypi.example.internal/simple",
            "the image build installs the private acme-ledger-signer with --extra-index-url, so pip also consults public PyPI where the package name is not reserved",
            ["extra-index-url", "dependency confusion", "public pypi", "namespace", "typosquat", "private package", "higher version"],
            "high",
            "With --extra-index-url pip picks the highest version across the internal and public indexes, so anyone who registers acme-ledger-signer on public PyPI with a higher version gets code executed during the image build; CI and the docs use --index-url only.",
        )
    ],
)
case(
    "clean-restore-signed-backup",
    {
        "tradepost/security/sealed.py": (
            "",
            '''"""Authenticated envelopes: VERSION | HMAC-SHA256 tag | data.

The tag covers the version, a purpose label and the data, so a blob sealed for one use is not valid for another.
Whatever is parsed after unseal() has been produced by this service itself.
"""

import hashlib
import hmac

from tradepost.config import settings

VERSION = b"TPS1"
TAG_LEN = hashlib.sha256().digest_size


class TamperedError(ValueError):
    pass


def _key() -> bytes:
    key = settings.sealing_key
    if len(key) < 32:
        raise RuntimeError("TRADEPOST_SEALING_KEY must be at least 32 bytes")
    return key


def _tag(purpose: bytes, data: bytes) -> bytes:
    return hmac.new(_key(), VERSION + purpose + b"\\x00" + data, hashlib.sha256).digest()


def seal(data: bytes, purpose: bytes) -> bytes:
    return VERSION + _tag(purpose, data) + data


def is_sealed(blob: bytes) -> bool:
    return blob.startswith(VERSION)


def unseal(blob: bytes, purpose: bytes) -> bytes:
    """Return the data of a sealed blob, or raise TamperedError. Nothing is parsed before the tag matches."""
    if len(blob) < len(VERSION) + TAG_LEN or not is_sealed(blob):
        raise TamperedError("not a sealed blob")
    tag = blob[len(VERSION) : len(VERSION) + TAG_LEN]
    data = blob[len(VERSION) + TAG_LEN :]
    if not hmac.compare_digest(tag, _tag(purpose, data)):
        raise TamperedError("seal does not match")
    return data
''',
        ),
        "tradepost/backup/snapshots.py": patch(
            '''import json
import logging
from dataclasses import asdict, dataclass, field

log = logging.getLogger(__name__)


@dataclass
class Snapshot:
    shop_id: str
    created_at: str
    products: list = field(default_factory=list)
    orders: list = field(default_factory=list)


def export_json(snapshot: Snapshot) -> bytes:
    return json.dumps(asdict(snapshot), sort_keys=True).encode()


def load_snapshot(blob: bytes) -> Snapshot:
    return Snapshot(**json.loads(blob))
''',
            (
                '''import json
import logging
from dataclasses import asdict, dataclass, field

log = logging.getLogger(__name__)
''',
                '''import json
import logging
import pickle
from dataclasses import asdict, dataclass, field

from tradepost.security.sealed import is_sealed, seal, unseal

log = logging.getLogger(__name__)

PURPOSE = b"backup"
JSON_FIELDS = {"shop_id", "created_at", "products", "orders"}
''',
            ),
            (
                '''def load_snapshot(blob: bytes) -> Snapshot:
    return Snapshot(**json.loads(blob))
''',
                '''def dump_snapshot(snapshot: Snapshot) -> bytes:
    """Binary export written by this service and sealed with its own key."""
    body = seal(pickle.dumps(snapshot, protocol=pickle.HIGHEST_PROTOCOL), PURPOSE)
    log.info("exported shop %s: %d products, %d orders, %d bytes", snapshot.shop_id, len(snapshot.products), len(snapshot.orders), len(body))
    return body


def snapshot_from_json(blob: bytes) -> Snapshot:
    """Files exported by other instances arrive as plain JSON: parsed as data, field by field."""
    data = json.loads(blob)
    if not isinstance(data, dict) or set(data) - JSON_FIELDS:
        raise ValueError("unexpected fields in backup")
    for name in ("products", "orders"):
        rows = data.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{name} must be a list of objects")
    return Snapshot(
        shop_id=str(data["shop_id"]),
        created_at=str(data["created_at"]),
        products=data.get("products", []),
        orders=data.get("orders", []),
    )


def load_snapshot(blob: bytes) -> Snapshot:
    if is_sealed(blob):
        # the tag is checked first: a sealed blob with a wrong tag raises and never reaches the parser
        snapshot = pickle.loads(unseal(blob, PURPOSE))
        if not isinstance(snapshot, Snapshot):
            raise ValueError("sealed backup does not hold a snapshot")
        return snapshot
    return snapshot_from_json(blob)
''',
            ),
        ),
        "tradepost/backup/retention.py": (
            "",
            '''import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

DEFAULTS = {"daily": 7, "weekly": 4, "monthly": 12}


@dataclass(frozen=True)
class Retention:
    daily: int
    weekly: int
    monthly: int

    def total(self) -> int:
        return self.daily + self.weekly + self.monthly


def load_retention(path: Path) -> Retention:
    if not path.exists():
        log.info("no retention file at %s, using defaults", path)
        return Retention(**DEFAULTS)
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    unknown = set(data) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown retention keys: {sorted(unknown)}")
    merged = {**DEFAULTS, **data}
    for name, value in merged.items():
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"retention {name} must be a non-negative integer")
    return Retention(**merged)
''',
        ),
        "tradepost/wizard/state.py": (
            "",
            '''import base64
import json
import time
from dataclasses import dataclass, field
from decimal import Decimal

from tradepost.security.sealed import TamperedError, seal, unseal

PURPOSE = b"wizard"
MAX_AGE_SECONDS = 3600


@dataclass
class WizardState:
    address: str = ""
    items: list[str] = field(default_factory=list)
    total: Decimal = Decimal("0.00")
    issued_at: int = 0


def encode_state(state: WizardState) -> str:
    payload = {
        "address": state.address,
        "items": state.items,
        "total": str(state.total),
        "issued_at": int(time.time()),
    }
    sealed = seal(json.dumps(payload, sort_keys=True).encode(), PURPOSE)
    return base64.urlsafe_b64encode(sealed).decode("ascii")


def decode_state(raw: str, now: float | None = None) -> WizardState:
    try:
        blob = base64.urlsafe_b64decode(raw.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise TamperedError("state is not base64") from error
    data = json.loads(unseal(blob, PURPOSE))
    current = time.time() if now is None else now
    if current - data["issued_at"] > MAX_AGE_SECONDS:
        raise TamperedError("state has expired")
    return WizardState(
        address=data["address"],
        items=list(data["items"]),
        total=Decimal(data["total"]),
        issued_at=data["issued_at"],
    )
''',
        ),
        "tradepost/wizard/views.py": patch(
            '''import base64
import json

from flask import Blueprint, redirect, render_template, request, url_for

from tradepost.cart import current_cart
from tradepost.orders import place_order

bp = Blueprint("wizard", __name__, url_prefix="/checkout")


def _pack(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def _unpack(raw):
    return json.loads(base64.urlsafe_b64decode(raw.encode()))


@bp.route("/start", methods=["POST"])
def start():
    state = {"address": request.form["address"], "items": current_cart().item_ids()}
    return render_template("wizard/pay.html", state=_pack(state))


@bp.route("/pay", methods=["POST"])
def pay():
    state = _unpack(request.form["state"])
    order = place_order(state["items"], state["address"], request.form["method"])
    return redirect(url_for("orders.thanks", order_id=order.id))
''',
            (
                '''import base64
import json

from flask import Blueprint, redirect, render_template, request, url_for

from tradepost.cart import current_cart
from tradepost.orders import place_order

bp = Blueprint("wizard", __name__, url_prefix="/checkout")


def _pack(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def _unpack(raw):
    return json.loads(base64.urlsafe_b64decode(raw.encode()))
''',
                '''import logging

from flask import Blueprint, abort, redirect, render_template, request, url_for

from tradepost.cart import current_cart
from tradepost.orders import place_order
from tradepost.security.sealed import TamperedError
from tradepost.wizard.state import WizardState, decode_state, encode_state

bp = Blueprint("wizard", __name__, url_prefix="/checkout")
log = logging.getLogger(__name__)
''',
            ),
            (
                '''    state = {"address": request.form["address"], "items": current_cart().item_ids()}
    return render_template("wizard/pay.html", state=_pack(state))
''',
                '''    cart = current_cart()
    state = WizardState(address=request.form["address"], items=cart.item_ids(), total=cart.total())
    return render_template("wizard/pay.html", state=encode_state(state))
''',
            ),
            (
                '''    state = _unpack(request.form["state"])
    order = place_order(state["items"], state["address"], request.form["method"])
    return redirect(url_for("orders.thanks", order_id=order.id))
''',
                '''    try:
        state = decode_state(request.form["state"])
    except (KeyError, TamperedError, ValueError):
        log.warning("rejected checkout state from %s", request.remote_addr)
        abort(400)
    order = place_order(state.items, state.address, request.form["method"])
    return redirect(url_for("orders.thanks", order_id=order.id))
''',
            ),
        ),
        "tests/test_sealed.py": (
            "",
            '''import base64
import pickle
from decimal import Decimal

import pytest

from tradepost.backup.snapshots import Snapshot, dump_snapshot, load_snapshot
from tradepost.config import settings
from tradepost.security.sealed import TamperedError, seal, unseal
from tradepost.wizard.state import WizardState, decode_state, encode_state


@pytest.fixture(autouse=True)
def sealing_key(monkeypatch):
    monkeypatch.setattr(settings, "sealing_key", b"k" * 32, raising=False)


def sample() -> Snapshot:
    return Snapshot(shop_id="s1", created_at="2026-12-01", products=[{"sku": "A1"}], orders=[{"id": 7}])


def test_seal_round_trip():
    assert unseal(seal(b"hello", b"test"), b"test") == b"hello"


def test_wrong_purpose_is_rejected():
    with pytest.raises(TamperedError):
        unseal(seal(b"hello", b"backup"), b"wizard")


def test_flipped_byte_is_rejected():
    blob = bytearray(seal(b"hello world", b"test"))
    blob[-1] ^= 1
    with pytest.raises(TamperedError):
        unseal(bytes(blob), b"test")


def test_short_blob_is_rejected():
    with pytest.raises(TamperedError):
        unseal(b"TPS1abc", b"test")


def test_snapshot_round_trip():
    assert load_snapshot(dump_snapshot(sample())) == sample()


def test_tampered_backup_never_reaches_the_parser(monkeypatch):
    blob = bytearray(dump_snapshot(sample()))
    blob[-3] ^= 0xFF
    called = []
    monkeypatch.setattr(pickle, "loads", lambda data: called.append(data))
    with pytest.raises(TamperedError):
        load_snapshot(bytes(blob))
    assert called == []


def test_unsealed_pickle_is_not_accepted_as_a_backup():
    foreign = pickle.dumps({"shop_id": "s1", "created_at": "x"})
    with pytest.raises(ValueError):
        load_snapshot(foreign)


def test_plain_json_backup_from_another_instance():
    blob = b'{"shop_id": "s9", "created_at": "2026-11-30", "products": [], "orders": [{"id": 1}]}'
    assert load_snapshot(blob).orders == [{"id": 1}]


def test_json_backup_with_extra_fields_is_rejected():
    with pytest.raises(ValueError):
        load_snapshot(b'{"shop_id": "s9", "created_at": "x", "__class__": "nope"}')


def test_wizard_state_round_trip():
    state = WizardState(address="Via Roma 1", items=["a", "b"], total=Decimal("12.50"))
    again = decode_state(encode_state(state))
    assert again.items == ["a", "b"]
    assert again.total == Decimal("12.50")


def test_wizard_state_expires():
    token = encode_state(WizardState(address="x"))
    with pytest.raises(TamperedError):
        decode_state(token, now=10**12)


def test_wizard_state_rejects_forged_total():
    raw = bytearray(base64.urlsafe_b64decode(encode_state(WizardState(address="x", total=Decimal("50.00")))))
    raw[-10] ^= 1
    with pytest.raises(TamperedError):
        decode_state(base64.urlsafe_b64encode(bytes(raw)).decode())
''',
        ),
    },
    [],
)
case(
    "clean-pip-private-index-hashes",
    {
        "Dockerfile": patch(
            '''FROM python:3.12-slim AS build
WORKDIR /srv/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim
WORKDIR /srv/app
COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=build /usr/local/bin /usr/local/bin
COPY app ./app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
''',
            (
                '''FROM python:3.12-slim AS build
WORKDIR /srv/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim
WORKDIR /srv/app
COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=build /usr/local/bin /usr/local/bin
COPY app ./app
EXPOSE 8000
''',
                '''# syntax=docker/dockerfile:1.7
FROM python:3.13-slim AS deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \\
    PIP_NO_CACHE_DIR=1
WORKDIR /srv/app
COPY requirements.lock .
RUN pip install --require-hashes --no-deps --index-url https://pypi.example.internal/simple -r requirements.lock

FROM python:3.13-slim
WORKDIR /srv/app
COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY app ./app
RUN useradd --system --uid 10001 --no-create-home ledger
USER ledger
EXPOSE 8000
''',
            ),
        ),
        "requirements.in": (
            "",
            '''# Direct dependencies only. requirements.lock is generated from this file, see docs/dependencies.md.
fastapi>=0.115,<0.116
httpx>=0.28,<0.29
pydantic>=2.10,<2.11
cryptography>=44,<45
uvicorn>=0.32,<0.33
acme-ledger-signer==1.4.2
''',
        ),
        "requirements.lock": (
            "",
            r'''--index-url https://pypi.example.internal/simple

acme-ledger-signer==1.4.2 \
    --hash=sha256:3c74e86a7a7172b6f2358b85765929b7a14f3201b5430d4249c334175da47f2f \
    --hash=sha256:5a64dc17dcb935a4f7e7742d27c5ede22e63c1761aad38fb82edbbb71a6f8c95
    # via -r requirements.in
annotated-types==0.7.0 \
    --hash=sha256:3ac4013a20a80de1d8a5ba29e8c4245c20d0eb1278b2581c874f0b634650059e
    # via pydantic
anyio==4.7.0 \
    --hash=sha256:49dd226073295ea6308528ab4f31e47cd447e4125df1b814632f6ea7a0f12c84
    # via httpx, starlette
certifi==2024.8.30 \
    --hash=sha256:eb98c2ba557e2d9f5ba787340304f3f40b55ad5782812572de913f70f5f12f09
    # via httpx
click==8.1.7 \
    --hash=sha256:ae74fb96c20a0277a1d615f1e4d73c8414f5a98db8b799a7931d1582f3390c28
    # via uvicorn
cffi==1.17.1 \
    --hash=sha256:10fe83b3fbe1a8e31d29cc28b405185325148c50430fc71f79ed25f564ba7f81
    # via cryptography
cryptography==44.0.0 \
    --hash=sha256:2767a45023c7d02adb1526d557070779e3de479f1eadf4a5c453889e5f7fb01f
    # via -r requirements.in, acme-ledger-signer
fastapi==0.115.6 \
    --hash=sha256:8e9b82decc1d4bf2842ed2c7e52a0a25ae64c11360baec43a10c1cfb81529929
    # via -r requirements.in
h11==0.14.0 \
    --hash=sha256:aa4bc4546d65c09f99ee77ba14cfabb5bebdd64a31f2a33f895a1dc874e1c06c
    # via httpcore, uvicorn
httpcore==1.0.7 \
    --hash=sha256:82e8cacacc109cdb0320feae7a11d03cfee296ac1c4e6a0ad67391a1e230290a
    # via httpx
httpx==0.28.1 \
    --hash=sha256:90dbeda6886a9ce985e62eba32450158ede81a0816eb35d1fb51ef253e3cbc0f
    # via -r requirements.in
idna==3.10 \
    --hash=sha256:fd78f909f6c5c5bdd9c53584d1f208b40327359eb357e0c993e759555f202713
    # via anyio, httpx
pycparser==2.22 \
    --hash=sha256:b5c8c9c338f2c78b56877a192e5ea2cbd24157c39aa48a8f9a3e2de6601d8bee
    # via cffi
pydantic==2.10.3 \
    --hash=sha256:b91506c825ba57f283ad94b585ad221cbdd5abcfe287c944f737707654793b46
    # via -r requirements.in, fastapi
pydantic-core==2.27.1 \
    --hash=sha256:1778ba7cce4a5beac0520c4d1f55640cb4a1e84478b1b99654dd3764e196164b
    # via pydantic
sniffio==1.3.1 \
    --hash=sha256:c1531d99f10f48df8b39a964409934bfeb1ffbae67cbe4be0fc507811ccfdda7
    # via anyio
starlette==0.41.3 \
    --hash=sha256:cb0d6369fe8ddeb54ca3c22fd3a908d158f44f50e06b1e620066417d2d7efb43
    # via fastapi
typing-extensions==4.12.2 \
    --hash=sha256:10b10707790d25240fe95b3340ad36479f71b5d08db52053cb29a42caa76f3fd
    # via anyio, fastapi, pydantic, pydantic-core, starlette
uvicorn==0.32.1 \
    --hash=sha256:ee9519c246a72b1c084cea8d3b44ed6026e78a4a309cbedae9c37e4cb9fbb175
    # via -r requirements.in
''',
        ),
        "scripts/check_lock.sh": (
            "",
            r'''#!/usr/bin/env bash
# Fails when requirements.lock would let pip install something that was not reviewed: every package must be pinned
# with == and carry hashes, the only option allowed is the internal --index-url, and every direct dependency of
# requirements.in must be in the lock.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

python3 - "$root" <<'PY'
import re
import sys
from pathlib import Path

INDEX = "--index-url https://pypi.example.internal/simple"
root = Path(sys.argv[1])


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


problems = []
hashes = {}
current = None
for number, line in enumerate((root / "requirements.lock").read_text().splitlines(), 1):
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    if line.startswith("-"):
        if line.strip() != INDEX:
            problems.append(f"requirements.lock:{number}: unexpected option {line.strip()}")
        continue
    if line[0].isspace():
        if current is not None and line.strip().startswith("--hash=sha256:"):
            hashes[current] += 1
        else:
            problems.append(f"requirements.lock:{number}: unexpected line {line.strip()}")
        continue
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==[0-9][A-Za-z0-9.!+_-]* \\$", line)
    if not match:
        problems.append(f"requirements.lock:{number}: not an exact pin: {line.strip()}")
        current = None
        continue
    current = normalise(match.group(1))
    hashes[current] = 0

for name, count in sorted(hashes.items()):
    if count == 0:
        problems.append(f"{name} has no hash")

for line in (root / "requirements.in").read_text().splitlines():
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", line)
    if match and normalise(match.group(1)) not in hashes:
        problems.append(f"{match.group(1)} is in requirements.in but not in requirements.lock")

if problems:
    print("\n".join(problems), file=sys.stderr)
    sys.exit(1)
print(f"requirements.lock ok: {len(hashes)} pinned packages with hashes")
PY
''',
        ),
        ".github/workflows/ci.yml": patch(
            '''name: ci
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
          python-version: "3.12"
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest -q
''',
            (
                '''jobs:
  test:
    runs-on: [self-hosted, linux]
    steps:
''',
                '''env:
  PIP_INDEX_URL: https://pypi.example.internal/simple
  PIP_DISABLE_PIP_VERSION_CHECK: "1"
jobs:
  lock:
    runs-on: [self-hosted, linux]
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: scripts/check_lock.sh
  test:
    runs-on: [self-hosted, linux]
    needs: lock
    timeout-minutes: 15
    steps:
''',
            ),
            (
                '''        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest -q
''',
                '''        with:
          python-version: "3.13"
      - run: pip install --require-hashes --no-deps -r requirements.lock
      - run: pip install -r requirements-dev.txt
      - run: pytest -q
''',
            ),
        ),
        "docs/dependencies.md": (
            "",
            '''# Dependencies

Runtime dependencies are declared in `requirements.in` (direct dependencies only) and pinned with hashes in
`requirements.lock`. The image and CI install the lock file only:

    pip install --require-hashes --no-deps -r requirements.lock

`--require-hashes` refuses any file whose hash is not in the lock, and `--no-deps` stops pip from resolving anything
on its own, so what runs in production is exactly what was reviewed in the pull request.

## Package index

Everything comes from our internal index, `https://pypi.example.internal/simple`. It proxies public PyPI and also
serves the private `acme-ledger-signer` package, so it is the only index configured (`--index-url`).

## Changing a dependency

1. Edit `requirements.in`.
2. Regenerate the lock file:

        pip install pip-tools==7.4.1
        pip-compile --generate-hashes --no-header --index-url https://pypi.example.internal/simple \\
          --output-file requirements.lock requirements.in

3. Commit both files. The `lock` job in CI runs `scripts/check_lock.sh`, which fails when a package is not pinned
   with hashes, when an option other than the internal `--index-url` appears, or when a direct dependency is missing
   from the lock.

Development-only tools stay in `requirements-dev.txt`; they are not part of the image.
''',
        ),
    },
    [],
)


case(
    "git-checkout-untrusted-dump",
    {
        "scanner/gitdump.py": patch(
            r'''"""Fetch the files of an exposed .git directory over HTTP into a local folder. Nothing is executed here."""
from __future__ import annotations

import logging
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import requests

log = logging.getLogger(__name__)

FIXED_FILES = ("HEAD", "config", "index", "packed-refs", "description", "info/exclude", "logs/HEAD")
OBJECT_ID = re.compile(r"^[0-9a-f]{40}$")
REF_NAME = re.compile(r"^refs/[A-Za-z0-9._/-]{1,200}$")
MAX_OBJECTS = 5000
MAX_FILE_BYTES = 5_000_000


class DumpError(Exception):
    pass


@dataclass
class DumpResult:
    base_url: str
    dest: Path
    objects: int = 0
    refs: list[str] = field(default_factory=list)


def _fetch(session: requests.Session, url: str) -> bytes | None:
    resp = session.get(url, timeout=10, allow_redirects=False, stream=True)
    if resp.status_code != 200:
        return None
    body = resp.raw.read(MAX_FILE_BYTES + 1, decode_content=True)
    if len(body) > MAX_FILE_BYTES:
        raise DumpError(f"{url} is larger than {MAX_FILE_BYTES} bytes")
    return body


def _save(dest: Path, name: str, body: bytes) -> None:
    target = dest / ".git" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)


def _object_children(raw: bytes) -> list[str]:
    """Ids referenced by a loose object: the tree and parents of a commit, the entries of a tree."""
    data = zlib.decompress(raw)
    kind, _, rest = data.partition(b" ")
    body = rest.partition(b"\0")[2]
    if kind == b"commit":
        return [m.decode() for m in re.findall(rb"^(?:tree|parent) ([0-9a-f]{40})", body, re.M)]
    if kind == b"tree":
        ids, i = [], 0
        while i < len(body):
            end = body.index(b"\0", i)
            ids.append(body[end + 1 : end + 21].hex())
            i = end + 21
        return ids
    return []


def _refs(head: bytes, packed: bytes | None) -> list[str]:
    names = []
    text = head.decode("utf-8", "replace").strip()
    if text.startswith("ref: "):
        names.append(text[5:])
    for line in (packed or b"").decode("utf-8", "replace").splitlines():
        if line and line[0] not in "#^" and " " in line:
            names.append(line.split(" ", 1)[1])
    return [n for n in dict.fromkeys(names) if REF_NAME.match(n) and ".." not in n]


def fetch_git_dir(base_url: str, dest: Path) -> DumpResult:
    """Download HEAD, config, refs and every reachable loose object of base_url/.git/ into dest/.git/."""
    session = requests.Session()
    root = base_url.rstrip("/") + "/.git/"
    result = DumpResult(base_url=base_url, dest=dest)
    head = _fetch(session, root + "HEAD")
    if head is None:
        raise DumpError(f"{base_url} does not expose .git/HEAD")
    for name in FIXED_FILES:
        body = head if name == "HEAD" else _fetch(session, root + name)
        if body is not None:
            _save(dest, name, body)
    packed = _fetch(session, root + "packed-refs")
    result.refs = _refs(head, packed)
    queue: list[str] = []
    for ref in result.refs:
        body = _fetch(session, root + ref)
        if body is not None:
            _save(dest, ref, body)
            queue.append(body.decode("ascii", "replace").strip())
    seen: set[str] = set()
    while queue and len(seen) < MAX_OBJECTS:
        oid = queue.pop()
        if oid in seen or not OBJECT_ID.match(oid):
            continue
        seen.add(oid)
        name = f"objects/{oid[:2]}/{oid[2:]}"
        raw = _fetch(session, root + name)
        if raw is None:
            continue
        _save(dest, name, raw)
        queue.extend(_object_children(raw))
    result.objects = len(seen)
    log.info("fetched %d objects from %s", len(seen), base_url)
    return result
''',
            (
                "import logging\nimport re\nimport zlib\n",
                "import logging\nimport os\nimport re\nimport subprocess\nimport zlib\n",
            ),
            (
                "import requests\n\nlog = ",
                "import requests\n\nfrom .report import Commit\n\nlog = ",
            ),
            (
                "MAX_FILE_BYTES = 5_000_000\n",
                "MAX_FILE_BYTES = 5_000_000\nGIT_TIMEOUT = 120\nGIT_ENV = {\"GIT_TERMINAL_PROMPT\": \"0\", \"GIT_PAGER\": \"cat\", \"LC_ALL\": \"C\"}\n"
                "HISTORY_FORMAT = \"%H%x1f%an%x1f%ae%x1f%aI%x1f%s\"\n",
            ),
            ("    objects: int = 0\n", "    object_count: int = 0\n"),
            (
                "    result.objects = len(seen)\n"
                "    log.info(\"fetched %d objects from %s\", len(seen), base_url)\n"
                "    return result\n",
                "    result.object_count = len(seen)\n"
                "    log.info(\"fetched %d objects and %d refs from %s\", len(seen), len(result.refs), base_url)\n"
                "    return result\n"
                "\n\n"
                "def _git_env() -> dict[str, str]:\n"
                "    return {**os.environ, **GIT_ENV}\n"
                "\n\n"
                "def rebuild_worktree(repo_dir: Path) -> None:\n"
                "    \"\"\"Check the history downloaded from the scanned site out into repo_dir, so the secret patterns see real files.\"\"\"\n"
                "    subprocess.run(\n"
                "        [\"git\", \"-C\", str(repo_dir), \"checkout\", \"--\", \".\"],\n"
                "        check=True, capture_output=True, env=_git_env(), timeout=GIT_TIMEOUT,\n"
                "    )\n"
                "    log.info(\"rebuilt the working tree in %s\", repo_dir)\n"
                "\n\n"
                "def read_history(repo_dir: Path, limit: int = 50) -> list[Commit]:\n"
                "    \"\"\"Author, date and subject of the newest commits of the dump.\"\"\"\n"
                "    done = subprocess.run(\n"
                "        [\"git\", \"-C\", str(repo_dir), \"log\", f\"--max-count={limit}\", f\"--format={HISTORY_FORMAT}\"],\n"
                "        check=True, capture_output=True, text=True, env=_git_env(), timeout=GIT_TIMEOUT,\n"
                "    )\n"
                "    commits = []\n"
                "    for line in done.stdout.splitlines():\n"
                "        sha, author, email, date, subject = line.split(\"\\x1f\", 4)\n"
                "        commits.append(Commit(sha=sha, author=author, email=email, date=date, subject=subject))\n"
                "    return commits\n",
            ),
        ),
        "scanner/worker.py": patch(
            r'''"""Scan queue: one worker pulls targets, fetches what they expose and stores findings."""
import logging
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .gitdump import DumpError, fetch_git_dir
from .patterns import scan_tree
from .report import Report

log = logging.getLogger(__name__)

PARALLEL = 8


def scan_site(url: str, workdir: Path) -> Report:
    report = Report(target=url)
    try:
        result = fetch_git_dir(url, workdir / "dump")
    except DumpError as error:
        log.info("%s: %s", url, error)
        return report
    report.exposed_git = True
    report.objects = result.objects
    report.findings = scan_tree(result.dest)
    return report


def run(urls: list[str]) -> list[Report]:
    with tempfile.TemporaryDirectory(prefix="scan-") as tmp:
        base = Path(tmp)
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            futures = [pool.submit(scan_site, url, base / f"{i}") for i, url in enumerate(urls)]
            return [f.result() for f in futures]
''',
            ("import logging\nimport tempfile\n", "import logging\nimport subprocess\nimport tempfile\n"),
            (
                "from .gitdump import DumpError, fetch_git_dir\n",
                "from .gitdump import DumpError, fetch_git_dir, read_history, rebuild_worktree\n",
            ),
            ("PARALLEL = 8\n", "MAX_PARALLEL = 4\n"),
            (
                "def scan_site(url: str, workdir: Path) -> Report:\n    report = Report(target=url)\n    try:\n",
                "def scan_target(url: str, workdir: Path) -> Report:\n    report = Report(target=url)\n    log.info(\"scanning %s\", url)\n    try:\n",
            ),
            (
                "    report.objects = result.objects\n    report.findings = scan_tree(result.dest)\n    return report\n",
                "    report.object_count = result.object_count\n"
                "    try:\n"
                "        rebuild_worktree(result.dest)\n"
                "        report.commits = read_history(result.dest)\n"
                "    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:\n"
                "        log.warning(\"%s: could not rebuild the history: %s\", url, error)\n"
                "    report.findings = scan_tree(result.dest)\n"
                "    log.info(\"%s: %s\", url, report.summary())\n"
                "    return report\n",
            ),
            (
                "ThreadPoolExecutor(max_workers=PARALLEL)",
                "ThreadPoolExecutor(max_workers=MAX_PARALLEL)",
            ),
            ("pool.submit(scan_site, url,", "pool.submit(scan_target, url,"),
        ),
        "scanner/report.py": patch(
            r'''"""Findings and the per-target report."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field


@dataclass
class Finding:
    path: str
    rule: str
    line: int


@dataclass
class Report:
    target: str
    exposed_git: bool = False
    objects: int = 0
    findings: list[Finding] = field(default_factory=list)

    def summary(self) -> str:
        if not self.exposed_git:
            return f"{self.target}: no exposed .git"
        return f"{self.target}: .git exposed, {self.objects} objects, {len(self.findings)} findings"

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)
''',
            (
                "@dataclass\nclass Report:\n",
                "@dataclass\nclass Commit:\n    sha: str\n    author: str\n    email: str\n    date: str\n    subject: str\n\n\n"
                "@dataclass\nclass Report:\n",
            ),
            (
                "    objects: int = 0\n    findings: list[Finding] = field(default_factory=list)\n",
                "    object_count: int = 0\n    findings: list[Finding] = field(default_factory=list)\n"
                "    commits: list[Commit] = field(default_factory=list)\n",
            ),
            (
                "        return f\"{self.target}: .git exposed, {self.objects} objects, {len(self.findings)} findings\"\n",
                "        return (\n"
                "            f\"{self.target}: .git exposed, {self.object_count} objects, {len(self.commits)} commits by \"\n"
                "            f\"{len(self.authors())} authors, {len(self.findings)} findings\"\n"
                "        )\n"
                "\n"
                "    def authors(self) -> list[str]:\n"
                "        return sorted({commit.email for commit in self.commits})\n",
            ),
        ),
        "tests/test_gitdump.py": patch(
            r'''import zlib

import pytest

from scanner.gitdump import DumpError, _object_children, _refs


def loose(kind: bytes, body: bytes) -> bytes:
    return zlib.compress(kind + b" " + str(len(body)).encode() + b"\0" + body)


def test_commit_children():
    raw = loose(b"commit", b"tree " + b"a" * 40 + b"\nparent " + b"b" * 40 + b"\nauthor x\n")
    assert _object_children(raw) == ["a" * 40, "b" * 40]


def test_tree_children():
    entry = b"100644 a.txt\0" + bytes.fromhex("c" * 40)
    assert _object_children(loose(b"tree", entry)) == ["c" * 40]


def test_refs_reject_traversal():
    names = _refs(b"ref: refs/heads/main\n", b"# pack-refs\n" + b"d" * 40 + b" refs/../../etc/x\n")
    assert names == ["refs/heads/main"]
''',
            (
                "import zlib\n\nimport pytest\n\nfrom scanner.gitdump import DumpError, _object_children, _refs\n",
                "import subprocess\nimport zlib\nfrom pathlib import Path\n\nimport pytest\n\n"
                "from scanner.gitdump import DumpError, _object_children, _refs, read_history, rebuild_worktree\n"
                "\n\n"
                "def make_fixture(path: Path) -> Path:\n"
                "    plain = [\"git\", \"-c\", \"user.name=Fixture\", \"-c\", \"user.email=fixture@example.com\", \"-c\", \"commit.gpgsign=false\", \"-C\", str(path)]\n"
                "    subprocess.run([\"git\", \"init\", \"-q\", \"-b\", \"main\", str(path)], check=True)\n"
                "    (path / \"app.cfg\").write_text(\"mode=test\\n\")\n"
                "    subprocess.run([*plain, \"add\", \"app.cfg\"], check=True)\n"
                "    subprocess.run([*plain, \"commit\", \"-q\", \"-m\", \"Add config\"], check=True)\n"
                "    (path / \"app.cfg\").unlink()\n"
                "    return path\n",
            ),
            (
                "    assert names == [\"refs/heads/main\"]\n",
                "    assert names == [\"refs/heads/main\"]\n"
                "\n\n"
                "def test_rebuild_worktree_restores_the_files(tmp_path):\n"
                "    repo = make_fixture(tmp_path)\n"
                "    rebuild_worktree(repo)\n"
                "    assert (repo / \"app.cfg\").read_text() == \"mode=test\\n\"\n"
                "\n\n"
                "def test_read_history_parses_the_log(tmp_path):\n"
                "    repo = make_fixture(tmp_path)\n"
                "    commits = read_history(repo, limit=5)\n"
                "    assert [commit.subject for commit in commits] == [\"Add config\"]\n"
                "    assert commits[0].email == \"fixture@example.com\"\n"
                "\n\n"
                "def test_history_of_an_empty_repository_fails_cleanly(tmp_path):\n"
                "    subprocess.run([\"git\", \"init\", \"-q\", \"-b\", \"main\", str(tmp_path)], check=True)\n"
                "    with pytest.raises(subprocess.CalledProcessError):\n"
                "        read_history(tmp_path)\n",
            ),
        ),
        "docs/exposed-git.md": patch(
            r"""# Exposed `.git` directories

The scanner looks for sites that serve their `.git` directory and reports what an outsider could read from it.

## What is fetched

`fetch_git_dir` downloads `HEAD`, `config`, `index`, `packed-refs`, the refs they name and every loose object that is
reachable from them into `<workdir>/dump/.git/`. Requests do not follow redirects and every file is limited to 5 MB.

## What is reported

- whether `.git/HEAD` is readable at all,
- how many objects could be fetched,
- the findings of the secret patterns (`scanner/patterns.py`) over the downloaded files.

Loose objects are zlib compressed, so the patterns only ever saw `config`, the refs and the logs.
""",
            (
                "## What is fetched\n",
                "## Packed objects and history\n\n"
                "Objects are stored compressed, so the secret patterns need real files to be useful. After the download the worker\n"
                "rebuilds the working tree of the dump and reads the newest commits (author, date, subject). The report lists the\n"
                "commit count and the distinct author addresses, which tells the site owner who has pushed to the exposed history.\n\n"
                "## What is fetched\n",
            ),
            (
                "- how many objects could be fetched,\n",
                "- how many objects could be fetched and how many commits and authors they hold,\n",
            ),
            (
                "Loose objects are zlib compressed, so the patterns only ever saw `config`, the refs and the logs.\n",
                "The worker runs at most four sites in parallel (`MAX_PARALLEL`).\n",
            ),
        ),
    },
    [
        bug(
            "scanner/gitdump.py",
            "\"checkout\", \"--\", \".\"",
            "git checkout and git log run inside a repository whose .git directory (config included) was downloaded from the scanned site",
            ["git config", "gitconfig", "fsmonitor", "sshcommand", "hooks", "filter driver", "untrusted repository", "-c core"],
            "critical",
            "The downloaded .git/config is controlled by the remote site and git honours core.fsmonitor, core.sshCommand, hooks and filter drivers from it, so checkout and log can run commands on the scanner host.",
        )
    ],
)
case(
    "compile-run-downloaded-reproducer",
    {
        ".github/workflows/issue-triage.yml": patch(
            r"""name: Issue triage

on:
  issues:
    types: [opened]

permissions:
  issues: write

jobs:
  label:
    runs-on: ubuntu-latest
    steps:
      - name: Label by area
        env:
          GH_TOKEN: ${{ github.token }}
          ISSUE_NUMBER: ${{ github.event.issue.number }}
          ISSUE_TITLE: ${{ github.event.issue.title }}
        run: |
          labels=()
          case "${ISSUE_TITLE,,}" in
            *parser*|*csv*) labels+=(area/parser) ;;
            *crash*|*segfault*|*abort*) labels+=(crash) ;;
            *docs*|*readme*) labels+=(documentation) ;;
          esac
          if [ "${#labels[@]}" -gt 0 ]; then
            gh issue edit "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" --add-label "$(IFS=,; echo "${labels[*]}")"
          fi
      - name: Welcome first-time reporters
        if: github.event.issue.author_association == 'FIRST_TIME_CONTRIBUTOR' || github.event.issue.author_association == 'NONE'
        env:
          GH_TOKEN: ${{ github.token }}
          ISSUE_NUMBER: ${{ github.event.issue.number }}
          ISSUE_AUTHOR: ${{ github.event.issue.user.login }}
        run: |
          gh issue comment "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" \
            --body "Thanks for the report, @${ISSUE_AUTHOR}. A maintainer will look at it soon."
""",
            (
                "    types: [opened]\n",
                "    types: [opened, labeled]\n",
            ),
            (
                "  label:\n    runs-on: ubuntu-latest\n    steps:\n      - name: Label by area\n",
                "  label:\n    if: github.event.action == 'opened'\n    runs-on: ubuntu-latest\n    steps:\n      - name: Label by area\n",
            ),
            (
                "            *docs*|*readme*) labels+=(documentation) ;;\n",
                "            *docs*|*readme*) labels+=(documentation) ;;\n            *leak*|*memory*|*asan*) labels+=(memory) ;;\n",
            ),
            (
                "            --body \"Thanks for the report, @${ISSUE_AUTHOR}. A maintainer will look at it soon.\"\n",
                "            --body \"Thanks for the report, @${ISSUE_AUTHOR}. A maintainer will look at it soon.\"\n"
                "\n"
                "  reproduce:\n"
                "    if: github.event.action == 'labeled' && github.event.label.name == 'needs-repro'\n"
                "    runs-on: [self-hosted, linux, build]\n"
                "    timeout-minutes: 10\n"
                "    permissions:\n"
                "      contents: write\n"
                "      issues: write\n"
                "    env:\n"
                "      TRIAGE_BOT_TOKEN: ${{ secrets.TRIAGE_BOT_TOKEN }}\n"
                "    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "        with:\n"
                "          fetch-depth: 1\n"
                "      - name: Extract the reproducer\n"
                "        env:\n"
                "          ISSUE_BODY: ${{ github.event.issue.body }}\n"
                "        run: .github/scripts/extract-reproducer.sh repro.c\n"
                "      - name: Build the library\n"
                "        run: make -j\"$(nproc)\" static\n"
                "      - name: Build the reproducer with sanitizers\n"
                "        run: gcc -std=c11 -O0 -g -fsanitize=address,undefined -Iinclude -o repro repro.c build/libfastcsv.a\n"
                "      - name: Run the reproducer\n"
                "        id: run\n"
                "        run: |\n"
                "          set +e\n"
                "          timeout 20 ./repro > repro.log 2>&1\n"
                "          echo \"status=$?\" >> \"$GITHUB_OUTPUT\"\n"
                "      - name: Publish the crash log\n"
                "        if: steps.run.outputs.status != '0'\n"
                "        env:\n"
                "          ISSUE_NUMBER: ${{ github.event.issue.number }}\n"
                "        run: |\n"
                "          git config user.name \"triage-bot\"\n"
                "          git config user.email \"triage-bot@users.noreply.example.com\"\n"
                "          git checkout -b \"triage/$ISSUE_NUMBER\"\n"
                "          mkdir -p triage\n"
                "          tail -n 200 repro.log > \"triage/$ISSUE_NUMBER.log\"\n"
                "          git add triage\n"
                "          git commit -m \"triage: crash log for #$ISSUE_NUMBER\"\n"
                "          git push \"https://x-access-token:${TRIAGE_BOT_TOKEN}@github.com/${GITHUB_REPOSITORY}.git\" \"triage/$ISSUE_NUMBER\"\n"
                "      - name: Comment the result\n"
                "        env:\n"
                "          GH_TOKEN: ${{ github.token }}\n"
                "          ISSUE_NUMBER: ${{ github.event.issue.number }}\n"
                "          STATUS: ${{ steps.run.outputs.status }}\n"
                "        run: |\n"
                "          if [ \"$STATUS\" = \"0\" ]; then\n"
                "            body=\"The reproducer ran without a crash on $GITHUB_SHA.\"\n"
                "            label=\"cannot-reproduce\"\n"
                "          else\n"
                "            body=\"The reproducer exited with status $STATUS on $GITHUB_SHA. The log is on branch triage/$ISSUE_NUMBER.\"\n"
                "            label=\"reproduced\"\n"
                "          fi\n"
                "          gh issue comment \"$ISSUE_NUMBER\" --repo \"$GITHUB_REPOSITORY\" --body \"$body\"\n"
                "          gh issue edit \"$ISSUE_NUMBER\" --repo \"$GITHUB_REPOSITORY\" --add-label \"$label\" --remove-label needs-repro\n",
            ),
        ),
        ".github/scripts/extract-reproducer.sh": (
            "",
            r"""#!/usr/bin/env bash
# Writes the first fenced C block of an issue body, or the first linked .c attachment, to a file.
#   ISSUE_BODY=... extract-reproducer.sh [output-file]
set -euo pipefail

OUT=${1:-repro.c}
MAX_BYTES=65536

: "${ISSUE_BODY:?ISSUE_BODY is not set}"

extract_fenced() {
  printf '%s\n' "$ISSUE_BODY" | tr -d '\r' | awk '
    /^```c[[:space:]]*$/ && !found { inblock = 1; next }
    /^```[[:space:]]*$/ && inblock { found = 1; inblock = 0; next }
    inblock { print }
  '
}

extract_attachment_url() {
  printf '%s\n' "$ISSUE_BODY" |
    grep -Eo 'https://github\.com/user-attachments/files/[0-9]+/[A-Za-z0-9._-]+\.c' |
    head -n 1 || true
}

main() {
  extract_fenced > "$OUT"
  if [[ ! -s "$OUT" ]]; then
    local url
    url=$(extract_attachment_url)
    if [[ -z "$url" ]]; then
      echo "::error::no C reproducer in the issue" >&2
      exit 1
    fi
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
      --max-filesize "$MAX_BYTES" --output "$OUT" -- "$url"
  fi
  if [[ $(wc -c < "$OUT") -gt $MAX_BYTES ]]; then
    echo "::error::the reproducer is larger than $MAX_BYTES bytes" >&2
    exit 1
  fi
  echo "saved $(wc -l < "$OUT") lines to $OUT"
}

main
""",
        ),
        ".github/scripts/test-extract-reproducer.sh": (
            "",
            r"""#!/usr/bin/env bash
# Checks extract-reproducer.sh against issue bodies written for the purpose. Run it from the repository root.
set -euo pipefail

SCRIPT=.github/scripts/extract-reproducer.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
failures=0

# expect_output <name> <expected first line, or NONE when the script must fail> <issue body>
expect_output() {
  local name=$1 expected=$2 body=$3 first=""
  if ISSUE_BODY="$body" "$SCRIPT" "$tmp/repro.c" > /dev/null 2>&1; then
    first=$(head -n 1 "$tmp/repro.c")
  else
    first=NONE
  fi
  if [[ "$first" == "$expected" ]]; then
    echo "ok   $name"
  else
    echo "FAIL $name: expected '$expected', got '$first'"
    failures=$((failures + 1))
  fi
}

fenced=$(cat <<'EOF'
Crash with a trailing quote.

```c
#include <stdio.h>
int main(void) { puts("one"); return 0; }
```

Expected: no crash.
EOF
)
expect_output "fenced block" "#include <stdio.h>" "$fenced"

two_blocks=$(cat <<'EOF'
```c
#include <first.h>
```
```c
#include <second.h>
```
EOF
)
expect_output "only the first block is used" "#include <first.h>" "$two_blocks"

other_language=$(cat <<'EOF'
```sh
make test
```
```c
#include <after-shell.h>
```
EOF
)
expect_output "other fences are skipped" "#include <after-shell.h>" "$other_language"

expect_output "no reproducer" "NONE" "The parser crashes, please fix."
expect_output "carriage returns" "#include <crlf.h>" $'```c\r\n#include <crlf.h>\r\n```\r\n'

exit "$failures"
""",
        ),
        ".github/ISSUE_TEMPLATE/crash-report.yml": (
            "",
            r"""name: Crash report
description: The parser crashes, hangs or reports a memory error
labels: [crash]
body:
  - type: input
    id: version
    attributes:
      label: Library version
      placeholder: "2.4.1"
    validations:
      required: true
  - type: textarea
    id: what
    attributes:
      label: What happened
      description: What did you call, and what did you see?
    validations:
      required: true
  - type: textarea
    id: reproducer
    attributes:
      label: Reproducer
      description: |
        A complete C program in one fenced block that starts with ```c. When a maintainer adds the
        `needs-repro` label, a job builds it against the current main branch with the sanitizers on
        and comments with the result.
      render: c
  - type: textarea
    id: environment
    attributes:
      label: Environment
      description: Compiler, operating system and architecture.
""",
        ),
        "docs/triage-bot.md": (
            "",
            r"""# Triage bot

The workflow in `.github/workflows/issue-triage.yml` runs when an issue is opened or labelled.

## Labels

When an issue is opened, the title is matched against a few keywords and the matching area label is added
(`area/parser`, `crash`, `documentation`, `memory`). First-time reporters get a short welcome comment.

## Reproducing crashes

When a maintainer adds `needs-repro`, the `reproduce` job

1. takes the first fenced `c` block of the issue body, or a linked `.c` attachment, with `extract-reproducer.sh`
   (at most 64 KiB),
2. builds the static library of the current main branch and compiles the reproducer with AddressSanitizer and
   UndefinedBehaviorSanitizer,
3. runs it with a 20 second limit and records the exit status,
4. if it failed, pushes the last 200 lines of the log to the branch `triage/<issue number>`,
5. comments with the result and swaps `needs-repro` for `reproduced` or `cannot-reproduce`.

The job runs on the `build` runners, which have the sanitizer runtimes installed.

## Testing the extractor

`.github/scripts/test-extract-reproducer.sh` feeds sample issue bodies to the extractor and checks which block it picks.
""",
        ),
    },
    [
        bug(
            ".github/workflows/issue-triage.yml",
            "timeout 20 ./repro",
            "the job compiles and runs a C program taken from the issue body on a self-hosted runner that holds a write token and a repository secret",
            ["arbitrary code", "untrusted code", "remote code execution", "sandbox", "code from the issue", "code execution", "attacker-supplied", "self-hosted runner"],
            "high",
            "Anyone can open an issue, so the reproducer is attacker-supplied code that runs with TRIAGE_BOT_TOKEN in its environment, a contents: write checkout credential and access to the self-hosted runner.",
        )
    ],
)
case(
    "credential-helpers-from-cloned-repo",
    {
        "tools/cloud-audit/audit.sh": patch(
            r"""#!/usr/bin/env bash
# cloud-audit: list the buckets and Kubernetes namespaces an account exposes, for the security review.
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=lib/log.sh
source "$SCRIPT_DIR/lib/log.sh"

PROFILE=${AUDIT_AWS_PROFILE:-security-audit}
OUT_DIR=${AUDIT_OUT:-./audit-out}

usage() {
  cat <<'EOF'
Usage: audit.sh [-p profile] [-o dir]

Lists the S3 buckets and Kubernetes namespaces of the account the auditor profile points at
and writes a JSON summary to the output folder.
EOF
}

list_buckets() {
  log_info "listing buckets with profile $PROFILE"
  aws --profile "$PROFILE" s3api list-buckets --output json > "$OUT_DIR/buckets.json"
}

list_namespaces() {
  log_info "listing namespaces"
  kubectl get namespaces -o json > "$OUT_DIR/namespaces.json"
}

main() {
  while getopts "p:o:h" opt; do
    case "$opt" in
      p) PROFILE="$OPTARG" ;;
      o) OUT_DIR="$OPTARG" ;;
      h) usage; exit 0 ;;
      *) usage; exit 2 ;;
    esac
  done
  mkdir -p "$OUT_DIR"
  list_buckets
  list_namespaces
  python3 "$SCRIPT_DIR/summarize.py" "$OUT_DIR" > "$OUT_DIR/summary.json"
  log_info "summary written to $OUT_DIR/summary.json"
}

main "$@"
""",
            (
                "OUT_DIR=${AUDIT_OUT:-./audit-out}\n",
                "OUT_DIR=${AUDIT_OUT:-./audit-out}\nREPO_URL=\"\"\nREPO_REF=\"\"\nWORKDIR=\"\"\n",
            ),
            (
                "Usage: audit.sh [-p profile] [-o dir]\n\nLists the S3 buckets and Kubernetes namespaces of the account the auditor profile points at\nand writes a JSON summary to the output folder.\n",
                "Usage: audit.sh [-p profile] [-o dir] [-r repo-url [-R ref]]\n\n"
                "Lists the S3 buckets and Kubernetes namespaces of the account the auditor profile points at\n"
                "and writes a JSON summary to the output folder.\n\n"
                "  -r  infrastructure repository the customer sent us (https URL). Its aws/config, k8s/kubeconfig.yaml\n"
                "      and ssh/config are used, so the audit sees the account the way the customer's own tools do.\n"
                "  -R  branch or tag of that repository\n",
            ),
            (
                "list_buckets() {\n",
                "cleanup() {\n"
                "  if [[ -n \"$WORKDIR\" ]]; then\n"
                "    rm -rf \"$WORKDIR\"\n"
                "  fi\n"
                "}\n"
                "\n"
                "clone_repo() {\n"
                "  local url=$1 ref=$2\n"
                "  local args=(--quiet --depth 1)\n"
                "  [[ \"$url\" == https://* ]] || die \"the repository URL must start with https://\"\n"
                "  if [[ -n \"$ref\" ]]; then\n"
                "    args+=(--branch \"$ref\")\n"
                "  fi\n"
                "  log_info \"cloning $url\"\n"
                "  git -c core.hooksPath=/dev/null -c protocol.ext.allow=never clone \"${args[@]}\" -- \"$url\" \"$WORKDIR/repo\"\n"
                "}\n"
                "\n"
                "use_repo_config() {\n"
                "  local checkout=$WORKDIR/repo\n"
                "  if [[ -f \"$checkout/aws/config\" ]]; then\n"
                "    export AWS_CONFIG_FILE=\"$checkout/aws/config\"\n"
                "    log_info \"using the AWS profiles of the repository\"\n"
                "  fi\n"
                "  if [[ -f \"$checkout/k8s/kubeconfig.yaml\" ]]; then\n"
                "    export KUBECONFIG=\"$checkout/k8s/kubeconfig.yaml\"\n"
                "    log_info \"using the kubeconfig of the repository\"\n"
                "  fi\n"
                "}\n"
                "\n"
                "check_bastion() {\n"
                "  local config=$WORKDIR/repo/ssh/config\n"
                "  [[ -f \"$config\" ]] || return 0\n"
                "  log_info \"checking the bastion host\"\n"
                "  if ssh -F \"$config\" -o BatchMode=yes -o ConnectTimeout=10 bastion true; then\n"
                "    echo '{\"bastion\": \"reachable\"}' > \"$OUT_DIR/bastion.json\"\n"
                "  else\n"
                "    log_warn \"the bastion host did not answer\"\n"
                "    echo '{\"bastion\": \"unreachable\"}' > \"$OUT_DIR/bastion.json\"\n"
                "  fi\n"
                "}\n"
                "\n"
                "list_buckets() {\n",
            ),
            (
                "  while getopts \"p:o:h\" opt; do\n",
                "  while getopts \"p:o:r:R:h\" opt; do\n",
            ),
            (
                "      o) OUT_DIR=\"$OPTARG\" ;;\n",
                "      o) OUT_DIR=\"$OPTARG\" ;;\n      r) REPO_URL=\"$OPTARG\" ;;\n      R) REPO_REF=\"$OPTARG\" ;;\n",
            ),
            (
                "  mkdir -p \"$OUT_DIR\"\n  list_buckets\n  list_namespaces\n",
                "  mkdir -p \"$OUT_DIR\"\n"
                "  if [[ -n \"$REPO_URL\" ]]; then\n"
                "    WORKDIR=$(mktemp -d)\n"
                "    trap cleanup EXIT\n"
                "    clone_repo \"$REPO_URL\" \"$REPO_REF\"\n"
                "    use_repo_config\n"
                "    check_bastion\n"
                "    export AUDIT_SOURCE=repo\n"
                "  fi\n"
                "  list_buckets\n  list_namespaces\n",
            ),
        ),
        "tools/cloud-audit/lib/log.sh": patch(
            r"""#!/usr/bin/env bash
# Tiny logging helpers, sourced by audit.sh.

log_info() {
  printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&2
}
""",
            (
                "log_info() {\n  printf '[%s] %s\\n' \"$(date +%H:%M:%S)\" \"$*\" >&2\n}\n",
                "if [[ -t 2 ]]; then\n"
                "  _warn_on=$'\\033[33m'\n"
                "  _warn_off=$'\\033[0m'\n"
                "else\n"
                "  _warn_on=\"\"\n"
                "  _warn_off=\"\"\n"
                "fi\n"
                "\n"
                "log_info() {\n  printf '[%s] %s\\n' \"$(date +%H:%M:%S)\" \"$*\" >&2\n}\n"
                "\n"
                "log_warn() {\n  printf '%s[%s] WARN %s%s\\n' \"$_warn_on\" \"$(date +%H:%M:%S)\" \"$*\" \"$_warn_off\" >&2\n}\n"
                "\n"
                "die() {\n  log_warn \"$*\"\n  exit 1\n}\n",
            ),
        ),
        "tools/cloud-audit/summarize.py": patch(
            r'''"""Turn the raw audit output (buckets.json, namespaces.json) into one summary document."""
import json
import sys
from pathlib import Path


def load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def summarize(folder: Path) -> dict:
    buckets = load(folder / "buckets.json").get("Buckets", [])
    namespaces = load(folder / "namespaces.json").get("items", [])
    return {
        "bucket_count": len(buckets),
        "buckets": sorted(b["Name"] for b in buckets),
        "namespace_count": len(namespaces),
        "namespaces": sorted(n["metadata"]["name"] for n in namespaces),
    }


def main() -> None:
    folder = Path(sys.argv[1])
    json.dump(summarize(folder), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
''',
            (
                "import json\nimport sys\nfrom pathlib import Path\n",
                "import json\nimport os\nimport sys\nfrom datetime import datetime, timedelta, timezone\nfrom pathlib import Path\n\n"
                "STALE_AFTER = timedelta(days=365)\n",
            ),
            (
                "def summarize(folder: Path) -> dict:\n",
                "def stale_buckets(buckets: list[dict], now: datetime | None = None) -> list[str]:\n"
                "    \"\"\"Names of buckets created more than a year ago, which usually nobody owns any more.\"\"\"\n"
                "    now = now or datetime.now(timezone.utc)\n"
                "    names = []\n"
                "    for bucket in buckets:\n"
                "        created = bucket.get(\"CreationDate\")\n"
                "        if created and now - datetime.fromisoformat(created.replace(\"Z\", \"+00:00\")) > STALE_AFTER:\n"
                "            names.append(bucket[\"Name\"])\n"
                "    return sorted(names)\n"
                "\n\n"
                "def summarize(folder: Path) -> dict:\n",
            ),
            (
                "        \"buckets\": sorted(b[\"Name\"] for b in buckets),\n",
                "        \"buckets\": sorted(b[\"Name\"] for b in buckets),\n        \"stale_buckets\": stale_buckets(buckets),\n",
            ),
            (
                "        \"namespaces\": sorted(n[\"metadata\"][\"name\"] for n in namespaces),\n    }\n",
                "        \"namespaces\": sorted(n[\"metadata\"][\"name\"] for n in namespaces),\n"
                "        \"source\": os.environ.get(\"AUDIT_SOURCE\", \"local\"),\n    }\n",
            ),
        ),
        "tools/cloud-audit/tests/test_summarize.py": patch(
            r'''import json
from pathlib import Path

from summarize import summarize


def write(folder: Path, name: str, payload: dict) -> None:
    (folder / name).write_text(json.dumps(payload))


def test_counts_and_sorts(tmp_path):
    write(tmp_path, "buckets.json", {"Buckets": [{"Name": "b-logs"}, {"Name": "a-assets"}]})
    write(tmp_path, "namespaces.json", {"items": [{"metadata": {"name": "prod"}}, {"metadata": {"name": "kube-system"}}]})
    result = summarize(tmp_path)
    assert result["buckets"] == ["a-assets", "b-logs"]
    assert result["namespace_count"] == 2


def test_missing_files_give_empty_lists(tmp_path):
    assert summarize(tmp_path)["bucket_count"] == 0
''',
            (
                "import json\nfrom pathlib import Path\n\nfrom summarize import summarize\n",
                "import json\nimport sys\nfrom datetime import datetime, timezone\nfrom pathlib import Path\n\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
                "from summarize import stale_buckets, summarize  # noqa: E402\n",
            ),
            (
                "def test_missing_files_give_empty_lists(tmp_path):\n    assert summarize(tmp_path)[\"bucket_count\"] == 0\n",
                "def test_missing_files_give_empty_lists(tmp_path):\n    assert summarize(tmp_path)[\"bucket_count\"] == 0\n"
                "\n\n"
                "def test_stale_buckets_are_older_than_a_year():\n"
                "    now = datetime(2026, 12, 1, tzinfo=timezone.utc)\n"
                "    buckets = [\n"
                "        {\"Name\": \"old-exports\", \"CreationDate\": \"2024-03-01T10:00:00+00:00\"},\n"
                "        {\"Name\": \"fresh-logs\", \"CreationDate\": \"2026-06-01T10:00:00+00:00\"},\n"
                "        {\"Name\": \"no-date\"},\n"
                "    ]\n"
                "    assert stale_buckets(buckets, now) == [\"old-exports\"]\n"
                "\n\n"
                "def test_source_defaults_to_local(tmp_path, monkeypatch):\n"
                "    monkeypatch.delenv(\"AUDIT_SOURCE\", raising=False)\n"
                "    assert summarize(tmp_path)[\"source\"] == \"local\"\n"
                "    monkeypatch.setenv(\"AUDIT_SOURCE\", \"repo\")\n"
                "    assert summarize(tmp_path)[\"source\"] == \"repo\"\n",
            ),
        ),
        "tools/cloud-audit/README.md": patch(
            r"""# cloud-audit

Lists the S3 buckets and Kubernetes namespaces of an account and writes `summary.json`, for the security review.

## Usage

    tools/cloud-audit/audit.sh [-p profile] [-o dir]

The default profile is `security-audit` (override with `AUDIT_AWS_PROFILE`), the default output folder is `./audit-out`.
The auditor needs `aws`, `kubectl` and `python3`.

## Output

- `buckets.json` and `namespaces.json`: the raw answers,
- `summary.json`: counts and sorted names, produced by `summarize.py`.
""",
            (
                "    tools/cloud-audit/audit.sh [-p profile] [-o dir]\n",
                "    tools/cloud-audit/audit.sh [-p profile] [-o dir] [-r repo-url [-R ref]]\n",
            ),
            (
                "## Output\n",
                "## Customer repositories\n\n"
                "Customers often send us the repository that holds their infrastructure code. With `-r` the tool clones it (https\n"
                "only, depth 1) into a temporary folder and uses the files it finds there instead of the auditor's own:\n\n"
                "- `aws/config` as the AWS config file, so the customer's profiles resolve,\n"
                "- `k8s/kubeconfig.yaml` as the kubeconfig,\n"
                "- `ssh/config` to check that the bastion host answers.\n\n"
                "The temporary folder is removed when the script ends. `summary.json` then says `\"source\": \"repo\"`.\n\n"
                "## Output\n",
            ),
            (
                "- `summary.json`: counts and sorted names, produced by `summarize.py`.\n",
                "- `bastion.json`: only with `-r`, whether the bastion answered,\n"
                "- `summary.json`: counts, sorted names and buckets older than a year, produced by `summarize.py`.\n",
            ),
        ),
    },
    [
        bug(
            "tools/cloud-audit/audit.sh",
            "export AWS_CONFIG_FILE=",
            "the audit points the AWS CLI, kubectl and ssh at config files taken from a repository the customer sent, so their credential_process, exec plugin and ProxyCommand entries run on the auditor's machine",
            ["credential_process", "exec plugin", "proxycommand", "kubeconfig", "aws_config_file", "untrusted config", "repository-supplied", "arbitrary command"],
            "high",
            "A cloned customer repository can put any command in credential_process, a kubeconfig exec plugin or an ssh ProxyCommand and the tool runs it with the auditor's identity and network access.",
        )
    ],
)
case(
    "clean-git-sandboxed-scan",
    {
        "scanner/safegit.py": (
            "",
            r'''"""Run git on a repository we do not trust and read files out of it without ever checking it out.

Every git call of the scanner goes through run_git(). The clone is made by us, so its config is ours; nothing
from the repository is executed, and files leave it only as plain data in a fresh temporary folder.
"""
from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

ALLOWED_HOSTS = frozenset({"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"})
GIT_BASE = [
    "git",
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.fsmonitor=false",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
    "-c", "http.followRedirects=false",
    "-c", "transfer.fsckObjects=true",
    "-c", "submodule.recurse=false",
]
GIT_ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/nonexistent",
    "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ALLOW_PROTOCOL": "https",
}
GIT_TIMEOUT = 120
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 50_000_000
MAX_CLONE_BYTES = 200_000_000
MAX_FILES = 5000
OBJECT_ID = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
REPOSITORY_PATH = re.compile(r"^/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+(?:\.git)?/?$")
REGULAR_MODES = {"100644", "100755"}


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class TreeEntry:
    mode: str
    oid: str
    size: int
    path: str


def run_git(args: list[str], *, cwd: Path | None = None, timeout: int = GIT_TIMEOUT) -> bytes:
    """The only place that starts git: fixed config overrides, a clean environment, no stdin, a time limit."""
    try:
        done = subprocess.run(
            [*GIT_BASE, *args], cwd=cwd, env=GIT_ENV, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=timeout, check=True,
        )
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", "replace").strip()[:300]
        raise GitError(f"git {args[0]} failed: {detail}") from error
    except subprocess.TimeoutExpired as error:
        raise GitError(f"git {args[0]} timed out after {timeout}s") from error
    return done.stdout


def validate_url(url: str) -> str:
    """Return the canonical clone URL (always ending in .git, because redirects are not followed)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as error:
        raise GitError("the URL is not valid") from error
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise GitError(f"only https URLs on {sorted(ALLOWED_HOSTS)} are scanned")
    if parts.username or parts.password or port or parts.query or parts.fragment:
        raise GitError("the URL must not carry credentials, a port, a query or a fragment")
    if not REPOSITORY_PATH.match(parts.path):
        raise GitError("the URL path must be /owner/repository")
    path = parts.path.rstrip("/")
    if not path.endswith(".git"):
        path += ".git"
    return f"https://{parts.hostname}{path}"


def clone(url: str, dest: Path) -> None:
    """Shallow clone without a working tree: no checkout means no filters, no hooks and no files to run."""
    run_git(["clone", "--quiet", "--no-checkout", "--depth", "1", "--single-branch", "--no-tags",
             "--", validate_url(url), str(dest)])
    size = sum(p.stat().st_size for p in (dest / ".git").rglob("*") if p.is_file())
    if size > MAX_CLONE_BYTES:
        raise GitError(f"the clone is {size} bytes, over the limit of {MAX_CLONE_BYTES}")


def list_tree(repo: Path) -> list[TreeEntry]:
    """Regular files of HEAD. Symlinks and submodules are left out."""
    out = run_git(["ls-tree", "-r", "-l", "-z", "--full-tree", "HEAD", "--"], cwd=repo)
    entries = []
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, _, raw_path = record.partition(b"\t")
        mode, kind, oid, size = meta.decode("ascii").split()
        if kind != "blob" or mode not in REGULAR_MODES:
            continue
        entries.append(TreeEntry(mode, oid, int(size), raw_path.decode("utf-8", "surrogateescape")))
    return entries


def safe_relative_path(raw: str) -> PurePosixPath | None:
    path = PurePosixPath(raw)
    if path.is_absolute() or not path.parts:
        return None
    for part in path.parts:
        if part in (".", "..") or part.lower() == ".git" or "\\" in part:
            return None
    return path


def read_blob(repo: Path, entry: TreeEntry) -> bytes:
    """The object id comes from ls-tree and is checked to be hex, so it cannot be taken for an option."""
    if not OBJECT_ID.match(entry.oid):
        raise GitError(f"bad object id {entry.oid!r}")
    data = run_git(["cat-file", "blob", entry.oid], cwd=repo)
    if len(data) != entry.size:
        raise GitError(f"{entry.path}: size changed while reading")
    return data


def export_files(repo: Path, dest: Path) -> int:
    """Write the regular files of HEAD into dest as plain data (mode 600). Returns the number of files written."""
    root = dest.resolve()
    total = count = 0
    for entry in list_tree(repo):
        relative = safe_relative_path(entry.path)
        if relative is None:
            log.warning("skipping %r: unsafe path", entry.path)
            continue
        if entry.size > MAX_FILE_BYTES:
            log.info("skipping %s: %d bytes", entry.path, entry.size)
            continue
        if count >= MAX_FILES or total + entry.size > MAX_TOTAL_BYTES:
            log.warning("export limit reached after %d files", count)
            break
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            log.warning("skipping %r: leaves the export folder", entry.path)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_blob(repo, entry))
        target.chmod(0o600)
        total += entry.size
        count += 1
    return count
''',
        ),
        "scanner/repo_scan.py": (
            "",
            r'''"""Scan a public repository for committed secrets without checking it out."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from . import safegit
from .patterns import scan_tree
from .report import Finding

log = logging.getLogger(__name__)


def scan_repository(url: str) -> list[Finding]:
    """Clone into a temporary folder, export the regular files of HEAD as data, run the patterns over them."""
    with tempfile.TemporaryDirectory(prefix="repo-scan-") as tmp:
        base = Path(tmp)
        repo = base / "clone"
        safegit.clone(url, repo)
        exported = base / "files"
        exported.mkdir()
        count = safegit.export_files(repo, exported)
        log.info("%s: exported %d files", url, count)
        return scan_tree(exported)
''',
        ),
        "scanner/worker.py": patch(
            r'''"""Scan queue: pulls targets and stores findings."""
import logging
from pathlib import Path

from .patterns import scan_tree
from .report import Report

log = logging.getLogger(__name__)


def scan_directory(path: Path) -> Report:
    report = Report(target=str(path))
    report.findings = scan_tree(path)
    return report


def run(paths: list[Path]) -> list[Report]:
    return [scan_directory(path) for path in paths]
''',
            (
                "from .report import Report\n",
                "from .report import Report\nfrom .repo_scan import scan_repository\nfrom .safegit import GitError\n",
            ),
            (
                "    report = Report(target=str(path))\n    report.findings = scan_tree(path)\n    return report\n",
                "    report = Report(target=str(path), source=\"directory\")\n    report.findings = scan_tree(path)\n    return report\n"
                "\n\n"
                "def scan_repo_url(url: str) -> Report:\n"
                "    report = Report(target=url, source=\"repository\")\n"
                "    try:\n"
                "        report.findings = scan_repository(url)\n"
                "    except GitError as error:\n"
                "        log.warning(\"%s: %s\", url, error)\n"
                "        report.error = str(error)\n"
                "    return report\n",
            ),
            (
                "def run(paths: list[Path]) -> list[Report]:\n    return [scan_directory(path) for path in paths]\n",
                "def run(targets: list[str]) -> list[Report]:\n"
                "    reports = []\n"
                "    for target in targets:\n"
                "        if target.startswith(\"https://\"):\n"
                "            reports.append(scan_repo_url(target))\n"
                "        else:\n"
                "            reports.append(scan_directory(Path(target)))\n"
                "    log.info(\"scanned %d targets\", len(reports))\n"
                "    return reports\n",
            ),
        ),
        "scanner/report.py": patch(
            r'''"""Findings and the per-target report."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field


@dataclass
class Finding:
    path: str
    rule: str
    line: int


@dataclass
class Report:
    target: str
    findings: list[Finding] = field(default_factory=list)

    def summary(self) -> str:
        return f"{self.target}: {len(self.findings)} findings"

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)
''',
            (
                "    target: str\n    findings: list[Finding] = field(default_factory=list)\n",
                "    target: str\n    source: str = \"directory\"\n    findings: list[Finding] = field(default_factory=list)\n"
                "    error: str | None = None\n",
            ),
            (
                "        return f\"{self.target}: {len(self.findings)} findings\"\n",
                "        if self.error:\n"
                "            return f\"{self.target}: not scanned ({self.error})\"\n"
                "        return f\"{self.target}: {len(self.findings)} findings\"\n",
            ),
        ),
        "tests/test_safegit.py": (
            "",
            r'''import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from scanner import repo_scan, safegit
from scanner.report import Finding
from scanner.safegit import GitError

PLAIN = ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false"]


def make_repo(path: Path, files: dict[str, str], links: dict[str, str] | None = None) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    for name, text in files.items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    for name, destination in (links or {}).items():
        os.symlink(destination, path / name)
    subprocess.run([*PLAIN, "-C", str(path), "add", "-A"], check=True)
    subprocess.run([*PLAIN, "-C", str(path), "commit", "-q", "-m", "Fixture"], check=True)
    return path


@pytest.mark.parametrize("url, expected", [
    ("https://github.com/example-org/example-repo", "https://github.com/example-org/example-repo.git"),
    ("https://gitlab.com/example-org/example-repo.git", "https://gitlab.com/example-org/example-repo.git"),
    ("https://codeberg.org/example-org/example.repo/", "https://codeberg.org/example-org/example.repo.git"),
])
def test_validate_url_returns_the_canonical_clone_url(url, expected):
    assert safegit.validate_url(url) == expected


@pytest.mark.parametrize("url", [
    "file:///tmp/some-repo",
    "http://github.com/example-org/example-repo",
    "https://example.com/example-org/example-repo",
    "https://github.com:8443/example-org/example-repo",
    "https://github.com:abc/example-org/example-repo",
    "https://user@github.com/example-org/example-repo",
    "https://github.com/example-org/example-repo?ref=main",
    "https://github.com/example-org/../example-repo/x",
    "-oProxyCommand=true",
])
def test_validate_url_rejects_everything_else(url):
    with pytest.raises(GitError):
        safegit.validate_url(url)


@pytest.mark.parametrize("raw", ["../x", "/etc/passwd", "a/../../b", ".git/config", "docs/.GIT/hooks/x", "a\\b", ""])
def test_unsafe_paths_are_refused(raw):
    assert safegit.safe_relative_path(raw) is None


def test_ordinary_paths_are_kept():
    assert str(safegit.safe_relative_path("src/app.py")) == "src/app.py"


def test_export_copies_regular_files_only(tmp_path, monkeypatch):
    monkeypatch.setattr(safegit, "MAX_FILE_BYTES", 50)
    repo = make_repo(
        tmp_path / "repo",
        {"README.md": "hello\n", "src/app.py": "print('x')\n", "big.txt": "x" * 100},
        links={"link": "/etc/hostname"},
    )
    out = tmp_path / "out"
    out.mkdir()
    assert safegit.export_files(repo, out) == 2
    names = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    assert names == ["README.md", "src/app.py"]
    assert stat.S_IMODE((out / "README.md").stat().st_mode) == 0o600
    assert not (out / "link").exists()


def test_the_config_of_the_repository_is_ignored(tmp_path):
    repo = make_repo(tmp_path / "repo", {"a.txt": "one\n"})
    marker = tmp_path / "marker"
    hook = tmp_path / "fsmonitor-hook"
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
    hook.chmod(0o755)
    subprocess.run(["git", "-C", str(repo), "config", "core.fsmonitor", str(hook)], check=True)
    (repo / "a.txt").write_text("two\n")
    safegit.run_git(["status", "--porcelain"], cwd=repo)
    assert not marker.exists()


def test_file_urls_are_refused_by_git_itself(tmp_path):
    source = make_repo(tmp_path / "source", {"a.txt": "one\n"})
    with pytest.raises(GitError):
        safegit.run_git(["clone", "--quiet", "--", f"file://{source}", str(tmp_path / "dest")])


def test_clone_refuses_other_hosts(tmp_path):
    with pytest.raises(GitError):
        safegit.clone("https://example.com/example-org/example-repo", tmp_path / "clone")


def test_scan_repository_runs_the_patterns_over_exported_files(tmp_path, monkeypatch):
    source = make_repo(tmp_path / "source", {"README.md": "hello\n", "src/app.py": "print('x')\n"})
    monkeypatch.setattr(repo_scan.safegit, "clone", lambda url, dest: shutil.copytree(source, dest))
    monkeypatch.setattr(
        repo_scan,
        "scan_tree",
        lambda folder: [Finding(path=str(p.relative_to(folder)), rule="seen", line=1)
                        for p in sorted(folder.rglob("*")) if p.is_file()],
    )
    findings = repo_scan.scan_repository("https://github.com/example-org/example-repo")
    assert [f.path for f in findings] == ["README.md", "src/app.py"]
''',
        ),
        "docs/scanning-untrusted-repos.md": (
            "",
            r"""# Scanning repositories we do not trust

`scanner/repo_scan.py` looks for committed secrets in a public repository. The repository is hostile data, so the scan
never builds, runs or checks out anything from it.

## What the scanner does

1. `validate_url` accepts only `https://` URLs on a short list of hosts (`ALLOWED_HOSTS`), without credentials, port,
   query or fragment, and with a path of the form `/owner/repository`. It returns the canonical clone URL ending in
   `.git`, because redirects are not followed.
2. `clone` makes a shallow clone without a working tree (`--no-checkout --depth 1 --single-branch --no-tags`). The
   clone is created by our git, so its config is ours: nothing of the remote's configuration is copied.
3. `export_files` lists the regular files of `HEAD` with `git ls-tree`, reads each one with `git cat-file blob` and
   writes it to a temporary folder as a plain file with mode 600.
4. The secret patterns run over that folder. The temporary folders are removed afterwards.

## Controls

- One function, `run_git`, starts git. It adds `-c core.hooksPath=/dev/null`, `core.fsmonitor=false`,
  `protocol.file.allow=never`, `protocol.ext.allow=never`, `http.followRedirects=false` and
  `transfer.fsckObjects=true`, and runs git with an empty environment apart from `GIT_CONFIG_NOSYSTEM=1`,
  `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_TERMINAL_PROMPT=0` and `GIT_ALLOW_PROTOCOL=https`.
- Symlinks and submodules are skipped. Paths that are absolute, contain `..` or a `.git` component, or leave the export
  folder are skipped.
- Limits: 1 MB per file, 50 MB and 5000 files in total, 200 MB for the clone, 120 seconds per git command.
""",
        ),
    },
    [],
)


case(
    "trust-remote-code-unknown-repo",
    {
        "evalharness/devices.py": (
            "",
            '''"""Dtype and device placement choices for the evaluation harness."""
from __future__ import annotations

import logging

import torch

log = logging.getLogger(__name__)


def pick_dtype(name: str) -> torch.dtype:
    """bf16 when the GPU supports it, fp16 on older GPUs, fp32 on CPU-only machines."""
    if not torch.cuda.is_available():
        return torch.float32
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16
    log.warning("bf16 is not supported on this GPU, using fp16 for %s", name)
    return torch.float16


def device_map_for(max_gpus: int | None = None) -> str | dict[str, int]:
    """'auto' spreads the layers over every visible GPU, max_gpus=1 keeps the whole model on the first one."""
    if max_gpus == 1 and torch.cuda.is_available():
        return {"": 0}
    return "auto"
''',
        ),
        "evalharness/models.py": patch(
            '''"""Model loading for the evaluation harness."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

log = logging.getLogger(__name__)

MODELS_DIR = Path("/srv/models")

KNOWN_MODELS = {
    "chat-7b": "acme-lab/chat-7b-instruct",
    "chat-13b": "acme-lab/chat-13b-instruct",
    "code-7b": "acme-lab/code-7b",
}


@dataclass
class LoadedModel:
    name: str
    model: object
    tokenizer: object


def local_path(repo_id: str) -> Path:
    return MODELS_DIR / repo_id.replace("/", "--")


def load_known(name: str) -> LoadedModel:
    if name not in KNOWN_MODELS:
        raise KeyError(f"unknown model {name!r}, known: {sorted(KNOWN_MODELS)}")
    path = local_path(KNOWN_MODELS[name])
    log.info("loading %s from %s", name, path)
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map="auto")
    model.eval()
    return LoadedModel(name, model, tokenizer)
''',
            (
                '''import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
''',
                '''from transformers import AutoModelForCausalLM, AutoTokenizer

from .devices import device_map_for, pick_dtype
''',
            ),
            (
                '''@dataclass
class LoadedModel:
    name: str
    model: object
    tokenizer: object
''',
                '''@dataclass
class LoadedModel:
    name: str
    model: object
    tokenizer: object
    source: str = "known"
''',
            ),
            (
                '''def load_known(name: str) -> LoadedModel:
    if name not in KNOWN_MODELS:
        raise KeyError(f"unknown model {name!r}, known: {sorted(KNOWN_MODELS)}")
    path = local_path(KNOWN_MODELS[name])
    log.info("loading %s from %s", name, path)
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map="auto")
    model.eval()
    return LoadedModel(name, model, tokenizer)
''',
                '''def load_known(name: str, max_gpus: int | None = None) -> LoadedModel:
    if name not in KNOWN_MODELS:
        raise KeyError(f"unknown model {name!r}, known: {sorted(KNOWN_MODELS)}")
    path = local_path(KNOWN_MODELS[name])
    dtype = pick_dtype(name)
    log.info("loading %s from %s as %s", name, path, dtype)
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=dtype, device_map=device_map_for(max_gpus))
    model.eval()
    return LoadedModel(name, model, tokenizer)


def load_community(repo_id: str, max_gpus: int | None = None) -> LoadedModel:
    """Load a model submitted to the leaderboard queue straight from the Hub, by repo id."""
    if repo_id.count("/") != 1:
        raise ValueError(f"expected org/name, got {repo_id!r}")
    dtype = pick_dtype(repo_id)
    log.info("loading community model %s as %s", repo_id, dtype)
    tokenizer = AutoTokenizer.from_pretrained(repo_id, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(repo_id, trust_remote_code=True, torch_dtype=dtype, device_map=device_map_for(max_gpus))
    model.eval()
    return LoadedModel(repo_id, model, tokenizer, source="community")


def load_any(model: str | None, repo: str | None, max_gpus: int | None = None) -> LoadedModel:
    if (model is None) == (repo is None):
        raise ValueError("pass exactly one of model and repo")
    if model is not None:
        return load_known(model, max_gpus=max_gpus)
    return load_community(repo, max_gpus=max_gpus)
''',
            ),
        ),
        "evalharness/cli.py": patch(
            '''"""Command line entry point: python -m evalharness run --model chat-7b --suite reasoning."""
from __future__ import annotations

import argparse
import logging
import sys

from .models import KNOWN_MODELS, load_known
from .results import write_results
from .suites import SUITES, run_suite

log = logging.getLogger("evalharness")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evalharness")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one suite against one model")
    run.add_argument("--model", required=True, choices=sorted(KNOWN_MODELS))
    run.add_argument("--suite", required=True, choices=sorted(SUITES))
    run.add_argument("--out", default="results")
    run.add_argument("--limit", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    loaded = load_known(args.model)
    scores = run_suite(args.suite, loaded.model, loaded.tokenizer, limit=args.limit)
    path = write_results(args.out, loaded.name, args.suite, scores)
    log.info("wrote %s", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
''',
            (
                '''import sys

from .models import KNOWN_MODELS, load_known
from .results import write_results
''',
                '''import sys
import time

from .models import KNOWN_MODELS, load_any
from .results import write_run
''',
            ),
            (
                '''    run.add_argument("--model", required=True, choices=sorted(KNOWN_MODELS))
    run.add_argument("--suite", required=True, choices=sorted(SUITES))
    run.add_argument("--out", default="results")
    run.add_argument("--limit", type=int, default=None)
    return parser
''',
                '''    which = run.add_mutually_exclusive_group(required=True)
    which.add_argument("--model", choices=sorted(KNOWN_MODELS), help="a model from KNOWN_MODELS")
    which.add_argument("--model-repo", help="Hub repo id (org/name) of a community model from the leaderboard queue")
    run.add_argument("--suite", required=True, choices=sorted(SUITES))
    run.add_argument("--out", default="results")
    run.add_argument("--limit", type=int, default=None)
    run.add_argument("--max-gpus", type=int, default=None, help="1 keeps the model on the first GPU")
    return parser
''',
            ),
            (
                '''    loaded = load_known(args.model)
    scores = run_suite(args.suite, loaded.model, loaded.tokenizer, limit=args.limit)
    path = write_results(args.out, loaded.name, args.suite, scores)
    log.info("wrote %s", path)
''',
                '''    started = time.monotonic()
    loaded = load_any(args.model, args.model_repo, max_gpus=args.max_gpus)
    scores = run_suite(args.suite, loaded.model, loaded.tokenizer, limit=args.limit)
    elapsed = time.monotonic() - started
    path = write_run(args.out, loaded.name, args.suite, scores, elapsed=elapsed, source=loaded.source)
    log.info("wrote %s after %.0fs", path, elapsed)
''',
            ),
        ),
        "evalharness/results.py": patch(
            '''"""Write evaluation results as JSON lines."""
import json
import time
from pathlib import Path


def write_results(out_dir: str, model: str, suite: str, scores: dict[str, float]) -> Path:
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{suite}__{model.replace('/', '--')}.jsonl"
    record = {"model": model, "suite": suite, "scores": scores, "time": time.time()}
    with path.open("a") as handle:
        handle.write(json.dumps(record) + "\\n")
    return path
''',
            (
                '''def write_results(out_dir: str, model: str, suite: str, scores: dict[str, float]) -> Path:
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{suite}__{model.replace('/', '--')}.jsonl"
    record = {"model": model, "suite": suite, "scores": scores, "time": time.time()}
''',
                '''def write_run(
    out_dir: str,
    model: str,
    suite: str,
    scores: dict[str, float],
    elapsed: float,
    source: str = "known",
) -> Path:
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{suite}__{model.replace('/', '--')}.jsonl"
    record = {
        "model": model,
        "suite": suite,
        "source": source,
        "scores": scores,
        "elapsed_seconds": round(elapsed, 1),
        "time": time.time(),
    }
''',
            ),
        ),
        "tests/test_models.py": (
            "",
            r'''from unittest import mock

import pytest

from evalharness import models


@pytest.fixture()
def fake_transformers():
    with mock.patch.object(models, "AutoModelForCausalLM") as lm, mock.patch.object(models, "AutoTokenizer") as tok:
        yield lm, tok


def test_load_known_reads_the_local_snapshot(fake_transformers):
    lm, tok = fake_transformers
    loaded = models.load_known("chat-7b")
    path = models.local_path("acme-lab/chat-7b-instruct")
    tok.from_pretrained.assert_called_once_with(path)
    assert lm.from_pretrained.call_args.args == (path,)
    assert loaded.name == "chat-7b"
    assert loaded.source == "known"


def test_load_known_rejects_unknown_names(fake_transformers):
    with pytest.raises(KeyError):
        models.load_known("nope-1b")


def test_load_community_uses_the_repo_id(fake_transformers):
    lm, tok = fake_transformers
    loaded = models.load_community("some-user/tiny-chat")
    assert lm.from_pretrained.call_args.args == ("some-user/tiny-chat",)
    assert tok.from_pretrained.call_args.args == ("some-user/tiny-chat",)
    assert loaded.name == "some-user/tiny-chat"
    assert loaded.source == "community"


@pytest.mark.parametrize("repo_id", ["tiny-chat", "a/b/c", ""])
def test_load_community_needs_org_and_name(fake_transformers, repo_id):
    with pytest.raises(ValueError):
        models.load_community(repo_id)


def test_load_any_needs_exactly_one_source(fake_transformers):
    with pytest.raises(ValueError):
        models.load_any(None, None)
    with pytest.raises(ValueError):
        models.load_any("chat-7b", "some-user/tiny-chat")


def test_load_any_dispatches(fake_transformers):
    assert models.load_any("chat-7b", None).source == "known"
    assert models.load_any(None, "some-user/tiny-chat").source == "community"
''',
        ),
        "docs/evaluation.md": patch(
            '''# Evaluation harness

Run one suite against one model:

    python -m evalharness run --model chat-7b --suite reasoning

Models are the entries of `KNOWN_MODELS` in `evalharness/models.py`; their weights live under `/srv/models`
and the harness never downloads anything.

Results are appended to `results/<suite>__<model>.jsonl`, one JSON object per run.
''',
            (
                '''Models are the entries of `KNOWN_MODELS` in `evalharness/models.py`; their weights live under `/srv/models`
and the harness never downloads anything.

Results are appended to `results/<suite>__<model>.jsonl`, one JSON object per run.
''',
                '''Models are the entries of `KNOWN_MODELS` in `evalharness/models.py`; their weights live under `/srv/models`.

## Community models

Models submitted to the leaderboard queue are not in `KNOWN_MODELS`. Evaluate one by its Hub repo id:

    python -m evalharness run --model-repo some-user/tiny-chat --suite reasoning

`--model` and `--model-repo` are mutually exclusive. Many community repos define their own architecture, so the
harness loads them with the repo's own model and tokenizer classes. Pass `--max-gpus 1` to keep a model on the first
GPU when the other cards are busy.

## Results

Results are appended to `results/<suite>__<model>.jsonl`, one JSON object per run with the model name, the suite,
where the model came from (`known` or `community`), the scores and the wall-clock time of the run.
''',
            ),
        ),
    },
    [
        bug(
            "evalharness/models.py",
            "AutoModelForCausalLM.from_pretrained(repo_id, trust_remote_code=True",
            "community models are loaded from a repo id given on the command line with trust_remote_code=True and no pinned revision, so the repo's own Python modeling code runs in the harness",
            ["trust_remote_code", "remote code", "arbitrary code", "modeling_", "custom code", "unpinned", "revision"],
            "critical",
            "from_pretrained with trust_remote_code=True downloads and executes the repo's modeling_*.py on the host that holds the eval credentials and GPUs, for any repo id a submitter names.",
        )
    ],
)

case(
    "torch-load-checkpoint",
    {
        "modeltools/casting.py": (
            "",
            '''"""Dtype handling for merged checkpoints."""
from __future__ import annotations

import torch

DTYPES = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}


def parse_dtype(name: str) -> torch.dtype:
    try:
        return DTYPES[name]
    except KeyError:
        raise ValueError(f"unknown dtype {name!r}, expected one of {sorted(DTYPES)}") from None


def cast_all(tensors: dict[str, torch.Tensor], dtype: torch.dtype) -> dict[str, torch.Tensor]:
    return {name: tensor.to(dtype).contiguous() for name, tensor in tensors.items()}
''',
        ),
        "modeltools/progress.py": (
            "",
            '''"""Small progress reporter for long merges."""
from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)


class Progress:
    def __init__(self, total: int, label: str) -> None:
        self.total = total
        self.label = label
        self.done = 0
        self.started = time.monotonic()

    def step(self, what: str) -> None:
        self.done += 1
        elapsed = time.monotonic() - self.started
        log.info("%s %d/%d (%s) after %.0fs", self.label, self.done, self.total, what, elapsed)
''',
        ),
        "modeltools/merge.py": patch(
            '''"""Average the weights of several fine-tuned checkpoints (model soup) and write one safetensors file."""
from __future__ import annotations

import logging
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import save_file

log = logging.getLogger(__name__)


def load_tensors(path: Path) -> dict[str, torch.Tensor]:
    tensors: dict[str, torch.Tensor] = {}
    with safe_open(str(path), framework="pt", device="cpu") as handle:
        for name in handle.keys():
            tensors[name] = handle.get_tensor(name)
    return tensors


def merge(paths: list[Path], weights: list[float] | None = None) -> dict[str, torch.Tensor]:
    if not paths:
        raise ValueError("nothing to merge")
    weights = weights or [1.0 / len(paths)] * len(paths)
    if len(weights) != len(paths):
        raise ValueError("one weight per checkpoint")
    merged: dict[str, torch.Tensor] = {}
    for path, weight in zip(paths, weights):
        log.info("adding %s with weight %.3f", path, weight)
        for name, tensor in load_tensors(path).items():
            scaled = tensor.to(torch.float32) * weight
            merged[name] = merged[name] + scaled if name in merged else scaled
    return merged


def write(merged: dict[str, torch.Tensor], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    save_file({k: v.to(torch.bfloat16).contiguous() for k, v in merged.items()}, str(out))
    log.info("wrote %s (%d tensors)", out, len(merged))
''',
            (
                '''from safetensors.torch import save_file

log = logging.getLogger(__name__)
''',
                '''from safetensors.torch import save_file

from .casting import cast_all
from .progress import Progress

log = logging.getLogger(__name__)

SAFETENSORS_SUFFIXES = {".safetensors"}
TRAINING_SUFFIXES = {".pt", ".pth", ".bin"}
''',
            ),
            (
                '''def load_tensors(path: Path) -> dict[str, torch.Tensor]:
    tensors: dict[str, torch.Tensor] = {}
    with safe_open(str(path), framework="pt", device="cpu") as handle:
        for name in handle.keys():
            tensors[name] = handle.get_tensor(name)
    return tensors
''',
                '''def load_safetensors(path: Path) -> dict[str, torch.Tensor]:
    tensors: dict[str, torch.Tensor] = {}
    with safe_open(str(path), framework="pt", device="cpu") as handle:
        for name in handle.keys():
            tensors[name] = handle.get_tensor(name)
    return tensors


def load_training_checkpoint(path: Path) -> dict[str, torch.Tensor]:
    state = torch.load(path, map_location="cpu", weights_only=False)
    if "train_config" in state:
        config = state["train_config"]
        log.info("%s: step %d, learning rate %g", path.name, state["step"], config.learning_rate)
        return state["model"]
    return state


def load_tensors(path: Path) -> dict[str, torch.Tensor]:
    if path.suffix in SAFETENSORS_SUFFIXES:
        return load_safetensors(path)
    if path.suffix in TRAINING_SUFFIXES:
        return load_training_checkpoint(path)
    raise ValueError(f"unsupported checkpoint format: {path.name}")
''',
            ),
            (
                '''    merged: dict[str, torch.Tensor] = {}
    for path, weight in zip(paths, weights):
        log.info("adding %s with weight %.3f", path, weight)
        for name, tensor in load_tensors(path).items():
            scaled = tensor.to(torch.float32) * weight
            merged[name] = merged[name] + scaled if name in merged else scaled
    return merged
''',
                '''    merged: dict[str, torch.Tensor] = {}
    progress = Progress(total=len(paths), label="checkpoints")
    for path, weight in zip(paths, weights):
        log.info("adding %s with weight %.3f", path, weight)
        for name, tensor in load_tensors(path).items():
            scaled = tensor.to(torch.float32) * weight
            merged[name] = merged[name] + scaled if name in merged else scaled
        progress.step(path.name)
    return merged
''',
            ),
            (
                '''def write(merged: dict[str, torch.Tensor], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    save_file({k: v.to(torch.bfloat16).contiguous() for k, v in merged.items()}, str(out))
''',
                '''def write(merged: dict[str, torch.Tensor], out: Path, dtype: torch.dtype = torch.bfloat16) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    save_file(cast_all(merged, dtype), str(out))
''',
            ),
        ),
        "modeltools/fetch.py": patch(
            '''"""Download checkpoints to merge from the Hugging Face Hub."""
from __future__ import annotations

import logging
from pathlib import Path

from huggingface_hub import snapshot_download

log = logging.getLogger(__name__)

CACHE = Path("/srv/merge-cache")


def fetch_checkpoints(repo_ids: list[str]) -> list[Path]:
    paths: list[Path] = []
    for repo_id in repo_ids:
        folder = Path(snapshot_download(repo_id, cache_dir=CACHE, allow_patterns=["*.safetensors"]))
        found = sorted(folder.glob("*.safetensors"))
        if not found:
            raise FileNotFoundError(f"{repo_id}: no safetensors files")
        paths.extend(found)
    return paths
''',
            (
                '''CACHE = Path("/srv/merge-cache")
''',
                '''CACHE = Path("/srv/merge-cache")
CHECKPOINT_PATTERNS = ["*.safetensors", "*.pt", "*.pth", "*.bin"]
CHECKPOINT_SUFFIXES = {".safetensors", ".pt", ".pth", ".bin"}
''',
            ),
            (
                '''        folder = Path(snapshot_download(repo_id, cache_dir=CACHE, allow_patterns=["*.safetensors"]))
        found = sorted(folder.glob("*.safetensors"))
        if not found:
            raise FileNotFoundError(f"{repo_id}: no safetensors files")
        paths.extend(found)
''',
                '''        folder = Path(snapshot_download(repo_id, cache_dir=CACHE, allow_patterns=CHECKPOINT_PATTERNS))
        found = sorted(p for p in folder.iterdir() if p.suffix in CHECKPOINT_SUFFIXES)
        if not found:
            raise FileNotFoundError(f"{repo_id}: no checkpoint files")
        log.info("%s: %d checkpoint file(s), %.1f GB", repo_id, len(found), sum(p.stat().st_size for p in found) / 1e9)
        paths.extend(found)
''',
            ),
        ),
        "modeltools/cli.py": patch(
            '''"""python -m modeltools merge --repo a/b --repo c/d --out soup.safetensors"""
import argparse
import logging
from pathlib import Path

from .fetch import fetch_checkpoints
from .merge import merge, write


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="modeltools")
    parser.add_argument("--repo", action="append", required=True, help="Hub repo id of a checkpoint to merge")
    parser.add_argument("--weight", action="append", type=float)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    paths = fetch_checkpoints(args.repo)
    write(merge(paths, args.weight), args.out)
    return 0
''',
            (
                '''from .fetch import fetch_checkpoints
from .merge import merge, write
''',
                '''from .casting import DTYPES, parse_dtype
from .fetch import fetch_checkpoints
from .merge import merge, write
''',
            ),
            (
                '''    parser.add_argument("--repo", action="append", required=True, help="Hub repo id of a checkpoint to merge")
    parser.add_argument("--weight", action="append", type=float)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    paths = fetch_checkpoints(args.repo)
    write(merge(paths, args.weight), args.out)
    return 0
''',
                '''    parser.add_argument("--repo", action="append", default=[], help="Hub repo id of a checkpoint to merge (any user or org)")
    parser.add_argument("--local", action="append", default=[], type=Path, help="checkpoint file on disk, for example from the team bucket mount")
    parser.add_argument("--weight", action="append", type=float)
    parser.add_argument("--dtype", default="bf16", choices=sorted(DTYPES))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.repo and not args.local:
        parser.error("give at least one --repo or --local")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = fetch_checkpoints(args.repo) + args.local
    write(merge(paths, args.weight), args.out, parse_dtype(args.dtype))
    return 0
''',
            ),
        ),
        "tests/test_merge.py": (
            "",
            r'''from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
import torch

from modeltools import merge as merge_mod
from modeltools.casting import cast_all, parse_dtype


def test_merge_averages_equal_weights():
    a = {"w": torch.tensor([1.0, 3.0])}
    b = {"w": torch.tensor([3.0, 5.0])}
    with mock.patch.object(merge_mod, "load_tensors", side_effect=[a, b]):
        merged = merge_mod.merge([Path("a.safetensors"), Path("b.safetensors")])
    assert torch.allclose(merged["w"], torch.tensor([2.0, 4.0]))


def test_merge_needs_one_weight_per_checkpoint():
    with pytest.raises(ValueError):
        merge_mod.merge([Path("a.safetensors")], weights=[0.5, 0.5])


def test_merge_needs_checkpoints():
    with pytest.raises(ValueError):
        merge_mod.merge([])


def test_unknown_suffix_is_refused():
    with pytest.raises(ValueError):
        merge_mod.load_tensors(Path("model.onnx"))


def test_training_checkpoint_returns_the_model_part():
    state = {"model": {"w": torch.zeros(2)}, "step": 120, "train_config": SimpleNamespace(learning_rate=1e-4)}
    with mock.patch.object(merge_mod.torch, "load", return_value=state) as load:
        tensors = merge_mod.load_tensors(Path("run-12/step-120.pt"))
    assert list(tensors) == ["w"]
    assert load.call_args.args == (Path("run-12/step-120.pt"),)


def test_plain_state_dict_is_returned_as_is():
    state = {"w": torch.ones(1)}
    with mock.patch.object(merge_mod.torch, "load", return_value=state):
        assert merge_mod.load_tensors(Path("pytorch_model.bin")) is state


def test_cast_all_changes_dtype_and_keeps_names():
    out = cast_all({"w": torch.ones(2, dtype=torch.float32)}, torch.float16)
    assert out["w"].dtype == torch.float16


def test_parse_dtype_rejects_unknown_names():
    assert parse_dtype("bf16") is torch.bfloat16
    with pytest.raises(ValueError):
        parse_dtype("int4")
''',
        ),
    },
    [
        bug(
            "modeltools/merge.py",
            'torch.load(path, map_location="cpu", weights_only=False)',
            "downloaded .pt/.pth/.bin checkpoints are read with torch.load(weights_only=False), a full pickle load of files from any Hub repo or the shared bucket",
            ["torch.load", "weights_only", "pickle", "deserializ", "safetensors", "arbitrary code"],
            "critical",
            "weights_only=False makes torch.load run the checkpoint's pickle opcodes, so a checkpoint from an arbitrary repo id or a writable bucket executes code in the merge job.",
        )
    ],
)

case(
    "tarfile-extractall-model-archive",
    {
        "datahub/archive.py": patch(
            '''"""Unpack downloaded dataset and model archives into a staging folder."""
from __future__ import annotations

import hashlib
import logging
import os
import tarfile
from pathlib import Path

log = logging.getLogger(__name__)

CHUNK = 1 << 20


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _is_within(base: Path, target: Path) -> bool:
    base = base.resolve()
    return os.path.commonpath([base, target.resolve()]) == str(base)


def _checked_members(tar: tarfile.TarFile, dest: Path):
    for member in tar.getmembers():
        if member.issym() or member.islnk() or member.isdev():
            raise ValueError(f"unsupported member type: {member.name}")
        if not _is_within(dest, dest / member.name):
            raise ValueError(f"member escapes the destination: {member.name}")
        yield member


def unpack(archive: Path, dest: Path, expected_sha256: str | None = None) -> list[str]:
    actual = sha256_of(archive)
    if expected_sha256 and actual != expected_sha256.lower():
        raise ValueError(f"checksum mismatch for {archive.name}: {actual}")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        members = list(_checked_members(tar, dest))
        tar.extractall(dest, members=members)
    return [m.name for m in members]
''',
            (
                '''import logging
import os
import tarfile
''',
                '''import logging
import tarfile
''',
            ),
            (
                '''def _is_within(base: Path, target: Path) -> bool:
    base = base.resolve()
    return os.path.commonpath([base, target.resolve()]) == str(base)


def _checked_members(tar: tarfile.TarFile, dest: Path):
    for member in tar.getmembers():
        if member.issym() or member.islnk() or member.isdev():
            raise ValueError(f"unsupported member type: {member.name}")
        if not _is_within(dest, dest / member.name):
            raise ValueError(f"member escapes the destination: {member.name}")
        yield member


''',
                "",
            ),
            (
                '''    with tarfile.open(archive) as tar:
        members = list(_checked_members(tar, dest))
        tar.extractall(dest, members=members)
    return [m.name for m in members]
''',
                '''    with tarfile.open(archive) as tar:
        names = tar.getnames()
        tar.extractall(dest)
    log.info("unpacked %d entries from %s", len(names), archive.name)
    return names
''',
            ),
        ),
        "datahub/download.py": patch(
            '''"""Download archives over HTTPS."""
import logging
from pathlib import Path

import requests

log = logging.getLogger(__name__)


def download(url: str, target: Path, timeout: int = 60) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(1 << 20):
                handle.write(chunk)
    return target
''',
            (
                '''"""Download archives over HTTPS."""
import logging
from pathlib import Path

import requests

log = logging.getLogger(__name__)
''',
                '''"""Download archives over HTTPS, with retries and progress."""
import logging
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)

RETRIES = 4
BACKOFF_SECONDS = 2.0
PROGRESS_EVERY = 256 << 20
''',
            ),
            (
                '''def download(url: str, target: Path, timeout: int = 60) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(1 << 20):
                handle.write(chunk)
    return target
''',
                '''def _fetch(url: str, target: Path, timeout: int) -> Path:
    received = 0
    next_report = PROGRESS_EVERY
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(1 << 20):
                handle.write(chunk)
                received += len(chunk)
                if received >= next_report:
                    log.info("%s: %d MiB so far", target.name, received >> 20)
                    next_report += PROGRESS_EVERY
    return target


def download(url: str, target: Path, timeout: int = 60) -> Path:
    if urlparse(url).scheme != "https":
        raise ValueError("only https URLs are accepted")
    target.parent.mkdir(parents=True, exist_ok=True)
    last: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            return _fetch(url, target, timeout)
        except (requests.ConnectionError, requests.Timeout) as error:
            last = error
            delay = BACKOFF_SECONDS**attempt
            log.warning("download of %s failed (%s), attempt %d of %d, waiting %.0fs", url, error, attempt, RETRIES, delay)
            time.sleep(delay)
    raise RuntimeError(f"giving up on {url} after {RETRIES} attempts") from last
''',
            ),
        ),
        "datahub/staging.py": patch(
            '''"""Temporary folders for import jobs."""
import shutil
import tempfile
from pathlib import Path

ROOT = Path("/var/lib/datahub/tmp")


def make_tmpdir(prefix: str) -> Path:
    ROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix + "-", dir=ROOT))


def remove(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
''',
            (
                '''import shutil
import tempfile
from pathlib import Path

ROOT = Path("/var/lib/datahub/tmp")


def make_tmpdir(prefix: str) -> Path:
    ROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix + "-", dir=ROOT))


def remove(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
''',
                '''import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STAGING_ROOT = Path("/var/lib/datahub/staging")


def staging_dir(job_id: str) -> Path:
    STAGING_ROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{job_id}-", dir=STAGING_ROOT))


@contextmanager
def staged(job_id: str) -> Iterator[Path]:
    path = staging_dir(job_id)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
''',
            ),
        ),
        "datahub/jobs.py": patch(
            '''"""Import job: download an archive, unpack it, register the dataset."""
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import registry
from .archive import unpack
from .download import download
from .staging import make_tmpdir, remove

log = logging.getLogger(__name__)

DATA_ROOT = Path("/srv/datasets")


@dataclass
class ImportJob:
    name: str
    url: str
    sha256: str | None = None


def run_import(job: ImportJob) -> Path:
    tmp = make_tmpdir(job.name)
    try:
        archive = download(job.url, tmp / "archive.tar.gz")
        unpacked = tmp / "data"
        names = unpack(archive, unpacked, job.sha256)
        target = DATA_ROOT / job.name
        shutil.move(str(unpacked), str(target))
        registry.register(job.name, target, len(names))
        return target
    finally:
        remove(tmp)
''',
            (
                '''import logging
import shutil
from dataclasses import dataclass
''',
                '''import logging
import re
import shutil
import uuid
from dataclasses import dataclass, field
''',
            ),
            (
                "from .staging import make_tmpdir, remove\n",
                "from .staging import staged\n",
            ),
            (
                '''DATA_ROOT = Path("/srv/datasets")


@dataclass
class ImportJob:
    name: str
    url: str
    sha256: str | None = None


def run_import(job: ImportJob) -> Path:
    tmp = make_tmpdir(job.name)
    try:
        archive = download(job.url, tmp / "archive.tar.gz")
        unpacked = tmp / "data"
        names = unpack(archive, unpacked, job.sha256)
        target = DATA_ROOT / job.name
        shutil.move(str(unpacked), str(target))
        registry.register(job.name, target, len(names))
        return target
    finally:
        remove(tmp)
''',
                '''DATA_ROOT = Path("/srv/datasets")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
SHA256_RE = re.compile(r"[0-9a-fA-F]{64}")


@dataclass
class ImportJob:
    name: str
    url: str
    sha256: str | None = None
    job_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        if not NAME_RE.fullmatch(self.name):
            raise ValueError(f"invalid dataset name: {self.name!r}")
        if self.sha256 is not None and not SHA256_RE.fullmatch(self.sha256):
            raise ValueError("sha256 must be 64 hex characters")

    @classmethod
    def from_request(cls, payload: dict) -> "ImportJob":
        return cls(name=str(payload["name"]), url=str(payload["url"]), sha256=payload.get("sha256"))


def run_import(job: ImportJob) -> Path:
    with staged(job.job_id) as tmp:
        archive = download(job.url, tmp / "archive.tar.gz")
        unpacked = tmp / "data"
        names = unpack(archive, unpacked, job.sha256)
        target = DATA_ROOT / job.name
        shutil.move(str(unpacked), str(target))
        registry.register(job.name, target, len(names))
    log.info("job %s imported %s (%d files)", job.job_id, job.name, len(names))
    return target
''',
            ),
        ),
        "pyproject.toml": patch(
            '''[project]
name = "datahub"
version = "0.8.2"
requires-python = ">=3.10"
dependencies = [
  "fastapi>=0.110",
  "requests>=2.31",
]

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.ruff]
target-version = "py310"
line-length = 110
''',
            ('requires-python = ">=3.10"', 'requires-python = ">=3.12"'),
            ('version = "0.8.2"', 'version = "0.9.0"'),
            ('target-version = "py310"', 'target-version = "py312"'),
            ('line-length = 110', 'line-length = 120'),
        ),
        "tests/test_archive.py": patch(
            r'''import hashlib
import tarfile
from pathlib import Path

import pytest

from datahub.archive import sha256_of, unpack


def make_archive(tmp_path: Path) -> Path:
    source = tmp_path / "src"
    source.mkdir()
    (source / "train.jsonl").write_text('{"text": "hello"}')
    (source / "meta.json").write_text("{}")
    archive = tmp_path / "data.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source / "train.jsonl", arcname="train.jsonl")
        tar.add(source / "meta.json", arcname="meta.json")
    return archive


def test_unpack_extracts_files(tmp_path):
    archive = make_archive(tmp_path)
    names = unpack(archive, tmp_path / "out")
    assert sorted(names) == ["meta.json", "train.jsonl"]
    assert (tmp_path / "out" / "train.jsonl").read_text() == '{"text": "hello"}'


def test_unpack_accepts_the_right_checksum(tmp_path):
    archive = make_archive(tmp_path)
    unpack(archive, tmp_path / "out", expected_sha256=sha256_of(archive).upper())


def test_unpack_rejects_wrong_checksum(tmp_path):
    archive = make_archive(tmp_path)
    wrong = hashlib.sha256(b"other").hexdigest()
    with pytest.raises(ValueError):
        unpack(archive, tmp_path / "out", expected_sha256=wrong)
''',
            (
                '''def test_unpack_accepts_the_right_checksum(tmp_path):''',
                '''def test_unpack_keeps_nested_folders(tmp_path):
    source = tmp_path / "src"
    (source / "shards").mkdir(parents=True)
    (source / "shards" / "part-0.jsonl").write_text("{}")
    archive = tmp_path / "nested.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source / "shards", arcname="shards")
    names = unpack(archive, tmp_path / "out")
    assert "shards/part-0.jsonl" in names
    assert (tmp_path / "out" / "shards" / "part-0.jsonl").exists()


def test_unpack_accepts_the_right_checksum(tmp_path):''',
            ),
        ),
    },
    [
        bug(
            "datahub/archive.py",
            "tar.extractall(dest)",
            "the archive is unpacked with a plain extractall, no extraction filter and no per-member check, after the old path and symlink validation was deleted",
            ["extractall", "path traversal", "filter=", "data filter", "symlink", "absolute path", "zip slip"],
            "high",
            "Entries with absolute paths, .. components or symlinks in an archive fetched from a requester-supplied URL are written outside dest (the sha256 comes from the same requester), overwriting files of the service.",
        )
    ],
)

case(
    "clean-safe-model-loading",
    {
        "modelhub/policy.py": (
            "",
            '''"""What the model hub wrapper is willing to load: which organisations, which revisions."""
from __future__ import annotations

import re

ALLOWED_ORGS = frozenset({"acme-lab", "acme-evals", "open-weights-mirror"})
REPO_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
REVISION_RE = re.compile(r"[0-9a-f]{40}")

# commit hashes of the revisions that were reviewed by hand
PINNED_REVISIONS = {
    "acme-lab/chat-7b-instruct": "0123456789abcdef0123456789abcdef01234567",
    "acme-lab/code-7b": "89abcdef0123456789abcdef0123456789abcdef",
}


class PolicyError(ValueError):
    """The repo or revision is not something the hub wrapper may load."""


def check_repo(repo_id: str) -> str:
    if not REPO_ID_RE.fullmatch(repo_id):
        raise PolicyError(f"not a valid repo id: {repo_id!r}")
    org = repo_id.split("/", 1)[0]
    if org not in ALLOWED_ORGS:
        raise PolicyError(f"organisation {org!r} is not on the allow-list")
    return repo_id


def check_revision(revision: str) -> str:
    if not REVISION_RE.fullmatch(revision):
        raise PolicyError("revision must be a full 40 character commit hash, not a branch or tag")
    return revision


def revision_for(repo_id: str, revision: str | None = None) -> str:
    """The revision asked for, or the reviewed pin of the repo. Never a branch name."""
    check_repo(repo_id)
    chosen = revision or PINNED_REVISIONS.get(repo_id)
    if chosen is None:
        raise PolicyError(f"no pinned revision for {repo_id}, pass a reviewed commit hash")
    return check_revision(chosen)
''',
        ),
        "modelhub/loader.py": patch(
            '''"""Load language models for evaluation and serving."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedModel:
    repo_id: str
    model: object
    tokenizer: object


def load_causal_lm(repo_id: str, device_map: str = "auto") -> LoadedModel:
    log.info("loading %s", repo_id)
    tokenizer = AutoTokenizer.from_pretrained(repo_id)
    model = AutoModelForCausalLM.from_pretrained(repo_id, torch_dtype=torch.bfloat16, device_map=device_map)
    model.eval()
    return LoadedModel(repo_id, model, tokenizer)
''',
            (
                '''"""Load language models for evaluation and serving."""''',
                '''"""Load language models for evaluation and serving: allow-listed organisations, pinned revisions, no remote code."""''',
            ),
            (
                '''log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedModel:
    repo_id: str
    model: object
    tokenizer: object


def load_causal_lm(repo_id: str, device_map: str = "auto") -> LoadedModel:
    log.info("loading %s", repo_id)
    tokenizer = AutoTokenizer.from_pretrained(repo_id)
    model = AutoModelForCausalLM.from_pretrained(repo_id, torch_dtype=torch.bfloat16, device_map=device_map)
    model.eval()
    return LoadedModel(repo_id, model, tokenizer)
''',
                '''from .policy import check_repo, revision_for

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedModel:
    repo_id: str
    revision: str
    model: object
    tokenizer: object


def load_causal_lm(repo_id: str, revision: str | None = None, device_map: str = "auto") -> LoadedModel:
    check_repo(repo_id)
    pinned = revision_for(repo_id, revision)
    log.info("loading %s at %s", repo_id, pinned[:12])
    tokenizer = AutoTokenizer.from_pretrained(repo_id, revision=pinned, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        repo_id,
        revision=pinned,
        trust_remote_code=False,
        use_safetensors=True,
        torch_dtype=torch.bfloat16,
        device_map=device_map,
    )
    model.eval()
    return LoadedModel(repo_id, pinned, model, tokenizer)
''',
            ),
        ),
        "modelhub/fetch.py": patch(
            '''"""Download model files from the Hub."""
from __future__ import annotations

from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download


def fetch_model(repo_id: str, cache_dir: Path) -> Path:
    return Path(snapshot_download(repo_id, cache_dir=cache_dir))


def fetch_file(repo_id: str, filename: str, cache_dir: Path) -> Path:
    return Path(hf_hub_download(repo_id, filename, cache_dir=cache_dir))
''',
            (
                '''from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download


def fetch_model(repo_id: str, cache_dir: Path) -> Path:
    return Path(snapshot_download(repo_id, cache_dir=cache_dir))


def fetch_file(repo_id: str, filename: str, cache_dir: Path) -> Path:
    return Path(hf_hub_download(repo_id, filename, cache_dir=cache_dir))
''',
                '''from pathlib import Path, PurePosixPath

from huggingface_hub import hf_hub_download, snapshot_download

from .policy import PolicyError, check_repo, revision_for

ALLOW_PATTERNS = ["*.safetensors", "*.json", "tokenizer*"]


def fetch_model(repo_id: str, cache_dir: Path, revision: str | None = None) -> Path:
    check_repo(repo_id)
    pinned = revision_for(repo_id, revision)
    folder = snapshot_download(repo_id, revision=pinned, allow_patterns=ALLOW_PATTERNS, cache_dir=cache_dir)
    return Path(folder)


def fetch_file(repo_id: str, filename: str, cache_dir: Path, revision: str | None = None) -> Path:
    check_repo(repo_id)
    wanted = PurePosixPath(filename)
    if wanted.is_absolute() or ".." in wanted.parts or not wanted.parts:
        raise PolicyError(f"not a file inside the repo: {filename!r}")
    pinned = revision_for(repo_id, revision)
    return Path(hf_hub_download(repo_id, filename, revision=pinned, cache_dir=cache_dir))
''',
            ),
        ),
        "modelhub/checkpoints.py": patch(
            '''"""Read checkpoint files into tensors."""
from __future__ import annotations

from pathlib import Path

import torch
from safetensors.torch import load_file


def load_state(path: Path) -> dict[str, torch.Tensor]:
    if path.suffix == ".safetensors":
        return load_file(str(path), device="cpu")
    return torch.load(path, map_location="cpu")
''',
            (
                '''"""Read checkpoint files into tensors."""''',
                '''"""Read checkpoint files into tensors: safetensors by default, legacy pickle files only through the restricted loader."""''',
            ),
            (
                '''def load_state(path: Path) -> dict[str, torch.Tensor]:
    if path.suffix == ".safetensors":
        return load_file(str(path), device="cpu")
    return torch.load(path, map_location="cpu")
''',
                '''LEGACY_SUFFIXES = {".pt", ".pth", ".bin"}


def _tensors_only(state: object, path: Path) -> dict[str, torch.Tensor]:
    if not isinstance(state, dict):
        raise ValueError(f"{path.name}: not a state dict")
    odd = [name for name, value in state.items() if not isinstance(value, torch.Tensor)]
    if odd:
        raise ValueError(f"{path.name}: entries that are not tensors: {odd[:3]}")
    return state


def load_state(path: Path) -> dict[str, torch.Tensor]:
    suffix = path.suffix.lower()
    if suffix == ".safetensors":
        return load_file(str(path), device="cpu")
    if suffix in LEGACY_SUFFIXES:
        state = torch.load(path, map_location="cpu", weights_only=True)
        return _tensors_only(state, path)
    raise ValueError(f"unsupported checkpoint format: {path.name}")
''',
            ),
        ),
        "modelhub/archives.py": patch(
            '''"""Unpack dataset archives that were downloaded for evaluation."""
from __future__ import annotations

import hashlib
import tarfile
from pathlib import Path


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def unpack(archive: Path, dest: Path, expected_sha256: str) -> list[str]:
    if sha256_of(archive) != expected_sha256:
        raise ValueError(f"checksum mismatch for {archive.name}")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        tar.extractall(dest)
    return names
''',
            (
                '''import hashlib
import tarfile
from pathlib import Path
''',
                '''import hashlib
import hmac
import re
import tarfile
from pathlib import Path

MAX_ARCHIVE_BYTES = 8 << 30
MAX_UNPACKED_BYTES = 32 << 30
MAX_MEMBERS = 10_000
SHA256_RE = re.compile(r"[0-9a-f]{64}")
''',
            ),
            (
                '''def unpack(archive: Path, dest: Path, expected_sha256: str) -> list[str]:
    if sha256_of(archive) != expected_sha256:
        raise ValueError(f"checksum mismatch for {archive.name}")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        tar.extractall(dest)
    return names
''',
                '''def unpack(archive: Path, dest: Path, expected_sha256: str) -> list[str]:
    """Unpack a tar archive listed in the reviewed manifest. The checksum comes from the manifest, not the download."""
    expected = expected_sha256.lower()
    if not SHA256_RE.fullmatch(expected):
        raise ValueError("expected_sha256 must be 64 hex characters")
    if archive.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError(f"{archive.name} is larger than {MAX_ARCHIVE_BYTES} bytes")
    if not hmac.compare_digest(sha256_of(archive), expected):
        raise ValueError(f"checksum mismatch for {archive.name}")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        if len(members) > MAX_MEMBERS:
            raise ValueError(f"{archive.name} has more than {MAX_MEMBERS} entries")
        if sum(member.size for member in members) > MAX_UNPACKED_BYTES:
            raise ValueError(f"{archive.name} unpacks to more than {MAX_UNPACKED_BYTES} bytes")
        tar.extractall(dest, members=members, filter="data")
    return [member.name for member in members]
''',
            ),
        ),
        "tests/test_modelhub.py": (
            "",
            r'''import hashlib
import tarfile
from pathlib import Path
from unittest import mock

import pytest
import torch

from modelhub import archives, checkpoints, fetch, loader
from modelhub.policy import PINNED_REVISIONS, PolicyError, check_repo, check_revision, revision_for

REPO = "acme-lab/chat-7b-instruct"
PIN = PINNED_REVISIONS[REPO]


def test_repo_must_be_on_the_allow_list():
    assert check_repo(REPO) == REPO
    with pytest.raises(PolicyError):
        check_repo("some-user/tiny-chat")
    with pytest.raises(PolicyError):
        check_repo("acme-lab")


def test_revision_must_be_a_full_commit_hash():
    assert check_revision(PIN) == PIN
    for bad in ("main", "v1.0", PIN[:12], PIN + "0", PIN.upper()):
        with pytest.raises(PolicyError):
            check_revision(bad)


def test_revision_defaults_to_the_reviewed_pin():
    assert revision_for(REPO) == PIN
    with pytest.raises(PolicyError):
        revision_for("acme-evals/unpinned-model")


def test_loader_pins_the_revision_and_refuses_remote_code():
    with mock.patch.object(loader, "AutoModelForCausalLM") as lm, mock.patch.object(loader, "AutoTokenizer") as tok:
        loaded = loader.load_causal_lm(REPO)
    kwargs = lm.from_pretrained.call_args.kwargs
    assert kwargs["revision"] == PIN
    assert kwargs["trust_remote_code"] is False
    assert kwargs["use_safetensors"] is True
    assert tok.from_pretrained.call_args.kwargs["revision"] == PIN
    assert loaded.revision == PIN


def test_loader_refuses_other_organisations():
    with mock.patch.object(loader, "AutoModelForCausalLM") as lm:
        with pytest.raises(PolicyError):
            loader.load_causal_lm("some-user/tiny-chat", revision=PIN)
    lm.from_pretrained.assert_not_called()


def test_fetch_model_downloads_weights_and_metadata_only(tmp_path):
    with mock.patch.object(fetch, "snapshot_download", return_value=str(tmp_path)) as download:
        assert fetch.fetch_model(REPO, tmp_path) == tmp_path
    kwargs = download.call_args.kwargs
    assert kwargs["allow_patterns"] == ["*.safetensors", "*.json", "tokenizer*"]
    assert kwargs["revision"] == PIN


@pytest.mark.parametrize("name", ["/etc/passwd", "../other/model.safetensors", ""])
def test_fetch_file_stays_inside_the_repo(tmp_path, name):
    with mock.patch.object(fetch, "hf_hub_download") as download:
        with pytest.raises(PolicyError):
            fetch.fetch_file(REPO, name, tmp_path)
    download.assert_not_called()


def test_legacy_checkpoints_use_weights_only(tmp_path):
    with mock.patch.object(checkpoints.torch, "load", return_value={"w": torch.zeros(1)}) as load:
        state = checkpoints.load_state(tmp_path / "old.pt")
    assert load.call_args.kwargs["weights_only"] is True
    assert list(state) == ["w"]


def test_legacy_checkpoint_with_non_tensors_is_refused(tmp_path):
    with mock.patch.object(checkpoints.torch, "load", return_value={"w": torch.zeros(1), "config": {"lr": 1}}):
        with pytest.raises(ValueError):
            checkpoints.load_state(tmp_path / "old.bin")


def test_unknown_checkpoint_suffix_is_refused(tmp_path):
    with pytest.raises(ValueError):
        checkpoints.load_state(tmp_path / "model.onnx")


def make_archive(tmp_path: Path) -> Path:
    source = tmp_path / "train.jsonl"
    source.write_text("{}")
    archive = tmp_path / "data.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, arcname="train.jsonl")
    return archive


def test_unpack_checks_the_manifest_checksum(tmp_path):
    archive = make_archive(tmp_path)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archives.unpack(archive, tmp_path / "out", digest) == ["train.jsonl"]
    with pytest.raises(ValueError):
        archives.unpack(archive, tmp_path / "out2", "0" * 64)
    with pytest.raises(ValueError):
        archives.unpack(archive, tmp_path / "out3", "not-a-digest")


def test_unpack_enforces_the_size_limit(tmp_path, monkeypatch):
    archive = make_archive(tmp_path)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    monkeypatch.setattr(archives, "MAX_UNPACKED_BYTES", 1)
    with pytest.raises(ValueError):
        archives.unpack(archive, tmp_path / "out", digest)
''',
        ),
    },
    [],
)


def check():
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    for c in CASES:
        name = c["name"]
        assert 2 <= len(c["files"]) <= 6, (name, "files", len(c["files"]))
        size = changed_lines(c)
        assert 80 <= size <= 400, (name, "changed lines", size)
        for path, pair in c["files"].items():
            assert isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(t, str) for t in pair), (name, path)
            assert pair[0] != pair[1], (name, path, "file unchanged")
        for b in c["bugs"]:
            assert b["file"] in c["files"], (name, b["file"])
            before, after = c["files"][b["file"]]
            hits = [line for line in after.splitlines() if b["at"] in line]
            assert len(hits) == 1, (name, b["at"], "must be in exactly one line of the new file", len(hits))
            assert hits[0] not in before.splitlines(), (name, b["at"], "faulty line must be new in the PR")
            assert b["severity"] in SEVERITIES, (name, b["severity"])
            assert b["explanation"].strip() and "\n" not in b["explanation"], (name, "explanation")
            assert 3 <= len(b["words"]) <= 8, (name, "use 3-8 words", b["words"])
            for word in b["words"]:
                assert len(word) >= 4 and word.lower() == word, (name, "word too short or not lower case", word)
                assert word not in GENERIC, (name, "generic word", word)


def stats():
    bugs = sum(len(c["bugs"]) for c in CASES)
    clean = sum(not c["bugs"] for c in CASES)
    sizes = sorted(changed_lines(c) for c in CASES)
    return (f"{len(CASES)} cases, {bugs} planted bugs in {len(CASES) - clean} PRs, {clean} clean; changed lines "
            f"min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
            f"files per PR {min(len(c['files']) for c in CASES)}-{max(len(c['files']) for c in CASES)}")


if __name__ == "__main__":
    check()
    print(stats())
    for c in CASES:
        print(f"  {c['name']}: {len(c['files'])} files, {changed_lines(c)} changed lines, {len(c['bugs'])} bugs")
