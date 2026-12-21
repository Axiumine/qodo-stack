# Judge input item-272

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-272.json. Use only this file and the rubric.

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


## File: 'src/App.vue'

@@ -1,13 +1,45 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { computed, ref } from 'vue'
3  import AppHeader from './components/AppHeader.vue'
4 +import RefreshIndicator from './components/RefreshIndicator.vue'
5 +import SettingsPanel from './components/SettingsPanel.vue'
6 +import { fetchStatus } from './api/status'
7 +import { usePreferencesStore } from './stores/preferences'
8  import { useWorkspaceStore } from './stores/workspace'
9  
10  const workspace = useWorkspaceStore()
11 +const preferences = usePreferencesStore()
12 +const themeClass = computed(() => `theme-${preferences.theme}`)
13 +const settingsOpen = ref(false)
14  </script>
15  
16  <template>
17 +  <div class="app" :class="themeClass">
18      <AppHeader :title="workspace.title" @rename="workspace.rename" />
19 +    <RefreshIndicator :fetch-status="fetchStatus" />
20 +    <button type="button" class="app__settings-toggle" :aria-expanded="settingsOpen" @click="settingsOpen = !settingsOpen">
21 +      Settings
22 +    </button>
23 +    <SettingsPanel v-if="settingsOpen" :workspace-title="workspace.title" @rename="workspace.rename" />
24      <RouterView />
25    </div>
26  </template>
27 +
28 +<style>
29 +.theme-light {
30 +  color-scheme: light;
31 +}
32 +
33 +.theme-dark {
34 +  color-scheme: dark;
35 +}
36 +
37 +.theme-system {
38 +  color-scheme: light dark;
39 +}
40 +
41 +.app {
42 +  background: Canvas;
43 +  color: CanvasText;
44 +}
45 +</style>
__old hunk__
 <script setup lang="ts">
 import AppHeader from './components/AppHeader.vue'
 import { useWorkspaceStore } from './stores/workspace'
 
 const workspace = useWorkspaceStore()
 </script>
 
 <template>
-  <div class="app">
     <AppHeader :title="workspace.title" @rename="workspace.rename" />
     <RouterView />
   </div>
 </template>


## File: 'src/components/RefreshIndicator.vue'

@@ -0,0 +1,54 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
3 +import { usePreferencesStore } from '../stores/preferences'
4 +
5 +const props = defineProps<{ fetchStatus: () => Promise<string> }>()
6 +
7 +const preferences = usePreferencesStore()
8 +const status = ref('checking')
9 +const failed = ref(false)
10 +let timer: ReturnType<typeof setInterval> | undefined
11 +let inFlight = false
12 +
13 +async function refresh() {
14 +  if (inFlight) {
15 +    return
16 +  }
17 +  inFlight = true
18 +  try {
19 +    status.value = await props.fetchStatus()
20 +    failed.value = false
21 +  } catch {
22 +    failed.value = true
23 +  } finally {
24 +    inFlight = false
25 +  }
26 +}
27 +
28 +function stop() {
29 +  if (timer !== undefined) {
30 +    clearInterval(timer)
31 +    timer = undefined
32 +  }
33 +}
34 +
35 +function start() {
36 +  stop()
37 +  timer = setInterval(refresh, preferences.refreshMs)
38 +}
39 +
40 +onMounted(async () => {
41 +  start()
42 +  await refresh()
43 +})
44 +
45 +watch(() => preferences.refreshMs, start)
46 +onBeforeUnmount(stop)
47 +</script>
48 +
49 +<template>
50 +  <p class="refresh-indicator" :class="{ 'refresh-indicator--failed': failed }">
51 +    Status: {{ status }}
52 +    <span v-if="failed">(last refresh failed)</span>
53 +  </p>
54 +</template>


## File: 'src/components/SettingsPanel.vue'

