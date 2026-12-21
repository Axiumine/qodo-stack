# Judge input item-491

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-491.json. Use only this file and the rubric.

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


## File: 'billing/render.py'

@@ -0,0 +1,75 @@
__new hunk__
1 +"""Render invoices to PDF: Jinja2 HTML piped through wkhtmltopdf, then moved into the invoice archive."""
2 +from __future__ import annotations
3 +
4 +import html
5 +import os
6 +import re
7 +import shutil
8 +import subprocess
9 +import tempfile
10 +from pathlib import Path
11 +
12 +from jinja2 import Environment, PackageLoader, select_autoescape
13 +
14 +TIMEOUT_SECONDS = 60
15 +UNSAFE = re.compile(r"[^A-Za-z0-9]+")
16 +
17 +env = Environment(loader=PackageLoader("billing", "templates"), autoescape=select_autoescape(["html"]))
18 +
19 +
20 +class RenderError(Exception):
21 +    pass
22 +
23 +
24 +def money(cents: int, currency: str) -> str:
25 +    return f"{cents / 100:,.2f} {currency}"
26 +
27 +
28 +env.filters["money"] = money
29 +
30 +
31 +def notes_html(notes: str | None) -> str:
32 +    return "<br>\n".join(html.escape(line) for line in (notes or "").splitlines())
33 +
34 +
35 +def file_name(invoice_id: int, number: str, customer: str) -> str:
36 +    stem = UNSAFE.sub("-", f"{number}-{customer}").strip("-")[:80]
37 +    return f"{invoice_id}-{stem}.pdf" if stem else f"{invoice_id}.pdf"
38 +
39 +
40 +def archive_root() -> Path:
41 +    return Path(os.environ.get("INVOICE_ARCHIVE_DIR", "/srv/invoices"))
42 +
43 +
44 +def render_html(invoice, lines) -> str:
45 +    template = env.get_template("invoice.html")
46 +    return template.render(invoice=invoice, lines=lines, notes_html=notes_html(invoice.notes))
47 +
48 +
49 +def html_to_pdf(document: str, target: Path) -> None:
50 +    try:
51 +        subprocess.run(
52 +            ["wkhtmltopdf", "--quiet", "--disable-local-file-access", "--encoding", "utf-8", "-", str(target)],
53 +            input=document.encode("utf-8"),
54 +            capture_output=True,
55 +            check=True,
56 +            timeout=TIMEOUT_SECONDS,
57 +        )
58 +    except subprocess.CalledProcessError as error:
59 +        detail = error.stderr.decode("utf-8", "replace").strip()[-500:]
60 +        raise RenderError(f"wkhtmltopdf exited with {error.returncode}: {detail}") from error
61 +    except subprocess.TimeoutExpired as error:
62 +        raise RenderError(f"wkhtmltopdf took longer than {TIMEOUT_SECONDS} s") from error
63 +
64 +
65 +def write_invoice_pdf(invoice_id: int, invoice, lines, root: Path) -> Path:
66 +    folder = root / f"{invoice.issued_on:%Y}"
67 +    folder.mkdir(parents=True, exist_ok=True)
68 +    name = file_name(invoice_id, invoice.number, invoice.customer_name)
69 +    workdir = Path(tempfile.mkdtemp(prefix=".render-", dir=folder))
70 +    try:
71 +        html_to_pdf(render_html(invoice, lines), workdir / name)
72 +        os.replace(workdir / name, folder / name)
73 +    finally:
74 +        shutil.rmtree(workdir, ignore_errors=True)
75 +    return folder / name


## File: 'billing/tasks.py'

@@ -1,7 +1,7 @@ 
__new hunk__
1  import logging
2  
3 +from billing import mailer, render, repository
4  from billing.celery_app import app
5  
6  log = logging.getLogger(__name__)
7  
__old hunk__
 import logging
 
-from billing import mailer, repository
 from billing.celery_app import app
 
 log = logging.getLogger(__name__)
 

@@ -24,8 +24,25 @@ def send_invoice_email(self, invoice_id: int) -> None:
__new hunk__
24              f"invoice {invoice.number} of {invoice.issued_on.isoformat()}:",
25              *rows,
26              f"Total: {invoice.total_cents / 100:.2f} {invoice.currency}",
27              "",
28              invoice.notes or "",
29          ]
30      )
31      mailer.send(invoice.customer_email, f"Invoice {invoice.number}", body)
32 +    render_invoice_pdf.delay(invoice_id)
33 +
34 +
35 +@app.task(bind=True, max_retries=3, default_retry_delay=120)
36 +def render_invoice_pdf(self, invoice_id: int) -> str | None:
37 +    invoice = repository.get_invoice(invoice_id)
38 +    if invoice is None:
39 +        log.warning("invoice %s vanished before its PDF was rendered", invoice_id)
40 +        return None
41 +    lines = repository.list_lines(invoice_id)
42 +    try:
43 +        path = render.write_invoice_pdf(invoice_id, invoice, lines, render.archive_root())
44 +    except render.RenderError as error:
45 +        log.warning("rendering invoice %s failed: %s", invoice_id, error)
46 +        raise self.retry(exc=error)
47 +    log.info("invoice %s rendered to %s", invoice_id, path)
48 +    return str(path)


