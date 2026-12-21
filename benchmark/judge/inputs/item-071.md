# Judge input item-071

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-071.json. Use only this file and the rubric.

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


## File: 'src/components/Comment.vue'

@@ -1,10 +1,13 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { computed } from 'vue'
3 +
4 +const props = defineProps<{ author: string; body: string }>()
5 +const formatted = computed(() => props.body.replace(/\n/g, '<br>'))
6  </script>
7  
8  <template>
9    <article>
10      <h4>{{ author }}</h4>
11 +    <p v-html="formatted" />
12    </article>
13  </template>
__old hunk__
 <script setup lang="ts">
-defineProps<{ author: string; body: string }>()
 </script>
 
 <template>
   <article>
     <h4>{{ author }}</h4>
-    <p>{{ body }}</p>
   </article>
 </template>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/components/Comment.vue
lines: 11
header: XSS Vulnerability
content:
The component uses v-html to render user-provided content without sanitization. The formatted computed property only replaces newlines with <br> tags but does not escape or sanitize any HTML/JavaScript in the body prop. An attacker could inject malicious scripts that will execute in users' browsers. For example, if body contains <script>alert('XSS')</script>, it will be rendered and executed.

--- R02 ---
file: src/components/Comment.vue
lines: 5
header: XSS Vulnerability
content:
The comment body is now rendered with `v-html` after only converting newlines to `<br>`, so any HTML in `body` is executed. A comment containing `<img src=x onerror=alert(document.cookie)>` or `<script>`-style payloads (or an `<a href="javascript:...">`) will run in the viewer's origin, enabling session/cookie theft and actions on behalf of the user. Since comment bodies are user-supplied, this is directly exploitable. Either keep text interpolation (with `white-space: pre-wrap` in CSS to preserve line breaks) or escape the HTML before injecting `<br>`.

--- R03 ---
file: src/components/Comment.vue
lines: 5-11
header: XSS Vulnerability
content:
The `body` prop is user-supplied content. Replacing newlines with `<br>` and rendering via `v-html` executes any HTML/JavaScript embedded in the comment body (e.g. `<img onerror="alert(1)" src=x>`). The previous `{{ body }}` interpolation safely escaped HTML. To render line breaks without `v-html`, apply `white-space: pre-line` via CSS on the `<p>` element instead.

--- R04 ---
file: src/components/Comment.vue
lines: 11
header: Security Risk
content:
The use of `v-html` with user-provided content (`props.body`) introduces an XSS vulnerability. If the `body` contains malicious scripts or HTML, they will be executed in the browser context.

--- R05 ---
file: src/components/Comment.vue
lines: 11
header: XSS Vulnerability
content:
`body` is now rendered through `v-html` with only newlines replaced, so any HTML in it is parsed as markup. If a comment body is user-supplied, a value such as `<img src=x onerror=alert(document.cookie)>` runs script in every viewer's browser. Text interpolation with `white-space: pre-line` keeps the line breaks while escaping the content; `formatted` and the `computed` import can then be removed.

--- R06 ---
file: src/components/Comment.vue
lines: 2-11
header: XSS via v-html
content:
`formatted` is built by injecting raw `props.body` into HTML with only newline replacement, then rendered via `v-html`. Any user-controlled `body` containing markup (e.g. `<img src=x onerror=...>` or `<script>`) will execute in the page. This is a stored/reflected XSS risk for any comment rendered from untrusted input. Render the body as text and preserve line breaks with CSS instead.

--- R07 ---
file: src/components/Comment.vue
lines: 5-11
header: XSS Vulnerability
content:
The comment body is user-supplied content rendered via `v-html`, which injects raw HTML without sanitization. An attacker can embed malicious markup (e.g. `<img src=x onerror="alert(document.cookie)">` or `<script>…</script>`) in the `body` prop, and it will execute in the viewer's browser. The previous `{{ body }}` interpolation was safe because Vue auto-escapes it. The fix is to avoid `v-html` entirely and use CSS `white-space: pre-line` to render line breaks, or to sanitize the HTML with a library like DOMPurify before rendering.

--- R08 ---
file: src/components/Comment.vue
lines: 141
header: XSS Vulnerability
content:
`body` is rendered through `v-html` after only replacing newlines with `<br>`, so any HTML in it is no longer escaped. A comment body such as `<img src=x onerror=alert(1)>` would execute script in the browser of anyone viewing it, if the body is user-supplied. Line breaks can be preserved with text interpolation and `white-space: pre-line`, which also makes the `formatted` computed unnecessary.

=== END OF REMARKS ===
