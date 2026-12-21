# Judge input item-157

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-157.json. Use only this file and the rubric.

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


## File: 'src/stores/tasks.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import { defineStore } from 'pinia'
2  import { api } from '../api'
3 +import { addMonths } from '../utils/dueDates'
4  
5  export interface Task {
6    id: string
7    title: string

@@ -22,10 +23,22 @@ export const useTasksStore = defineStore('tasks', {
__new hunk__
23      async update(task: Task) {
24        const saved = await api.put<Task>(`/tasks/${encodeURIComponent(task.id)}`, task)
25        const index = this.tasks.findIndex((item) => item.id === saved.id)
26        if (index !== -1) {
27          this.tasks[index] = saved
28        }
29        return saved
30      },
31 +    async snooze(id: string, today: string) {
32 +      const task = this.byId(id)
33 +      if (!task) {
34 +        throw new Error('This task no longer exists')
35 +      }
36 +      const base = task.due === null || task.due < today ? today : task.due
37 +      const due = addMonths(base, 1)
38 +      if (due === null) {
39 +        throw new Error(`Cannot snooze a task due on ${base}`)
40 +      }
41 +      return this.update({ ...task, due })
42 +    },
43    },
44  })


## File: 'src/utils/dueDates.test.ts'

@@ -0,0 +1,57 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { addMonths, daysBetween, daysInMonth, formatDateOnly, parseDateOnly, todayDateOnly } from './dueDates'
3 +
4 +describe('parseDateOnly', () => {
5 +  it('accepts real calendar dates only', () => {
6 +    expect(parseDateOnly('2028-02-29')).toEqual({ year: 2028, month: 2, day: 29 })
7 +    expect(parseDateOnly('2026-02-29')).toBeNull()
8 +    expect(parseDateOnly('2026-13-01')).toBeNull()
9 +    expect(parseDateOnly('2026-3-1')).toBeNull()
10 +    expect(parseDateOnly('2026-03-01T00:00:00Z')).toBeNull()
11 +  })
12 +})
13 +
14 +describe('daysInMonth', () => {
15 +  it('knows the length of every month', () => {
16 +    expect([1, 2, 3, 4, 12].map((month) => daysInMonth(2026, month))).toEqual([31, 28, 31, 30, 31])
17 +    expect(daysInMonth(2028, 2)).toBe(29)
18 +  })
19 +})
20 +
21 +describe('daysBetween', () => {
22 +  it('counts calendar days across the spring and autumn clock changes', () => {
23 +    expect(daysBetween('2026-03-28', '2026-03-30')).toBe(2)
24 +    expect(daysBetween('2026-10-24', '2026-10-26')).toBe(2)
25 +    expect(daysBetween('2026-03-30', '2026-03-28')).toBe(-2)
26 +  })
27 +
28 +  it('returns null for invalid input', () => {
29 +    expect(daysBetween('soon', '2026-03-30')).toBeNull()
30 +  })
31 +})
32 +
33 +describe('addMonths', () => {
34 +  it('keeps the day when the target month has it', () => {
35 +    expect(addMonths('2026-03-15', 1)).toBe('2026-04-15')
36 +    expect(addMonths('2026-12-15', 1)).toBe('2027-01-15')
37 +    expect(addMonths('2026-01-10', -1)).toBe('2025-12-10')
38 +  })
39 +
40 +  it('clamps to the end of shorter months', () => {
41 +    expect(addMonths('2026-01-31', 1)).toBe('2026-02-28')
42 +    expect(addMonths('2028-01-31', 1)).toBe('2028-02-29')
43 +    expect(addMonths('2026-03-31', 1)).toBe('2026-04-30')
44 +  })
45 +})
46 +
47 +describe('todayDateOnly and formatDateOnly', () => {
48 +  it('uses the local calendar day for today', () => {
49 +    expect(todayDateOnly(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05')
50 +    expect(todayDateOnly(new Date(2026, 8, 9, 0, 5))).toBe('2026-09-09')
51 +  })
52 +
53 +  it('prints the stored date whatever the time zone', () => {
54 +    expect(formatDateOnly('2026-03-01', 'en-US')).toBe('Mar 1, 2026')
55 +    expect(formatDateOnly('not a date', 'en-US')).toBe('not a date')
56 +  })
57 +})


## File: 'src/utils/dueDates.ts'

@@ -0,0 +1,68 @@
__new hunk__
1 +const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/
2 +const DAY_MS = 86_400_000
3 +
4 +export interface DateParts {
5 +  year: number
6 +  month: number
7 +  day: number
8 +}
9 +
10 +function pad(value: number): string {
11 +  return String(value).padStart(2, '0')
12 +}
13 +
14 +export function daysInMonth(year: number, month: number): number {
15 +  return new Date(Date.UTC(year, month, 0)).getUTCDate()
16 +}
17 +
18 +export function parseDateOnly(value: string): DateParts | null {
19 +  const match = DATE_ONLY.exec(value)
20 +  if (!match) {
21 +    return null
22 +  }
23 +  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])]
24 +  if (year < 1900 || month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) {
25 +    return null
26 +  }
27 +  return { year, month, day }
28 +}
29 +
30 +export function toDateOnly(parts: DateParts): string {
31 +  return `${parts.year}-${pad(parts.month)}-${pad(parts.day)}`
32 +}
33 +
34 +export function todayDateOnly(now: Date = new Date()): string {
35 +  return toDateOnly({ year: now.getFullYear(), month: now.getMonth() + 1, day: now.getDate() })
36 +}
37 +
38 +function utcMidnight(parts: DateParts): number {
39 +  return Date.UTC(parts.year, parts.month - 1, parts.day)
40 +}
41 +
42 +export function daysBetween(from: string, to: string): number | null {
43 +  const start = parseDateOnly(from)
44 +  const end = parseDateOnly(to)
45 +  if (start === null || end === null) {
46 +    return null
47 +  }
48 +  return (utcMidnight(end) - utcMidnight(start)) / DAY_MS
49 +}
50 +
51 +export function addMonths(value: string, months: number): string | null {
52 +  const parts = parseDateOnly(value)
53 +  if (parts === null) {
54 +    return null
55 +  }
56 +  const index = parts.year * 12 + (parts.month - 1) + months
57 +  const year = Math.floor(index / 12)
58 +  const month = index - year * 12 + 1
59 +  return toDateOnly({ year, month, day: Math.min(parts.day, daysInMonth(year, month)) })
60 +}
61 +
62 +export function formatDateOnly(value: string, locale: string): string {
63 +  const parts = parseDateOnly(value)
64 +  if (parts === null) {
65 +    return value
66 +  }
67 +  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(utcMidnight(parts)))
68 +}


