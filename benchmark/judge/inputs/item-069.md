# Judge input item-069

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-069.json. Use only this file and the rubric.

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


## File: 'shop/wizard/forms.py'

@@ -1,7 +1,7 @@ 
__new hunk__
1  import re
2  
3 +from wtforms import BooleanField, Form, SelectField, StringField, validators
4  
5  POSTCODE = re.compile(r"^[A-Za-z0-9 -]{3,10}$")
6  
7  
__old hunk__
 import re
 
-from wtforms import Form, SelectField, StringField, validators
 
 POSTCODE = re.compile(r"^[A-Za-z0-9 -]{3,10}$")
 
 

@@ -8,10 +8,15 @@ 
__new hunk__
8  class AddressForm(Form):
9      name = StringField("Name", [validators.InputRequired(), validators.Length(max=80)])
10      street = StringField("Street", [validators.InputRequired(), validators.Length(max=120)])
11      city = StringField("City", [validators.InputRequired()])
12      postcode = StringField("Postcode", [validators.Regexp(POSTCODE)])
13 +    country = SelectField("Country", choices=[("IT", "Italy"), ("DE", "Germany"), ("FR", "France"), ("ES", "Spain")])
14  
15  
16  class ShippingForm(Form):
17      method = SelectField("Method", choices=[("standard", "Standard"), ("express", "Express")])
18 +
19 +
20 +class ConfirmForm(Form):
21 +    accept_terms = BooleanField("I accept the terms of sale", [validators.InputRequired()])
22 +    note = StringField("Note for the courier", [validators.Length(max=140)])
__old hunk__
 class AddressForm(Form):
     name = StringField("Name", [validators.InputRequired(), validators.Length(max=80)])
     street = StringField("Street", [validators.InputRequired(), validators.Length(max=120)])
     city = StringField("City", [validators.InputRequired()])
     postcode = StringField("Postcode", [validators.Regexp(POSTCODE)])
-    country = SelectField("Country", choices=[("IT", "Italy"), ("DE", "Germany"), ("FR", "France")])
 
 
 class ShippingForm(Form):
     method = SelectField("Method", choices=[("standard", "Standard"), ("express", "Express")])


## File: 'shop/wizard/state.py'

@@ -0,0 +1,31 @@
__new hunk__
1 +import base64
2 +import pickle
3 +from dataclasses import dataclass, field
4 +from datetime import datetime, timezone
5 +from decimal import Decimal
6 +
7 +
8 +@dataclass
9 +class WizardState:
10 +    """Everything the checkout wizard has collected so far; it travels in a hidden form field between steps."""
11 +
12 +    address: dict = field(default_factory=dict)
13 +    shipping: dict = field(default_factory=dict)
14 +    subtotal: Decimal = Decimal("0.00")
15 +    shipping_cost: Decimal = Decimal("0.00")
16 +    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
17 +
18 +    @property
19 +    def total(self) -> Decimal:
20 +        return self.subtotal + self.shipping_cost
21 +
22 +
23 +def encode_state(state: WizardState) -> str:
24 +    return base64.urlsafe_b64encode(pickle.dumps(state, protocol=4)).decode("ascii")
25 +
26 +
27 +def decode_state(raw: str) -> WizardState:
28 +    state = pickle.loads(base64.urlsafe_b64decode(raw.encode("ascii")))
29 +    if not isinstance(state, WizardState):
30 +        raise ValueError("unexpected wizard state")
31 +    return state


## File: 'shop/wizard/views.py'

