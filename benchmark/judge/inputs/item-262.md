# Judge input item-262

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-262.json. Use only this file and the rubric.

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


## File: 'src/config.ts'

@@ -1,13 +1,39 @@ 
__new hunk__
1  function required(name: string): string {
2    const value = process.env[name]
3    if (!value) {
4      throw new Error(`${name} is not set`)
5    }
6    return value
7  }
8  
9 +function wholeNumber(name: string, fallback: number, min: number, max: number): number {
10 +  const raw = process.env[name]?.trim()
11 +  if (raw === undefined || raw === '') {
12 +    return fallback
13 +  }
14 +  if (!/^\d+$/.test(raw)) {
15 +    throw new Error(`${name} must be a whole number`)
16 +  }
17 +  const value = Number(raw)
18 +  if (value < min || value > max) {
19 +    throw new Error(`${name} must be between ${min} and ${max}`)
20 +  }
21 +  return value
22 +}
23 +
24 +function sessionCleanupSettings() {
25 +  const batchSize = wholeNumber('SESSION_CLEANUP_BATCH_SIZE', 1000, 1, 10_000)
26 +  const maxPerRun = wholeNumber('SESSION_CLEANUP_MAX_PER_RUN', 100_000, 1, 10_000_000)
27 +  if (maxPerRun < batchSize) {
28 +    throw new Error('SESSION_CLEANUP_MAX_PER_RUN must be at least SESSION_CLEANUP_BATCH_SIZE')
29 +  }
30 +  const intervalMinutes = wholeNumber('SESSION_CLEANUP_INTERVAL_MINUTES', 60, 1, 24 * 60)
31 +  return { batchSize, maxPerRun, intervalMs: intervalMinutes * 60_000 }
32 +}
33 +
34  export const config = {
35    port: Number(process.env.PORT ?? 3000),
36    databaseUrl: required('DATABASE_URL'),
37    logLevel: process.env.LOG_LEVEL ?? 'info',
38 +  sessionCleanup: sessionCleanupSettings(),
39  }


## File: 'src/jobs/sessionCleanup.ts'

@@ -0,0 +1,56 @@
__new hunk__
1 +import { logger } from '../logger'
2 +import { jobFailures } from '../metrics'
3 +import { databaseNow, deleteExpiredBatch } from '../sessions/store'
4 +
5 +export interface SessionCleanupSettings {
6 +  batchSize: number
7 +  maxPerRun: number
8 +  intervalMs: number
9 +}
10 +
11 +export async function runSessionCleanup(settings: SessionCleanupSettings): Promise<number> {
12 +  const cutoff = await databaseNow()
13 +  const maxBatches = Math.floor(settings.maxPerRun / settings.batchSize)
14 +  let deleted = 0
15 +  let batches = 0
16 +  while (true) {
17 +    const count = await deleteExpiredBatch(cutoff, settings.batchSize)
18 +    deleted += count
19 +    batches += 1
20 +    if (count < settings.batchSize || batches >= maxBatches) {
21 +      break
22 +    }
23 +  }
24 +  return deleted
25 +}
26 +
27 +export function startSessionCleanup(settings: SessionCleanupSettings): { stop: () => Promise<void> } {
28 +  let current: Promise<void> | null = null
29 +
30 +  const tick = (): void => {
31 +    if (current !== null) {
32 +      return
33 +    }
34 +    current = (async () => {
35 +      try {
36 +        const deleted = await runSessionCleanup(settings)
37 +        logger.info({ deleted }, 'expired sessions removed')
38 +      } catch (error) {
39 +        logger.error({ err: error }, 'session cleanup failed')
40 +        jobFailures.inc({ job: 'session-cleanup' })
41 +      }
42 +    })().finally(() => {
43 +      current = null
44 +    })
45 +  }
46 +
47 +  const timer = setInterval(tick, settings.intervalMs)
48 +  timer.unref()
49 +
50 +  return {
51 +    stop: async () => {
52 +      clearInterval(timer)
53 +      await current
54 +    },
55 +  }
56 +}


## File: 'src/metrics.ts'

@@ -5,6 +5,13 @@ 
__new hunk__
5  export const httpRequests = new Counter({
6    name: 'http_requests_total',
7    help: 'HTTP requests by method, route and status',
8    labelNames: ['method', 'route', 'status'] as const,
9    registers: [registry],
10  })
11 +
12 +export const jobFailures = new Counter({
13 +  name: 'background_job_failures_total',
14 +  help: 'Background job runs that ended with an error',
15 +  labelNames: ['job'] as const,
16 +  registers: [registry],
17 +})