## File: 'src/components/DueDateBadge.vue'

@@ -0,0 +1,53 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed } from 'vue'
3 +import { daysBetween, formatDateOnly, todayDateOnly } from '../utils/dueDates'
4 +
5 +type Tone = 'neutral' | 'soon' | 'overdue'
6 +
7 +const props = defineProps<{ due?: string | null; done?: boolean; locale: string }>()
8 +
9 +const badge = computed<{ tone: Tone; text: string } | null>(() => {
10 +  if (props.due == null) {
11 +    return null
12 +  }
13 +  const days = daysBetween(todayDateOnly(), props.due)
14 +  if (days === null) {
15 +    return null
16 +  }
17 +  const label = formatDateOnly(props.due, props.locale)
18 +  if (props.done) {
19 +    return { tone: 'neutral', text: label }
20 +  }
21 +  if (days < 0) {
22 +    return { tone: 'overdue', text: `Overdue since ${label}` }
23 +  }
24 +  if (days === 0) {
25 +    return { tone: 'soon', text: 'Due today' }
26 +  }
27 +  if (days === 1) {
28 +    return { tone: 'soon', text: 'Due tomorrow' }
29 +  }
30 +  return { tone: days <= 7 ? 'soon' : 'neutral', text: `Due ${label}` }
31 +})
32 +</script>
33 +
34 +<template>
35 +  <span v-if="badge" class="due-badge" :class="`due-badge--${badge.tone}`">{{ badge.text }}</span>
36 +</template>
37 +
38 +<style scoped>
39 +.due-badge {
40 +  border-radius: 999px;
41 +  padding: 0 0.5rem;
42 +  font-size: 0.75rem;
43 +}
44 +
45 +.due-badge--soon {
46 +  background: var(--warning-bg);
47 +}
48 +
49 +.due-badge--overdue {
50 +  background: var(--danger-bg);
51 +  color: var(--danger-fg);
52 +}
53 +</style>


## File: 'src/components/TaskRow.vue'

