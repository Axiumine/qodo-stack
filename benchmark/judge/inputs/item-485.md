# Judge input item-485

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-485.json. Use only this file and the rubric.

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


## File: 'server/src/notes/routes.ts'

@@ -2,8 +2,10 @@ 
__new hunk__
2  import { pool } from '../db'
3  
4  export const notesRouter = Router()
5  
6 +const CLIENT_KEY = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
7 +
8  notesRouter.get('/notes', async (req, res) => {
9    const { rows } = await pool.query(
10      'SELECT id, text, created_at FROM notes WHERE user_id = $1 ORDER BY created_at DESC LIMIT 100',
11      [req.user!.id],

@@ -14,12 +16,32 @@ 
__new hunk__
16  notesRouter.post('/notes', async (req, res) => {
17    const text = typeof req.body?.text === 'string' ? req.body.text.trim() : ''
18    if (text === '' || text.length > 5000) {
19      res.status(400).json({ error: 'text must be 1-5000 characters' })
20      return
21    }
22 +  const clientKey = req.get('Idempotency-Key')
23 +  if (clientKey !== undefined && !CLIENT_KEY.test(clientKey)) {
24 +    res.status(400).json({ error: 'Idempotency-Key must be a UUID' })
25 +    return
26 +  }
27 +  const userId = req.user!.id
28 +  const inserted = await pool.query(
29 +    `INSERT INTO notes (user_id, text, client_key) VALUES ($1, $2, $3)
30 +     ON CONFLICT (user_id, client_key) DO NOTHING
31 +     RETURNING id, text, created_at`,
32 +    [userId, text, clientKey ?? null],
33    )
34 +  if (inserted.rows.length > 0) {
35 +    res.status(201).json(inserted.rows[0])
36 +    return
37 +  }
38 +  const existing = await pool.query(
39 +    'SELECT id, text, created_at FROM notes WHERE user_id = $1 AND client_key = $2',
40 +    [userId, clientKey],
41 +  )
42 +  if (existing.rows.length === 0) {
43 +    res.status(409).json({ error: 'the note created with this Idempotency-Key no longer exists' })
44 +    return
45 +  }
46 +  res.status(200).json(existing.rows[0])
47  })
__old hunk__
 notesRouter.post('/notes', async (req, res) => {
   const text = typeof req.body?.text === 'string' ? req.body.text.trim() : ''
   if (text === '' || text.length > 5000) {
     res.status(400).json({ error: 'text must be 1-5000 characters' })
     return
   }
-  const { rows } = await pool.query(
-    'INSERT INTO notes (user_id, text) VALUES ($1, $2) RETURNING id, text, created_at',
-    [req.user!.id, text],
   )
-  res.status(201).json(rows[0])
 })


## File: 'src/api/client.ts'

@@ -4,14 +4,22 @@ 
__new hunk__
4  async function authHeaders(): Promise<Record<string, string>> {
5    const token = await getToken()
6    return token ? { Authorization: `Bearer ${token}` } : {}
7  }
8  
9 +export async function apiRequest(
10 +  path: string,
11 +  init: RequestInit = {},
12 +  extraHeaders: Record<string, string> = {},
13 +): Promise<Response> {
14 +  return fetch(`${API_BASE}${path}`, {
15      ...init,
16 +    headers: { 'Content-Type': 'application/json', ...(await authHeaders()), ...extraHeaders },
17    })
18 +}
19 +
20 +export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
21 +  const response = await apiRequest(path, init)
22    if (!response.ok) {
23      throw new Error(`${init.method ?? 'GET'} ${path} failed with ${response.status}`)
24    }
25    return (await response.json()) as T
__old hunk__
 async function authHeaders(): Promise<Record<string, string>> {
   const token = await getToken()
   return token ? { Authorization: `Bearer ${token}` } : {}
 }
 
-export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
-  const response = await fetch(`${API_BASE}${path}`, {
     ...init,
-    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
   })
   if (!response.ok) {
     throw new Error(`${init.method ?? 'GET'} ${path} failed with ${response.status}`)
   }
   return (await response.json()) as T


## File: 'src/offline/queue.test.ts'

@@ -0,0 +1,113 @@
__new hunk__
1 +import { MAX_ATTEMPTS, classifyStatus, createQueue, retryDelayMs } from './queue'
2 +import type { KeyValueStorage, QueuedMutation, SendResult } from './queue'
3 +
4 +jest.mock('@react-native-async-storage/async-storage', () =>
5 +  require('@react-native-async-storage/async-storage/jest/async-storage-mock'),
6 +)
7 +jest.mock('expo-crypto', () => ({ randomUUID: () => '00000000-0000-4000-8000-000000000000' }))
8 +jest.mock('../api/client', () => ({ apiRequest: jest.fn() }))
9 +
10 +const KEY = 'offline-queue:v1:u1'
11 +
12 +function memoryStorage(initial: Record<string, string> = {}) {
13 +  const data: Record<string, string> = { ...initial }
14 +  const storage: KeyValueStorage = {
15 +    getItem: async (key) => (key in data ? data[key]! : null),
16 +    setItem: async (key, value) => {
17 +      data[key] = value
18 +    },
19 +  }
20 +  return { data, storage }
21 +}
22 +
23 +function stored(data: Record<string, string>, key = KEY): QueuedMutation[] {
24 +  return JSON.parse(data[key] ?? '[]')
25 +}
26 +
27 +describe('classifyStatus', () => {
28 +  it('separates success, waiting, retries and permanent refusals', () => {
29 +    expect(classifyStatus(204)).toBe('sent')
30 +    expect(classifyStatus(401)).toBe('wait')
31 +    expect(classifyStatus(429)).toBe('retry')
32 +    expect(classifyStatus(403)).toBe('rejected')
33 +    expect(classifyStatus(422)).toBe('rejected')
34 +  })
35 +})
36 +
37 +describe('createQueue', () => {
38 +  it('keeps every entry when several are queued at the same time', async () => {
39 +    const { data, storage } = memoryStorage()
40 +    const queue = createQueue(storage, KEY)
41 +    await Promise.all([
42 +      queue.enqueue('a', '/notes', { text: 'one' }),
43 +      queue.enqueue('b', '/notes', { text: 'two' }),
44 +      queue.enqueue('c', '/notes', { text: 'three' }),
45 +    ])
46 +    expect(stored(data).map((entry) => entry.id)).toEqual(['a', 'b', 'c'])
47 +  })
48 +
49 +  it('keeps the queues of different users apart', async () => {
50 +    const { data, storage } = memoryStorage()
51 +    await createQueue(storage, KEY).enqueue('a', '/notes', {})
52 +    await createQueue(storage, 'offline-queue:v1:u2').enqueue('b', '/notes', {})
53 +    expect(stored(data).map((entry) => entry.id)).toEqual(['a'])
54 +    expect(stored(data, 'offline-queue:v1:u2').map((entry) => entry.id)).toEqual(['b'])
55 +  })
56 +
57 +  it('sends in order and stops at the first retry, which waits for its backoff', async () => {
58 +    let now = 1_000
59 +    const { data, storage } = memoryStorage()
60 +    const queue = createQueue(storage, KEY, () => now)
61 +    await queue.enqueue('a', '/notes', {})
62 +    await queue.enqueue('b', '/notes', {})
63 +    await queue.enqueue('c', '/notes', {})
64 +    const results: Record<string, SendResult> = { a: 'sent', b: 'retry', c: 'sent' }
65 +    const send = jest.fn(async (entry: QueuedMutation) => results[entry.id]!)
66 +    expect(await queue.flush(send)).toEqual({ sent: 1, rejected: [], remaining: 2 })
67 +    expect(send.mock.calls.map(([entry]) => entry.id)).toEqual(['a', 'b'])
68 +    expect(stored(data)[0]).toMatchObject({ id: 'b', attempts: 1, notBefore: 1_000 + retryDelayMs(1) })
69 +    await queue.flush(send)
70 +    expect(send).toHaveBeenCalledTimes(2)
71 +    now += retryDelayMs(1)
72 +    await queue.flush(send)
73 +    expect(send).toHaveBeenCalledTimes(3)
74 +  })
75 +
76 +  it('does not count a wait as an attempt', async () => {
77 +    const { data, storage } = memoryStorage()
78 +    const queue = createQueue(storage, KEY)
79 +    await queue.enqueue('a', '/notes', {})
80 +    await queue.flush(async () => 'wait')
81 +    expect(stored(data)[0]).toMatchObject({ attempts: 0, notBefore: 0 })
82 +  })
83 +
84 +  it('moves refused entries and entries out of attempts to the rejected list and goes on', async () => {
85 +    const tired: QueuedMutation = { id: 'a', path: '/notes', body: {}, createdAt: 1, attempts: MAX_ATTEMPTS - 1, notBefore: 0 }
86 +    const { data, storage } = memoryStorage({ [KEY]: JSON.stringify([tired]) })
87 +    const queue = createQueue(storage, KEY)
88 +    await queue.enqueue('b', '/notes', {})
89 +    await queue.enqueue('c', '/notes', {})
90 +    const results: Record<string, SendResult> = { a: 'retry', b: 'rejected', c: 'sent' }
91 +    const summary = await queue.flush(async (entry) => results[entry.id]!)
92 +    expect(summary.sent).toBe(1)
93 +    expect(summary.rejected.map((entry) => entry.id)).toEqual(['a', 'b'])
94 +    expect(stored(data)).toEqual([])
95 +    expect((await queue.rejected()).map((entry) => entry.id)).toEqual(['a', 'b'])
96 +  })
97 +
98 +  it('runs one flush at a time', () => {
99 +    const { storage } = memoryStorage()
100 +    const queue = createQueue(storage, KEY)
101 +    const send = async (): Promise<SendResult> => 'sent'
102 +    expect(queue.flush(send)).toBe(queue.flush(send))
103 +  })
104 +
105 +  it('keeps a copy of unreadable storage or malformed entries', async () => {
106 +    const { data, storage } = memoryStorage({ [KEY]: '{not json' })
107 +    expect(await createQueue(storage, KEY).pending()).toEqual([])
108 +    expect(data[`${KEY}:corrupt`]).toBe('{not json')
109 +    data[KEY] = '[{"id":"x"}]'
110 +    expect(await createQueue(storage, KEY).pending()).toEqual([])
111 +    expect(data[`${KEY}:corrupt`]).toBe('[{"id":"x"}]')
112 +  })
113 +})


## File: 'src/offline/queue.ts'

@@ -0,0 +1,237 @@
__new hunk__
1 +import AsyncStorage from '@react-native-async-storage/async-storage'
2 +import { randomUUID } from 'expo-crypto'
3 +import { AppState } from 'react-native'
4 +import type { AppStateStatus } from 'react-native'
5 +import { apiRequest } from '../api/client'
6 +
7 +export interface KeyValueStorage {
8 +  getItem(key: string): Promise<string | null>
9 +  setItem(key: string, value: string): Promise<void>
10 +}
11 +
12 +export interface QueuedMutation {
13 +  id: string
14 +  path: string
15 +  body: unknown
16 +  createdAt: number
17 +  attempts: number
18 +  notBefore: number
19 +}
20 +
21 +export type SendResult = 'sent' | 'rejected' | 'retry' | 'wait'
22 +
23 +export interface FlushSummary {
24 +  sent: number
25 +  rejected: QueuedMutation[]
26 +  remaining: number
27 +}
28 +
29 +export const STORAGE_PREFIX = 'offline-queue:v1:'
30 +export const MAX_ATTEMPTS = 12
31 +export const REQUEST_TIMEOUT_MS = 30_000
32 +const TRANSIENT_STATUSES = new Set([408, 425, 429])
33 +
34 +function isQueuedMutation(value: unknown): value is QueuedMutation {
35 +  if (typeof value !== 'object' || value === null) {
36 +    return false
37 +  }
38 +  const entry = value as Record<string, unknown>
39 +  return (
40 +    typeof entry.id === 'string' &&
41 +    typeof entry.path === 'string' &&
42 +    typeof entry.createdAt === 'number' &&
43 +    typeof entry.attempts === 'number' &&
44 +    typeof entry.notBefore === 'number'
45 +  )
46 +}
47 +
48 +export function classifyStatus(status: number): SendResult {
49 +  if (status >= 200 && status < 300) {
50 +    return 'sent'
51 +  }
52 +  if (status === 401) {
53 +    return 'wait'
54 +  }
55 +  return status >= 500 || TRANSIENT_STATUSES.has(status) ? 'retry' : 'rejected'
56 +}
57 +
58 +export function retryDelayMs(attempts: number): number {
59 +  return Math.min(5_000 * 2 ** attempts, 30 * 60_000)
60 +}
61 +
62 +export function createQueue(storage: KeyValueStorage, key: string, clock: () => number = Date.now) {
63 +  let chain: Promise<unknown> = Promise.resolve()
64 +  let flushing: Promise<FlushSummary> | null = null
65 +  let rerun = false
66 +
67 +  function serial<T>(operation: () => Promise<T>): Promise<T> {
68 +    const run = chain.then(operation)
69 +    chain = run.catch(() => undefined)
70 +    return run
71 +  }
72 +
73 +  async function readList(listKey: string): Promise<QueuedMutation[]> {
74 +    const raw = await storage.getItem(listKey)
75 +    if (raw == null) {
76 +      return []
77 +    }
78 +    let parsed: unknown = null
79 +    try {
80 +      parsed = JSON.parse(raw)
81 +    } catch {
82 +      parsed = null
83 +    }
84 +    const entries = Array.isArray(parsed) ? parsed.filter(isQueuedMutation) : []
85 +    if (!Array.isArray(parsed) || entries.length !== parsed.length) {
86 +      await storage.setItem(`${listKey}:corrupt`, raw)
87 +    }
88 +    return entries
89 +  }
90 +
91 +  function writeList(listKey: string, entries: QueuedMutation[]): Promise<void> {
92 +    return storage.setItem(listKey, JSON.stringify(entries))
93 +  }
94 +
95 +  function enqueue(id: string, path: string, body: unknown): Promise<QueuedMutation> {
96 +    return serial(async () => {
97 +      const entry: QueuedMutation = { id, path, body, createdAt: clock(), attempts: 0, notBefore: 0 }
98 +      await writeList(key, [...(await readList(key)), entry])
99 +      return entry
100 +    })
101 +  }
102 +
103 +  function pending(): Promise<QueuedMutation[]> {
104 +    return serial(() => readList(key))
105 +  }
106 +
107 +  function rejected(): Promise<QueuedMutation[]> {
108 +    return serial(() => readList(`${key}:rejected`))
109 +  }
110 +
111 +  function settle(entry: QueuedMutation, outcome: 'sent' | 'rejected' | 'retry'): Promise<void> {
112 +    return serial(async () => {
113 +      const entries = await readList(key)
114 +      const rest = entries.filter((current) => current.id !== entry.id)
115 +      if (outcome === 'retry') {
116 +        const attempts = entry.attempts + 1
117 +        const retried = { ...entry, attempts, notBefore: clock() + retryDelayMs(attempts) }
118 +        await writeList(key, entries.map((current) => (current.id === entry.id ? retried : current)))
119 +        return
120 +      }
121 +      if (outcome === 'rejected') {
122 +        await writeList(`${key}:rejected`, [...(await readList(`${key}:rejected`)), entry])
123 +      }
124 +      await writeList(key, rest)
125 +    })
126 +  }
127 +
128 +  async function runFlush(send: (entry: QueuedMutation) => Promise<SendResult>): Promise<FlushSummary> {
129 +    const summary: FlushSummary = { sent: 0, rejected: [], remaining: 0 }
130 +    for (const entry of await pending()) {
131 +      if (entry.notBefore > clock()) {
132 +        break
133 +      }
134 +      const result = await send(entry)
135 +      if (result === 'wait') {
136 +        break
137 +      }
138 +      if (result === 'retry' && entry.attempts + 1 < MAX_ATTEMPTS) {
139 +        await settle(entry, 'retry')
140 +        break
141 +      }
142 +      const outcome = result === 'sent' ? 'sent' : 'rejected'
143 +      await settle(entry, outcome)
144 +      if (outcome === 'sent') {
145 +        summary.sent += 1
146 +      } else {
147 +        console.warn('offline queue: moved a change the server refused to the rejected list', entry.path, entry.id)
148 +        summary.rejected.push(entry)
149 +      }
150 +    }
151 +    summary.remaining = (await pending()).length
152 +    return summary
153 +  }
154 +
155 +  function flush(send: (entry: QueuedMutation) => Promise<SendResult>): Promise<FlushSummary> {
156 +    if (flushing !== null) {
157 +      rerun = true
158 +      return flushing
159 +    }
160 +    flushing = runFlush(send).finally(() => {
161 +      flushing = null
162 +      if (rerun) {
163 +        rerun = false
164 +        flush(send).catch((error: unknown) => console.warn('offline queue: follow-up flush failed', error))
165 +      }
166 +    })
167 +    return flushing
168 +  }
169 +
170 +  return { enqueue, pending, rejected, flush }
171 +}
172 +
173 +const queues = new Map<string, ReturnType<typeof createQueue>>()
174 +let activeUserId: string | null = null
175 +
176 +export function queueFor(userId: string): ReturnType<typeof createQueue> {
177 +  let queue = queues.get(userId)
178 +  if (queue === undefined) {
179 +    queue = createQueue(AsyncStorage, `${STORAGE_PREFIX}${userId}`)
180 +    queues.set(userId, queue)
181 +  }
182 +  return queue
183 +}
184 +
185 +export async function sendMutation(entry: QueuedMutation, timeoutMs = REQUEST_TIMEOUT_MS): Promise<SendResult> {
186 +  const controller = new AbortController()
187 +  const timer = setTimeout(() => controller.abort(), timeoutMs)
188 +  let response: Response
189 +  try {
190 +    response = await apiRequest(
191 +      entry.path,
192 +      { method: 'POST', body: JSON.stringify(entry.body), signal: controller.signal },
193 +      { 'Idempotency-Key': entry.id },
194 +    )
195 +  } catch (error) {
196 +    console.warn('offline queue: request failed or timed out, will try again later', error)
197 +    return 'wait'
198 +  } finally {
199 +    clearTimeout(timer)
200 +  }
201 +  return classifyStatus(response.status)
202 +}
203 +
204 +export async function flushNow(userId: string): Promise<FlushSummary | null> {
205 +  const send = (entry: QueuedMutation): Promise<SendResult> =>
206 +    activeUserId === userId ? sendMutation(entry) : Promise.resolve('wait')
207 +  try {
208 +    return await queueFor(userId).flush(send)
209 +  } catch (error) {
210 +    console.warn('offline queue: flush failed', error)
211 +    return null
212 +  }
213 +}
214 +
215 +export async function queueNote(userId: string, text: string): Promise<QueuedMutation> {
216 +  const entry = await queueFor(userId).enqueue(randomUUID(), '/notes', { text })
217 +  if (activeUserId === userId) {
218 +    void flushNow(userId)
219 +  }
220 +  return entry
221 +}
222 +
223 +export function startQueueSync(userId: string): () => void {
224 +  activeUserId = userId
225 +  void flushNow(userId)
226 +  const subscription = AppState.addEventListener('change', (state: AppStateStatus) => {
227 +    if (state === 'active') {
228 +      void flushNow(userId)
229 +    }
230 +  })
231 +  return () => {
232 +    subscription.remove()
233 +    if (activeUserId === userId) {
234 +      activeUserId = null
235 +    }
236 +  }
237 +}


## File: 'package.json'

@@ -10,12 +10,13 @@ 
__new hunk__
10    },
11    "jest": {
12      "preset": "jest-expo"
13    },
14    "dependencies": {
15      "@react-native-async-storage/async-storage": "1.23.1",
16      "@react-navigation/native": "^7.0.14",
17      "expo": "~52.0.11",
18 +    "expo-crypto": "~14.0.1",
19      "expo-secure-store": "~14.0.0",
20      "react": "18.3.1",
21      "react-native": "0.76.3"
22    },


## File: 'server/db/migrations/0031_notes_client_key.sql'

@@ -0,0 +1,3 @@
__new hunk__
1 +ALTER TABLE notes ADD COLUMN client_key uuid;
2 +
3 +CREATE UNIQUE INDEX notes_user_client_key_idx ON notes (user_id, client_key);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/api/client.ts
lines: 14-17
header: Possible Bug
content:
`apiRequest` spreads `...init` first and then unconditionally overwrites `headers`, so any headers a caller passes through `init.headers` are silently discarded. This is now a generally exported helper (the queue only uses `extraHeaders`, so it is unaffected), and the first caller that passes e.g. an `Accept` or custom header in `init` will get a request without it and no error. Merge the caller-supplied headers instead of replacing them.

--- R02 ---
file: src/offline/queue.ts
lines: 215-221
header: Silent Data Loss
content:
`queueNote` enqueues the text without applying the server's 1-5000 character limit, and any 4xx response is classified as `rejected` and moved to the `${key}:rejected` list where only a `console.warn` is emitted. Nothing in this diff reads that list back, so a note that is too long (or otherwise refused) disappears from the user's queue with no UI feedback while the caller of `queueNote` has already reported it as queued. Validate the payload before enqueueing and surface rejected entries to the user.

--- R03 ---
file: src/offline/queue.ts
lines: 130-133
header: Head-of-line Blocking
content:
`runFlush` breaks out of the loop as soon as it sees an entry whose `notBefore` is in the future, but retried entries keep their original position while newly enqueued entries are appended with `notBefore: 0`. So a single entry that keeps failing (e.g. a persistent 500) blocks every later entry for the whole backoff chain: with `MAX_ATTEMPTS = 12` the delays sum to roughly three hours before the entry is moved to the rejected list. A note the user creates during that window will not sync even though the network is fine. Consider tracking the earliest ready entry (or skipping not-ready entries) rather than stopping the whole flush.

--- R04 ---
file: server/src/notes/routes.ts
lines: 38-46
header: Idempotency Semantics
content:
The conflict path returns the previously stored note without comparing the request payload, so reusing an `Idempotency-Key` with different `text` silently returns 200 and the old note instead of signalling a key/payload mismatch. A client bug that recycles a key will therefore look like a successful write of the new text. Consider storing a hash of the request body with `client_key` and returning 422 when it differs.

=== END OF REMARKS ===