## File: 'src/server.ts'

@@ -1,16 +1,21 @@ 
__new hunk__
1  import { createApp } from './app'
2  import { config } from './config'
3  import { pool } from './db/pool'
4 +import { startSessionCleanup } from './jobs/sessionCleanup'
5  import { logger } from './logger'
6  
7  const app = createApp()
8  const server = app.listen(config.port, () => {
9    logger.info({ port: config.port }, 'listening')
10  })
11 +const sessionCleanup = startSessionCleanup(config.sessionCleanup)
12  
13  process.on('SIGTERM', () => {
14    logger.info('shutting down')
15    server.close(() => {
16 +    void sessionCleanup
17 +      .stop()
18 +      .then(() => pool.end())
19 +      .then(() => process.exit(0))
20    })
21  })
__old hunk__
 import { createApp } from './app'
 import { config } from './config'
 import { pool } from './db/pool'
 import { logger } from './logger'
 
 const app = createApp()
 const server = app.listen(config.port, () => {
   logger.info({ port: config.port }, 'listening')
 })
 
 process.on('SIGTERM', () => {
   logger.info('shutting down')
   server.close(() => {
-    void pool.end().then(() => process.exit(0))
   })
 })


## File: 'src/sessions/store.ts'

@@ -19,12 +19,36 @@ 
__new hunk__
19  export async function findSession(id: string): Promise<Session | null> {
20    const { rows } = await pool.query<{ id: string; user_id: string; expires_at: Date }>(
21      'SELECT id, user_id, expires_at FROM sessions WHERE id = $1 AND expires_at > now()',
22      [id],
23    )
24    const row = rows[0]
25    return row ? { id: row.id, userId: row.user_id, expiresAt: row.expires_at } : null
26  }
27  
28  export async function deleteSession(id: string): Promise<void> {
29    await pool.query('DELETE FROM sessions WHERE id = $1', [id])
30  }
31 +
32 +export async function databaseNow(): Promise<Date> {
33 +  const { rows } = await pool.query<{ now: Date }>('SELECT now() AS now')
34 +  const row = rows[0]
35 +  if (!row) {
36 +    throw new Error('SELECT now() returned no row')
37 +  }
38 +  return row.now
39 +}
40 +
41 +export async function deleteExpiredBatch(cutoff: Date, limit: number): Promise<number> {
42 +  const result = await pool.query(
43 +    `DELETE FROM sessions
44 +      WHERE id IN (
45 +        SELECT id
46 +          FROM sessions
47 +         WHERE expires_at < $1
48 +         LIMIT $2
49 +           FOR UPDATE SKIP LOCKED
50 +      )`,
51 +    [cutoff, limit],
52 +  )
53 +  return result.rowCount ?? 0
54 +}


## File: 'tests/sessionCleanup.test.ts'