@@ -1,13 +1,34 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { ref } from 'vue'
3 +import DueDateBadge from './DueDateBadge.vue'
4  import { useTasksStore, type Task } from '../stores/tasks'
5 +import { todayDateOnly } from '../utils/dueDates'
6  
7  const props = defineProps<{ task: Task }>()
8  const tasks = useTasksStore()
9 +const locale = navigator.language
10 +const snoozing = ref(false)
11 +const error = ref<string | null>(null)
12  
13  async function toggle() {
14    await tasks.update({ ...props.task, done: !props.task.done })
15  }
16 +
17 +async function snooze() {
18 +  if (snoozing.value) {
19 +    return
20 +  }
21 +  snoozing.value = true
22 +  error.value = null
23 +  try {
24 +    await tasks.snooze(props.task.id, todayDateOnly())
25 +  } catch (err) {
26 +    error.value = err instanceof Error ? err.message : 'Could not snooze the task'
27 +  } finally {
28 +    snoozing.value = false
29 +  }
30 +}
31  </script>
32  
33  <template>
34    <li class="task-row">

@@ -14,7 +35,9 @@ async function toggle() {
__new hunk__
35      <label>
36        <input type="checkbox" :checked="task.done" @change="toggle" />
37        {{ task.title }}
38      </label>
39 +    <DueDateBadge :due="task.due" :done="task.done" :locale="locale" />
40 +    <button v-if="!task.done" type="button" class="task-row__snooze" :disabled="snoozing" @click="snooze">+1 month</button>
41 +    <span v-if="error" class="task-row__error" role="alert">{{ error }}</span>
42    </li>
43  </template>
__old hunk__
     <label>
       <input type="checkbox" :checked="task.done" @change="toggle" />
       {{ task.title }}
     </label>
-    <span v-if="task.due" class="task-row__due">{{ task.due }}</span>
   </li>
 </template>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/components/DueDateBadge.vue
lines: 13
header: Stale Date at Midnight
content:
`todayDateOnly()` is called inside the `badge` computed but is not a reactive dependency, so the computed only re-evaluates when `props.due` or `props.done` change. If the app remains open across midnight without any other state change, the badge will continue to show the previous day's relative labels (e.g., "Due today" for a task that is now overdue) until an unrelated re-render occurs. This is a narrow trigger (requires the app to be idle across midnight), but it can produce a visibly wrong label.

--- R02 ---
file: src/stores/tasks.ts
lines: 36-37
header: Possible Bug
content:
The `snooze` guard only treats a `null` due date as "no due date". If `task.due` is `undefined` (the field is optional in the UI types, e.g. `DueDateBadge` declares `due?: string | null`), then `task.due === null` is false and `undefined < today` is also false, so `base` becomes `undefined`. `addMonths(undefined, 1)` returns `null` and the action throws "Cannot snooze a task due on undefined" instead of snoozing from today. Using a falsy check covers both `null` and `undefined`.

--- R03 ---
file: src/components/DueDateBadge.vue
lines: 13
header: Stale Badge
content:
The `badge` computed calls `todayDateOnly()` directly, which has no reactive dependency, so it is only recomputed when `due`, `done`, or `locale` change. A task list left open across midnight keeps showing the previous day's state (e.g. "Due today" stays "Due today" instead of turning into "Overdue since ...") until some unrelated reactive change forces a re-render. Track today in a ref that is refreshed (for example on an interval or on `visibilitychange`) and depend on that ref instead.

--- R04 ---
file: src/utils/dueDates.ts
lines: 57-59
header: Range Check
content:
Only affects dates at the edge of the supported range. `addMonths` can return a string that `parseDateOnly` rejects, because `parseDateOnly` accepts only years 1900-9999 and `addMonths` does not check the result year. `addMonths('9999-12-31', 1)` returns `10000-01-31` and `addMonths('1900-01-15', -1)` returns `1899-12-15`. Neither is `null`, so the `due === null` guard in `snooze` does not trigger. The malformed due date is then saved, and `DueDateBadge` hides the badge for it because `daysBetween` returns `null`. A task with a far-future sentinel date such as 9999-12-31 is the realistic trigger.

--- R05 ---
file: src/components/DueDateBadge.vue
lines: 13
header: Stale Badge
content:
Low severity. The `badge` computed reads the current date through `todayDateOnly()`, but Vue only tracks `props.due`, `props.done` and `props.locale`, so the clock is not a reactive input. In a tab left open past midnight, a row that said "Due tomorrow" keeps saying it on the day it is due. A row that said "Due today" never turns into "Overdue since ..." until the task changes or the page reloads. A shared reactive "today" ref that refreshes at local midnight would fix it.

=== END OF REMARKS ===