@@ -1,38 +1,66 @@ 
__new hunk__
1 +import logging
2 +from decimal import Decimal
3  
4 +from flask import Blueprint, abort, redirect, render_template, request, url_for
5  
6  from shop.cart import current_cart
7  from shop.orders import place_order
8 +from shop.pricing import shipping_cost
9 +from shop.wizard.forms import AddressForm, ConfirmForm, ShippingForm
10 +from shop.wizard.state import WizardState, decode_state, encode_state
11  
12  bp = Blueprint("wizard", __name__, url_prefix="/checkout")
13 +log = logging.getLogger(__name__)
14  
15  
16 +def _load_state() -> WizardState:
17 +    try:
18 +        return decode_state(request.form["state"])
19 +    except (KeyError, ValueError):
20 +        log.info("checkout wizard called without usable state from %s", request.remote_addr)
21 +        abort(400)
22  
23  
24  @bp.route("/address", methods=["GET", "POST"])
25  def address():
26      form = AddressForm(request.form)
27      if request.method == "POST" and form.validate():
28 +        state = WizardState(address=form.data, subtotal=current_cart().subtotal())
29 +        return render_template("wizard/step2.html", form=ShippingForm(), state=encode_state(state), step=2)
30 +    return render_template("wizard/step1.html", form=form, step=1)
31  
32  
33  @bp.route("/shipping", methods=["POST"])
34  def shipping():
35 +    state = _load_state()
36      form = ShippingForm(request.form)
37      if not form.validate():
38 +        return render_template("wizard/step2.html", form=form, state=request.form["state"], step=2)
39 +    state.shipping = form.data
40 +    state.shipping_cost = shipping_cost(state.address["country"], form.method.data)
41 +    return render_template("wizard/step3.html", form=ConfirmForm(), state=encode_state(state), summary=_summary(state), step=3)
42 +
43 +
44 +@bp.route("/confirm", methods=["POST"])
45 +def confirm():
46 +    state = _load_state()
47 +    form = ConfirmForm(request.form)
48 +    if not form.validate():
49 +        return render_template("wizard/step3.html", form=form, state=request.form["state"], summary=_summary(state), step=3)
50 +    cart = current_cart()
51 +    if cart.subtotal() != state.subtotal:
52 +        # the cart changed in another tab while the wizard was open: start over
53 +        return redirect(url_for("wizard.address"))
54 +    order = place_order(cart, state)
55 +    log.info("order %s placed through the wizard, total %s", order.id, state.total)
56      return redirect(url_for("orders.thanks", order_id=order.id))
57 +
58 +
59 +def _summary(state: WizardState) -> dict:
60 +    return {
61 +        "lines": current_cart().lines(),
62 +        "subtotal": state.subtotal,
63 +        "shipping": state.shipping_cost,
64 +        "total": state.total,
65 +        "free_shipping": state.shipping_cost == Decimal("0.00"),
66 +    }
__old hunk__
-import base64
-import json
 
-from flask import Blueprint, redirect, render_template, request, url_for
 
 from shop.cart import current_cart
 from shop.orders import place_order
-from shop.wizard.forms import AddressForm, ShippingForm
 
 bp = Blueprint("wizard", __name__, url_prefix="/checkout")
 
 
-def _pack(data):
-    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
-
-
-def _unpack(raw):
-    return json.loads(base64.urlsafe_b64decode(raw.encode()))
 
 
 @bp.route("/address", methods=["GET", "POST"])
 def address():
     form = AddressForm(request.form)
     if request.method == "POST" and form.validate():
-        state = {"address": form.data}
-        return render_template("wizard/step2.html", form=ShippingForm(), state=_pack(state))
-    return render_template("wizard/step1.html", form=form)
 
 
 @bp.route("/shipping", methods=["POST"])
 def shipping():
-    state = _unpack(request.form["state"])
     form = ShippingForm(request.form)
     if not form.validate():
-        return render_template("wizard/step2.html", form=form, state=request.form["state"])
-    state["shipping"] = form.data
-    order = place_order(current_cart(), state)
     return redirect(url_for("orders.thanks", order_id=order.id))


## File: 'tests/test_wizard.py'

@@ -0,0 +1,45 @@
__new hunk__
1 +from decimal import Decimal
2 +
3 +import pytest
4 +
5 +from shop.wizard.state import WizardState, decode_state, encode_state
6 +
7 +
8 +def sample_state() -> WizardState:
9 +    return WizardState(
10 +        address={"name": "Ada", "street": "Via Roma 1", "city": "Turin", "postcode": "10121", "country": "IT"},
11 +        shipping={"method": "express"},
12 +        subtotal=Decimal("120.50"),
13 +        shipping_cost=Decimal("7.90"),
14 +    )
15 +
16 +
17 +def test_state_round_trip():
18 +    state = sample_state()
19 +    again = decode_state(encode_state(state))
20 +    assert again == state
21 +    assert again.total == Decimal("128.40")
22 +
23 +
24 +def test_rejects_garbage():
25 +    with pytest.raises(Exception):
26 +        decode_state("not-a-state")
27 +
28 +
29 +def test_total_adds_shipping():
30 +    state = WizardState(subtotal=Decimal("10.00"), shipping_cost=Decimal("0.00"))
31 +    assert state.total == Decimal("10.00")
32 +
33 +
34 +def test_confirm_without_state_is_a_bad_request(client):
35 +    response = client.post("/checkout/confirm", data={"accept_terms": "y"})
36 +    assert response.status_code == 400
37 +
38 +
39 +def test_address_step_hands_state_to_step_two(client, cart_with_one_item):
40 +    response = client.post(
41 +        "/checkout/address",
42 +        data={"name": "Ada", "street": "Via Roma 1", "city": "Turin", "postcode": "10121", "country": "IT"},
43 +    )
44 +    assert response.status_code == 200
45 +    assert b'name="state"' in response.data


