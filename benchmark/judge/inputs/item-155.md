# Judge input item-155

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-155.json. Use only this file and the rubric.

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

@@ -1,19 +1,54 @@ 
__new hunk__
1  import { defineStore } from 'pinia'
2  import { api } from '../api'
3  import type { Task, TaskStatus } from '../types'
4  
5 +function replaceTask(tasks: Task[], next: Task) {
6 +  const index = tasks.findIndex((task) => task.id === next.id)
7 +  if (index !== -1) {
8 +    tasks[index] = next
9 +  }
10 +}
11 +
12 +const moving = new Set<string>()
13 +
14  export const useTasksStore = defineStore('tasks', {
15    state: () => ({
16      tasks: [] as Task[],
17 +    loadError: null as string | null,
18    }),
19    getters: {
20      byStatus: (state) => (status: TaskStatus) =>
21        state.tasks.filter((task) => task.status === status).sort((a, b) => a.position - b.position),
22 +    ordered: (state) => [...state.tasks].sort((a, b) => a.position - b.position),
23    },
24    actions: {
25      async load() {
26 +      try {
27 +        this.tasks = await api.get<Task[]>('/tasks')
28 +        this.loadError = null
29 +      } catch (error) {
30 +        this.loadError = error instanceof Error ? error.message : 'Could not load tasks'
31 +      }
32 +    },
33 +    async moveTask(id: string, status: TaskStatus) {
34 +      if (moving.has(id)) {
35 +        throw new Error('This task is still being saved')
36 +      }
37 +      const previous = this.tasks.find((task) => task.id === id)
38 +      if (!previous) {
39 +        return
40 +      }
41 +      moving.add(id)
42 +      replaceTask(this.tasks, Object.assign({}, previous, { status }))
43 +      try {
44 +        await api.put<Task>(`/tasks/${id}/status`, { status })
45 +      } catch (error) {
46 +        replaceTask(this.tasks, previous)
47 +        throw error
48 +      } finally {
49 +        moving.delete(id)
50 +      }
51      },
52      async setStatus(id: string, status: TaskStatus) {
53        await api.put<Task>(`/tasks/${id}/status`, { status })
54        await this.load()
__old hunk__
 import { defineStore } from 'pinia'
 import { api } from '../api'
 import type { Task, TaskStatus } from '../types'
 
 export const useTasksStore = defineStore('tasks', {
   state: () => ({
     tasks: [] as Task[],
   }),
   getters: {
     byStatus: (state) => (status: TaskStatus) =>
       state.tasks.filter((task) => task.status === status).sort((a, b) => a.position - b.position),
   },
   actions: {
     async load() {
-      this.tasks = await api.get<Task[]>('/tasks')
     },
     async setStatus(id: string, status: TaskStatus) {
       await api.put<Task>(`/tasks/${id}/status`, { status })
       await this.load()


## File: 'src/types.ts'

@@ -1,6 +1,12 @@ 
__new hunk__
1  export type TaskStatus = 'todo' | 'doing' | 'done'
2  
3 +export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
4 +  todo: 'To do',
5 +  doing: 'In progress',
6 +  done: 'Done',
7 +}
8 +
9  export interface Task {
10    id: string
11    title: string
12    status: TaskStatus


## File: 'src/utils/taskFilter.test.ts'

@@ -0,0 +1,25 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import type { Task } from '../types'
3 +import { matchesQuery } from './taskFilter'
4 +
5 +function task(overrides: Partial<Task> = {}): Task {
6 +  return { id: 't1', title: 'Write docs', status: 'todo', position: 1, ...overrides }
7 +}
8 +
9 +describe('matchesQuery', () => {
10 +  it('matches everything for an empty or blank query', () => {
11 +    expect(matchesQuery(task(), '')).toBe(true)
12 +    expect(matchesQuery(task(), '   ')).toBe(true)
13 +  })
14 +
15 +  it('matches the title ignoring case', () => {
16 +    expect(matchesQuery(task(), 'WRITE')).toBe(true)
17 +    expect(matchesQuery(task(), 'deploy')).toBe(false)
18 +  })
19 +
20 +  it('treats regular expression characters literally', () => {
21 +    expect(matchesQuery(task({ title: 'Fix a+b (draft)' }), 'a+b')).toBe(true)
22 +    expect(matchesQuery(task({ title: 'Fix axb' }), 'a.b')).toBe(false)
23 +    expect(matchesQuery(task({ title: 'Fix [x' }), '[x')).toBe(true)
24 +  })
25 +})


## File: 'src/utils/taskFilter.ts'

@@ -0,0 +1,14 @@
__new hunk__
1 +import type { Task } from '../types'
2 +
3 +function escapeRegExp(text: string): string {
4 +  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
5 +}
6 +
7 +export function matchesQuery(task: Task, query: string): boolean {
8 +  const needle = query.trim()
9 +  if (needle.length === 0) {
10 +    return true
11 +  }
12 +  const pattern = new RegExp(escapeRegExp(needle), 'i')
13 +  return pattern.test(task.title)
14 +}


## File: 'src/components/TaskBoard.vue'

@@ -1,19 +1,53 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { onMounted, ref } from 'vue'
3  import TaskColumn from './TaskColumn.vue'
4  import { useTasksStore } from '../stores/tasks'
5 +import { TASK_STATUS_LABELS } from '../types'
6 +import type { TaskStatus } from '../types'
7 +
8 +const COLUMNS = (Object.keys(TASK_STATUS_LABELS) as TaskStatus[]).map((status) => ({
9 +  status,
10 +  title: TASK_STATUS_LABELS[status],
11 +}))
12  
13  const tasks = useTasksStore()
14 +const query = ref('')
15 +const loaded = ref(false)
16 +const moveError = ref<string | null>(null)
17 +
18 +onMounted(async () => {
19 +  await tasks.load()
20 +  loaded.value = true
21 +})
22  
23 +async function onDropTask(id: string, status: TaskStatus) {
24 +  moveError.value = null
25 +  try {
26 +    await tasks.moveTask(id, status)
27 +  } catch (error) {
28 +    moveError.value = error instanceof Error ? error.message : 'Could not move the task'
29 +  }
30 +}
31  </script>
32  
33  <template>
34    <div class="task-board">
35 +    <header class="task-board__header">
36 +      <input v-model.trim="query" type="search" placeholder="Filter tasks" aria-label="Filter tasks" />
37 +    </header>
38 +    <p v-if="!loaded">Loading tasks</p>
39 +    <p v-if="tasks.loadError" class="task-board__error" role="alert">{{ tasks.loadError }}</p>
40 +    <p v-if="moveError" class="task-board__error" role="alert">{{ moveError }}</p>
41      <div class="task-board__columns">
42 +      <TaskColumn
43 +        v-for="column in COLUMNS"
44 +        :key="column.status"
45 +        :title="column.title"
46 +        :status="column.status"
47 +        :tasks="tasks.ordered"
48 +        :query="query"
49 +        @drop-task="onDropTask"
50 +      />
51      </div>
52    </div>
53  </template>
__old hunk__
 <script setup lang="ts">
-import { onMounted } from 'vue'
 import TaskColumn from './TaskColumn.vue'
 import { useTasksStore } from '../stores/tasks'
 
 const tasks = useTasksStore()
 
-onMounted(() => tasks.load())
 </script>
 
 <template>
   <div class="task-board">
     <div class="task-board__columns">
-      <TaskColumn title="To do" :tasks="tasks.byStatus('todo')" />
-      <TaskColumn title="In progress" :tasks="tasks.byStatus('doing')" />
-      <TaskColumn title="Done" :tasks="tasks.byStatus('done')" />
     </div>
   </div>
 </template>


## File: 'src/components/TaskColumn.vue'

@@ -1,19 +1,45 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { computed } from 'vue'
3  import TaskCard from './TaskCard.vue'
4 +import { matchesQuery } from '../utils/taskFilter'
5 +import type { Task, TaskStatus } from '../types'
6  
7 +const props = defineProps<{
8    title: string
9 +  status: TaskStatus
10    tasks: Task[]
11 +  query: string
12  }>()
13 +
14 +const emit = defineEmits<{ (event: 'drop-task', id: string, status: TaskStatus): void }>()
15 +
16 +const { status, query } = props
17 +
18 +const visible = computed(() => props.tasks.filter((task) => task.status === status && matchesQuery(task, query)))
19 +
20 +function onDragStart(event: DragEvent, id: string) {
21 +  event.dataTransfer?.setData('text/plain', id)
22 +}
23 +
24 +function onDrop(event: DragEvent) {
25 +  const id = event.dataTransfer?.getData('text/plain')
26 +  if (id) {
27 +    emit('drop-task', id, status)
28 +  }
29 +}
30  </script>
31  
32  <template>
33 +  <section class="task-column" @dragover.prevent @drop.prevent="onDrop">
34 +    <h3>{{ title }} ({{ visible.length }})</h3>
35      <ul>
36 +      <li
37 +        v-for="task in visible"
38 +        :key="task.id"
39 +        draggable="true"
40 +        @dragstart="onDragStart($event, task.id)"
41 +      >
42          <TaskCard :task="task" />
43        </li>
44      </ul>
45    </section>
__old hunk__
 <script setup lang="ts">
 import TaskCard from './TaskCard.vue'
-import type { Task } from '../types'
 
-defineProps<{
   title: string
   tasks: Task[]
 }>()
 </script>
 
 <template>
-  <section class="task-column">
-    <h3>{{ title }}</h3>
     <ul>
-      <li v-for="task in tasks" :key="task.id">
         <TaskCard :task="task" />
       </li>
     </ul>
   </section>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: src/components/TaskColumn.vue
lines: 24-29
header: Redundant API call
content:
Dropping a task onto the column it already belongs to still triggers `moveTask`, which makes a `PUT` request to the server even though the status hasn't changed. This is a wasted network round-trip and can briefly show a "saving" state (via the `moving` set) for a no-op. A simple guard in `onDrop` (or at the top of `moveTask`) comparing the task's current status to the target status would avoid this.

--- R02 ---
file: src/stores/tasks.ts
lines: 43-44
header: Stale Position
content:
The optimistic update only overrides `status` and the response from `PUT /tasks/{id}/status` is discarded, so the moved task keeps the `position` it had in its old column. Since both `ordered` and `byStatus` sort by `position`, the task can now tie with an existing task in the target column and its placement becomes arbitrary until the next `load()`. Applying the returned task keeps client state consistent with the server.

--- R03 ---
file: src/stores/tasks.ts
lines: 26-31
header: Silent Failure
content:
`load()` now swallows errors, but `setStatus` still does `await this.load()` after its PUT. When the reload fails, `setStatus` resolves normally and the caller sees success while the list stays stale. Only `loadError` signals the failure. Callers that rely on `setStatus` throwing will not notice.

--- R04 ---
file: src/components/TaskColumn.vue
lines: 16-18
header: Lost Reactivity
content:
`status` and `query` are destructured from the `props` variable. This copies the values once at setup, and Vue's reactive props destructure only applies when destructuring directly from `defineProps()`. The `computed` therefore keeps using the initial `query` (an empty string) forever. Typing in the filter input will not filter the cards. Read `props.query` and `props.status` inside the computed and the drop handler instead.

--- R05 ---
file: src/components/TaskColumn.vue
lines: 18
header: Reactivity Bug
content:
Destructuring `props` with `const { status, query } = props` captures non-reactive snapshots of the prop values. The `visible` computed reads `query` from the closure, which is frozen at its initial value (empty string). When the user types in the search box, the `query` prop changes but the computed never re-evaluates, so the filter is non-functional. Use `props.query` and `props.status` directly inside the computed to preserve reactivity.

--- R06 ---
file: src/stores/tasks.ts
lines: 44
header: Stale Server Data
content:
After a successful move, the `api.put<Task>` response is discarded and the task keeps the locally copied fields (only `status` is changed). The previous `setStatus` called `this.load()` after the PUT to pick up server state. If the backend recalculates `position` (or other fields) when the status changes, the moved card stays in the wrong place and may share a `position` with another card in the target column until the next full load. Apply the returned task (or reload) once the request succeeds.

--- R07 ---
file: src/stores/tasks.ts
lines: 41
header: Unneeded Request
content:
`moveTask` does not check whether `previous.status` already equals `status`. Dropping a card back onto its own column, which is easy to do in drag and drop, sends a PUT request and flips the moving state for no change. Return early when the status is unchanged.

--- R08 ---
file: src/components/TaskColumn.vue
lines: 27
header: Lost Reactivity
content:
The drop handler emits the destructured `status`, a non-reactive copy made at setup. It is only correct while the prop never changes. Use `props.status` so the emitted value follows the prop.

--- R09 ---
file: src/components/TaskColumn.vue
lines: 16-18
header: Possible Bug
content:
Destructuring `props` into `const { status, query } = props` copies the values once at setup time, so the `visible` computed only tracks `props.tasks`. When the user types in the filter box on the board, `query` changes but the computed has no reactive dependency on it, so it stays cached and the task list is never re-filtered. Read `props.query`/`props.status` inside the computed instead (keeping `status` for the emit is fine since it never changes).

--- R10 ---
file: src/components/TaskColumn.vue
lines: 16-18
header: Lost Reactivity
content:
`const { status, query } = props` copies the prop values once at setup, so `query` is a plain string that never changes. The `visible` computed therefore keeps filtering with the initial empty query. Typing in the "Filter tasks" input in `TaskBoard.vue` has no effect on any column, so the new filter feature does not work. Read `props.query` inside the computed instead. `status` is fixed per column (the column is keyed by it), so the snapshot is fine for that one.

--- R11 ---
file: src/stores/tasks.ts
lines: 44
header: Possible Bug
content:
After a successful `moveTask`, the server response is discarded and the store keeps only the optimistic copy. Server-side changes such as a new `position` are never applied, and nothing reloads. `ordered` sorts by `position`, so a moved task can show in the wrong order until the next `load()`. Apply the `api.put` result with `replaceTask`, or reload after success.

=== END OF REMARKS ===
