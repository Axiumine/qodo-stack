# Judge input item-188

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-188.json. Use only this file and the rubric.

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


## File: 'src/cache/swr.ts'

@@ -0,0 +1,62 @@
__new hunk__
1 +import type { Redis } from 'ioredis'
2 +import { logger } from '../logger'
3 +
4 +interface Entry<T> {
5 +  value: T
6 +  freshUntil: number
7 +}
8 +
9 +const REFRESH_CLAIM_MS = 5000
10 +
11 +function parseEntry<T>(raw: string): Entry<T> | null {
12 +  try {
13 +    const entry = JSON.parse(raw)
14 +    if (typeof entry?.freshUntil === 'number' && 'value' in entry) {
15 +      return entry as Entry<T>
16 +    }
17 +    return null
18 +  } catch {
19 +    return null
20 +  }
21 +}
22 +
23 +async function refresh<T>(
24 +  redis: Redis,
25 +  key: string,
26 +  ttlSec: number,
27 +  staleSec: number,
28 +  load: () => Promise<T>,
29 +): Promise<T> {
30 +  const value = await load()
31 +  const entry: Entry<T> = { value, freshUntil: Date.now() + ttlSec * 1000 }
32 +  await redis.set(key, JSON.stringify(entry), 'EX', ttlSec + staleSec)
33 +  return value
34 +}
35 +
36 +/**
37 + * Stale-while-revalidate read: a fresh entry is returned as it is, an entry past `ttlSec` but inside the extra
38 + * `staleSec` is returned at once while one caller refreshes it, a missing or unreadable entry is loaded.
39 + */
40 +export async function cached<T>(
41 +  redis: Redis,
42 +  key: string,
43 +  ttlSec: number,
44 +  staleSec: number,
45 +  load: () => Promise<T>,
46 +): Promise<T> {
47 +  const raw = await redis.get(key)
48 +  const entry = raw === null ? null : parseEntry<T>(raw)
49 +  if (entry && Date.now() < entry.freshUntil) {
50 +    return entry.value
51 +  }
52 +  if (entry) {
53 +    const claimed = await redis.set(`${key}:refresh`, '1', 'PX', REFRESH_CLAIM_MS, 'NX')
54 +    if (claimed === 'OK') {
55 +      void refresh(redis, key, ttlSec, staleSec, load).catch((error) => {
56 +        logger.warn({ key, err: String(error) }, 'cache refresh failed')
57 +      })
58 +    }
59 +    return entry.value
60 +  }
61 +  return refresh(redis, key, ttlSec, staleSec, load)
62 +}


## File: 'src/locks/redisLock.ts'

@@ -0,0 +1,26 @@
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2 +import type { Redis } from 'ioredis'
3 +
4 +const RELEASE = `
5 +if redis.call('get', KEYS[1]) == ARGV[1] then
6 +  return redis.call('del', KEYS[1])
7 +end
8 +return 0
9 +`
10 +
11 +export interface Lock {
12 +  key: string
13 +  token: string
14 +}
15 +
16 +export async function acquireLock(redis: Redis, name: string, ttlMs: number): Promise<Lock | null> {
17 +  const key = `lock:${name}`
18 +  const token = randomUUID()
19 +  const reply = await redis.set(key, token, 'PX', ttlMs, 'NX')
20 +  return reply === 'OK' ? { key, token } : null
21 +}
22 +
23 +export async function releaseLock(redis: Redis, lock: Lock): Promise<boolean> {
24 +  const deleted = await redis.eval(RELEASE, 1, lock.key, lock.token)
25 +  return deleted === 1
26 +}


## File: 'src/queue.ts'

@@ -1,4 +1,7 @@ 
__new hunk__
1  import { Queue } from 'bullmq'
2 +import type { JobsOptions } from 'bullmq'
3  import { redis } from './redis'
4  
5  export const queue = new Queue('search', { connection: redis })
6 +
7 +export const REBUILD_JOB_OPTIONS: JobsOptions = { removeOnComplete: true, removeOnFail: true }


## File: 'src/search/cron.ts'

