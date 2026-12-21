# Judge input item-208

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-208.json. Use only this file and the rubric.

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


## File: 'billing/invoice.py'

@@ -0,0 +1,67 @@
__new hunk__
1 +"""Invoice lines, totals and page layout."""
2 +from dataclasses import dataclass
3 +
4 +from billing.tax import VAT_RATES, vat_cents
5 +
6 +LINES_PER_PAGE = 18
7 +MAX_QUANTITY = 100_000
8 +MAX_UNIT_CENTS = 100_000_000
9 +
10 +
11 +@dataclass(frozen=True)
12 +class Line:
13 +    description: str
14 +    quantity: int
15 +    unit_cents: int
16 +    vat_class: str
17 +
18 +    @property
19 +    def net_cents(self) -> int:
20 +        return self.quantity * self.unit_cents
21 +
22 +    @property
23 +    def vat_cents(self) -> int:
24 +        return vat_cents(self.net_cents, VAT_RATES[self.vat_class])
25 +
26 +
27 +@dataclass(frozen=True)
28 +class Totals:
29 +    net_cents: int
30 +    vat_cents: int
31 +    gross_cents: int
32 +
33 +
34 +def validate_line(line: Line) -> None:
35 +    if not line.description.strip():
36 +        raise ValueError("a line needs a description")
37 +    if not 1 <= line.quantity <= MAX_QUANTITY:
38 +        raise ValueError(f"quantity must be between 1 and {MAX_QUANTITY}")
39 +    if not 0 <= line.unit_cents <= MAX_UNIT_CENTS:
40 +        raise ValueError(f"unit price must be between 0 and {MAX_UNIT_CENTS} cents")
41 +    if line.vat_class not in VAT_RATES:
42 +        raise ValueError(f"unknown VAT class: {line.vat_class!r}")
43 +
44 +
45 +def totals(lines: list[Line]) -> Totals:
46 +    if not lines:
47 +        raise ValueError("an invoice needs at least one line")
48 +    for line in lines:
49 +        validate_line(line)
50 +    net = sum(line.net_cents for line in lines)
51 +    vat = sum(line.vat_cents for line in lines)
52 +    return Totals(net_cents=net, vat_cents=vat, gross_cents=net + vat)
53 +
54 +
55 +def vat_summary(lines: list[Line]) -> dict[str, int]:
56 +    """VAT per class, for the summary box at the bottom of the invoice."""
57 +    summary: dict[str, int] = {}
58 +    for line in lines:
59 +        validate_line(line)
60 +        summary[line.vat_class] = summary.get(line.vat_class, 0) + line.vat_cents
61 +    return summary
62 +
63 +
64 +def page_count(lines: list[Line]) -> int:
65 +    if not lines:
66 +        raise ValueError("an invoice needs at least one line")
67 +    return (len(lines) + LINES_PER_PAGE - 1) // LINES_PER_PAGE


## File: 'billing/money.py'

@@ -0,0 +1,21 @@
__new hunk__
1 +"""Parsing and display of euro amounts; everywhere else amounts are integer cents."""
2 +import re
3 +from decimal import ROUND_HALF_UP, Decimal
4 +
5 +CENT = Decimal("0.01")
6 +AMOUNT = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,4})?")
7 +
8 +
9 +def parse_amount(text: str) -> int:
10 +    """Price field text -> cents: '12.345' -> 1235 (half up), '7' -> 700."""
11 +    cleaned = text.strip()
12 +    if not AMOUNT.fullmatch(cleaned):
13 +        raise ValueError(f"not an amount: {text!r}")
14 +    amount = Decimal(cleaned).quantize(CENT, rounding=ROUND_HALF_UP)
15 +    return int(amount * 100)
16 +
17 +
18 +def format_eur(cents: int) -> str:
19 +    """123456 -> '€ 1,234.56'."""
20 +    sign = "-" if cents < 0 else ""
21 +    return f"{sign}€ {abs(cents) / 100:,.2f}"