## File: 'shop/templates/wizard/step2.html'

@@ -1,9 +1,10 @@ 
__new hunk__
1  {% extends "base.html" %}
2  {% block content %}
3 +{% include "wizard/_progress.html" %}
4  <h1>Shipping</h1>
5  <form method="post" action="{{ url_for('wizard.shipping') }}">
6    <input type="hidden" name="state" value="{{ state }}">
7    {{ form.method.label }} {{ form.method() }}
8 +  <button type="submit">Review order</button>
9  </form>
10  {% endblock %}
__old hunk__
 {% extends "base.html" %}
 {% block content %}
 <h1>Shipping</h1>
 <form method="post" action="{{ url_for('wizard.shipping') }}">
   <input type="hidden" name="state" value="{{ state }}">
   {{ form.method.label }} {{ form.method() }}
-  <button type="submit">Place order</button>
 </form>
 {% endblock %}


## File: 'shop/templates/wizard/step3.html'

@@ -0,0 +1,19 @@
__new hunk__
1 +{% extends "base.html" %}
2 +{% block content %}
3 +{% include "wizard/_progress.html" %}
4 +<h1>Review your order</h1>
5 +<table class="summary">
6 +  {% for line in summary.lines %}
7 +  <tr><td>{{ line.name }} x {{ line.quantity }}</td><td>{{ line.total }}</td></tr>
8 +  {% endfor %}
9 +  <tr><td>Subtotal</td><td>{{ summary.subtotal }}</td></tr>
10 +  <tr><td>Shipping</td><td>{% if summary.free_shipping %}free{% else %}{{ summary.shipping }}{% endif %}</td></tr>
11 +  <tr class="total"><td>Total</td><td>{{ summary.total }}</td></tr>
12 +</table>
13 +<form method="post" action="{{ url_for('wizard.confirm') }}">
14 +  <input type="hidden" name="state" value="{{ state }}">
15 +  {{ form.accept_terms() }} {{ form.accept_terms.label }}
16 +  {{ form.note.label }} {{ form.note() }}
17 +  <button type="submit">Place order</button>
18 +</form>
19 +{% endblock %}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (15) ===

--- R01 ---
file: shop/wizard/state.py
lines: 27-31
header: Remote Code Execution
content:
`decode_state` calls `pickle.loads()` on data taken directly from a user-supplied form field (`request.form["state"]`). A crafted pickle payload can execute arbitrary code on the server during deserialization, before the `isinstance` check on line 29 ever runs. The previous implementation used `json`, which is safe for untrusted input. Switching to `pickle` for a value that travels through a hidden HTML form field (and is therefore fully attacker-controllable) is a critical vulnerability. Consider using `json` (the dataclass fields are all JSON-serializable) or a signed/encrypted token scheme.

--- R02 ---
file: shop/wizard/views.py
lines: 16-21
header: Unhandled Errors
content:
`_load_state` only catches `KeyError` and `ValueError`. Malformed or non-ASCII `state` values can raise other exceptions from `decode_state` (e.g. `_pickle.UnpicklingError`, `AttributeError`, `ImportError`, `TypeError`), which turn a bad request into a 500 error page instead of the intended 400. Since the input is entirely untrusted, catch the parse failure broadly here.

--- R03 ---
file: shop/wizard/views.py
lines: 19
header: Error Handling
content:
Malformed pickle data raises `pickle.UnpicklingError`, `EOFError` and other exceptions that are not `ValueError`. A truncated or corrupted `state` that still base64-decodes therefore returns a 500 instead of the intended 400. Whatever decoder replaces pickle should report all invalid input in a way this handler catches.

--- R04 ---
file: shop/wizard/state.py
lines: 23-24
header: Price Tampering
content:
The state is only base64-encoded, with no signature or other integrity check, yet it carries `shipping_cost`, `subtotal` and the address. A user can edit the hidden field before confirming, for example setting `shipping_cost` to zero or negative, or changing the country after shipping was priced. `confirm` compares only `subtotal` with the cart and passes the rest to `place_order`. Replacing pickle alone does not fix this: sign the state (HMAC with the app secret) or recompute prices server-side at confirmation.

--- R05 ---
file: shop/wizard/state.py
lines: 23-31
header: Remote Code Execution
content:
`decode_state` unpickles data that comes straight from the `state` hidden form field, which is fully attacker controlled. Any unauthenticated visitor can craft a malicious pickle (e.g. one whose `__reduce__` runs `os.system`) and POST it to `/checkout/shipping` or `/checkout/confirm` to get arbitrary code execution on the server. The `isinstance` check runs after `pickle.loads`, so it does not help. The previous JSON-based `_pack`/`_unpack` did not have this problem; serialize the wizard state with JSON (or sign it server-side) instead of pickle.