@@ -1,10 +1,13 @@ 
__new hunk__
1 +import { runRebuildSchedule } from './schedule'
2  import { listIndexes } from './registry'
3  import { redis } from '../redis'
4  import { logger } from '../logger'
5  
6  export async function tick(): Promise<void> {
7 +  const summary = await runRebuildSchedule(redis, await listIndexes())
8 +  if (summary.failed.length > 0) {
9 +    throw new Error(`rebuild scheduling failed for: ${summary.failed.join(', ')}`)
10 +  }
11    await redis.set('search:last-tick', new Date().toISOString(), 'EX', 86_400)
12 +  logger.info({ queued: summary.queued }, 'search tick done')
13  }
__old hunk__
-import { scheduleRebuilds } from './schedule'
 import { listIndexes } from './registry'
 import { redis } from '../redis'
 import { logger } from '../logger'
 
 export async function tick(): Promise<void> {
-  const queued = await scheduleRebuilds(await listIndexes())
   await redis.set('search:last-tick', new Date().toISOString(), 'EX', 86_400)
-  logger.info({ queued }, 'search tick done')
 }


## File: 'src/search/schedule.ts'

@@ -1,17 +1,62 @@ 
__new hunk__
1 +import type { Redis } from 'ioredis'
2  import { currentVersion } from './indexer'
3 +import { acquireLock, releaseLock } from '../locks/redisLock'
4 +import { queue, REBUILD_JOB_OPTIONS } from '../queue'
5 +import { redis as sharedRedis } from '../redis'
6  import { logger } from '../logger'
7  import type { SearchIndex } from './types'
8  
9 +const QUEUE_LOCK_MS = 30_000
10 +
11 +export type Outcome = 'queued' | 'skipped' | 'busy'
12 +
13 +export interface ScheduleSummary {
14 +  queued: number
15 +  skipped: number
16 +  busy: number
17 +  failed: string[]
18 +}
19 +
20 +async function scheduleOne(redis: Redis, index: SearchIndex): Promise<Outcome> {
21 +  const lock = await acquireLock(redis, `reindex:${index.name}`, QUEUE_LOCK_MS)
22 +  if (!lock) {
23 +    return 'busy'
24 +  }
25 +  try {
26      const version = await currentVersion(index)
27 +    if (version === index.expectedVersion) {
28 +      return 'skipped'
29      }
30 +    await queue.add(
31 +      'rebuild-index',
32 +      { name: index.name, version: index.expectedVersion },
33 +      { ...REBUILD_JOB_OPTIONS, jobId: `rebuild-${index.name}-${index.expectedVersion}` },
34 +    )
35 +    return 'queued'
36 +  } finally {
37 +    await releaseLock(redis, lock)
38 +  }
39 +}
40 +
41 +export async function runRebuildSchedule(redis: Redis, indexes: SearchIndex[]): Promise<ScheduleSummary> {
42 +  const results = await Promise.allSettled(indexes.map((index) => scheduleOne(redis, index)))
43 +  const summary: ScheduleSummary = { queued: 0, skipped: 0, busy: 0, failed: [] }
44 +  results.forEach((result, position) => {
45 +    if (result.status === 'rejected') {
46 +      summary.failed.push(indexes[position].name)
47 +      logger.error({ index: indexes[position].name, err: String(result.reason) }, 'rebuild scheduling failed')
48 +      return
49 +    }
50 +    summary[result.value] += 1
51 +  })
52 +  logger.info({ ...summary, failed: summary.failed.length }, 'rebuilds scheduled')
53 +  return summary
54 +}
55 +
56 +export async function scheduleRebuilds(indexes: SearchIndex[]): Promise<number> {
57 +  const summary = await runRebuildSchedule(sharedRedis, indexes)
58 +  if (summary.failed.length > 0) {
59 +    throw new Error(`rebuild scheduling failed for: ${summary.failed.join(', ')}`)
60    }
61 +  return summary.queued
62  }
__old hunk__
 import { currentVersion } from './indexer'
-import { queue } from '../queue'
 import { logger } from '../logger'
 import type { SearchIndex } from './types'
 
-export async function scheduleRebuilds(indexes: SearchIndex[]): Promise<number> {
-  let queued = 0
-  for (const index of indexes) {
     const version = await currentVersion(index)
-    if (version !== index.expectedVersion) {
-      await queue.add('rebuild-index', { name: index.name, version: index.expectedVersion })
-      queued += 1
     }
   }
-  logger.info({ queued }, 'rebuilds scheduled')
-  return queued
 }


## File: 'tests/redis.test.ts'