## File: 'billing/tax.py'

@@ -0,0 +1,15 @@
__new hunk__
1 +"""VAT of invoice lines. Rates are in basis points, amounts in integer cents."""
2 +
3 +VAT_RATES = {"standard": 2200, "reduced": 1000, "super_reduced": 400, "exempt": 0}
4 +
5 +
6 +def vat_cents(net_cents: int, rate_bp: int) -> int:
7 +    """VAT of one line, in cents (rounding rule: docs/billing/vat.md)."""
8 +    if net_cents < 0:
9 +        raise ValueError("net amount cannot be negative")
10 +    return net_cents * rate_bp // 10_000
11 +
12 +
13 +def rate_label(rate_bp: int) -> str:
14 +    """2200 -> '22%', 550 -> '5.5%'."""
15 +    return f"{rate_bp / 100:g}%"


## File: 'tests/test_invoice.py'

@@ -0,0 +1,59 @@
__new hunk__
1 +import pytest
2 +
3 +from billing.invoice import Line, page_count, totals, vat_summary
4 +from billing.money import format_eur, parse_amount
5 +from billing.tax import rate_label, vat_cents
6 +
7 +
8 +def test_vat_of_a_line():
9 +    assert vat_cents(10_000, 2200) == 2200
10 +    assert vat_cents(2000, 1000) == 200
11 +    assert vat_cents(0, 2200) == 0
12 +    assert vat_cents(5000, 0) == 0
13 +
14 +
15 +def test_vat_refuses_negative_amounts():
16 +    with pytest.raises(ValueError):
17 +        vat_cents(-1, 2200)
18 +
19 +
20 +def test_totals_add_line_vat():
21 +    lines = [Line("Widget", 2, 1500, "standard"), Line("Manual", 1, 2000, "reduced")]
22 +    assert totals(lines).net_cents == 5000
23 +    assert totals(lines).vat_cents == 860
24 +    assert totals(lines).gross_cents == 5860
25 +    assert vat_summary(lines) == {"standard": 660, "reduced": 200}
26 +
27 +
28 +@pytest.mark.parametrize(
29 +    "line",
30 +    [Line(" ", 1, 100, "standard"), Line("x", 0, 100, "standard"), Line("x", 1, -1, "standard"), Line("x", 1, 1, "luxury")],
31 +)
32 +def test_invalid_lines_are_refused(line):
33 +    with pytest.raises(ValueError):
34 +        totals([line])
35 +
36 +
37 +def test_an_empty_invoice_is_refused():
38 +    with pytest.raises(ValueError):
39 +        totals([])
40 +
41 +
42 +@pytest.mark.parametrize(("count", "pages"), [(1, 1), (18, 1), (19, 2), (36, 2), (37, 3)])
43 +def test_page_count(count, pages):
44 +    assert page_count([Line("x", 1, 100, "standard")] * count) == pages
45 +
46 +
47 +def test_parse_amount_rounds_half_up_to_the_cent():
48 +    assert parse_amount("12.345") == 1235
49 +    assert parse_amount("0.005") == 1
50 +    assert parse_amount(" 7 ") == 700
51 +    with pytest.raises(ValueError):
52 +        parse_amount("12,34")
53 +
54 +
55 +def test_display_helpers():
56 +    assert format_eur(123456) == "€ 1,234.56"
57 +    assert format_eur(-5) == "-€ 0.05"
58 +    assert rate_label(2200) == "22%"
59 +    assert rate_label(550) == "5.5%"


## File: 'docs/billing/vat.md'