--- R06 ---
file: shop/wizard/forms.py
lines: 13
header: Missing required validator
content:
The `country` SelectField has no `InputRequired()` validator, so a user can submit the address form without selecting a country. The resulting `form.data["country"]` will be `None`, which is stored in `state.address["country"]` and later passed to `shipping_cost(state.address["country"], ...)` in the shipping view, causing a 500 error (or incorrect shipping calculation) for any request that skips the country selection.

--- R07 ---
file: shop/wizard/state.py
lines: 28
header: Unhandled Errors
content:
A `state` value that is valid base64 but a truncated or corrupt pickle raises `pickle.UnpicklingError`, `EOFError` or similar. `_load_state` catches only `KeyError` and `ValueError`, so these requests return a 500 instead of the intended 400. This goes away if pickle is replaced by a format whose decode errors are all handled.

--- R08 ---
file: shop/wizard/state.py
lines: 23-24
header: State Tampering
content:
The state sent to the client is not signed or encrypted, yet it is trusted when it comes back. A user can edit `shipping_cost` (to zero or a negative value) or change `address` after validation. `confirm` only rechecks `subtotal`, so the altered values reach `place_order`. This remains a problem even if pickle is replaced with JSON: sign the state or keep it server-side, and recompute prices on the server.

--- R09 ---
file: shop/wizard/state.py
lines: 27-31
header: Remote Code Execution
content:
`decode_state` runs `pickle.loads` on the hidden `state` field, which the client fully controls. Anyone posting a crafted payload to `/checkout/shipping` or `/checkout/confirm` can execute arbitrary code on the server. The `isinstance` check runs only after the payload has already executed. Use a data-only format such as JSON with explicit conversion of `Decimal` and `datetime`, protected by a signature, or keep the state server-side.

--- R10 ---
file: shop/wizard/views.py
lines: 54
header: Contract Change
content:
`place_order` previously received a dict with `address` and `shipping` keys, but now receives a `WizardState` dataclass, which is not subscriptable. No change to `shop.orders` appears in this PR, so if it still reads `state["address"]`, every order confirmation fails with a `TypeError`. Verify the signature, then either update `place_order` or pass the shape it expects.

--- R11 ---
file: shop/wizard/views.py
lines: 54
header: Lost Input
content:
The confirmation step collects a "Note for the courier", but `form.note.data` is never read. `place_order` receives only the cart and `state`, which does not contain the note, so whatever the customer types is silently discarded. Add it to the state (or pass it explicitly) and make sure the order code stores it.

--- R12 ---
file: shop/wizard/forms.py
lines: 21
header: Validator No-op
content:
`InputRequired` on a `BooleanField` never fires for an unchecked checkbox: WTForms leaves `raw_data` empty when the field is absent from the form data, and `InputRequired` raises `StopValidation` in that case, so validation passes silently. An order can therefore be placed without accepting the terms of sale. Use `DataRequired` (or `Optional` plus an explicit check) so an unchecked box actually fails validation.

--- R13 ---
file: shop/wizard/state.py
lines: 27-28
header: Remote Code Execution
content:
`decode_state` calls `pickle.loads` on the hidden `state` form field, which any client fully controls. A crafted POST to `/checkout/shipping` or `/checkout/confirm` executes arbitrary code on the server. The `isinstance` check runs only after the payload has already executed. Use a data-only format such as JSON with an authenticated signature (e.g. `itsdangerous`), or keep the state server-side.

--- R14 ---
file: shop/wizard/views.py
lines: 46-47
header: Step Bypass
content:
`confirm` does not check that the shipping step was completed. The state embedded in the step 2 page can be posted unchanged to `/checkout/confirm` with `accept_terms`, placing an order with empty `shipping` and a shipping cost of `0.00`. Signing the state alone would not prevent this.

--- R15 ---
file: shop/wizard/views.py
lines: 50-54
header: Untrusted Pricing
content:
`confirm` only re-checks `subtotal` against the cart; `shipping_cost` (and `address`) are taken from the client-supplied state. A user can POST directly to `/checkout/confirm` with the state produced by the address step — that state has `shipping={}` and `shipping_cost=Decimal("0.00")` — and place an order with free shipping, or edit the state to force any shipping price. Recompute the shipping cost server-side from the stored method/country before calling `place_order`.

=== END OF REMARKS ===
