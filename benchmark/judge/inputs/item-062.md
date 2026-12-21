# Judge input item-062

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-062.json. Use only this file and the rubric.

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


## File: 'src/webhooks/redeliver.ts'

@@ -0,0 +1,86 @@
__new hunk__
1 +import { createHmac } from 'node:crypto'
2 +import { db } from '../db'
3 +import { logger } from '../logger'
4 +import { assertPublicUrl } from './url-guard'
5 +
6 +const MAX_ATTEMPTS = 5
7 +const BACKOFF_SECONDS = [0, 30, 120, 600, 3600]
8 +
9 +interface PendingDelivery {
10 +  id: string
11 +  webhookId: string
12 +  url: string
13 +  secret: string
14 +  payload: string
15 +  attempts: number
16 +}
17 +
18 +export function sign(secret: string, body: string): string {
19 +  return createHmac('sha256', secret).update(body).digest('hex')
20 +}
21 +
22 +async function nextBatch(limit: number): Promise<PendingDelivery[]> {
23 +  const { rows } = await db.query(
24 +    `SELECT d.id, d.webhook_id AS "webhookId", w.url, w.secret, d.payload::text AS payload, d.attempts
25 +       FROM webhook_deliveries d
26 +       JOIN webhooks w ON w.id = d.webhook_id
27 +      WHERE d.status = 'pending' AND d.next_attempt_at <= now()
28 +      ORDER BY d.next_attempt_at
29 +      LIMIT $1`,
30 +    [limit],
31 +  )
32 +  return rows
33 +}
34 +
35 +async function markDelivered(id: string, status: number): Promise<void> {
36 +  await db.query(
37 +    `UPDATE webhook_deliveries SET status = 'delivered', last_status = $2::int, delivered_at = now() WHERE id = $1`,
38 +    [id, status],
39 +  )
40 +}
41 +
42 +async function scheduleRetry(delivery: PendingDelivery, reason: string): Promise<void> {
43 +  const attempts = delivery.attempts + 1
44 +  const delay = BACKOFF_SECONDS[Math.min(attempts, BACKOFF_SECONDS.length - 1)]
45 +  await db.query(
46 +    `UPDATE webhook_deliveries
47 +        SET attempts = $2::int,
48 +            status = CASE WHEN $2::int >= $3::int THEN 'failed' ELSE 'pending' END,
49 +            next_attempt_at = now() + make_interval(secs => $4::double precision),
50 +            last_error = $5
51 +      WHERE id = $1`,
52 +    [delivery.id, attempts, MAX_ATTEMPTS, delay, reason],
53 +  )
54 +}
55 +
56 +async function deliver(delivery: PendingDelivery): Promise<void> {
57 +  try {
58 +    await assertPublicUrl(delivery.url)
59 +    const response = await fetch(delivery.url, {
60 +      method: 'POST',
61 +      redirect: 'manual',
62 +      headers: {
63 +        'Content-Type': 'application/json',
64 +        'X-Signature': sign(delivery.secret, delivery.payload),
65 +      },
66 +      body: delivery.payload,
67 +      signal: AbortSignal.timeout(10_000),
68 +    })
69 +    if (response.ok) {
70 +      await markDelivered(delivery.id, response.status)
71 +      return
72 +    }
73 +    await scheduleRetry(delivery, `http ${response.status}`)
74 +  } catch (error) {
75 +    logger.warn({ deliveryId: delivery.id, err: error }, 'webhook redelivery failed')
76 +    await scheduleRetry(delivery, (error as Error).message)
77 +  }
78 +}
79 +
80 +export async function redeliverPending(limit = 50): Promise<number> {
81 +  const batch = await nextBatch(limit)
82 +  for (const delivery of batch) {
83 +    await deliver(delivery)
84 +  }
85 +  return batch.length
86 +}


## File: 'src/webhooks/routes.ts'

