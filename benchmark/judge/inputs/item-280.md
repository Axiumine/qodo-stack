# Judge input item-280

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-280.json. Use only this file and the rubric.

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


## File: 'src/stores/comments.ts'

@@ -4,11 +4,36 @@ 
__new hunk__
4  export interface RawComment {
5    id: string
6    body: string
7    created_at: string
8    author: { id: string; display_name: string | null } | null
9  }
10  
11 +export interface ThreadComment {
12 +  id: string
13 +  body: string
14 +  createdAt: string
15 +  authorId: string | null
16 +  authorName: string
17 +}
18 +
19 +export function normalizeComment(raw: RawComment): ThreadComment {
20 +  return {
21 +    id: raw.id,
22 +    body: raw.body,
23 +    createdAt: new Date(raw.created_at).toISOString(),
24 +    authorId: raw.author?.id ?? null,
25 +    authorName: raw.author === null ? '' : raw.author.display_name?.trim() || 'Unnamed member',
26 +  }
27 +}
28 +
29 +export function byCreatedAt(a: ThreadComment, b: ThreadComment): number {
30 +  if (a.createdAt !== b.createdAt) {
31 +    return a.createdAt < b.createdAt ? -1 : 1
32 +  }
33 +  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0
34 +}
35 +
36  function commentsPath(threadId: string): string {
37    return `/threads/${encodeURIComponent(threadId)}/comments`
38  }
39  