## File: 'tests/test_render.py'

@@ -0,0 +1,77 @@
__new hunk__
1 +from dataclasses import dataclass
2 +from datetime import date
3 +from pathlib import Path
4 +
5 +import pytest
6 +
7 +from billing import render
8 +
9 +
10 +@dataclass
11 +class Invoice:
12 +    number: str
13 +    customer_name: str
14 +    issued_on: date
15 +    currency: str
16 +    total_cents: int
17 +    notes: str | None = None
18 +
19 +
20 +@dataclass
21 +class Line:
22 +    description: str
23 +    quantity: int
24 +    unit_cents: int
25 +    total_cents: int
26 +
27 +
28 +INVOICE = Invoice("2026-0042", "Müller & <Söhne>", date(2026, 11, 30), "EUR", 123456, "Thanks!\n<b>Pay</b> by 15 Dec")
29 +LINES = [Line("Consulting <senior>", 3, 41152, 123456)]
30 +
31 +
32 +def test_money_formats_integer_cents():
33 +    assert render.money(123456, "EUR") == "1,234.56 EUR"
34 +    assert render.money(5, "CHF") == "0.05 CHF"
35 +    assert render.money(0, "EUR") == "0.00 EUR"
36 +
37 +
38 +def test_notes_are_escaped_line_by_line():
39 +    assert render.notes_html("a < b\nfish & chips") == "a &lt; b<br>\nfish &amp; chips"
40 +    assert render.notes_html(None) == ""
41 +
42 +
43 +def test_html_escapes_customer_data():
44 +    page = render.render_html(INVOICE, LINES)
45 +    assert "Müller &amp; &lt;Söhne&gt;" in page
46 +    assert "Consulting &lt;senior&gt;" in page
47 +    assert "Thanks!<br>\n&lt;b&gt;Pay&lt;/b&gt; by 15 Dec" in page
48 +    assert "<b>" not in page
49 +    assert "1,234.56 EUR" in page
50 +
51 +
52 +def test_file_name_keeps_plain_characters_only():
53 +    assert render.file_name(81, "2026-0042", "Müller & <Söhne>") == "81-2026-0042-M-ller-S-hne.pdf"
54 +    assert render.file_name(82, "", "../../") == "82.pdf"
55 +
56 +
57 +def test_write_moves_the_pdf_into_the_year_folder(tmp_path, monkeypatch):
58 +    def fake_pdf(document, target):
59 +        assert Path(target).is_absolute()
60 +        Path(target).write_bytes(b"%PDF-1.4 fake")
61 +
62 +    monkeypatch.setattr(render, "html_to_pdf", fake_pdf)
63 +    path = render.write_invoice_pdf(81, INVOICE, LINES, tmp_path)
64 +    assert path == tmp_path / "2026" / "81-2026-0042-M-ller-S-hne.pdf"
65 +    assert path.read_bytes() == b"%PDF-1.4 fake"
66 +    assert [p.name for p in (tmp_path / "2026").iterdir()] == [path.name]
67 +
68 +
69 +def test_a_failed_render_leaves_nothing_behind(tmp_path, monkeypatch):
70 +    def failing_pdf(document, target):
71 +        Path(target).write_bytes(b"partial")
72 +        raise render.RenderError("boom")
73 +
74 +    monkeypatch.setattr(render, "html_to_pdf", failing_pdf)
75 +    with pytest.raises(render.RenderError):
76 +        render.write_invoice_pdf(81, INVOICE, LINES, tmp_path)
77 +    assert list((tmp_path / "2026").iterdir()) == []


## File: 'Dockerfile'