@@ -0,0 +1,11 @@
__new hunk__
1 +# VAT on invoices
2 +
3 +- Rates are stored in basis points: standard 22% (`2200`), reduced 10% (`1000`), super-reduced 4% (`400`),
4 +  exempt (`0`).
5 +- Amounts are integer cents. The price field accepts up to four decimals with a dot (`12.3456`); the value is
6 +  rounded half up to the cent when it is read.
7 +- **Rounding rule:** the VAT of each line is `net × rate`, rounded half up to the cent (half a cent goes up).
8 +  The VAT of the invoice is the sum of the line VAT, and the summary box shows the same sums per rate, so the
9 +  two always agree.
10 +- Pages hold 18 lines; the page count is the number of lines divided by 18, rounded up.
11 +- Euro amounts are only turned into decimal text for display (`format_eur`).
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: billing/tax.py
lines: 10
header: Rounding Bug
content:
`vat_cents` uses floor division (`net_cents * rate_bp // 10_000`), which truncates the fractional cent instead of rounding half up. This contradicts both the function's own docstring (which points at `docs/billing/vat.md`) and that document's stated rule "rounded half up to the cent (half a cent goes up)". Any line whose VAT has a fractional part of 0.5 cents or more is under-reported by one cent: e.g. `vat_cents(25, 2200)` returns 5 instead of 6 (25 x 22% = 5.5 cents), and `vat_cents(45, 2200)` returns 9 instead of 10. Since `totals()` and `vat_summary()` both derive from this function, invoice VAT and the summary box will be systematically one cent low on those lines. No test exercises a half-cent case, so the suite passes despite the mismatch.

--- R02 ---
file: billing/tax.py
lines: 6-10
header: VAT rounding
content:
The docs specify half-up rounding, but `vat_cents` uses floor division. For a 25-cent line at standard 22%, VAT should be 6 cents but is 5; for a 5-cent line at reduced 10%, it should be 1 cent but is 0. This understates VAT on invoices.

--- R03 ---
file: billing/tax.py
lines: 10
header: Incorrect Rounding
content:
The doc (docs/billing/vat.md) specifies that line VAT is "rounded half up to the cent (half a cent goes up)", but `vat_cents` uses integer floor division (`//`), which truncates. Any line whose exact VAT has a fractional part of 0.5 cents or more is rounded down instead of up. For example, `vat_cents(3, 2200)` computes `3 * 2200 // 10000 = 0`, but the exact value is 0.66 cents, which half-up should round to 1. The existing tests only use values that divide evenly, so this is not caught.

--- R04 ---
file: billing/tax.py
lines: 10
header: Rounding Bug
content:
`vat_cents` uses floor division, but the docstring and `docs/billing/vat.md` say line VAT is rounded half up to the cent. Any line whose VAT has a fractional cent of 0.5 or more is under-charged by one cent. For example, net 1001 cents at 22% gives 220.22, which is correct. Net 1025 cents at 22% gives 225.5, which floors to 225 where half-up gives 226. Net 999 cents at 10% gives 99.9, which floors to 99 where half-up gives 100. The error goes into the line VAT, the invoice totals and the per-class summary. The tests only use exact values (2200, 200, 660), so they don't catch it.

--- R05 ---
file: billing/tax.py
lines: 10
header: Wrong Rounding
content:
`vat_cents` uses floor division, but the docstring and `docs/billing/vat.md` define the rule as "net x rate, rounded half up to the cent". Any line whose VAT has a fractional part of .5 or more is understated by one cent. For example, a 1025-cent net at 22% is 225.5 cents and returns 225 instead of 226. A 5-cent net at 10% returns 0 instead of 1. The error is per line, so it carries into `totals`, `vat_summary` and the gross amount, and an invoice can be off by up to one cent per line. The tests do not catch it, because every tested net/rate pair divides exactly.

--- R06 ---
file: billing/money.py
lines: 21
header: Float Money
content:
`format_eur` converts the integer cent amount to a float (`abs(cents) / 100`) before formatting. This breaks the integer-cents invariant the module docstring states and loses precision once the value exceeds what a double can represent exactly (roughly 9e15 cents, i.e. totals above ~90 trillion EUR, reachable by summing many lines since `totals()` caps per-line values but not the number of lines), producing a wrong displayed amount. Converting through `Decimal` keeps the display exact and is a one-line change.

=== END OF REMARKS ===
