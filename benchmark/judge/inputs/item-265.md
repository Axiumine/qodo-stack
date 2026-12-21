# Judge input item-265

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-265.json. Use only this file and the rubric.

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


## File: 'src/scheduler/dedupe.ts'

@@ -0,0 +1,11 @@
__new hunk__
1 +import type { Redis } from 'ioredis'
2 +
3 +const SENT_TTL_SEC = 7 * 24 * 60 * 60
4 +
5 +export async function wasSent(redis: Redis, id: string): Promise<boolean> {
6 +  return (await redis.exists(`sent:${id}`)) === 1
7 +}
8 +
9 +export async function markSent(redis: Redis, id: string): Promise<void> {
10 +  await redis.set(`sent:${id}`, '1', 'EX', SENT_TTL_SEC)
11 +}


## File: 'src/scheduler/digest.ts'

@@ -1,19 +1,62 @@ 
__new hunk__
1 +import type { Redis } from 'ioredis'
2  import { loadSubscribers } from './subscribers'
3  import { buildDigest, renderDigest } from './content'
4  import type { Digest, Subscriber } from './content'
5 +import { claimLeadership, releaseLeadership } from './leader'
6 +import { markSent, wasSent } from './dedupe'
7 +import { retryRead } from './retry'
8  import { mailer } from '../mailer'
9  import { logger } from '../logger'
10  
11 +const BATCH_SIZE = 50
12 +
13 +export type DigestResult = 'sent' | 'not-leader'
14 +
15 +async function sendOnce(redis: Redis, subscriber: Subscriber, digest: Digest): Promise<void> {
16 +  const id = `${digest.date}:${subscriber.id}`
17 +  if (await wasSent(redis, id)) {
18 +    return
19 +  }
20    await mailer.send(subscriber.email, renderDigest(subscriber, digest))
21 +  await markSent(redis, id)
22 +}
23 +
24 +async function sendBatch(redis: Redis, batch: Subscriber[], digest: Digest): Promise<number> {
25 +  const pending: Promise<void>[] = []
26 +  batch.forEach((subscriber) => {
27 +    pending.push(sendOnce(redis, subscriber, digest))
28 +  })
29 +  const settled = await Promise.allSettled(pending)
30 +  const failures = settled.filter((result): result is PromiseRejectedResult => result.status === 'rejected')
31 +  failures.forEach((failure) => logger.warn({ err: String(failure.reason) }, 'digest mail failed'))
32 +  return failures.length
33  }
34  
35 +function chunk<T>(items: T[], size: number): T[][] {
36 +  const chunks: T[][] = []
37 +  for (let start = 0; start < items.length; start += size) {
38 +    chunks.push(items.slice(start, start + size))
39 +  }
40 +  return chunks
41 +}
42 +
43 +export async function runDigest(redis: Redis, instanceId: string): Promise<DigestResult> {
44 +  if (!(await claimLeadership(redis, 'digest', instanceId))) {
45 +    return 'not-leader'
46 +  }
47 +  try {
48 +    const digest = await buildDigest()
49 +    const subscribers = await retryRead(() => loadSubscribers())
50 +    let failedMails = 0
51 +    for (const batch of chunk(subscribers, BATCH_SIZE)) {
52 +      failedMails += await sendBatch(redis, batch, digest)
53 +    }
54 +    logger.info({ subscribers: subscribers.length, failedMails }, 'digest finished')
55 +    if (failedMails > 0) {
56 +      throw new Error(`${failedMails} digest mails failed`)
57 +    }
58 +    return 'sent'
59 +  } finally {
60 +    await releaseLeadership(redis, 'digest', instanceId)
61    }
62  }
__old hunk__
 import { loadSubscribers } from './subscribers'
 import { buildDigest, renderDigest } from './content'
 import type { Digest, Subscriber } from './content'
 import { mailer } from '../mailer'
 import { logger } from '../logger'
 
-async function sendTo(subscriber: Subscriber, digest: Digest): Promise<void> {
   await mailer.send(subscriber.email, renderDigest(subscriber, digest))
-  logger.debug({ subscriber: subscriber.id, date: digest.date }, 'digest mail sent')
 }
 
-export async function runDigest(): Promise<void> {
-  const digest = await buildDigest()
-  const subscribers = await loadSubscribers()
-  for (const subscriber of subscribers) {
-    await sendTo(subscriber, digest)
   }
-  logger.info({ count: subscribers.length, date: digest.date }, 'digest sent')
 }


## File: 'src/scheduler/index.ts'