@@ -1,5 +1,10 @@ 
__new hunk__
1 +FROM python:3.12-slim-bookworm
2 +RUN apt-get update \
3 +    && apt-get install -y --no-install-recommends wkhtmltopdf fonts-dejavu-core \
4 +    && rm -rf /var/lib/apt/lists/*
5 +ENV INVOICE_ARCHIVE_DIR=/srv/invoices
6 +VOLUME ["/srv/invoices"]
7  WORKDIR /app
8  COPY requirements.txt .
9  RUN pip install --no-cache-dir -r requirements.txt
10  COPY . .
__old hunk__
-FROM python:3.12-slim
 WORKDIR /app
 COPY requirements.txt .
 RUN pip install --no-cache-dir -r requirements.txt
 COPY . .


## File: 'requirements.txt'

@@ -1,3 +1,4 @@
__new hunk__
1  celery==5.4.0
2 +Jinja2==3.1.6
3  psycopg[binary]==3.2.3
4  redis==5.2.1


## File: 'billing/templates/invoice.html'

@@ -0,0 +1,39 @@
__new hunk__
1 +<!DOCTYPE html>
2 +<html lang="en">
3 +<head>
4 +  <meta charset="utf-8">
5 +  <title>Invoice {{ invoice.number }}</title>
6 +  <style>
7 +    body { font-family: "DejaVu Sans", sans-serif; font-size: 11pt; margin: 2cm; }
8 +    table { width: 100%; border-collapse: collapse; margin-top: 1.5em; }
9 +    th, td { padding: 4px 6px; border-bottom: 1px solid #ccc; text-align: left; }
10 +    td.amount, th.amount { text-align: right; }
11 +    .notes { margin-top: 2em; color: #444; }
12 +  </style>
13 +</head>
14 +<body>
15 +  <h1>Invoice {{ invoice.number }}</h1>
16 +  <p>{{ invoice.customer_name }}<br>Issued on {{ invoice.issued_on.isoformat() }}</p>
17 +  <table>
18 +    <thead>
19 +      <tr><th>Description</th><th class="amount">Quantity</th><th class="amount">Unit price</th><th class="amount">Amount</th></tr>
20 +    </thead>
21 +    <tbody>
22 +    {% for line in lines %}
23 +      <tr>
24 +        <td>{{ line.description }}</td>
25 +        <td class="amount">{{ line.quantity }}</td>
26 +        <td class="amount">{{ line.unit_cents | money(invoice.currency) }}</td>
27 +        <td class="amount">{{ line.total_cents | money(invoice.currency) }}</td>
28 +      </tr>
29 +    {% endfor %}
30 +    </tbody>
31 +    <tfoot>
32 +      <tr><th colspan="3">Total</th><td class="amount">{{ invoice.total_cents | money(invoice.currency) }}</td></tr>
33 +    </tfoot>
34 +  </table>
35 +  {% if notes_html %}
36 +  <div class="notes">{{ notes_html | safe }}</div>
37 +  {% endif %}
38 +</body>
39 +</html>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: billing/render.py
lines: 15
header: Filename Mangling
content:
`UNSAFE` only allows ASCII `A-Za-z0-9`, so every non-ASCII letter is replaced with a dash. Customer names such as "Müller & Söhne" become "M-ller-S-hne" (the new test even asserts this), and for customers whose name/number contains no ASCII alphanumerics (e.g. a fully CJK or Cyrillic name) the stem collapses to an empty string and the file is written as just `<invoice_id>.pdf`, losing the invoice number and customer entirely from the archive. Since `\w` is Unicode-aware in Python 3 and still excludes `/`, `.`, and NUL, widening the class keeps the path-traversal protection intact. Note that `tests/test_render.py::test_file_name_keeps_plain_characters_only` encodes the current behaviour and will need updating.

--- R02 ---
file: billing/templates/invoice.html
lines: 35-37
header: Unsafe Filter
content:
The notes block is emitted with `{{ notes_html | safe }}`. This is correct today only because `render.notes_html()` pre-escapes every line, but the escaping is entirely implicit and invisible at the call site. Any future caller that passes raw `invoice.notes` into the `notes_html` context variable (or a refactor that drops the `html.escape` call) turns customer-supplied notes into arbitrary HTML in the generated PDF, which wkhtmltopdf will happily render, including `<script>` and remote resource fetches. Safer to pass the notes as a list of plain lines and let Jinja's autoescaping handle them, e.g. `{% for line in note_lines %}{{ line }}<br>{% endfor %}`, instead of relying on a `| safe` boundary.

--- R03 ---
file: billing/render.py
lines: 69-74
header: Leftover Temp Dirs
content:
The scratch directory is created inside the archive year folder and only removed in the `finally` block. If the worker is killed hard (Celery soft time limit, OOM kill, container restart, or a `SIGKILL` during a 60 s render), the `finally` never runs and a `.render-*` directory containing a partial PDF stays in `/srv/invoices/<year>/` permanently. Nothing ever sweeps these, and any downstream process that globs the year folder will pick them up. Consider creating the scratch directory outside the archive tree (still on the same filesystem so `os.replace` stays atomic) and/or removing stale `.render-*` entries when a worker starts.

--- R04 ---
file: Dockerfile
lines: 5-6
header: Anonymous Volume
content:
`VOLUME ["/srv/invoices"]` makes Docker create a fresh anonymous volume for every container start. Rendered PDFs therefore disappear from the application's point of view whenever the container is recreated (a normal redeploy), and each old anonymous volume is left dangling on the host, accumulating disk usage that nothing reclaims. It also means multiple worker replicas each get their own private archive instead of sharing one. The archive location should be supplied by a named volume or bind mount configured at deploy time rather than baked into the image.

--- R05 ---
file: billing/tasks.py
lines: 37-41
header: Possible Bug
content:
render_invoice_pdf task calls repository.get_invoice and repository.list_lines without importing repository, leading to NameError when task runs.

=== END OF REMARKS ===
