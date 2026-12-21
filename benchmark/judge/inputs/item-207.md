# Judge input item-207

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-207.json. Use only this file and the rubric.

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


## File: 'src/components/ProfileAbout.vue'

@@ -0,0 +1,48 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed } from 'vue'
3 +import type { ProfileLink } from '../stores/profile'
4 +import { renderMarkdown } from '../utils/richText'
5 +
6 +const MAX_LINKS = 5
7 +
8 +const props = defineProps<{ bio: string; links: ProfileLink[] }>()
9 +
10 +const bioHtml = computed(() => renderMarkdown(props.bio))
11 +const visibleLinks = computed(() => props.links.slice(0, MAX_LINKS))
12 +</script>
13 +
14 +<template>
15 +  <section class="profile-about">
16 +    <h2>About</h2>
17 +    <div v-if="bio.trim()" class="profile-about__bio" v-html="bioHtml"></div>
18 +    <p v-else class="profile-about__empty">No bio yet.</p>
19 +    <ul v-if="visibleLinks.length" class="profile-about__links">
20 +      <li v-for="link in visibleLinks" :key="link.url">
21 +        <a :href="link.url" target="_blank" rel="noopener noreferrer nofollow">{{ link.label }}</a>
22 +      </li>
23 +    </ul>
24 +  </section>
25 +</template>
26 +
27 +<style scoped>
28 +.profile-about {
29 +  margin-top: 1.5rem;
30 +}
31 +
32 +.profile-about__bio :deep(blockquote) {
33 +  border-left: 3px solid var(--color-border);
34 +  padding-left: 0.75rem;
35 +}
36 +
37 +.profile-about__empty {
38 +  color: var(--color-muted);
39 +}
40 +
41 +.profile-about__links {
42 +  display: flex;
43 +  flex-wrap: wrap;
44 +  gap: 0.75rem;
45 +  list-style: none;
46 +  padding: 0;
47 +}
48 +</style>


## File: 'src/components/ProfileStatus.vue'

@@ -0,0 +1,23 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed } from 'vue'
3 +import { renderMarkdown, sanitizeHtml } from '../utils/richText'
4 +
5 +const props = defineProps<{ markdown: string }>()
6 +
7 +const statusHtml = computed(() => sanitizeHtml(renderMarkdown(props.markdown)))
8 +</script>
9 +
10 +<template>
11 +  <div class="profile-status" v-html="statusHtml"></div>
12 +</template>
13 +
14 +<style scoped>
15 +.profile-status {
16 +  font-style: italic;
17 +  color: var(--color-muted);
18 +}
19 +
20 +.profile-status :deep(p) {
21 +  margin: 0;
22 +}
23 +</style>


## File: 'src/views/ProfileView.vue'

@@ -1,7 +1,9 @@ 
__new hunk__
1  <script setup lang="ts">
2  import { onMounted, watch } from 'vue'
3  import { storeToRefs } from 'pinia'
4 +import ProfileAbout from '../components/ProfileAbout.vue'
5 +import ProfileStatus from '../components/ProfileStatus.vue'
6  import { useProfileStore } from '../stores/profile'
7  
8  const props = defineProps<{ username: string }>()
9  const store = useProfileStore()

@@ -11,24 +13,19 @@ 
__new hunk__
13  watch(
14    () => props.username,
15    (username) => store.load(username),
16  )
17  </script>
18  
19  <template>
20    <p v-if="loading">Loading…</p>
21    <p v-else-if="error" class="profile__error">{{ error }}</p>
22    <article v-else-if="profile" class="profile">
23      <header class="profile__header">
24        <img v-if="profile.avatarUrl" :src="profile.avatarUrl" alt="" class="profile__avatar" />
25 +      <h1>{{ profile.displayName || profile.username }}</h1>
26        <p class="profile__handle">@{{ profile.username }}</p>
27      </header>
28 +    <ProfileStatus v-if="profile.status" :markdown="profile.status" />
29 +    <ProfileAbout :bio="profile.bio" :links="profile.links" />
30    </article>
31  </template>
__old hunk__
 watch(
   () => props.username,
   (username) => store.load(username),
 )
 </script>
 
 <template>
   <p v-if="loading">Loading…</p>
   <p v-else-if="error" class="profile__error">{{ error }}</p>
   <article v-else-if="profile" class="profile">
     <header class="profile__header">
       <img v-if="profile.avatarUrl" :src="profile.avatarUrl" alt="" class="profile__avatar" />