@@ -1,11 +1,20 @@ 
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2  import { runDigest } from './digest'
3  import { redis } from '../redis'
4  import { logger } from '../logger'
5  
6 +const INSTANCE_ID = randomUUID()
7 +
8  export function startScheduler(): void {
9    setInterval(() => {
10 +    runDigest(redis, INSTANCE_ID)
11 +      .then(async (result) => {
12 +        logger.info({ result }, 'digest tick')
13 +        if (result === 'sent') {
14 +          await redis.set('digest:last-success', new Date().toISOString())
15 +        }
16 +      })
17        .catch((error) => logger.error({ err: String(error) }, 'digest failed'))
18    }, 60 * 60 * 1000)
19 +  setInterval(() => logger.debug({ instance: INSTANCE_ID }, 'scheduler alive'), 60 * 1000).unref()
20  }
__old hunk__
 import { runDigest } from './digest'
 import { redis } from '../redis'
 import { logger } from '../logger'
 
 export function startScheduler(): void {
   setInterval(() => {
-    runDigest()
-      .then(() => redis.set('digest:last-success', new Date().toISOString()))
       .catch((error) => logger.error({ err: String(error) }, 'digest failed'))
   }, 60 * 60 * 1000)
 }


## File: 'src/scheduler/leader.ts'

@@ -0,0 +1,17 @@
__new hunk__
1 +import type { Redis } from 'ioredis'
2 +
3 +const RELEASE = `
4 +if redis.call('get', KEYS[1]) == ARGV[1] then
5 +  return redis.call('del', KEYS[1])
6 +end
7 +return 0
8 +`
9 +
10 +export async function claimLeadership(redis: Redis, name: string, instanceId: string): Promise<boolean> {
11 +  const reply = await redis.set(`leader:${name}`, instanceId, 'NX')
12 +  return reply === 'OK'
13 +}
14 +
15 +export async function releaseLeadership(redis: Redis, name: string, instanceId: string): Promise<void> {
16 +  await redis.eval(RELEASE, 1, `leader:${name}`, instanceId)
17 +}


## File: 'src/scheduler/retry.ts'

@@ -0,0 +1,16 @@
__new hunk__
1 +const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
2 +
3 +export async function retryRead<T>(read: () => Promise<T>, attempts = 4, baseMs = 200): Promise<T> {
4 +  let lastError: unknown
5 +  for (let attempt = 0; attempt < attempts; attempt += 1) {
6 +    try {
7 +      return await read()
8 +    } catch (error) {
9 +      lastError = error
10 +      if (attempt < attempts - 1) {
11 +        await sleep(baseMs * 2 ** attempt)
12 +      }
13 +    }
14 +  }
15 +  throw lastError
16 +}


## File: 'tests/digest.test.ts'

