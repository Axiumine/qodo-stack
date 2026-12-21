# Judge input item-138

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-138.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (19) ===

--- R01 ---
file: src/webhooks/redeliver.ts
lines: 58-59
header: DNS Rebinding
content:
`assertPublicUrl` resolves the hostname and returns the `URL`, but the subsequent `fetch` performs its own DNS resolution. An attacker who controls the authoritative DNS for their webhook host can return a public address for the guard's lookup and a private one (e.g. `169.254.169.254`, `127.0.0.1`) for the connection, defeating the check. To close this, connect to the validated address (pin the IP and set the `Host` header / SNI) or re-validate the resolved peer address at connect time.

--- R02 ---
file: src/webhooks/routes.ts
lines: 51-57
header: SSRF
content:
The new `POST /webhooks/test` handler fetches an arbitrary caller-supplied URL without ever passing it through `assertPublicUrl`, and it uses `redirect: 'follow'` plus echoes up to 500 chars of the upstream response body back to the caller. Any authenticated tenant can point it at internal targets (e.g. `http://169.254.169.254/latest/meta-data/`, `http://127.0.0.1:<admin-port>/...`) and read the response, and can also bounce through an open redirect on a public host to reach internal services. The new tests in `test/webhooks/routes.test.ts` actually exercise `http://127.0.0.1:...`, which confirms loopback is accepted. Validate the target with `assertPublicUrl` (import it from `./url-guard`) and disable redirects.

--- R03 ---
file: src/webhooks/routes.ts
lines: 51-57
header: SSRF
content:
The new `POST /webhooks/test` handler fetches a caller-supplied URL without ever passing it through `assertPublicUrl`, unlike `createWebhook` in the service layer. Any authenticated user can point it at internal hosts (`http://169.254.169.254/latest/meta-data/`, `http://127.0.0.1:<admin-port>/...`) and the handler both follows redirects (`redirect: 'follow'`) and echoes up to 500 bytes of the response body back to the caller, turning this into a full read-primitive SSRF. The existing tests actually confirm the gap: they successfully reach `http://127.0.0.1` and `http://127.0.0.1:1`, which the guard would have rejected. Validate the URL with `assertPublicUrl` (needs to be imported here) and use `redirect: 'manual'` so a public host cannot redirect inward.

--- R04 ---
file: src/webhooks/url-guard.ts
lines: 34
header: Invalid URL throws 500
content:
new URL(raw) throws a TypeError for malformed input, which is not an UnsafeUrlError, so the route handler's 400 mapping does not apply and the caller gets a 500 instead of a 400.

--- R05 ---
file: src/webhooks/routes.ts
lines: 10-19
header: Possible Bug
content:
The `handle` function does not properly handle errors that are not instances of `UnsafeUrlError`. These errors are passed to `next(error)`, but the function does not ensure that the error is properly propagated or logged.