@@ -15,8 +40,11 @@ 
__new hunk__
40  export const useCommentsStore = defineStore('comments', {
41    state: () => ({
42      byThread: {} as Record<string, RawComment[]>,
43    }),
44 +  getters: {
45 +    thread: (state) => (threadId: string) => (state.byThread[threadId] ?? []).map(normalizeComment).sort(byCreatedAt),
46 +  },
47    actions: {
48      async load(threadId: string) {
49        this.byThread[threadId] = await api.get<RawComment[]>(commentsPath(threadId))
50      },


## File: 'src/utils/commentMarkdown.ts'

@@ -0,0 +1,10 @@
__new hunk__
1 +import DOMPurify from 'dompurify'
2 +import { marked } from 'marked'
3 +
4 +const ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'code', 'pre', 'ul', 'ol', 'li', 'blockquote', 'a']
5 +const ALLOWED_ATTR = ['href']
6 +
7 +export function renderComment(source: string): string {
8 +  const html = marked.parse(source, { async: false, gfm: true, breaks: true }) as string
9 +  return DOMPurify.sanitize(html, { ALLOWED_TAGS, ALLOWED_ATTR })
10 +}


## File: 'src/utils/comments.test.ts'

@@ -0,0 +1,61 @@
__new hunk__
1 +// @vitest-environment jsdom
2 +import { describe, expect, it } from 'vitest'
3 +import { byCreatedAt, normalizeComment } from '../stores/comments'
4 +import { renderComment } from './commentMarkdown'
5 +
6 +describe('renderComment', () => {
7 +  it('keeps basic formatting and links', () => {
8 +    const html = renderComment('**bold** see [docs](https://example.com/docs)')
9 +    expect(html).toContain('<strong>bold</strong>')
10 +    expect(html).toContain('<a href="https://example.com/docs">docs</a>')
11 +  })
12 +
13 +  it('removes scripts, handlers and javascript: links', () => {
14 +    const html = renderComment('<img src=x onerror="steal()"><script>steal()</script>[x](javascript:steal())')
15 +    expect(html).not.toContain('<script')
16 +    expect(html).not.toContain('onerror')
17 +    expect(html).not.toContain('<img')
18 +    expect(html).not.toContain('javascript:')
19 +  })
20 +})
21 +
22 +describe('normalizeComment', () => {
23 +  it('turns offsets into UTC ISO timestamps', () => {
24 +    const comment = normalizeComment({
25 +      id: 'c1',
26 +      body: 'hi',
27 +      created_at: '2026-03-01T10:15:00+02:00',
28 +      author: { id: 'u1', display_name: ' Ada ' },
29 +    })
30 +    expect(comment.createdAt).toBe('2026-03-01T08:15:00.000Z')
31 +    expect(comment.authorName).toBe('Ada')
32 +    expect(comment.authorId).toBe('u1')
33 +  })
34 +
35 +  it('names live authors without a display name neutrally', () => {
36 +    const comment = normalizeComment({
37 +      id: 'c3',
38 +      body: 'hi',
39 +      created_at: '2026-03-01T08:00:00Z',
40 +      author: { id: 'u2', display_name: null },
41 +    })
42 +    expect(comment.authorName).toBe('Unnamed member')
43 +  })
44 +
45 +  it('gives deleted authors an empty name', () => {
46 +    const comment = normalizeComment({ id: 'c2', body: 'hi', created_at: '2026-03-01T08:00:00Z', author: null })
47 +    expect(comment.authorName).toBe('')
48 +    expect(comment.authorId).toBeNull()
49 +  })
50 +})
51 +
52 +describe('byCreatedAt', () => {
53 +  it('orders by time across offsets, then by id', () => {
54 +    const rows = [
55 +      { id: 'b', body: '', created_at: '2026-03-01T09:00:00+01:00', author: null },
56 +      { id: 'c', body: '', created_at: '2026-03-01T07:30:00Z', author: null },
57 +      { id: 'a', body: '', created_at: '2026-03-01T08:00:00Z', author: null },
58 +    ].map(normalizeComment)
59 +    expect([...rows].sort(byCreatedAt).map((row) => row.id)).toEqual(['c', 'a', 'b'])
60 +  })
61 +})


## File: 'src/components/CommentItem.vue'

@@ -0,0 +1,39 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed } from 'vue'
3 +import type { ThreadComment } from '../stores/comments'
4 +import { renderComment } from '../utils/commentMarkdown'
5 +
6 +const props = defineProps<{ comment: ThreadComment; locale: string }>()
7 +
8 +const bodyHtml = computed(() => renderComment(props.comment.body))
9 +const authorLabel = computed(() => props.comment.authorName || 'Former member')
10 +const postedAt = computed(() =>
11 +  new Intl.DateTimeFormat(props.locale, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(props.comment.createdAt)),
12 +)
13 +</script>
14 +
15 +<template>
16 +  <article class="comment">
17 +    <header class="comment__header">
18 +      <span class="comment__author">{{ authorLabel }}</span>
19 +      <time class="comment__time" :datetime="comment.createdAt">{{ postedAt }}</time>
20 +    </header>
21 +    <div class="comment__body" v-html="bodyHtml"></div>
22 +  </article>
23 +</template>
24 +
25 +<style scoped>
26 +.comment__header {
27 +  display: flex;
28 +  gap: 0.5rem;
29 +  font-size: 0.875rem;
30 +}
31 +
32 +.comment__author {
33 +  font-weight: 600;
34 +}
35 +
36 +.comment__body :deep(pre) {
37 +  white-space: pre-wrap;
38 +}
39 +</style>


## File: 'src/components/CommentThread.vue'

@@ -1,36 +1,85 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { computed, ref, watch } from 'vue'
3 +import CommentItem from './CommentItem.vue'
4 +import { useCommentsStore } from '../stores/comments'
5  
6 +const MAX_LENGTH = 4000
7  
8 +const props = withDefaults(defineProps<{ threadId: string; locale?: string }>(), {
9 +  locale: () => navigator.language,
10 +})
11 +const store = useCommentsStore()
12  const error = ref<string | null>(null)
13 +const loading = ref(false)
14 +const posting = ref(false)
15 +const draft = ref('')
16 +
17 +const comments = computed(() => store.thread(props.threadId))
18 +const tooLong = computed(() => draft.value.length > MAX_LENGTH)
19  
20 +async function load(threadId: string) {
21 +  loading.value = true
22 +  error.value = null
23    try {
24 +    await store.load(threadId)
25    } catch (err) {
26 +    if (threadId === props.threadId) {
27 +      error.value = err instanceof Error ? err.message : 'Could not load the comments'
28 +    }
29 +  } finally {
30 +    if (threadId === props.threadId) {
31 +      loading.value = false
32 +    }
33    }
34 +}
35 +
36 +watch(
37 +  () => props.threadId,
38 +  (threadId) => {
39 +    draft.value = ''
40 +    void load(threadId)
41 +  },
42 +  { immediate: true },
43 +)
44 +
45 +async function submit() {
46 +  const body = draft.value.trim()
47 +  if (body === '' || tooLong.value || posting.value || loading.value) {
48 +    return
49 +  }
50 +  const threadId = props.threadId
51 +  posting.value = true
52 +  error.value = null
53 +  try {
54 +    await store.post(threadId, body)
55 +    if (threadId === props.threadId) {
56 +      draft.value = ''
57 +    }
58 +  } catch (err) {
59 +    if (threadId === props.threadId) {
60 +      error.value = err instanceof Error ? err.message : 'Could not post the comment'
61 +    }
62 +  } finally {
63 +    posting.value = false
64 +  }
65 +}
66  </script>
67  
68  <template>
69    <section class="comment-thread">
70 +    <p v-if="error" class="comment-thread__error" role="alert">{{ error }}</p>
71 +    <p v-if="loading && comments.length === 0" class="comment-thread__loading">Loading comments…</p>
72 +    <ul class="comment-thread__list">
73        <li v-for="comment in comments" :key="comment.id" class="comment-thread__item">
74 +        <CommentItem :comment="comment" :locale="locale" />
75        </li>
76      </ul>
77 +    <form class="comment-thread__form" @submit.prevent="submit">
78 +      <textarea v-model="draft" rows="4" :aria-invalid="tooLong" placeholder="Write a comment (Markdown supported)" />
79 +      <p v-if="tooLong" class="comment-thread__hint">Comments are limited to {{ MAX_LENGTH }} characters.</p>
80 +      <button type="submit" :disabled="posting || loading || tooLong || draft.trim() === ''">Post</button>
81 +    </form>
82    </section>
83  </template>
84  
85  <style scoped>
__old hunk__
 <script setup lang="ts">
-import { onMounted, ref } from 'vue'
-import { api } from '../api'
 
-interface ThreadComment {
-  id: string
-  body: string
-  created_at: string
-}
 
-const props = defineProps<{ threadId: string }>()
-const comments = ref<ThreadComment[]>([])
 const error = ref<string | null>(null)
 
-onMounted(async () => {
   try {
-    comments.value = await api.get<ThreadComment[]>(`/threads/${encodeURIComponent(props.threadId)}/comments`)
   } catch (err) {
-    error.value = err instanceof Error ? err.message : 'Could not load the comments'
   }
-})
 </script>
 
 <template>
   <section class="comment-thread">
-    <p v-if="error" class="comment-thread__error">{{ error }}</p>
-    <ul v-else class="comment-thread__list">
       <li v-for="comment in comments" :key="comment.id" class="comment-thread__item">
-        <p class="comment-thread__body">{{ comment.body }}</p>
-        <time :datetime="comment.created_at">{{ comment.created_at }}</time>
       </li>
     </ul>
   </section>
 </template>
 
 <style scoped>

@@ -37,9 +86,10 @@ onMounted(async () => {
__new hunk__
86  .comment-thread__list {
87    list-style: none;
88    padding: 0;
89  }
90  
91 +.comment-thread__form {
92 +  display: grid;
93 +  gap: 0.5rem;
94  }
95  </style>
__old hunk__
 .comment-thread__list {
   list-style: none;
   padding: 0;
 }
 
-.comment-thread__body {
-  white-space: pre-wrap;
 }
 </style>


## File: 'package.json'

@@ -3,12 +3,14 @@ 
__new hunk__
3    "private": true,
4    "type": "module",
5    "scripts": {
6      "dev": "vite",
7      "build": "vue-tsc --noEmit && vite build",
8      "test": "vitest run"
9    },
10    "dependencies": {
11 +    "dompurify": "^3.2.6",
12 +    "marked": "^16.2.0",
13      "pinia": "^3.0.3",
14      "vue": "^3.5.18",
15      "vue-router": "^4.5.1"
16    },
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/stores/comments.ts
lines: 23
header: Possible Bug
content:
If raw.created_at is an invalid date string (e.g. malformed or missing from the API), new Date(raw.created_at).toISOString() throws a RangeError, which crashes the entire thread getter and makes all comments for that thread inaccessible. This would manifest whenever the API returns a comment with a non-parseable timestamp.

--- R02 ---
file: src/components/CommentThread.vue
lines: 20-34
header: Stale Request Race
content:
The in-flight guard compares against `props.threadId`, which only distinguishes "current thread" from "other thread". If the user switches A -> B -> A quickly, the first (older) request for A still matches `props.threadId` when it settles, so it clears `loading` while the second request for A is still running, re-enabling the Post button against stale data. The same ordering problem applies to the store write inside `store.load`: whichever response happens to finish last overwrites `byThread[threadId]`, which can be the older one. Guarding with a monotonically increasing request token (checked in both `catch` and `finally`) instead of the thread id would make the state updates order-independent.

--- R03 ---
file: src/stores/comments.ts
lines: 19-27
header: Possible Bug
content:
`normalizeComment` calls `new Date(raw.created_at).toISOString()` unconditionally. If the API ever returns an empty string, a malformed timestamp, or a value `Date` cannot parse, the constructor yields an Invalid Date and `toISOString()` throws `RangeError: Invalid time value`. Because this runs inside the `thread` getter (invoked from the `comments` computed in `CommentThread.vue`), a single bad row makes the whole getter throw and blanks the entire comment list instead of degrading one item. The same expression also crashes when `author` is omitted (`undefined`) rather than `null`, since the check is a strict `=== null` comparison before dereferencing `raw.author.display_name`.

=== END OF REMARKS ===