@@ -0,0 +1,195 @@
__new hunk__
1 +import type { Redis } from 'ioredis'
2 +import { acquireLock, releaseLock } from '../src/locks/redisLock'
3 +import { cached } from '../src/cache/swr'
4 +import { runRebuildSchedule } from '../src/search/schedule'
5 +import { currentVersion } from '../src/search/indexer'
6 +import { queue } from '../src/queue'
7 +import { logger } from '../src/logger'
8 +import type { SearchIndex } from '../src/search/types'
9 +
10 +jest.mock('../src/logger', () => ({ logger: { info: jest.fn(), warn: jest.fn(), error: jest.fn() } }))
11 +jest.mock('../src/redis', () => ({ redis: {} }))
12 +jest.mock('../src/queue', () => ({
13 +  queue: { add: jest.fn() },
14 +  REBUILD_JOB_OPTIONS: { removeOnComplete: true, removeOnFail: true },
15 +}))
16 +jest.mock('../src/search/indexer', () => ({ currentVersion: jest.fn() }))
17 +
18 +let now = 1_700_000_000_000
19 +
20 +class FakeRedis {
21 +  store = new Map<string, { value: string; expiresAt: number | null }>()
22 +
23 +  private read(key: string): string | null {
24 +    const item = this.store.get(key)
25 +    if (!item) {
26 +      return null
27 +    }
28 +    if (item.expiresAt !== null && item.expiresAt <= now) {
29 +      this.store.delete(key)
30 +      return null
31 +    }
32 +    return item.value
33 +  }
34 +
35 +  async get(key: string): Promise<string | null> {
36 +    return this.read(key)
37 +  }
38 +
39 +  async set(key: string, value: string, ...args: (string | number)[]): Promise<'OK' | null> {
40 +    let ttl: number | null = null
41 +    let onlyIfMissing = false
42 +    for (let i = 0; i < args.length; i += 1) {
43 +      if (args[i] === 'PX') {
44 +        ttl = Number(args[i + 1])
45 +        i += 1
46 +      } else if (args[i] === 'EX') {
47 +        ttl = Number(args[i + 1]) * 1000
48 +        i += 1
49 +      } else if (args[i] === 'NX') {
50 +        onlyIfMissing = true
51 +      }
52 +    }
53 +    if (onlyIfMissing && this.read(key) !== null) {
54 +      return null
55 +    }
56 +    this.store.set(key, { value, expiresAt: ttl === null ? null : now + ttl })
57 +    return 'OK'
58 +  }
59 +
60 +  async eval(_script: string, _keys: number, key: string, token: string): Promise<number> {
61 +    if (this.read(key) === token) {
62 +      this.store.delete(key)
63 +      return 1
64 +    }
65 +    return 0
66 +  }
67 +}
68 +
69 +function fake(): { redis: Redis; raw: FakeRedis } {
70 +  const raw = new FakeRedis()
71 +  return { redis: raw as unknown as Redis, raw }
72 +}
73 +
74 +const flush = () => new Promise<void>((resolve) => setImmediate(resolve))
75 +
76 +beforeEach(() => {
77 +  now = 1_700_000_000_000
78 +  jest.spyOn(Date, 'now').mockImplementation(() => now)
79 +  ;(logger.warn as jest.Mock).mockClear()
80 +  ;(queue.add as jest.Mock).mockReset()
81 +  ;(currentVersion as jest.Mock).mockReset()
82 +})
83 +
84 +afterEach(() => {
85 +  jest.restoreAllMocks()
86 +})
87 +
88 +describe('redis lock', () => {
89 +  it('lets one holder in and lets the next one in after the release', async () => {
90 +    const { redis } = fake()
91 +    const first = await acquireLock(redis, 'job', 1000)
92 +    expect(first).not.toBeNull()
93 +    expect(await acquireLock(redis, 'job', 1000)).toBeNull()
94 +    expect(await releaseLock(redis, first!)).toBe(true)
95 +    expect(await acquireLock(redis, 'job', 1000)).not.toBeNull()
96 +  })
97 +
98 +  it('frees the lock when the ttl passes', async () => {
99 +    const { redis } = fake()
100 +    await acquireLock(redis, 'job', 1000)
101 +    now += 1001
102 +    expect(await acquireLock(redis, 'job', 1000)).not.toBeNull()
103 +  })
104 +
105 +  it('does not release a lock that now belongs to somebody else', async () => {
106 +    const { redis, raw } = fake()
107 +    const old = await acquireLock(redis, 'job', 1000)
108 +    now += 1001
109 +    const current = await acquireLock(redis, 'job', 1000)
110 +    expect(await releaseLock(redis, old!)).toBe(false)
111 +    expect(raw.store.get('lock:job')?.value).toBe(current!.token)
112 +  })
113 +})
114 +
115 +describe('cached', () => {
116 +  it('loads on a miss and serves the fresh value afterwards', async () => {
117 +    const { redis } = fake()
118 +    const load = jest.fn().mockResolvedValue({ n: 1 })
119 +    expect(await cached(redis, 'facets', 10, 60, load)).toEqual({ n: 1 })
120 +    expect(await cached(redis, 'facets', 10, 60, load)).toEqual({ n: 1 })
121 +    expect(load).toHaveBeenCalledTimes(1)
122 +  })
123 +
124 +  it('serves the stale value and refreshes once in the background', async () => {
125 +    const { redis } = fake()
126 +    const load = jest.fn().mockResolvedValueOnce({ n: 1 }).mockResolvedValueOnce({ n: 2 })
127 +    await cached(redis, 'facets', 10, 60, load)
128 +    now += 11_000
129 +    const [a, b] = await Promise.all([cached(redis, 'facets', 10, 60, load), cached(redis, 'facets', 10, 60, load)])
130 +    expect(a).toEqual({ n: 1 })
131 +    expect(b).toEqual({ n: 1 })
132 +    await flush()
133 +    expect(load).toHaveBeenCalledTimes(2)
134 +    expect(await cached(redis, 'facets', 10, 60, load)).toEqual({ n: 2 })
135 +  })
136 +
137 +  it('treats an unreadable entry as a miss', async () => {
138 +    const { redis, raw } = fake()
139 +    raw.store.set('facets', { value: '{not json', expiresAt: null })
140 +    const load = jest.fn().mockResolvedValue({ n: 3 })
141 +    expect(await cached(redis, 'facets', 10, 60, load)).toEqual({ n: 3 })
142 +    expect(load).toHaveBeenCalledTimes(1)
143 +  })
144 +
145 +  it('keeps serving the stale value and logs when a refresh fails', async () => {
146 +    const { redis } = fake()
147 +    const load = jest.fn().mockResolvedValueOnce({ n: 1 }).mockRejectedValueOnce(new Error('db down'))
148 +    await cached(redis, 'facets', 10, 60, load)
149 +    now += 11_000
150 +    expect(await cached(redis, 'facets', 10, 60, load)).toEqual({ n: 1 })
151 +    await flush()
152 +    expect(logger.warn).toHaveBeenCalledTimes(1)
153 +  })
154 +})
155 +
156 +describe('runRebuildSchedule', () => {
157 +  const indexes = [
158 +    { name: 'products', expectedVersion: 3 },
159 +    { name: 'orders', expectedVersion: 5 },
160 +  ] as SearchIndex[]
161 +
162 +  it('queues an index that is behind and skips one that is current, releasing both locks', async () => {
163 +    const { redis, raw } = fake()
164 +    ;(currentVersion as jest.Mock).mockImplementation(async (index: SearchIndex) => (index.name === 'products' ? 2 : 5))
165 +    const summary = await runRebuildSchedule(redis, indexes)
166 +    expect(summary).toEqual({ queued: 1, skipped: 1, busy: 0, failed: [] })
167 +    expect(queue.add).toHaveBeenCalledTimes(1)
168 +    expect((queue.add as jest.Mock).mock.calls[0][2]).toMatchObject({ removeOnComplete: true, removeOnFail: true })
169 +    expect(raw.store.has('lock:reindex:products')).toBe(false)
170 +    expect(raw.store.has('lock:reindex:orders')).toBe(false)
171 +  })
172 +
173 +  it('reports an index as busy when another scheduler holds its lock', async () => {
174 +    const { redis } = fake()
175 +    await acquireLock(redis, 'reindex:products', 30_000)
176 +    ;(currentVersion as jest.Mock).mockResolvedValue(5)
177 +    const summary = await runRebuildSchedule(redis, indexes)
178 +    expect(summary.busy).toBe(1)
179 +    expect(summary.skipped).toBe(1)
180 +  })
181 +
182 +  it('collects the indexes that fail and still schedules the others', async () => {
183 +    const { redis, raw } = fake()
184 +    ;(currentVersion as jest.Mock).mockImplementation(async (index: SearchIndex) => {
185 +      if (index.name === 'orders') {
186 +        throw new Error('db down')
187 +      }
188 +      return 1
189 +    })
190 +    const summary = await runRebuildSchedule(redis, indexes)
191 +    expect(summary.failed).toEqual(['orders'])
192 +    expect(summary.queued).toBe(1)
193 +    expect(raw.store.has('lock:reindex:orders')).toBe(false)
194 +  })
195 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/search/cron.ts
lines: 7-11
header: Heartbeat Skipped
content:
`tick()` now throws before writing `search:last-tick` whenever any index fails to schedule. A single transient error in `currentVersion()` for one index therefore stops the heartbeat key from being refreshed, so any monitor that checks the freshness of `search:last-tick` will report the cron as dead even though it ran and only one index was affected. Write the heartbeat before raising the error (or in a `finally`) so the failure is still surfaced to the scheduler.

--- R02 ---
file: src/search/schedule.ts
lines: 37
header: Release Error Masks Result
content:
The lock release is awaited bare inside `finally`. If `releaseLock` rejects (for example a Redis timeout or connection error on the `EVAL`), that rejection replaces the function's outcome. A job that `queue.add` already enqueued is then reported as a failed index, and an error from `currentVersion` is lost. `runRebuildSchedule` records the index in `failed`, and `tick` throws before writing `search:last-tick`. The lock has a 30s TTL, so a failed release is harmless and should only be logged. This only happens when Redis errors on the release call itself.

--- R03 ---
file: src/search/schedule.ts
lines: 36-38
header: Lock Release Failure
content:
`releaseLock` is awaited inside `finally`. If the Redis call fails (for example a connection blip) after `queue.add` has already succeeded, the exception replaces the `'queued'` return value. The index is then reported as failed even though its job was queued, and `tick` throws and skips writing `search:last-tick`. A release failure should be logged and swallowed, because the lock expires on its own after `QUEUE_LOCK_MS`.

--- R04 ---
file: src/cache/swr.ts
lines: 53
header: Short Refresh Claim
content:
The refresh claim `${key}:refresh` expires after 5 seconds, but the claim holder runs `load()` for as long as the loader takes. If `load` takes longer than `REFRESH_CLAIM_MS` (a slow DB query, for example), the claim expires while the first refresh is still running. The next stale read then claims it again and starts a second concurrent `load`. This defeats the "one caller refreshes" guarantee in the doc comment and can cause a stampede on the slow backend.

--- R05 ---
file: src/cache/swr.ts
lines: 14
header: Possible Bug
content:
`JSON.stringify` omits a `value` key whose result is `undefined`, so the entry written by `refresh` fails the `'value' in entry` check in `parseEntry` and is treated as unreadable. Any `load` that can resolve `undefined` (for example a lookup that finds no row) therefore never populates the cache: every call takes the miss path and invokes `load()` again, hitting the origin on each request instead of caching the negative result.

--- R06 ---
file: src/cache/swr.ts
lines: 53-58
header: Refresh Claim
content:
The single-flight guard is a fixed 5s key that is neither extended while `load()` runs nor released when it finishes. If a refresh takes longer than `REFRESH_CLAIM_MS` (slow aggregation query, cold upstream), the claim expires mid-flight and every subsequent stale read starts another concurrent `load()`, which is exactly the duplicate-refresh storm the claim exists to prevent. In the opposite direction, the key is not deleted on success, so a fast refresh still blocks other callers from refreshing for the remainder of the 5s window (relevant when `ttlSec` is small). Consider renewing the claim while the load is in flight, or deleting it when the refresh settles while keeping a short backoff TTL on failure.

--- R07 ---
file: src/search/schedule.ts
lines: 42
header: Unbounded Fan-out
content:
Scheduling changed from a sequential loop to `Promise.allSettled` over all indexes, so a single tick now issues one concurrent `currentVersion()` call plus a Redis lock round-trip per index at the same time. With a registry of dozens of indexes and a `currentVersion()` that queries the database or search cluster, this produces a load spike every tick that did not exist before. Bounding the concurrency (e.g. a small worker pool or chunked batches) would keep the parallelism benefit without the burst.

--- R08 ---
file: src/queue.ts
lines: 7
header: Lost Failure Data
content:
`removeOnFail: true` deletes failed rebuild jobs as soon as they fail, so `failedReason`, the stack trace and the attempt count are gone from BullMQ. Since the scheduler re-queues the same index on the next tick (the version still mismatches), a repeatedly failing rebuild will leave no trace in the queue and can only be diagnosed from worker logs. Consider `removeOnFail: { age: ... , count: ... }` or `removeOnFail: false` to keep the last failure inspectable.

=== END OF REMARKS ===