--- R06 ---
file: src/webhooks/routes.ts
lines: 51-57
header: SSRF in test endpoint
content:
POST /webhooks/test fetches an arbitrary user-supplied URL with no assertPublicUrl validation and uses redirect: 'follow', then returns the response body (up to 500 chars) to the caller. An authenticated tenant can point it at internal services or cloud metadata endpoints (e.g. http://169.254.169.254/latest/meta-data or an internal admin API) and read the response. The redeliver path correctly validates and uses redirect: 'manual'; the test path should do the same.

--- R07 ---
file: src/webhooks/redeliver.ts
lines: 74-77
header: Batch Abort
content:
`scheduleRetry` is called from inside the `catch` block of `deliver`. If that database update fails (connection drop, deadlock, statement timeout), the rejection propagates out of `deliver` and out of the `for` loop in `redeliverPending`, so every remaining delivery in the batch is silently skipped for that run and the caller sees a rejected promise. Guard the retry bookkeeping so a single failure cannot abort the whole batch.

--- R08 ---
file: src/webhooks/url-guard.ts
lines: 25-27
header: IPv6-mapped IPv4 bypass
content:
isNonPublicAddress only handles the dotted-decimal form of IPv4-mapped IPv6 (::ffff:127.0.0.1). The hex form (e.g. ::ffff:7f00:1) passes net.isIPv6, starts with '::ffff:', but slice(7) is not a valid IPv4 string, so it falls through and is treated as public. A hostname resolving to such an address would bypass the guard.

--- R09 ---
file: src/webhooks/redeliver.ts
lines: 82-84
header: Batch Aborted
content:
`deliver` only guards the HTTP call; the `scheduleRetry` call inside its `catch` block is unguarded. If that bookkeeping UPDATE fails (DB blip, connection reset, deadlock), the rejection propagates out of `deliver` and out of `redeliverPending`, so every remaining delivery in the batch is skipped for that run and the caller sees a rejected promise. Isolate each delivery so one failure cannot abort the batch.

--- R10 ---
file: src/webhooks/redeliver.ts
lines: 74-77
header: Retry failure aborts batch
content:
In deliver(), scheduleRetry is awaited inside the catch block without its own error handling. If the database update fails (e.g. transient connection error), the exception propagates out of deliver and redeliverPending aborts the remaining deliveries in the batch, leaving later pending deliveries unprocessed until the next run.

--- R11 ---
file: src/webhooks/routes.ts
lines: 50-57
header: SSRF Vulnerability
content:
The `/webhooks/test` endpoint fetches a user-supplied `url` directly without calling `assertPublicUrl`. An authenticated user can point this at internal addresses (e.g. `http://169.254.169.254/latest/meta-data/` for cloud credentials, or private IPs like `http://10.0.0.1/admin`), and the server will relay the response back. The `createWebhook` path validates the URL via `assertPublicUrl`, but this test endpoint skips that check entirely. Additionally, `redirect: 'follow'` means even a public initial URL could redirect to an internal target. Add `await assertPublicUrl(url)` before the `fetch` call.

--- R12 ---
file: src/webhooks/url-guard.ts
lines: 38-43
header: DNS Rebinding
content:
`assertPublicUrl` resolves the hostname and returns the `URL`, but the actual request (`fetch` in both `redeliver.ts` and `routes.ts`) performs its own DNS lookup afterwards. An attacker controlling the target's authoritative DNS can answer the first lookup with a public address and the second with `127.0.0.1`/`169.254.169.254`, defeating the check entirely. To close this, resolve once and connect to the validated IP (with a `Host`/SNI override) or re-validate the resolved address at connect time via a custom dispatcher/`lookup` hook.

--- R13 ---
file: src/webhooks/redeliver.ts
lines: 69-71
header: Possible Bug
content:
The `deliver` function does not handle the case where `response.text()` might throw an error for non-text responses (e.g., binary responses). This could lead to unhandled promise rejections.

--- R14 ---
file: src/webhooks/redeliver.ts
lines: 22-33
header: Duplicate Delivery
content:
`nextBatch` only reads rows; it never claims them (no `FOR UPDATE SKIP LOCKED`, no transition to an in-flight status). If `redeliverPending` is invoked concurrently — two worker processes, or an overlapping cron tick, which is likely because a batch of 50 deliveries can block for up to ~500s given the 10s fetch timeout — the same rows are selected again and the customer endpoint receives duplicate POSTs. A crash between the successful `fetch` and `markDelivered` also re-sends. Claim the rows atomically (e.g. `UPDATE ... SET status = 'in_flight' ... WHERE id IN (SELECT ... FOR UPDATE SKIP LOCKED) RETURNING ...`) inside a transaction before delivering.

--- R15 ---
file: src/webhooks/redeliver.ts
lines: 82-84
header: Throughput
content:
`redeliverPending` awaits each delivery sequentially with a 10s per-request timeout. With the default batch of 50 and a slow or unreachable set of endpoints, a single run can block for roughly 8 minutes, which will overlap with the next scheduled run and amplify the duplicate-delivery problem above. Deliveries could be dispatched with bounded concurrency (e.g. a small worker pool) instead of strictly one at a time.

--- R16 ---
file: src/webhooks/url-guard.ts
lines: 5-13
header: Blocklist Gaps
content:
The expanded `NON_PUBLIC_V4` list still misses several non-routable/reserved ranges, so a webhook URL such as `http://198.18.0.1/`, `http://192.0.0.1/`, `http://224.0.0.1/` or `http://240.0.0.1/` passes the guard and is fetched server-side. `198.18.0.0/15` in particular is commonly used for internal/benchmark networks. Add the missing ranges (and consider the IPv6 `::` unspecified and `64:ff9b::/96` NAT64 prefixes, which embed IPv4 targets).

--- R17 ---
file: src/webhooks/redeliver.ts
lines: 23-31
header: Duplicate Delivery
content:
`nextBatch` selects rows with `status = 'pending'` but never claims them, and `deliver` only updates the row after the HTTP call completes. If `redeliverPending` runs concurrently (overlapping cron ticks, more than one worker/replica, or a manual invocation while a scheduled run is in flight), every worker selects the same batch and sends the same webhook payload multiple times. Recipients that are idempotent by delivery id will see duplicates; recipients that are not will double-process. Claim the rows before dispatching (e.g. an `UPDATE ... SET status = 'in_flight' ... WHERE id IN (SELECT ... FOR UPDATE SKIP LOCKED)` inside a transaction, or `SELECT ... FOR UPDATE SKIP LOCKED` in a transaction) so each delivery is handed to exactly one worker.

--- R18 ---
file: src/webhooks/url-guard.ts
lines: 22-31
header: Possible Bug
content:
The `isNonPublicAddress` function does not handle IPv6 addresses that are not in the expected formats (e.g., compressed addresses like `::1`). This could lead to incorrect classification of addresses.

--- R19 ---
file: src/webhooks/url-guard.ts
lines: 28
header: Filter Gaps
content:
The IPv6 branch only blocks `::1`, `fc..`, `fd..` and `fe80..`. Addresses such as `::` (unspecified), `::ffff:0:0/96` written in hex form (e.g. `::ffff:a00:1`, which is not caught by the `net.isIPv4(lower.slice(7))` check added here), and NAT64/`64:ff9b::/96` prefixes that embed a private IPv4 all pass through as "public". These are reachable when a DNS record is authored in a non-canonical form. Consider normalising the address (or using a CIDR table) before matching.

=== END OF REMARKS ===