-      <h1>{{ profile.displayName }}</h1>
       <p class="profile__handle">@{{ profile.username }}</p>
     </header>
-    <p class="profile__status">{{ profile.status }}</p>
-    <p class="profile__bio">{{ profile.bio }}</p>
-    <ul class="profile__links">
-      <li v-for="link in profile.links" :key="link.url">
-        <a :href="link.url">{{ link.label }}</a>
-      </li>
-    </ul>
   </article>
 </template>


## File: 'src/stores/profile.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import { defineStore } from 'pinia'
2  import { http } from '../api/http'
3 +import { isHttpUrl } from '../utils/richText'
4  
5  export interface ProfileLink {
6    label: string
7    url: string

@@ -33,16 +34,18 @@ export const useProfileStore = defineStore('profile', {
__new hunk__
34    actions: {
35      async load(username: string) {
36        this.loading = true
37        this.error = null
38        try {
39          const raw = await http.get<ProfileResponse>(`/profiles/${encodeURIComponent(username)}`)
40          this.profile = {
41            username: raw.username,
42 +          displayName: raw.display_name?.trim() ?? '',
43            bio: raw.bio ?? '',
44 +          status: raw.status?.trim() ?? '',
45 +          links: (raw.links ?? []).filter(
46 +            (link, index, all) => isHttpUrl(link.url) && all.findIndex((other) => other.url === link.url) === index,
47 +          ),
48            avatarUrl: raw.avatar_url,
49          }
50        } catch (err) {
51          this.profile = null
__old hunk__
   actions: {
     async load(username: string) {
       this.loading = true
       this.error = null
       try {
         const raw = await http.get<ProfileResponse>(`/profiles/${encodeURIComponent(username)}`)
         this.profile = {
           username: raw.username,
-          displayName: raw.display_name ?? '',
           bio: raw.bio ?? '',
-          status: raw.status ?? '',
-          links: raw.links ?? [],
           avatarUrl: raw.avatar_url,
         }
       } catch (err) {
         this.profile = null


## File: 'src/utils/richText.test.ts'

@@ -1,7 +1,7 @@ 
__new hunk__
1  // @vitest-environment jsdom
2  import { describe, expect, it } from 'vitest'
3 +import { isHttpUrl, renderMarkdown, sanitizeHtml } from './richText'
4  
5  describe('renderMarkdown + sanitizeHtml', () => {
6    it('keeps simple formatting and links', () => {
7      const html = sanitizeHtml(renderMarkdown('**Hi** from [our shop](https://shop.example)'))
__old hunk__
 // @vitest-environment jsdom
 import { describe, expect, it } from 'vitest'
-import { renderMarkdown, sanitizeHtml } from './richText'
 
 describe('renderMarkdown + sanitizeHtml', () => {
   it('keeps simple formatting and links', () => {
     const html = sanitizeHtml(renderMarkdown('**Hi** from [our shop](https://shop.example)'))

@@ -8,9 +8,29 @@ describe('renderMarkdown + sanitizeHtml', () => {
__new hunk__
8      expect(html).toContain('<strong>Hi</strong>')
9      expect(html).toContain('<a href="https://shop.example">our shop</a>')
10    })
11  
12 +  it('removes scripts, event handlers and images', () => {
13 +    const html = sanitizeHtml('<p onmouseover="steal()">hey</p><script>steal()</script><img src=x onerror=steal()>')
14      expect(html).toBe('<p>hey</p>')
15    })
16 +
17 +  it('removes javascript: links but keeps their text', () => {
18 +    const html = sanitizeHtml(renderMarkdown('[click](javascript:steal())'))
19 +    expect(html).not.toContain('javascript:')
20 +    expect(html).toContain('click')
21 +  })
22 +
23 +  it('turns single line breaks into <br>', () => {
24 +    expect(sanitizeHtml(renderMarkdown('one\ntwo'))).toContain('<br>')
25 +  })
26 +})
27 +
28 +describe('isHttpUrl', () => {
29 +  it.each(['https://example.com', 'http://example.com/a?b=c'])('accepts %s', (url) => {
30 +    expect(isHttpUrl(url)).toBe(true)
31 +  })
32 +
33 +  it.each(['javascript:alert(1)', 'data:text/html,hi', 'ftp://example.com', 'not a url', ''])('rejects %s', (url) => {
34 +    expect(isHttpUrl(url)).toBe(false)
35 +  })
36  })
__old hunk__
     expect(html).toContain('<strong>Hi</strong>')
     expect(html).toContain('<a href="https://shop.example">our shop</a>')
   })
 
-  it('removes scripts and event handlers', () => {
-    const html = sanitizeHtml('<p onmouseover="steal()">hey</p><script>steal()</script>')
     expect(html).toBe('<p>hey</p>')
   })
 })


## File: 'src/utils/richText.ts'

@@ -1,13 +1,22 @@ 
__new hunk__
1  import DOMPurify from 'dompurify'
2  import { marked } from 'marked'
3  
4 +const ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'del', 'code', 'a', 'ul', 'ol', 'li', 'blockquote']
5  const ALLOWED_ATTR = ['href', 'title']
6  
7  export function renderMarkdown(source: string): string {
8 +  return marked.parse(source, { async: false, gfm: true, breaks: true }) as string
9  }
10  
11  export function sanitizeHtml(dirty: string): string {
12    return DOMPurify.sanitize(dirty, { ALLOWED_TAGS, ALLOWED_ATTR })
13  }
14 +
15 +export function isHttpUrl(value: string): boolean {
16 +  try {
17 +    const url = new URL(value)
18 +    return url.protocol === 'https:' || url.protocol === 'http:'
19 +  } catch {
20 +    return false
21 +  }
22 +}
__old hunk__
 import DOMPurify from 'dompurify'
 import { marked } from 'marked'
 
-const ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'code', 'a', 'ul', 'ol', 'li', 'blockquote']
 const ALLOWED_ATTR = ['href', 'title']
 
 export function renderMarkdown(source: string): string {
-  return marked.parse(source, { async: false, gfm: true }) as string
 }
 
 export function sanitizeHtml(dirty: string): string {
   return DOMPurify.sanitize(dirty, { ALLOWED_TAGS, ALLOWED_ATTR })
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/components/ProfileAbout.vue
lines: 10
header: XSS via unsanitized bio
content:
`renderMarkdown` output is rendered with `v-html` without going through `sanitizeHtml`. `marked` passes raw HTML through, so a user whose bio contains `<img src=x onerror=...>` or `<script>`/`<a href="javascript:...">` gets script execution in every visitor's browser when the profile is viewed. `ProfileStatus.vue` sanitizes correctly, but the bio path does not.

--- R02 ---
file: src/components/ProfileAbout.vue
lines: 4-10
header: Stored XSS
content:
`bioHtml` is the raw output of `renderMarkdown`, and it is injected with `v-html`. `marked` passes inline HTML through unchanged and does not sanitize it, so the bio is never sanitized. `ProfileStatus.vue` wraps the same call in `sanitizeHtml`, and this component does not. A user who saves a bio such as `<img src=x onerror=...>` or `[x](javascript:...)` runs script in every visitor's browser when they open the profile page. The `sanitizeHtml` import is also needed.

--- R03 ---
file: src/components/ProfileAbout.vue
lines: 4-10
header: XSS via unsanitized bio
content:
The bio is rendered with `renderMarkdown` only and bound to `v-html`. `marked` passes raw HTML through unchanged, so any HTML in a user-controlled bio is injected into the page. A profile bio containing something like `<img src=x onerror=alert(1)>` or `<p onmouseover=...>` executes script in the viewer's origin. `ProfileStatus.vue` correctly wraps the same call in `sanitizeHtml`; this component does not.

--- R04 ---
file: src/components/ProfileAbout.vue
lines: 2-10
header: Stored XSS
content:
ProfileAbout renders bio with v-html after renderMarkdown but without sanitizeHtml. Since marked passes raw HTML through, a profile bio containing <img src=x onerror=...> or <script> can execute in the viewer's browser.

--- R05 ---
file: src/components/ProfileAbout.vue
lines: 10
header: XSS Vulnerability
content:
`bioHtml` is computed from `renderMarkdown(props.bio)` without calling `sanitizeHtml`, and the result is injected into the DOM via `v-html`. If the profile bio contains raw HTML (e.g. `<img onerror=alert(1)>` or `<script>`), it will execute in the browser. `ProfileStatus.vue` correctly wraps its output with `sanitizeHtml`, but `ProfileAbout.vue` does not. The fix is to import `sanitizeHtml` and wrap the `renderMarkdown` call, matching the pattern used in `ProfileStatus.vue`.

=== END OF REMARKS ===