@@ -1,31 +1,74 @@ 
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2 +import { NextFunction, Request, RequestHandler, Response, Router } from 'express'
3  import { requireAuth } from '../auth/middleware'
4 +import { logger } from '../logger'
5  import { createWebhook, deleteWebhook, listWebhooks } from './service'
6 +import { UnsafeUrlError } from './url-guard'
7  
8  export const router = Router()
9  
10 +function handle(fn: (req: Request, res: Response) => Promise<unknown>): RequestHandler {
11 +  return (req: Request, res: Response, next: NextFunction) => {
12 +    fn(req, res).catch((error) => {
13 +      if (error instanceof UnsafeUrlError) {
14 +        res.status(400).json({ error: error.message })
15 +        return
16 +      }
17 +      next(error)
18 +    })
19    }
20 +}
21  
22 +router.get(
23 +  '/webhooks',
24 +  requireAuth,
25 +  handle(async (req, res) => {
26 +    res.json(await listWebhooks(req.user.tenantId))
27 +  }),
28 +)
29  
30 +router.post(
31 +  '/webhooks',
32 +  requireAuth,
33 +  handle(async (req, res) => {
34 +    const webhook = await createWebhook(req.user.tenantId, req.body)
35 +    res.status(201).json(webhook)
36 +  }),
37 +)
38 +
39 +router.post(
40 +  '/webhooks/test',
41 +  requireAuth,
42 +  handle(async (req, res) => {
43 +    const { url, event = 'webhook.test' } = req.body ?? {}
44 +    if (typeof url !== 'string' || url.length === 0) {
45 +      res.status(400).json({ error: 'url is required' })
46 +      return
47 +    }
48 +    const payload = JSON.stringify({ id: randomUUID(), type: event, createdAt: new Date().toISOString() })
49 +    const started = Date.now()
50 +    try {
51 +      const response = await fetch(url, {
52 +        method: 'POST',
53 +        redirect: 'follow',
54 +        headers: { 'Content-Type': 'application/json', 'User-Agent': 'Acme-Webhooks/1.0' },
55 +        body: payload,
56 +        signal: AbortSignal.timeout(5000),
57 +      })
58 +      const text = await response.text()
59 +      logger.info({ tenantId: req.user.tenantId, status: response.status }, 'webhook test sent')
60 +      res.json({ status: response.status, ms: Date.now() - started, body: text.slice(0, 500) })
61 +    } catch (error) {
62 +      res.status(502).json({ error: 'delivery failed', detail: (error as Error).message })
63 +    }
64 +  }),
65 +)
66 +
67 +router.delete(
68 +  '/webhooks/:id',
69 +  requireAuth,
70 +  handle(async (req, res) => {
71      const removed = await deleteWebhook(req.user.tenantId, req.params.id)
72      res.status(removed ? 204 : 404).end()
73 +  }),
74 +)
__old hunk__
-import { NextFunction, Request, Response, Router } from 'express'
 import { requireAuth } from '../auth/middleware'
 import { createWebhook, deleteWebhook, listWebhooks } from './service'
 
 export const router = Router()
 
-router.get('/webhooks', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
-  try {
-    res.json(await listWebhooks(req.user.tenantId))
-  } catch (error) {
-    next(error)
   }
-})
 
-router.post('/webhooks', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
-  try {
-    const hook = await createWebhook(req.user.tenantId, req.body)
-    res.status(201).json(hook)
-  } catch (error) {
-    next(error)
-  }
-})
 
-router.delete('/webhooks/:id', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
-  try {
     const removed = await deleteWebhook(req.user.tenantId, req.params.id)
     res.status(removed ? 204 : 404).end()
-  } catch (error) {
-    next(error)
-  }
-})