@@ -0,0 +1,85 @@
__new hunk__
1 +import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../src/sessions/store', () => ({ databaseNow: vi.fn(), deleteExpiredBatch: vi.fn() }))
4 +vi.mock('../src/logger', () => ({ logger: { info: vi.fn(), error: vi.fn() } }))
5 +vi.mock('../src/metrics', () => ({ jobFailures: { inc: vi.fn() } }))
6 +
7 +import { runSessionCleanup, startSessionCleanup } from '../src/jobs/sessionCleanup'
8 +import { jobFailures } from '../src/metrics'
9 +import { databaseNow, deleteExpiredBatch } from '../src/sessions/store'
10 +
11 +const cutoff = new Date('2026-12-01T03:00:00Z')
12 +const settings = { batchSize: 1000, maxPerRun: 2500, intervalMs: 60_000 }
13 +
14 +beforeEach(() => {
15 +  vi.mocked(databaseNow).mockReset().mockResolvedValue(cutoff)
16 +  vi.mocked(deleteExpiredBatch).mockReset()
17 +  vi.mocked(jobFailures.inc).mockReset()
18 +})
19 +
20 +afterEach(() => {
21 +  vi.useRealTimers()
22 +})
23 +
24 +describe('runSessionCleanup', () => {
25 +  it('stops after the first batch that is not full', async () => {
26 +    vi.mocked(deleteExpiredBatch).mockResolvedValueOnce(1000).mockResolvedValueOnce(10)
27 +    expect(await runSessionCleanup(settings)).toBe(1010)
28 +    expect(deleteExpiredBatch).toHaveBeenCalledTimes(2)
29 +    expect(deleteExpiredBatch).toHaveBeenNthCalledWith(2, cutoff, 1000)
30 +  })
31 +
32 +  it('makes one more call when the last batch was exactly full', async () => {
33 +    vi.mocked(deleteExpiredBatch).mockResolvedValueOnce(1000).mockResolvedValueOnce(0)
34 +    expect(await runSessionCleanup(settings)).toBe(1000)
35 +    expect(deleteExpiredBatch).toHaveBeenCalledTimes(2)
36 +  })
37 +
38 +  it('never deletes more than the per-run cap', async () => {
39 +    vi.mocked(deleteExpiredBatch).mockResolvedValue(1000)
40 +    expect(await runSessionCleanup(settings)).toBe(2000)
41 +    expect(deleteExpiredBatch).toHaveBeenCalledTimes(2)
42 +  })
43 +
44 +  it('uses one cutoff taken from the database for every batch', async () => {
45 +    vi.mocked(deleteExpiredBatch).mockResolvedValueOnce(1000).mockResolvedValueOnce(1)
46 +    await runSessionCleanup({ ...settings, maxPerRun: 10_000 })
47 +    expect(databaseNow).toHaveBeenCalledTimes(1)
48 +    expect(vi.mocked(deleteExpiredBatch).mock.calls.map((call) => call[0])).toEqual([cutoff, cutoff])
49 +  })
50 +})
51 +
52 +describe('startSessionCleanup', () => {
53 +  it('counts a failed run and keeps the schedule', async () => {
54 +    vi.useFakeTimers()
55 +    vi.mocked(deleteExpiredBatch).mockRejectedValueOnce(new Error('connection reset')).mockResolvedValue(0)
56 +    const job = startSessionCleanup(settings)
57 +    await vi.advanceTimersByTimeAsync(60_000)
58 +    expect(jobFailures.inc).toHaveBeenCalledWith({ job: 'session-cleanup' })
59 +    await vi.advanceTimersByTimeAsync(60_000)
60 +    expect(deleteExpiredBatch).toHaveBeenCalledTimes(2)
61 +    await job.stop()
62 +  })
63 +
64 +  it('skips a tick while a run is still going and stop waits for it', async () => {
65 +    vi.useFakeTimers()
66 +    let finish: (count: number) => void = () => {}
67 +    vi.mocked(deleteExpiredBatch).mockImplementation(
68 +      () => new Promise<number>((resolve) => {
69 +        finish = resolve
70 +      }),
71 +    )
72 +    const job = startSessionCleanup(settings)
73 +    await vi.advanceTimersByTimeAsync(120_000)
74 +    expect(deleteExpiredBatch).toHaveBeenCalledTimes(1)
75 +    let stopped = false
76 +    const stopping = job.stop().then(() => {
77 +      stopped = true
78 +    })
79 +    await Promise.resolve()
80 +    expect(stopped).toBe(false)
81 +    finish(3)
82 +    await stopping
83 +    expect(stopped).toBe(true)
84 +  })
85 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/jobs/sessionCleanup.ts
lines: 51-54
header: Shutdown Latency
content:
`stop()` awaits the whole in-flight `runSessionCleanup`, which can span many batches (up to `maxPerRun` rows). On an instance with a large backlog this can exceed the orchestrator's graceful-termination window, so the process is SIGKILLed mid-run and the pool is never closed cleanly. Consider bounding how long shutdown waits, or checking a cancellation flag between batches.

--- R02 ---
file: src/server.ts
lines: 16-19
header: Possible Bug
content:
The SIGTERM shutdown chain has no rejection handler. If `pool.end()` rejects (for example a connection error while draining), `process.exit(0)` is never reached and the rejection goes unhandled, which on modern Node terminates the process with a non-zero exit code instead of a clean shutdown. The same applies to anything surfaced by `sessionCleanup.stop()`.

--- R03 ---
file: src/jobs/sessionCleanup.ts
lines: 16-23
header: Performance
content:
`runSessionCleanup` issues up to `maxPerRun / batchSize` DELETE statements (100 with the default config) back to back with no pause. When a large backlog of expired sessions exists, this hammers the database and the pool connection for the whole run, competing with request traffic and potentially causing lock contention or replication lag. A short pause between batches, or a wall-clock budget per run, would bound the impact.

--- R04 ---
file: src/jobs/sessionCleanup.ts
lines: 47-48
header: Missing Initial Run
content:
The job only fires on the interval; nothing runs at startup. Sessions that expired while the service was down, or during a restart loop, are not purged until the first tick, which is up to `SESSION_CLEANUP_INTERVAL_MINUTES` (60 by default) after boot.

=== END OF REMARKS ===