@@ -0,0 +1,71 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed, ref, watch } from 'vue'
3 +import { THEMES, usePreferencesStore } from '../stores/preferences'
4 +
5 +const props = defineProps<{ workspaceTitle: string }>()
6 +const emit = defineEmits<{ (event: 'rename', title: string): void }>()
7 +
8 +const preferences = usePreferencesStore()
9 +const draftTitle = ref(props.workspaceTitle)
10 +const refreshInput = ref(String(preferences.refreshSeconds))
11 +const refreshError = ref<string | null>(null)
12 +
13 +const heading = computed(() => props.workspaceTitle || 'Untitled workspace')
14 +
15 +watch(
16 +  () => props.workspaceTitle,
17 +  (title) => {
18 +    draftTitle.value = title
19 +  },
20 +)
21 +
22 +function submitTitle() {
23 +  const title = draftTitle.value.trim()
24 +  if (title.length === 0) {
25 +    return
26 +  }
27 +  emit('rename', title)
28 +}
29 +
30 +function submitRefresh() {
31 +  refreshError.value = null
32 +  try {
33 +    preferences.setRefreshSeconds(Number(refreshInput.value))
34 +  } catch (error) {
35 +    refreshError.value = error instanceof RangeError ? error.message : 'Could not save the interval'
36 +  }
37 +}
38 +</script>
39 +
40 +<template>
41 +  <section class="settings-panel">
42 +    <h2>{{ heading }}</h2>
43 +
44 +    <form @submit.prevent="submitTitle">
45 +      <label for="workspace-title">Workspace name</label>
46 +      <input id="workspace-title" v-model="draftTitle" type="text" maxlength="80" />
47 +      <button type="submit" :disabled="draftTitle.trim().length === 0">Rename</button>
48 +    </form>
49 +
50 +    <fieldset>
51 +      <legend>Theme</legend>
52 +      <label v-for="theme in THEMES" :key="theme">
53 +        <input
54 +          type="radio"
55 +          name="theme"
56 +          :value="theme"
57 +          :checked="preferences.theme === theme"
58 +          @change="preferences.setTheme(theme)"
59 +        />
60 +        {{ theme }}
61 +      </label>
62 +    </fieldset>
63 +
64 +    <form @submit.prevent="submitRefresh">
65 +      <label for="refresh-seconds">Refresh every (seconds)</label>
66 +      <input id="refresh-seconds" v-model="refreshInput" type="text" inputmode="numeric" />
67 +      <button type="submit">Save</button>
68 +      <p v-if="refreshError" class="settings-panel__error" role="alert">{{ refreshError }}</p>
69 +    </form>
70 +  </section>
71 +</template>


## File: 'src/api/status.ts'

@@ -1,8 +1,13 @@ 
__new hunk__
1 +const STATUS_TIMEOUT_MS = 10_000
2 +
3  export async function fetchStatus(): Promise<string> {
4 +  const response = await fetch('/api/status', { signal: AbortSignal.timeout(STATUS_TIMEOUT_MS) })
5    if (!response.ok) {
6      throw new Error(`status request failed with ${response.status}`)
7    }
8 +  const body: unknown = await response.json()
9 +  if (typeof body !== 'object' || body === null || !('state' in body) || typeof body.state !== 'string') {
10 +    throw new Error('status response has an unexpected shape')
11 +  }
12    return body.state
13  }
__old hunk__
 export async function fetchStatus(): Promise<string> {
-  const response = await fetch('/api/status')
   if (!response.ok) {
     throw new Error(`status request failed with ${response.status}`)
   }
-  const body = (await response.json()) as { state: string }
   return body.state
 }


## File: 'src/stores/preferences.test.ts'

@@ -0,0 +1,58 @@
__new hunk__
1 +// @vitest-environment jsdom
2 +import { createPinia, setActivePinia } from 'pinia'
3 +import { beforeEach, describe, expect, it } from 'vitest'
4 +import { usePreferencesStore } from './preferences'
5 +
6 +function freshStore() {
7 +  setActivePinia(createPinia())
8 +  return usePreferencesStore()
9 +}
10 +
11 +describe('preferences store', () => {
12 +  beforeEach(() => {
13 +    window.localStorage.clear()
14 +  })
15 +
16 +  it('starts with the system theme and a 30 second refresh', () => {
17 +    const store = freshStore()
18 +    expect(store.theme).toBe('system')
19 +    expect(store.refreshSeconds).toBe(30)
20 +    expect(store.refreshMs).toBe(30000)
21 +  })
22 +
23 +  it('restores stored values', () => {
24 +    window.localStorage.setItem('ui:theme', 'dark')
25 +    window.localStorage.setItem('ui:refresh-seconds', '90')
26 +    const store = freshStore()
27 +    expect(store.theme).toBe('dark')
28 +    expect(store.refreshSeconds).toBe(90)
29 +  })
30 +
31 +  it('ignores stored values that are not valid', () => {
32 +    window.localStorage.setItem('ui:theme', 'neon')
33 +    window.localStorage.setItem('ui:refresh-seconds', '9000')
34 +    const store = freshStore()
35 +    expect(store.theme).toBe('system')
36 +    expect(store.refreshSeconds).toBe(30)
37 +  })
38 +
39 +  it('ignores a refresh value with trailing text', () => {
40 +    window.localStorage.setItem('ui:refresh-seconds', '45s')
41 +    expect(freshStore().refreshSeconds).toBe(30)
42 +  })
43 +
44 +  it('persists a new theme', () => {
45 +    const store = freshStore()
46 +    store.setTheme('light')
47 +    expect(window.localStorage.getItem('ui:theme')).toBe('light')
48 +  })
49 +
50 +  it('rejects an interval outside the allowed range', () => {
51 +    const store = freshStore()
52 +    expect(() => store.setRefreshSeconds(2)).toThrow(RangeError)
53 +    expect(() => store.setRefreshSeconds(1.5)).toThrow(RangeError)
54 +    store.setRefreshSeconds(60)
55 +    expect(store.refreshSeconds).toBe(60)
56 +    expect(window.localStorage.getItem('ui:refresh-seconds')).toBe('60')
57 +  })
58 +})


