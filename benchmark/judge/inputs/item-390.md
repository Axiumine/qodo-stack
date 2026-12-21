# Judge input item-390

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-390.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: shop/wizard/forms.py
lines: 21
header: Validator No-op
content:
`validators.InputRequired()` is a no-op for `BooleanField`: WTForms' `InputRequired` explicitly returns without raising when the field type is `BooleanField` and the value is falsy. An order can therefore be placed with the terms box unchecked, so the "I accept the terms of sale" gate is never enforced. Use `DataRequired()` (or `Optional()` plus an explicit check) instead.

--- R02 ---
file: shop/wizard/state.py
lines: 27-31
header: Security Vulnerability
content:
The wizard state is deserialized using pickle.loads, which can be exploited to execute arbitrary code if an attacker supplies a malicious state string.

--- R03 ---
file: shop/wizard/views.py
lines: 50-54
header: Price Tampering
content:
The confirm step re-validates only `subtotal` against the cart; `state.shipping_cost` is taken from the client-supplied state blob and passed to `place_order` as-is. A user who edits the hidden `state` value (or simply replays a step-2 request with a modified payload) can set `shipping_cost` to `0.00` and check out with free shipping. Recompute the shipping cost server-side from the stored country/method before placing the order.

--- R04 ---
file: shop/wizard/state.py
lines: 27-31
header: Remote Code Execution
content:
`decode_state` runs `pickle.loads` on data taken straight from the `state` hidden form field, which is fully attacker controlled. Any unauthenticated visitor can craft a malicious pickle (base64-encoded) and POST it to `/checkout/shipping` or `/checkout/confirm`, and the payload executes during deserialization — before the `isinstance(state, WizardState)` check on the next line ever runs. The previous implementation used JSON, so this is a regression introduced here. The state must be serialized with a non-executable format (e.g. JSON with explicit Decimal/datetime conversion) and/or signed with a server-side secret; never unpickle client input.

=== END OF REMARKS ===
