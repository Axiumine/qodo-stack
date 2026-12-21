# Judge input item-181

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-181.json. Use only this file and the rubric.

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


## File: 'src/stores/notes.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { defineStore } from 'pinia'
2  import { api } from '../api'
3  import type { Note } from '../types'
4 +import { readDraft, removeDraft } from '../utils/draftStorage'
5  
6  export const useNotesStore = defineStore('notes', {
7    state: () => ({
8      notes: [] as Note[],

@@ -22,12 +23,15 @@ export const useNotesStore = defineStore('notes', {
__new hunk__
23      async save(note: Note) {
24        const saved = await api.put<Note>(`/notes/${note.id}`, note)
25        const index = this.notes.findIndex((item) => item.id === saved.id)
26        if (index === -1) {
27          this.notes.push(saved)
28        } else {
29          this.notes[index] = saved
30        }
31 +      if (readDraft(saved.id) === saved.body) {
32 +        removeDraft(saved.id)
33 +      }
34        return saved
35      },
36    },
37  })


## File: 'src/utils/draftStorage.ts'

@@ -0,0 +1,23 @@
__new hunk__
1 +const PREFIX = 'notes:draft:'
2 +
3 +export function writeDraft(id: string, text: string): void {
4 +  try {
5 +    window.localStorage.setItem(PREFIX + id, text)
6 +  } catch {}
7 +}
8 +
9 +export function readDraft(id: string): string | null {
10 +  try {
11 +    return window.localStorage.getItem(PREFIX + id)
12 +  } catch {
13 +    return null
14 +  }
15 +}
16 +
17 +export function removeDraft(id: string): void {
18 +  try {
19 +    window.localStorage.removeItem(PREFIX + id)
20 +  } catch {
21 +    return
22 +  }
23 +}


## File: 'src/utils/markdown.ts'

@@ -1,12 +1,12 @@ 
__new hunk__
1  import DOMPurify from 'dompurify'
2  import { marked } from 'marked'
3  
4 +const ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'code', 'pre', 'ul', 'ol', 'li', 'blockquote', 'a', 'h1', 'h2', 'h3']
5  const ALLOWED_ATTR = ['href', 'title']
6  
7  export function renderMarkdown(source: string): string {
8 +  return marked.parse(source, { async: false, gfm: true, breaks: true }) as string
9  }
10  
11  export function sanitizeHtml(dirty: string): string {
12    return DOMPurify.sanitize(dirty, { ALLOWED_TAGS, ALLOWED_ATTR })
__old hunk__
 import DOMPurify from 'dompurify'
 import { marked } from 'marked'
 
-const ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'code', 'pre', 'ul', 'ol', 'li', 'a']
 const ALLOWED_ATTR = ['href', 'title']
 
 export function renderMarkdown(source: string): string {
-  return marked.parse(source, { async: false, gfm: true }) as string
 }
 
 export function sanitizeHtml(dirty: string): string {
   return DOMPurify.sanitize(dirty, { ALLOWED_TAGS, ALLOWED_ATTR })


## File: 'src/utils/notes.test.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  // @vitest-environment jsdom
2 +import { beforeEach, describe, expect, it, vi } from 'vitest'
3 +import { readDraft, removeDraft, writeDraft } from './draftStorage'
4  import { renderMarkdown, sanitizeHtml } from './markdown'
5  
6  describe('sanitizeHtml', () => {
7    it('keeps basic formatting', () => {
__old hunk__
 // @vitest-environment jsdom
-import { describe, expect, it } from 'vitest'
 import { renderMarkdown, sanitizeHtml } from './markdown'
 
 describe('sanitizeHtml', () => {
   it('keeps basic formatting', () => {

@@ -14,9 +15,44 @@ describe('sanitizeHtml', () => {
__new hunk__
15      expect(html).toBe('<p>hi</p>')
16    })
17  
18    it('drops javascript: links', () => {
19      const html = sanitizeHtml('<a href="javascript:steal()">open</a>')
20      expect(html).not.toContain('javascript:')
21      expect(html).toContain('open')
22    })
23 +
24 +  it('keeps headings and quotes', () => {
25 +    const html = sanitizeHtml(renderMarkdown('# Title\n\n> quoted'))
26 +    expect(html).toContain('<h1>Title</h1>')
27 +    expect(html).toContain('<blockquote>')
28 +  })
29 +})
30 +
31 +describe('draft storage', () => {
32 +  beforeEach(() => {
33 +    vi.restoreAllMocks()
34 +    window.localStorage.clear()
35 +  })
36 +
37 +  it('round-trips a draft', () => {
38 +    writeDraft('n1', 'hello')
39 +    expect(readDraft('n1')).toBe('hello')
40 +  })
41 +
42 +  it('returns null when there is no draft', () => {
43 +    expect(readDraft('missing')).toBeNull()
44 +  })
45 +
46 +  it('removes a draft', () => {
47 +    writeDraft('n1', 'hello')
48 +    removeDraft('n1')
49 +    expect(readDraft('n1')).toBeNull()
50 +  })
51 +
52 +  it('does not throw when storage refuses the write', () => {
53 +    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
54 +      throw new DOMException('quota', 'QuotaExceededError')
55 +    })
56 +    expect(() => writeDraft('n1', 'hello')).not.toThrow()
57 +  })
58  })


## File: 'src/components/NoteEditor.vue'

@@ -1,29 +1,60 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { onMounted, ref, watch } from 'vue'
3 +import NotePreview from './NotePreview.vue'
4  import { useNotesStore } from '../stores/notes'
5 +import { readDraft, writeDraft } from '../utils/draftStorage'
6 +
7 +const HINTS = ['**bold**', '_italic_', '> quote', '`code`', '- list item']
8  
9  const props = defineProps<{ noteId: string }>()
10  const notes = useNotesStore()
11  const text = ref('')
12 +const loadedId = ref<string | null>(null)
13  const error = ref<string | null>(null)
14  
15  async function load() {
16 +  const id = props.noteId
17 +  loadedId.value = null
18 +  text.value = ''
19    error.value = null
20    try {
21      await notes.load()
22 +    if (props.noteId !== id) {
23 +      return
24 +    }
25 +    text.value = readDraft(id) ?? notes.byId(id)?.body ?? ''
26 +    loadedId.value = id
27    } catch (err) {
28      error.value = err instanceof Error ? err.message : 'Could not load the note'
29    }
30  }
31  
32  onMounted(load)
33 +watch(() => props.noteId, load)
34 +
35 +function setText(next: string) {
36 +  if (loadedId.value !== props.noteId) {
37 +    return
38 +  }
39 +  text.value = next
40 +  writeDraft(props.noteId, next)
41 +}
42 +
43 +function onInput(event: Event) {
44 +  if (event.target instanceof HTMLTextAreaElement) {
45 +    setText(event.target.value)
46 +  }
47 +}
48  
49  async function save() {
50 +  if (loadedId.value !== props.noteId) {
51 +    return
52 +  }
53    error.value = null
54 +  const current = notes.byId(props.noteId)
55    try {
56 +    await notes.save(current ? { ...current, body: text.value } : { id: props.noteId, body: text.value })
57    } catch (err) {
58      error.value = err instanceof Error ? err.message : 'Could not save the note'
59    }
60  }
__old hunk__
 <script setup lang="ts">
-import { onMounted, ref } from 'vue'
 import { useNotesStore } from '../stores/notes'
 
 const props = defineProps<{ noteId: string }>()
 const notes = useNotesStore()
 const text = ref('')
 const error = ref<string | null>(null)
 
 async function load() {
   error.value = null
   try {
     await notes.load()
-    text.value = notes.byId(props.noteId)?.body ?? ''
   } catch (err) {
     error.value = err instanceof Error ? err.message : 'Could not load the note'
   }
 }
 
 onMounted(load)
 
 async function save() {
   error.value = null
   try {
-    await notes.save({ id: props.noteId, body: text.value })
   } catch (err) {
     error.value = err instanceof Error ? err.message : 'Could not save the note'
   }
 }

@@ -30,9 +61,21 @@ async function save() {
__new hunk__
61  </script>
62  
63  <template>
64    <section class="note-editor">
65 +    <div class="note-editor__toolbar" role="toolbar" aria-label="Markdown snippets">
66 +      <button
67 +        v-for="(hint, index) in HINTS"
68 +        :key="index"
69 +        type="button"
70 +        class="note-editor__snippet"
71 +        @click="setText(text + hint)"
72 +      >
73 +        {{ hint }}
74 +      </button>
75 +    </div>
76 +    <textarea :value="text" rows="12" :readonly="loadedId !== noteId" @input="onInput" />
77 +    <NotePreview :markdown="text" />
78 +    <button type="button" :disabled="loadedId !== noteId" @click="save">Save</button>
79      <p v-if="error" class="note-editor__error">{{ error }}</p>
80    </section>
81  </template>
__old hunk__
 </script>
 
 <template>
   <section class="note-editor">
-    <textarea v-model="text" rows="12" />
-    <button type="button" @click="save">Save</button>
     <p v-if="error" class="note-editor__error">{{ error }}</p>
   </section>
 </template>


## File: 'src/components/NotePreview.vue'

@@ -1,14 +1,23 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { computed } from 'vue'
3 +import { renderMarkdown, sanitizeHtml } from '../utils/markdown'
4 +
5 +const props = defineProps<{ markdown: string }>()
6 +
7 +const previewHtml = computed(() => sanitizeHtml(renderMarkdown(props.markdown)))
8  </script>
9  
10  <template>
11 +  <div class="note-preview" v-html="previewHtml"></div>
12  </template>
13  
14  <style scoped>
15  .note-preview {
16 +  line-height: 1.5;
17 +}
18 +
19 +.note-preview :deep(pre) {
20    white-space: pre-wrap;
21    font-family: var(--font-mono);
22  }
23  </style>
__old hunk__
 <script setup lang="ts">
-defineProps<{ markdown: string }>()
 </script>
 
 <template>
-  <pre class="note-preview">{{ markdown }}</pre>
 </template>
 
 <style scoped>
 .note-preview {
   white-space: pre-wrap;
   font-family: var(--font-mono);
 }
 </style>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/components/NoteEditor.vue
lines: 71
header: Snippet Insertion Bug
content:
Toolbar snippets are appended with plain concatenation, no separator. The block-level snippets `> quote` and `- list item` only work when the text is empty or already ends with a newline. With existing text such as `Hello`, clicking them yields `Hello> quote` or `Hello- list item`, which markdown renders as literal text. `_italic_` appended directly after a word character (`word_italic_`) is also not emphasised, because underscore emphasis does not apply inside a word. The preview then shows plain text, so the button looks broken. Start block snippets on a new line when the text is non-empty and does not end with a newline.

--- R02 ---
file: src/components/NoteEditor.vue
lines: 25
header: Stale Draft Overwrite
content:
`load()` unconditionally prefers `readDraft(id)` over the server body, and drafts carry no timestamp or "unsaved draft" indicator. If a user leaves an unsaved draft and the note is later updated elsewhere (another device, another tab, or a collaborator), reopening the note silently shows the old draft instead of the current content; pressing Save then overwrites the newer server version with the stale text. Consider storing a timestamp/version with the draft and surfacing it (or discarding drafts older than the note's `updatedAt`).

--- R03 ---
file: src/components/NotePreview.vue
lines: 7
header: Render Cost
content:
The preview recomputes `marked.parse` plus a full DOMPurify sanitization pass on every keystroke because `props.markdown` changes with each character typed in the editor. On large notes this is expensive enough to cause visible input lag. Debouncing the markdown source used by the computed removes most of the cost while keeping the preview responsive.

--- R04 ---
file: src/utils/draftStorage.ts
lines: 1
header: Draft Key Scoping
content:
Drafts are keyed only by note id (`notes:draft:<id>`) with no user/session scoping and nothing clears them on sign-out. On a shared browser profile, if a second account opens a note whose id matches a leftover draft from the previous account, that user will see the previous user's unsaved note text. Prefix the key with the current user id (or clear the `notes:draft:` namespace on logout).

--- R05 ---
file: src/components/NoteEditor.vue
lines: 40
header: Per-Keystroke Storage Write
content:
`setText` calls `writeDraft` synchronously on every input event, serializing the entire note body into `localStorage` each time. For long notes this blocks the main thread on every keystroke and makes typing noticeably laggy. Debounce the write (and flush it on unmount / note switch so the last edits are not lost).

--- R06 ---
file: src/components/NoteEditor.vue
lines: 28
header: Stale Load Error
content:
Low impact. The new `props.noteId !== id` guard drops a stale successful load, but the `catch` block has no such guard. If the user switches from note A to note B and A's `notes.load()` rejects afterwards, A's failure sets `error` while B has loaded fine. The banner "Could not load the note" then shows over B's working editor, and B's load never clears it. Apply the same stale check in the `catch`.

=== END OF REMARKS ===