## File: 'src/stores/preferences.ts'

@@ -0,0 +1,72 @@
__new hunk__
1 +import { defineStore } from 'pinia'
2 +import { computed, ref } from 'vue'
3 +
4 +export const THEMES = ['light', 'dark', 'system'] as const
5 +export type Theme = (typeof THEMES)[number]
6 +
7 +const THEME_KEY = 'ui:theme'
8 +const REFRESH_KEY = 'ui:refresh-seconds'
9 +const DEFAULT_REFRESH_SECONDS = 30
10 +const MIN_REFRESH_SECONDS = 5
11 +const MAX_REFRESH_SECONDS = 600
12 +
13 +function readStored(key: string): string | null {
14 +  try {
15 +    return window.localStorage.getItem(key)
16 +  } catch {
17 +    return null
18 +  }
19 +}
20 +
21 +function writeStored(key: string, value: string): void {
22 +  try {
23 +    window.localStorage.setItem(key, value)
24 +  } catch {
25 +    return
26 +  }
27 +}
28 +
29 +function isTheme(value: unknown): value is Theme {
30 +  return typeof value === 'string' && (THEMES as readonly string[]).includes(value)
31 +}
32 +
33 +function isValidRefresh(seconds: number): boolean {
34 +  return Number.isInteger(seconds) && seconds >= MIN_REFRESH_SECONDS && seconds <= MAX_REFRESH_SECONDS
35 +}
36 +
37 +function loadTheme(): Theme {
38 +  const stored = readStored(THEME_KEY)
39 +  return isTheme(stored) ? stored : 'system'
40 +}
41 +
42 +function loadRefreshSeconds(): number {
43 +  const raw = readStored(REFRESH_KEY)
44 +  if (raw === null || !/^\d{1,3}$/.test(raw)) {
45 +    return DEFAULT_REFRESH_SECONDS
46 +  }
47 +  const seconds = parseInt(raw, 10)
48 +  return isValidRefresh(seconds) ? seconds : DEFAULT_REFRESH_SECONDS
49 +}
50 +
51 +export const usePreferencesStore = defineStore('preferences', () => {
52 +  const theme = ref<Theme>(loadTheme())
53 +  const refreshSeconds = ref(loadRefreshSeconds())
54 +  const refreshMs = computed(() => refreshSeconds.value * 1000)
55 +
56 +  function setTheme(next: Theme) {
57 +    theme.value = next
58 +    writeStored(THEME_KEY, next)
59 +  }
60 +
61 +  function setRefreshSeconds(next: number) {
62 +    if (!isValidRefresh(next)) {
63 +      throw new RangeError(
64 +        `refresh interval must be a whole number of seconds from ${MIN_REFRESH_SECONDS} to ${MAX_REFRESH_SECONDS}`,
65 +      )
66 +    }
67 +    refreshSeconds.value = next
68 +    writeStored(REFRESH_KEY, String(next))
69 +  }
70 +
71 +  return { theme, refreshSeconds, refreshMs, setTheme, setRefreshSeconds }
72 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/App.vue
lines: 29-39
header: Theme Scope
content:
The `theme-*` class is bound to the inner `.app` div, so `color-scheme` only applies to that subtree. The document root keeps the default scheme, meaning the page background, scrollbars and any element rendered outside `.app` (portals, overlays, the body itself) stay light even when the user selects the dark theme. Setting the class on `document.documentElement` (or declaring the scheme on `:root`) would make the whole document follow the preference.

--- R02 ---
file: src/App.vue
lines: 42-43
header: Invalid CSS values
content:
The declarations `background: Canvas;` and `color: CanvasText;` use bare identifiers that are not valid CSS values. Browsers will silently ignore these rules, so the `.app` element will have no background or text color applied. These should be CSS custom properties referenced via `var()`, e.g. `var(--canvas)` and `var(--canvas-text)` (verify the exact token names used elsewhere in the project).

--- R03 ---
file: src/api/status.ts
lines: 4
header: Compatibility
content:
`AbortSignal.timeout` is called unconditionally. In environments that do not implement it (older Safari/Firefox, or non-browser/jsdom runtimes) the call throws `TypeError: AbortSignal.timeout is not a function` synchronously, so every status poll rejects and `RefreshIndicator` permanently shows "last refresh failed" even when the endpoint is healthy. Only affects browsers predating `AbortSignal.timeout` support, but the failure mode is total rather than degraded.

--- R04 ---
file: src/stores/preferences.ts
lines: 21-27
header: Silent Persistence Failure
content:
`writeStored` swallows every `localStorage` error (quota exceeded, storage disabled, privacy modes that block writes). `setTheme` and `setRefreshSeconds` still update the in-memory state and return normally, so the UI reports success while the preference is lost on the next reload. The user has no way to tell that their theme or refresh interval was not saved.

=== END OF REMARKS ===
