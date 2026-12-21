# Judge input item-144

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-144.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/components/Comment.vue
lines: 2-11
header: XSS Vulnerability
content:
The comment body is rendered with `v-html` after only replacing newlines with `<br>`. Since `body` is user-supplied comment content, any HTML in it is injected into the DOM unescaped. A comment containing e.g. `<img src=x onerror=alert(document.cookie)>` or `<script>`-based payloads (or an anchor with `javascript:` href) will execute in every viewer's browser, enabling session/cookie theft and account takeover. Interpolating with `{{ body }}` (as before) escapes the content; if rich formatting is genuinely required, run the HTML through a sanitizer such as DOMPurify before assigning it to `formatted`.

--- R02 ---
file: src/components/Comment.vue
lines: 11
header: Security Risk
content:
The use of `v-html` with user-provided content (`props.body`) introduces an XSS (Cross-Site Scripting) vulnerability. An attacker could inject malicious scripts into the `body` prop, which would be executed in the browser context.

--- R03 ---
file: src/components/Comment.vue
lines: 11
header: XSS
content:
The component renders `body` through `v-html` after only replacing newlines with `<br>`. If `body` contains HTML or script tags, it will be executed in the page, allowing stored XSS. Use text interpolation with CSS `white-space: pre-line` or sanitize the HTML before rendering.

--- R04 ---
file: src/components/Comment.vue
lines: 5-11
header: XSS Vulnerability
content:
The code uses v-html to render user-provided content without sanitization. The computed property only replaces newlines with <br> tags but does not escape or sanitize any HTML in props.body. If props.body contains malicious HTML/JavaScript (e.g., <script>alert('XSS')</script> or <img src=x onerror=alert('XSS')>), it will be executed in the browser.

--- R05 ---
file: src/components/Comment.vue
lines: 11
header: XSS Vulnerability
content:
Switching from `{{ body }}` (Vue's escaped text interpolation) to `v-html` renders the comment body as raw HTML. The `formatted` computed only replaces newlines with `<br>` and performs no escaping, so a comment containing `<img src=x onerror=alert(1)>` or `<script>alert(1)</script>` executes arbitrary JavaScript. Trigger: any user whose comment `body` contains HTML or script markup. If `v-html` must be kept, escape HTML entities in the computed before inserting `<br>`.

=== END OF REMARKS ===