## File: 'src/webhooks/service.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import { randomBytes } from 'node:crypto'
2  import { db } from '../db'
3 +import { logger } from '../logger'
4  import { assertPublicUrl } from './url-guard'
5  
6  export interface Webhook {
7    id: string

@@ -7,20 +8,29 @@ export interface Webhook {
__new hunk__
8    tenantId: string
9    url: string
10    secret: string
11    events: string[]
12  }
13  
14  export async function createWebhook(tenantId: string, input: { url: string; events: string[] }): Promise<Webhook> {
15 +  const target = await assertPublicUrl(input.url)
16    const secret = randomBytes(24).toString('hex')
17    const { rows } = await db.query(
18      'INSERT INTO webhooks (tenant_id, url, secret, events) VALUES ($1, $2, $3, $4) RETURNING id, tenant_id AS "tenantId", url, secret, events',
19 +    [tenantId, target.toString(), secret, input.events],
20    )
21 +  logger.info({ tenantId, webhookId: rows[0].id }, 'webhook created')
22    return rows[0]
23  }
24  
25 +export async function getWebhook(tenantId: string, id: string): Promise<Webhook | null> {
26 +  const { rows } = await db.query(
27 +    'SELECT id, tenant_id AS "tenantId", url, secret, events FROM webhooks WHERE tenant_id = $1 AND id = $2',
28 +    [tenantId, id],
29 +  )
30 +  return rows[0] ?? null
31 +}
32 +
33  export async function listWebhooks(tenantId: string): Promise<Webhook[]> {
34    const { rows } = await db.query(
35      'SELECT id, tenant_id AS "tenantId", url, secret, events FROM webhooks WHERE tenant_id = $1 ORDER BY id',
36      [tenantId],
__old hunk__
   tenantId: string
   url: string
   secret: string
   events: string[]
 }
 
 export async function createWebhook(tenantId: string, input: { url: string; events: string[] }): Promise<Webhook> {
-  const url = await assertPublicUrl(input.url)
   const secret = randomBytes(24).toString('hex')
   const { rows } = await db.query(
     'INSERT INTO webhooks (tenant_id, url, secret, events) VALUES ($1, $2, $3, $4) RETURNING id, tenant_id AS "tenantId", url, secret, events',
-    [tenantId, url.toString(), secret, input.events],
   )
   return rows[0]
 }
 
 export async function listWebhooks(tenantId: string): Promise<Webhook[]> {
   const { rows } = await db.query(
     'SELECT id, tenant_id AS "tenantId", url, secret, events FROM webhooks WHERE tenant_id = $1 ORDER BY id',
     [tenantId],


## File: 'src/webhooks/url-guard.ts'

@@ -1,24 +1,44 @@ 
__new hunk__
1  import dns from 'node:dns/promises'
2  import net from 'node:net'
3 +import { logger } from '../logger'
4  
5 +const NON_PUBLIC_V4 = [
6 +  /^10\./,
7 +  /^127\./,
8 +  /^169\.254\./,
9 +  /^172\.(1[6-9]|2\d|3[01])\./,
10 +  /^192\.168\./,
11 +  /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./,
12 +  /^0\./,
13 +]
14  
15 +export class UnsafeUrlError extends Error {
16 +  constructor(message: string) {
17 +    super(message)
18 +    this.name = 'UnsafeUrlError'
19 +  }
20 +}
21 +
22 +function isNonPublicAddress(address: string): boolean {
23    if (net.isIPv6(address)) {
24      const lower = address.toLowerCase()
25 +    if (lower.startsWith('::ffff:') && net.isIPv4(lower.slice(7))) {
26 +      return isNonPublicAddress(lower.slice(7))
27 +    }
28      return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
29    }
30 +  return NON_PUBLIC_V4.some((pattern) => pattern.test(address))
31  }
32  
33  export async function assertPublicUrl(raw: string): Promise<URL> {
34    const url = new URL(raw)
35    if (url.protocol !== 'https:' && url.protocol !== 'http:') {
36 +    throw new UnsafeUrlError('unsupported protocol')
37    }
38    const records = await dns.lookup(url.hostname, { all: true })
39 +  if (records.length === 0 || records.some((record) => isNonPublicAddress(record.address))) {
40 +    logger.warn({ host: url.hostname }, 'webhook target rejected')
41 +    throw new UnsafeUrlError('target address is not public')
42    }
43    return url
44  }
__old hunk__
 import dns from 'node:dns/promises'
 import net from 'node:net'
 
-const PRIVATE_V4 = [/^10\./, /^127\./, /^169\.254\./, /^172\.(1[6-9]|2\d|3[01])\./, /^192\.168\./, /^0\./]
 
-function isPrivate(address: string): boolean {
   if (net.isIPv6(address)) {
     const lower = address.toLowerCase()
     return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
   }
-  return PRIVATE_V4.some((pattern) => pattern.test(address))
 }
 
 export async function assertPublicUrl(raw: string): Promise<URL> {
   const url = new URL(raw)
   if (url.protocol !== 'https:' && url.protocol !== 'http:') {
-    throw new Error('unsupported protocol')
   }
   const records = await dns.lookup(url.hostname, { all: true })
-  if (records.length === 0 || records.some((record) => isPrivate(record.address))) {
-    throw new Error('target address is not public')
   }
   return url
 }


## File: 'test/webhooks/routes.test.ts'

@@ -0,0 +1,76 @@
__new hunk__
1 +import http from 'node:http'
2 +import { AddressInfo } from 'node:net'
3 +import express from 'express'
4 +import request from 'supertest'
5 +
6 +jest.mock('../../src/auth/middleware', () => ({
7 +  requireAuth: (req: any, _res: any, next: () => void) => {
8 +    req.user = { tenantId: 'tenant-1' }
9 +    next()
10 +  },
11 +}))
12 +jest.mock('../../src/logger', () => ({ logger: { info: jest.fn(), warn: jest.fn() } }))
13 +jest.mock('../../src/webhooks/service', () => ({
14 +  createWebhook: jest.fn(),
15 +  listWebhooks: jest.fn().mockResolvedValue([]),
16 +  deleteWebhook: jest.fn().mockResolvedValue(true),
17 +}))
18 +
19 +import { createWebhook } from '../../src/webhooks/service'
20 +import { UnsafeUrlError } from '../../src/webhooks/url-guard'
21 +import { router } from '../../src/webhooks/routes'
22 +
23 +const app = express().use(express.json()).use(router)
24 +
25 +let receiver: http.Server
26 +let receiverUrl: string
27 +let received: string[] = []
28 +
29 +beforeAll(async () => {
30 +  receiver = http.createServer((req, res) => {
31 +    let body = ''
32 +    req.on('data', (chunk) => (body += chunk))
33 +    req.on('end', () => {
34 +      received.push(body)
35 +      res.writeHead(200, { 'Content-Type': 'text/plain' })
36 +      res.end('pong')
37 +    })
38 +  })
39 +  await new Promise<void>((resolve) => receiver.listen(0, '127.0.0.1', resolve))
40 +  receiverUrl = `http://127.0.0.1:${(receiver.address() as AddressInfo).port}/hook`
41 +})
42 +
43 +afterAll(() => receiver.close())
44 +beforeEach(() => {
45 +  received = []
46 +})
47 +
48 +describe('POST /webhooks', () => {
49 +  it('maps an unsafe target to 400', async () => {
50 +    ;(createWebhook as jest.Mock).mockRejectedValueOnce(new UnsafeUrlError('target address is not public'))
51 +    const res = await request(app).post('/webhooks').send({ url: 'http://10.0.0.5/x', events: [] })
52 +    expect(res.status).toBe(400)
53 +    expect(res.body.error).toBe('target address is not public')
54 +  })
55 +})
56 +
57 +describe('POST /webhooks/test', () => {
58 +  it('requires a url', async () => {
59 +    const res = await request(app).post('/webhooks/test').send({})
60 +    expect(res.status).toBe(400)
61 +  })
62 +
63 +  it('sends a test event and reports the status', async () => {
64 +    const res = await request(app).post('/webhooks/test').send({ url: receiverUrl, event: 'invoice.paid' })
65 +    expect(res.status).toBe(200)
66 +    expect(res.body.status).toBe(200)
67 +    expect(res.body.body).toBe('pong')
68 +    expect(JSON.parse(received[0]).type).toBe('invoice.paid')
69 +  })
70 +
71 +  it('reports a delivery failure as 502', async () => {
72 +    const res = await request(app).post('/webhooks/test').send({ url: 'http://127.0.0.1:1/unreachable' })
73 +    expect(res.status).toBe(502)
74 +    expect(res.body.error).toBe('delivery failed')
75 +  })
76 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: src/webhooks/redeliver.ts
lines: 69-73
header: Unread Response Body
content:
Neither the success nor the failure path consumes or cancels the fetch response body. With undici, an unread body keeps the underlying socket occupied until the response is garbage collected, so a batch of 50 endpoints that all return 4xx/5xx (or a webhook that keeps failing across runs) can hold sockets open and stall subsequent requests. Cancel the body once the status code has been inspected.

--- R02 ---
file: src/webhooks/routes.ts
lines: 58
header: Memory Exhaustion
content:
`response.text()` buffers the whole response from a user-chosen server before cutting it to 500 characters. A target that streams a very large body quickly within the 5-second timeout can consume large amounts of memory, especially with concurrent requests. Stop reading once enough data has arrived.

--- R03 ---
file: src/webhooks/routes.ts
lines: 51-57
header: SSRF Vulnerability
content:
The `/webhooks/test` endpoint fetches a user-supplied `url` directly (line 51) without calling `assertPublicUrl`. An authenticated user can probe internal network addresses (e.g. `http://169.254.169.254/latest/meta-data/` for cloud credentials, or internal service endpoints). The `createWebhook` path validates the URL, but this test endpoint bypasses that check entirely. Additionally, `redirect: 'follow'` (line 53) means even a validated initial URL could be redirected to an internal target. The test at line 72 (`http://127.0.0.1:1/unreachable`) confirms no validation is performed.

--- R04 ---
file: src/webhooks/routes.ts
lines: 58-60
header: Unbounded Response
content:
`response.text()` buffers the entire remote body before it is cut to 500 characters. A tenant can point the test at an endpoint that streams a very large response, and within the 5-second timeout this can consume a large amount of server memory, especially with concurrent requests. Read the stream only up to a small byte limit, then cancel it.

--- R05 ---
file: src/webhooks/routes.ts
lines: 50-53
header: SSRF
content:
`POST /webhooks/test` fetches a caller-supplied `url` without `assertPublicUrl`, follows redirects, and returns the status and the first 500 characters of the body. Any authenticated tenant can read internal services, such as loopback, private-network hosts or `169.254.169.254`. The fix needs the guard before the request and `redirect: 'manual'`, so that a public URL cannot redirect inward. Also add `assertPublicUrl` to the `./url-guard` import. The tests that target `127.0.0.1` currently depend on the missing check and will need to mock the guard.

--- R06 ---
file: src/webhooks/redeliver.ts
lines: 22-33
header: Duplicate Delivery
content:
`nextBatch` only selects rows with `status = 'pending'` and never claims them, so the same deliveries are returned again on every run until the HTTP attempt finishes and `next_attempt_at`/`status` is updated. With more than one worker instance (or a single instance whose batch runs longer than the schedule interval — 50 deliveries x up to 10s timeout can exceed a 1-minute tick), the same webhook payload is POSTed to the customer multiple times. Select the batch with `FOR UPDATE SKIP LOCKED` inside a transaction, or atomically flip the rows to an in-flight status with an `UPDATE ... RETURNING` before delivering.

--- R07 ---
file: src/webhooks/redeliver.ts
lines: 24-29
header: Duplicate Delivery
content:
If `redeliverPending` runs on more than one instance, or a new run starts before the previous one ends, both select the same rows because nothing claims them. Receivers then get the same event twice, and a late failing run can set an already delivered row back to `pending`. Overlap is plausible since a batch of 50 slow endpoints takes several minutes. Claim the rows atomically, for example by leasing them with `FOR UPDATE SKIP LOCKED`.

--- R08 ---
file: src/webhooks/routes.ts
lines: 51-60
header: SSRF
content:
The new `POST /webhooks/test` endpoint fetches an arbitrary caller-supplied `url` without ever calling `assertPublicUrl`, and it uses `redirect: 'follow'` plus echoes up to 500 bytes of the response body back to the caller. Any authenticated user can make the server issue requests to internal targets (e.g. `http://169.254.169.254/latest/meta-data/`, `http://127.0.0.1:<admin-port>/...`) and read the response, turning this into a full-read SSRF/port-scanning primitive. Note that adding the guard alone is not enough: with `redirect: 'follow'` an attacker-controlled public host can 302 to an internal address. Validate the URL with `assertPublicUrl` (add it to the existing `./url-guard` import) and use `redirect: 'manual'`.

--- R09 ---
file: src/webhooks/routes.ts
lines: 50-53
header: SSRF
content:
`POST /webhooks/test` fetches the caller's `url` without `assertPublicUrl`, follows redirects, and returns the status and up to 500 characters of the body. Any authenticated user can read internal services or cloud metadata (e.g. `http://169.254.169.254/...`). Validate outside the `try` so `UnsafeUrlError` becomes a 400, do not follow redirects, and also import `assertPublicUrl` from `./url-guard`. The new route tests expect `127.0.0.1` targets to be fetched, so they need to stub the guard and should add a rejection case.

--- R10 ---
file: src/webhooks/redeliver.ts
lines: 23-31
header: Duplicate Delivery
content:
`nextBatch` selects pending rows without claiming or locking them. If `redeliverPending` runs concurrently (multiple instances, or a scheduled run starting while a slow batch is still in progress), both runs send the same webhooks. Their retry updates are also computed from the same stale `attempts` value. A batch of 50 sequential requests with 10-second timeouts can take several minutes. Claim rows atomically, for example with `FOR UPDATE SKIP LOCKED` in an update that marks them as in progress or pushes `next_attempt_at` forward.

--- R11 ---
file: src/webhooks/redeliver.ts
lines: 59-68
header: Redirects Never Followed
content:
The redeliver fetch uses `redirect: 'manual'` (line 61). Any webhook endpoint that responds with a 3xx redirect will have `response.ok === false`, causing the delivery to be retried and eventually marked as `failed` after 5 attempts. If the intent is to prevent SSRF via redirects, this is fine, but it means legitimate webhook consumers that use redirects (e.g. load balancers, CDN rewrites) will silently fail. Consider documenting this behavior or following redirects to a validated target.

--- R12 ---
file: src/webhooks/redeliver.ts
lines: 82-84
header: Batch Aborts
content:
`deliver` calls `scheduleRetry` from inside its own `catch` block without guarding it, and the loop in `redeliverPending` has no try/catch either. If a single database update fails (transient connection drop, deadlock, statement timeout), the rejection escapes `deliver` and aborts the whole batch, so every remaining delivery in the batch is silently skipped for that run and `redeliverPending` rejects. Wrap the per-delivery call so one failure cannot stop the rest of the batch.

=== END OF REMARKS ===
