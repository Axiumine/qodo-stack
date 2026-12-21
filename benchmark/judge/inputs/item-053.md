# Judge input item-053

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-053.json. Use only this file and the rubric.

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


## File: 'tcms/core/history.py'

@@ -7,10 +7,8 @@ 
__new hunk__
7  from django.utils.translation import gettext_lazy as _
8  from simple_history.admin import SimpleHistoryAdmin
9  from simple_history.models import HistoricalRecords
10  
11  
12  def diff_objects(old_instance, new_instance, fields):
13      """
14      Diff two objects by examining the given fields and
__old hunk__
 from django.utils.translation import gettext_lazy as _
 from simple_history.admin import SimpleHistoryAdmin
 from simple_history.models import HistoricalRecords
 
-from tcms.core.templatetags.extra_filters import bleach_input
-
 
 def diff_objects(old_instance, new_instance, fields):
     """
     Diff two objects by examining the given fields and

@@ -17,18 +15,12 @@ def diff_objects(old_instance, new_instance, fields):
__new hunk__
15      return a string.
16      """
17      full_diff = []
18  
19      for field in fields:
20          field_diff = []
21          old_value = getattr(old_instance, field.attname)
22          new_value = getattr(new_instance, field.attname)
23          for line in difflib.unified_diff(
24              str(old_value).split("\n"),
25              str(new_value).split("\n"),
26              fromfile=field.attname,
__old hunk__
     return a string.
     """
     full_diff = []
 
     for field in fields:
         field_diff = []
         old_value = getattr(old_instance, field.attname)
         new_value = getattr(new_instance, field.attname)
-
-        if isinstance(old_value, str):
-            old_value = bleach_input(old_value)
-        if isinstance(new_value, str):
-            new_value = bleach_input(new_value)
-
         for line in difflib.unified_diff(
             str(old_value).split("\n"),
             str(new_value).split("\n"),
             fromfile=field.attname,


## File: 'tcms/core/templatetags/extra_filters.py'

@@ -16,8 +16,16 @@ 
__new hunk__
16  def is_list(variable):
17      return isinstance(variable, list)
18  
19  
20 +def bleach_input(input_html):
21 +    return bleach.clean(
22 +        input_html,
23 +        markdown_tags + print_tags + ["del", "s"],
24 +        {**markdown_attrs, **print_attrs},
25 +    )
26 +
27 +
28  @register.filter(name="markdown2html")
29  def markdown2html(md_str):
30      """
31      Returns markdown string as HTML.

@@ -32,17 +40,13 @@ def markdown2html(md_str):
__new hunk__
40              "markdown.extensions.fenced_code",
41              "markdown.extensions.nl2br",
42              "markdown.extensions.sane_lists",
43              "markdown.extensions.tables",
44              "tcms.utils.markdown",
45          ],
46      )
47  
48 +    html = bleach_input(rendered_md)
49      return mark_safe(html)  # nosec:B703:B308:blacklist
50  
51  
52  @register.filter(name="message_icon")
__old hunk__
             "markdown.extensions.fenced_code",
             "markdown.extensions.nl2br",
             "markdown.extensions.sane_lists",
             "markdown.extensions.tables",
             "tcms.utils.markdown",
         ],
     )
 
-    html = bleach.clean(
-        rendered_md,
-        markdown_tags + print_tags + ["del", "s"],
-        {**markdown_attrs, **print_attrs},
-    )
     return mark_safe(html)  # nosec:B703:B308:blacklist
 
 
 @register.filter(name="message_icon")
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: tcms/core/history.py
lines: 21-22
header: Possible XSS
content:
`diff_objects` no longer sanitizes string values, so user-supplied markup such as `<img src=x onerror=...>` in a changed field is now copied verbatim into the returned diff. Sanitizing in `markdown2html` only protects consumers that render through that filter. Verify every place that displays or returns this diff; any that outputs it as raw HTML (for example with `|safe` or `innerHTML`) would be open to stored XSS. If such a path exists, sanitize or escape there, or restore the sanitization here.

--- R02 ---
file: tcms/core/history.py
lines: 21-22
header: Stored XSS
content:
`diff_objects` no longer sanitizes string field values, so HTML entered by a user in a tracked field now goes unchanged into the returned diff. Wherever that diff is rendered without escaping, a value such as `<img src=x onerror=alert(1)>` would execute in the browser of anyone viewing the history. The `bleach_input` refactor only keeps `markdown2html` sanitized and does not cover this path. Restore the sanitization here (the import can go back to module level), or sanitize at every place the diff is rendered. Any entries saved without sanitization stay unsafe in the database.

=== END OF REMARKS ===