@@ -0,0 +1,118 @@
__new hunk__
1 +import type { Redis } from 'ioredis'
2 +import { runDigest } from '../src/scheduler/digest'
3 +import { retryRead } from '../src/scheduler/retry'
4 +import { buildDigest } from '../src/scheduler/content'
5 +import { loadSubscribers } from '../src/scheduler/subscribers'
6 +import { mailer } from '../src/mailer'
7 +
8 +jest.mock('../src/logger', () => ({ logger: { info: jest.fn(), warn: jest.fn(), error: jest.fn(), debug: jest.fn() } }))
9 +jest.mock('../src/mailer', () => ({ mailer: { send: jest.fn() } }))
10 +jest.mock('../src/scheduler/subscribers', () => ({ loadSubscribers: jest.fn() }))
11 +jest.mock('../src/scheduler/content', () => ({
12 +  buildDigest: jest.fn(),
13 +  renderDigest: (subscriber: { id: string }) => `digest for ${subscriber.id}`,
14 +}))
15 +
16 +class FakeRedis {
17 +  store = new Map<string, string>()
18 +
19 +  async set(key: string, value: string, ...args: (string | number)[]): Promise<'OK' | null> {
20 +    if (args.includes('NX') && this.store.has(key)) {
21 +      return null
22 +    }
23 +    this.store.set(key, value)
24 +    return 'OK'
25 +  }
26 +
27 +  async exists(key: string): Promise<number> {
28 +    return this.store.has(key) ? 1 : 0
29 +  }
30 +
31 +  async eval(_script: string, _keys: number, key: string, token: string): Promise<number> {
32 +    if (this.store.get(key) === token) {
33 +      this.store.delete(key)
34 +      return 1
35 +    }
36 +    return 0
37 +  }
38 +}
39 +
40 +function fake(): { redis: Redis; raw: FakeRedis } {
41 +  const raw = new FakeRedis()
42 +  return { redis: raw as unknown as Redis, raw }
43 +}
44 +
45 +const subscribers = [
46 +  { id: 's1', email: 's1@example.com' },
47 +  { id: 's2', email: 's2@example.com' },
48 +  { id: 's3', email: 's3@example.com' },
49 +]
50 +
51 +beforeEach(() => {
52 +  ;(buildDigest as jest.Mock).mockResolvedValue({ date: '2026-12-05' })
53 +  ;(loadSubscribers as jest.Mock).mockResolvedValue(subscribers)
54 +  ;(mailer.send as jest.Mock).mockReset().mockResolvedValue(undefined)
55 +})
56 +
57 +describe('runDigest', () => {
58 +  it('lets only one of two concurrent instances send', async () => {
59 +    const { redis } = fake()
60 +    const results = await Promise.all([runDigest(redis, 'one'), runDigest(redis, 'two')])
61 +    expect([...results].sort()).toEqual(['not-leader', 'sent'])
62 +    expect(mailer.send).toHaveBeenCalledTimes(3)
63 +  })
64 +
65 +  it('sends each subscriber once even when the digest runs again', async () => {
66 +    const { redis, raw } = fake()
67 +    expect(await runDigest(redis, 'one')).toBe('sent')
68 +    expect(await runDigest(redis, 'one')).toBe('sent')
69 +    expect(mailer.send).toHaveBeenCalledTimes(3)
70 +    expect(mailer.send).toHaveBeenCalledWith('s1@example.com', 'digest for s1')
71 +    expect(raw.store.has('leader:digest')).toBe(false)
72 +  })
73 +
74 +  it('sends at most one batch of mails at a time', async () => {
75 +    const { redis } = fake()
76 +    ;(loadSubscribers as jest.Mock).mockResolvedValue(
77 +      Array.from({ length: 120 }, (_, n) => ({ id: `u${n}`, email: `u${n}@example.com` })),
78 +    )
79 +    let active = 0
80 +    let peak = 0
81 +    ;(mailer.send as jest.Mock).mockImplementation(async () => {
82 +      active += 1
83 +      peak = Math.max(peak, active)
84 +      await new Promise((resolve) => setImmediate(resolve))
85 +      active -= 1
86 +    })
87 +    expect(await runDigest(redis, 'one')).toBe('sent')
88 +    expect(mailer.send).toHaveBeenCalledTimes(120)
89 +    expect(peak).toBe(50)
90 +  })
91 +
92 +  it('leaves a failed mail unmarked, reports it and still releases leadership', async () => {
93 +    const { redis, raw } = fake()
94 +    ;(mailer.send as jest.Mock).mockImplementation(async (to: string) => {
95 +      if (to === 's2@example.com') {
96 +        throw new Error('smtp down')
97 +      }
98 +    })
99 +    await expect(runDigest(redis, 'one')).rejects.toThrow('1 digest mails failed')
100 +    expect(raw.store.has('sent:2026-12-05:s1')).toBe(true)
101 +    expect(raw.store.has('sent:2026-12-05:s2')).toBe(false)
102 +    expect(raw.store.has('leader:digest')).toBe(false)
103 +  })
104 +})
105 +
106 +describe('retryRead', () => {
107 +  it('retries a failing read and returns its result', async () => {
108 +    const read = jest.fn().mockRejectedValueOnce(new Error('a')).mockRejectedValueOnce(new Error('b')).mockResolvedValue('ok')
109 +    await expect(retryRead(read, 4, 1)).resolves.toBe('ok')
110 +    expect(read).toHaveBeenCalledTimes(3)
111 +  })
112 +
113 +  it('gives up after the last attempt with the last error', async () => {
114 +    const read = jest.fn().mockRejectedValue(new Error('down'))
115 +    await expect(retryRead(read, 3, 1)).rejects.toThrow('down')
116 +    expect(read).toHaveBeenCalledTimes(3)
117 +  })
118 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/scheduler/digest.ts
lines: 59-60
header: Error Masking
content:
The `finally` block awaits `releaseLeadership` without guarding it. When Redis is unavailable at the end of a run, this rejection replaces the original error from `buildDigest`/`retryRead`, so the caller in `index.ts` logs the leadership failure instead of the real cause, and the original failure context is lost.

--- R02 ---
file: src/scheduler/digest.ts
lines: 20-21
header: Duplicate Send
content:
`markSent` runs only after `mailer.send` resolves, and any rejection from it is treated as a mail failure. If Redis blips on the `set` right after a successful SMTP send, the subscriber is counted in `failedMails` (logged as "digest mail failed" although the mail went out) and is not marked, so the next hourly run sends the same digest to them again. The same duplicate happens if the process dies between the send and the mark. Handle the marker write separately from the send so a bookkeeping failure does not look like, and does not cause, a resend.

--- R03 ---
file: src/scheduler/leader.ts
lines: 11
header: Missing TTL on leadership key
content:
The leadership key is set with SET NX but no TTL. If the leader process crashes after claiming leadership, the key persists in Redis permanently, preventing any other instance from ever claiming leadership again. A single crash can permanently disable the digest scheduler across all instances.

--- R04 ---
file: src/scheduler/leader.ts
lines: 11
header: Lock Without TTL
content:
`claimLeadership` sets `leader:${name}` with `NX` but no expiry, so the key only disappears when `releaseLeadership` runs. If the process is killed between claiming and releasing (OOM kill, deploy/SIGKILL, host crash) or if the Redis call in the `finally` block fails, the key stays forever and every subsequent `runDigest` on every instance returns `not-leader` — the digest silently stops being sent with no error anywhere. Add a TTL comfortably longer than the expected digest run time so a dead holder is eventually evicted.

=== END OF REMARKS ===
