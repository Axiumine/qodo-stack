# Judge input item-417

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-417.json. Use only this file and the rubric.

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


## File: 'apps/api/src/integrations/safe-fetch.ts'

@@ -0,0 +1,155 @@
__new hunk__
1 +import dns from 'node:dns/promises'
2 +import type { LookupAddress } from 'node:dns'
3 +import net from 'node:net'
4 +import { Agent, fetch } from 'undici'
5 +import type { Response } from 'undici'
6 +
7 +export class UnsafeTargetError extends Error {
8 +  constructor(message: string) {
9 +    super(message)
10 +    this.name = 'UnsafeTargetError'
11 +  }
12 +}
13 +
14 +export interface SafeFetchInit {
15 +  method?: string
16 +  headers?: Record<string, string>
17 +  body?: string
18 +  timeoutMs?: number
19 +  maxBodyBytes?: number
20 +}
21 +
22 +export interface SafeResponse {
23 +  status: number
24 +  location: string | null
25 +  body: string
26 +}
27 +
28 +function isBlockedV4(address: string): boolean {
29 +  const [a, b] = address.split('.').map((part) => parseInt(part, 10))
30 +  return (
31 +    a === 0 ||
32 +    a === 10 ||
33 +    a === 127 ||
34 +    (a === 100 && b >= 64 && b <= 127) ||
35 +    (a === 169 && b === 254) ||
36 +    (a === 172 && b >= 16 && b <= 31) ||
37 +    (a === 192 && b === 168) ||
38 +    a >= 224
39 +  )
40 +}
41 +
42 +function isBlockedV6(address: string): boolean {
43 +  const lower = address.toLowerCase()
44 +  if (lower === '::' || lower === '::1') {
45 +    return true
46 +  }
47 +  const dotted = lower.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/)
48 +  if (dotted) {
49 +    return isBlockedV4(dotted[1])
50 +  }
51 +  const hex = lower.match(/^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/)
52 +  if (hex) {
53 +    const high = parseInt(hex[1], 16)
54 +    const low = parseInt(hex[2], 16)
55 +    return isBlockedV4(`${high >> 8}.${high & 255}.${low >> 8}.${low & 255}`)
56 +  }
57 +  const first = parseInt(lower.split(':')[0] || '0', 16)
58 +  const uniqueLocal = (first & 0xfe00) === 0xfc00
59 +  const linkLocal = (first & 0xffc0) === 0xfe80
60 +  return uniqueLocal || linkLocal
61 +}
62 +
63 +/** Anything that is not a plain public unicast address is blocked, including text that is not an IP at all. */
64 +export function isBlockedAddress(address: string): boolean {
65 +  if (net.isIPv4(address)) {
66 +    return isBlockedV4(address)
67 +  }
68 +  if (net.isIPv6(address)) {
69 +    return isBlockedV6(address)
70 +  }
71 +  return true
72 +}
73 +
74 +export function parseTarget(raw: string): URL {
75 +  let url: URL
76 +  try {
77 +    url = new URL(raw)
78 +  } catch {
79 +    throw new UnsafeTargetError('invalid url')
80 +  }
81 +  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
82 +    throw new UnsafeTargetError('unsupported protocol')
83 +  }
84 +  if (url.username !== '' || url.password !== '') {
85 +    throw new UnsafeTargetError('credentials in the url are not allowed')
86 +  }
87 +  return url
88 +}
89 +
90 +/** Resolves a host and requires every answer to be public: a mixed answer is as bad as a private one. */
91 +export async function resolvePublicAddress(hostname: string): Promise<LookupAddress> {
92 +  const host = hostname.replace(/^\[(.*)\]$/, '$1')
93 +  const records = await dns.lookup(host, { all: true, verbatim: true })
94 +  if (records.length === 0) {
95 +    throw new UnsafeTargetError(`no address found for ${host}`)
96 +  }
97 +  if (records.some((record) => isBlockedAddress(record.address))) {
98 +    throw new UnsafeTargetError(`${host} resolves to a non-public address`)
99 +  }
100 +  return records[0]
101 +}
102 +
103 +async function readLimited(response: Response, maxBytes: number): Promise<string> {
104 +  if (response.body === null) {
105 +    return ''
106 +  }
107 +  const reader = response.body.getReader()
108 +  const chunks: Uint8Array[] = []
109 +  let total = 0
110 +  while (total < maxBytes) {
111 +    const { done, value } = await reader.read()
112 +    if (done) {
113 +      break
114 +    }
115 +    chunks.push(value)
116 +    total += value.byteLength
117 +  }
118 +  await reader.cancel().catch(() => undefined)
119 +  return Buffer.concat(chunks).subarray(0, maxBytes).toString('utf8')
120 +}
121 +
122 +/**
123 + * The only way the API sends a request to an address a customer chose.
124 + * The host is resolved once, checked, and the connection is pinned to that answer (no second lookup that
125 + * could return another address). Redirects are never followed: the caller gets the 3xx and its Location.
126 + */
127 +export async function safeFetch(rawUrl: string, init: SafeFetchInit = {}): Promise<SafeResponse> {
128 +  const url = parseTarget(rawUrl)
129 +  const pinned = await resolvePublicAddress(url.hostname)
130 +  const dispatcher = new Agent({
131 +    connect: {
132 +      lookup: (_hostname, options, callback) => {
133 +        if (options.all) {
134 +          callback(null, [{ address: pinned.address, family: pinned.family }])
135 +        } else {
136 +          callback(null, pinned.address, pinned.family)
137 +        }
138 +      },
139 +    },
140 +  })
141 +  try {
142 +    const response = await fetch(url, {
143 +      method: init.method ?? 'GET',
144 +      headers: init.headers,
145 +      body: init.body,
146 +      redirect: 'manual',
147 +      dispatcher,
148 +      signal: AbortSignal.timeout(init.timeoutMs ?? 5000),
149 +    })
150 +    const body = await readLimited(response, init.maxBodyBytes ?? 4096)
151 +    return { status: response.status, location: response.headers.get('location'), body }
152 +  } finally {
153 +    await dispatcher.destroy()
154 +  }
155 +}


## File: 'apps/api/src/integrations/url-guard.ts'

@@ -1,24 +1,11 @@ 
__new hunk__
1 +import { parseTarget, resolvePublicAddress } from './safe-fetch'
2  
3 +/**
4 + * Early validation when a webhook is saved, so the customer gets an error right away.
5 + * It is not a security boundary: deliveries and tests go through safeFetch, which checks again.
6 + */
7  export async function assertPublicUrl(raw: string): Promise<URL> {
8 +  const url = parseTarget(raw)
9 +  await resolvePublicAddress(url.hostname)
10    return url
11  }
__old hunk__
-import dns from 'node:dns/promises'
-import net from 'node:net'
-
-const PRIVATE_V4 = [/^10\./, /^127\./, /^169\.254\./, /^172\.(1[6-9]|2\d|3[01])\./, /^192\.168\./, /^0\./]
-
-function isPrivate(address: string): boolean {
-  if (net.isIPv6(address)) {
-    const lower = address.toLowerCase()
-    return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
-  }
-  return PRIVATE_V4.some((pattern) => pattern.test(address))
-}
 
 export async function assertPublicUrl(raw: string): Promise<URL> {
-  const url = new URL(raw)
-  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
-    throw new Error('unsupported protocol')
-  }
-  const records = await dns.lookup(url.hostname, { all: true })
-  if (records.length === 0 || records.some((record) => isPrivate(record.address))) {
-    throw new Error('target address is not public')
-  }
   return url
 }


## File: 'apps/api/src/integrations/webhook-routes.ts'

@@ -1,8 +1,10 @@ 
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2  import { Router } from 'express'
3  import { requireAuth } from '../auth/middleware'
4 +import { logger } from '../logger'
5  import { createWebhook, deleteWebhook, listWebhooks } from './webhook-service'
6 +import { UnsafeTargetError, safeFetch } from './safe-fetch'
7  
8  export const router = Router()
9  
10  router.get('/webhooks', requireAuth, async (req, res, next) => {
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
 import { createWebhook, deleteWebhook, listWebhooks } from './webhook-service'
-import { assertPublicUrl } from './url-guard'
 
 export const router = Router()
 
 router.get('/webhooks', requireAuth, async (req, res, next) => {

@@ -16,28 +18,41 @@ 
__new hunk__
18  router.post('/webhooks', requireAuth, async (req, res, next) => {
19    try {
20      res.status(201).json(await createWebhook(req.user.tenantId, req.body))
21    } catch (error) {
22 +    if (error instanceof UnsafeTargetError) {
23 +      return res.status(400).json({ error: error.message })
24 +    }
25 +    return next(error)
26    }
27  })
28  
29  router.post('/webhooks/test', requireAuth, async (req, res, next) => {
30    try {
31      const { url } = req.body ?? {}
32 +    if (typeof url !== 'string' || url.length === 0) {
33        return res.status(400).json({ error: 'url is required' })
34      }
35 +    const started = Date.now()
36 +    const result = await safeFetch(url, {
37        method: 'POST',
38 +      headers: { 'Content-Type': 'application/json', 'User-Agent': 'Acme-Webhooks/1.0' },
39 +      body: JSON.stringify({ id: randomUUID(), type: 'webhook.test' }),
40 +      timeoutMs: 5000,
41 +    })
42 +    logger.info({ tenantId: req.user.tenantId, status: result.status }, 'webhook test sent')
43 +    return res.json({
44 +      status: result.status,
45 +      redirectTo: result.location,
46 +      ms: Date.now() - started,
47 +      body: result.body.slice(0, 500),
48      })
49    } catch (error) {
50 +    if (error instanceof UnsafeTargetError) {
51 +      return res.status(400).json({ error: error.message })
52 +    }
53 +    logger.warn({ tenantId: req.user.tenantId, err: error }, 'webhook test failed')
54 +    return res.status(502).json({ error: 'delivery failed' })
55    }
56  })
57  
58  router.delete('/webhooks/:id', requireAuth, async (req, res, next) => {
__old hunk__
 router.post('/webhooks', requireAuth, async (req, res, next) => {
   try {
     res.status(201).json(await createWebhook(req.user.tenantId, req.body))
   } catch (error) {
-    next(error)
   }
 })
 
 router.post('/webhooks/test', requireAuth, async (req, res, next) => {
   try {
     const { url } = req.body ?? {}
-    if (typeof url !== 'string') {
       return res.status(400).json({ error: 'url is required' })
     }
-    await assertPublicUrl(url)
-    const response = await fetch(url, {
       method: 'POST',
-      headers: { 'Content-Type': 'application/json' },
-      body: JSON.stringify({ type: 'webhook.test' }),
-      signal: AbortSignal.timeout(5000),
     })
-    return res.json({ status: response.status })
   } catch (error) {
-    return next(error)
   }
 })
 
 router.delete('/webhooks/:id', requireAuth, async (req, res, next) => {


## File: 'apps/api/src/jobs/redeliver-webhooks.ts'

@@ -0,0 +1,95 @@
__new hunk__
1 +import { createHmac } from 'node:crypto'
2 +import { db } from '../db'
3 +import { logger } from '../logger'
4 +import { UnsafeTargetError, safeFetch } from '../integrations/safe-fetch'
5 +
6 +const MAX_ATTEMPTS = 5
7 +const BACKOFF_SECONDS = [0, 30, 120, 600, 3600]
8 +
9 +interface PendingDelivery {
10 +  id: string
11 +  url: string
12 +  secret: string
13 +  payload: string
14 +  attempts: number
15 +}
16 +
17 +function sign(secret: string, body: string): string {
18 +  return createHmac('sha256', secret).update(body).digest('hex')
19 +}
20 +
21 +async function nextBatch(limit: number): Promise<PendingDelivery[]> {
22 +  const { rows } = await db.query(
23 +    `SELECT d.id, w.url, w.secret, d.payload::text AS payload, d.attempts
24 +       FROM webhook_deliveries d
25 +       JOIN webhooks w ON w.id = d.webhook_id
26 +      WHERE d.status = 'pending' AND d.next_attempt_at <= now()
27 +      ORDER BY d.next_attempt_at
28 +      LIMIT $1`,
29 +    [limit],
30 +  )
31 +  return rows
32 +}
33 +
34 +async function markDelivered(id: string, status: number): Promise<void> {
35 +  await db.query(
36 +    `UPDATE webhook_deliveries SET status = 'delivered', last_status = $2::int, delivered_at = now() WHERE id = $1`,
37 +    [id, status],
38 +  )
39 +}
40 +
41 +async function markFailed(id: string, reason: string): Promise<void> {
42 +  await db.query(
43 +    `UPDATE webhook_deliveries SET status = 'failed', last_error = $2 WHERE id = $1`,
44 +    [id, reason],
45 +  )
46 +}
47 +
48 +async function scheduleRetry(delivery: PendingDelivery, reason: string): Promise<void> {
49 +  const attempts = delivery.attempts + 1
50 +  const delay = BACKOFF_SECONDS[Math.min(attempts, BACKOFF_SECONDS.length - 1)]
51 +  await db.query(
52 +    `UPDATE webhook_deliveries
53 +        SET attempts = $2::int,
54 +            status = CASE WHEN $2::int >= $3::int THEN 'failed' ELSE 'pending' END,
55 +            next_attempt_at = now() + make_interval(secs => $4::double precision),
56 +            last_error = $5
57 +      WHERE id = $1`,
58 +    [delivery.id, attempts, MAX_ATTEMPTS, delay, reason],
59 +  )
60 +}
61 +
62 +async function deliver(delivery: PendingDelivery): Promise<void> {
63 +  try {
64 +    const result = await safeFetch(delivery.url, {
65 +      method: 'POST',
66 +      headers: {
67 +        'Content-Type': 'application/json',
68 +        'X-Signature': sign(delivery.secret, delivery.payload),
69 +      },
70 +      body: delivery.payload,
71 +      timeoutMs: 10_000,
72 +    })
73 +    if (result.status >= 200 && result.status < 300) {
74 +      await markDelivered(delivery.id, result.status)
75 +      return
76 +    }
77 +    await scheduleRetry(delivery, `http ${result.status}`)
78 +  } catch (error) {
79 +    if (error instanceof UnsafeTargetError) {
80 +      logger.warn({ deliveryId: delivery.id, reason: error.message }, 'webhook target is not public, giving up')
81 +      await markFailed(delivery.id, error.message)
82 +      return
83 +    }
84 +    logger.warn({ deliveryId: delivery.id, err: error }, 'webhook redelivery failed')
85 +    await scheduleRetry(delivery, (error as Error).message)
86 +  }
87 +}
88 +
89 +export async function redeliverPending(limit = 50): Promise<number> {
90 +  const batch = await nextBatch(limit)
91 +  for (const delivery of batch) {
92 +    await deliver(delivery)
93 +  }
94 +  return batch.length
95 +}


## File: 'apps/api/test/integrations/safe-fetch.test.ts'

@@ -0,0 +1,83 @@
__new hunk__
1 +import dns from 'node:dns/promises'
2 +import { fetch } from 'undici'
3 +import { UnsafeTargetError, isBlockedAddress, safeFetch } from '../../src/integrations/safe-fetch'
4 +
5 +jest.mock('node:dns/promises', () => ({ __esModule: true, default: { lookup: jest.fn() } }))
6 +jest.mock('undici', () => ({
7 +  Agent: jest.fn().mockImplementation((options) => ({ options, destroy: jest.fn().mockResolvedValue(undefined) })),
8 +  fetch: jest.fn(),
9 +}))
10 +
11 +const lookup = dns.lookup as unknown as jest.Mock
12 +const fetchMock = fetch as unknown as jest.Mock
13 +
14 +beforeEach(() => {
15 +  lookup.mockReset()
16 +  fetchMock.mockReset()
17 +})
18 +
19 +describe('isBlockedAddress', () => {
20 +  it.each([
21 +    '0.0.0.0', '10.1.2.3', '100.64.0.1', '127.0.0.1', '169.254.169.254', '172.16.0.9', '172.31.255.255',
22 +    '192.168.1.1', '224.0.0.1', '::', '::1', 'fc00::1', 'fd12:3456::1', 'fe80::1', '::ffff:127.0.0.1',
23 +    '::ffff:a9fe:a9fe', 'not-an-ip',
24 +  ])('blocks %s', (address) => {
25 +    expect(isBlockedAddress(address)).toBe(true)
26 +  })
27 +
28 +  it.each(['8.8.8.8', '93.184.216.34', '172.32.0.1', '100.63.0.1', '2606:4700:4700::1111', '::ffff:8.8.8.8'])(
29 +    'allows %s',
30 +    (address) => {
31 +      expect(isBlockedAddress(address)).toBe(false)
32 +    },
33 +  )
34 +})
35 +
36 +describe('safeFetch', () => {
37 +  it.each([
38 +    'ftp://hooks.example.com/x',
39 +    'http://user:secret@hooks.example.com/x',
40 +    'not a url',
41 +  ])('refuses %s before any lookup', async (url) => {
42 +    await expect(safeFetch(url)).rejects.toBeInstanceOf(UnsafeTargetError)
43 +    expect(lookup).not.toHaveBeenCalled()
44 +  })
45 +
46 +  it('refuses a host that resolves to a private address', async () => {
47 +    lookup.mockResolvedValue([{ address: '10.0.0.5', family: 4 }])
48 +    await expect(safeFetch('https://hooks.example.com/x')).rejects.toBeInstanceOf(UnsafeTargetError)
49 +    expect(fetchMock).not.toHaveBeenCalled()
50 +  })
51 +
52 +  it('refuses a host with one public and one private answer', async () => {
53 +    lookup.mockResolvedValue([
54 +      { address: '93.184.216.34', family: 4 },
55 +      { address: '169.254.169.254', family: 4 },
56 +    ])
57 +    await expect(safeFetch('https://hooks.example.com/x')).rejects.toBeInstanceOf(UnsafeTargetError)
58 +  })
59 +
60 +  it('looks up bracketed IPv6 literals without the brackets', async () => {
61 +    lookup.mockResolvedValue([{ address: '::1', family: 6 }])
62 +    await expect(safeFetch('http://[::1]:8080/x')).rejects.toBeInstanceOf(UnsafeTargetError)
63 +    expect(lookup).toHaveBeenCalledWith('::1', expect.anything())
64 +  })
65 +
66 +  it('pins the connection to the checked address and does not follow redirects', async () => {
67 +    lookup.mockResolvedValue([{ address: '93.184.216.34', family: 4 }])
68 +    fetchMock.mockResolvedValue(
69 +      new Response('moved', { status: 302, headers: { Location: 'http://169.254.169.254/latest' } }),
70 +    )
71 +    const result = await safeFetch('https://hooks.example.com/x', { method: 'POST', body: '{}' })
72 +    expect(result).toEqual({ status: 302, location: 'http://169.254.169.254/latest', body: 'moved' })
73 +    expect(fetchMock).toHaveBeenCalledTimes(1)
74 +    const init = fetchMock.mock.calls[0][1]
75 +    expect(init.redirect).toBe('manual')
76 +    const callback = jest.fn()
77 +    init.dispatcher.options.connect.lookup('hooks.example.com', {}, callback)
78 +    expect(callback).toHaveBeenCalledWith(null, '93.184.216.34', 4)
79 +    const listCallback = jest.fn()
80 +    init.dispatcher.options.connect.lookup('hooks.example.com', { all: true }, listCallback)
81 +    expect(listCallback).toHaveBeenCalledWith(null, [{ address: '93.184.216.34', family: 4 }])
82 +  })
83 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: apps/api/src/integrations/safe-fetch.ts
lines: 64-72
header: SSRF Bypass
content:
`isBlockedV6` matches textual spellings literally, so non-canonical forms of loopback and unique-local addresses slip through: `net.isIPv6('0:0:0:0:0:0:0:1')` and `net.isIPv6('::0001')` are both true, but neither equals `'::1'`, and the first-group extraction yields 0, so the function returns false and the address is treated as public. Today the input comes from `dns.lookup`, which normally returns canonical text, but `isBlockedAddress` is exported and its contract is "anything that is not a plain public unicast address is blocked". Normalizing before matching closes the gap.

--- R02 ---
file: apps/api/src/jobs/redeliver-webhooks.ts
lines: 21-32
header: Duplicate Delivery
content:
`nextBatch` only reads rows; nothing marks them in flight until after the HTTP call finishes. If two workers run this job concurrently, or a run overlaps the next scheduled run (likely, see the sequential-loop issue), the same pending rows are selected twice and the webhook payload is delivered twice to the customer. `scheduleRetry` also writes `attempts = $2` from the snapshot value instead of incrementing, so concurrent runs overwrite each other's attempt count. Claim the rows atomically (e.g. `FOR UPDATE SKIP LOCKED` inside a transaction, or an `UPDATE ... SET status = 'in_flight' ... RETURNING`) and increment attempts in SQL.

--- R03 ---
file: apps/api/src/integrations/webhook-routes.ts
lines: 43-48
header: Content Reflection
content:
The test endpoint now returns the fetched response body and the raw `Location` header to the caller. Combined with `safeFetch` this lets any authenticated tenant use the API as a read proxy for arbitrary public URLs and get untrusted remote content back in a JSON field that clients typically render or store. If the body is only needed for debugging, drop it or gate it behind an internal flag and return only the status.

--- R04 ---
file: apps/api/src/integrations/safe-fetch.ts
lines: 30-39
header: Missing Range
content:
`isBlockedV4` does not cover `198.18.0.0/15` (RFC 2544 benchmarking), which is used by some cloud/transparent-proxy setups and is on most SSRF blocklists. A DNS answer in that range is currently accepted as public.

--- R05 ---
file: apps/api/src/integrations/safe-fetch.ts
lines: 57-60
header: SSRF Bypass
content:
IPv6 prefixes that embed an IPv4 address are never decoded: 6to4 (`2002::/16`), Teredo (`2001:0::/32`) and NAT64 (`64:ff9b::/96`). A name resolving to `2002:7f00:0001::` (127.0.0.1) or `64:ff9b::7f00:1` passes every check and is then connected to. This is reachable on hosts with 6to4/NAT64 configured, and by an attacker controlling a DNS record for a customer-supplied webhook URL. Blocking these prefixes (fail-closed) is safer than trying to decode them.

--- R06 ---
file: apps/api/src/integrations/safe-fetch.ts
lines: 28-47
header: Security Issue
content:
isBlockedV6 fails to block IPv6 documentation addresses such as 2001:db8::, allowing non-public addresses to be considered safe, which could enable fetching from unintended networks.

--- R07 ---
file: apps/api/src/jobs/redeliver-webhooks.ts
lines: 89-95
header: Head-of-Line Blocking
content:
Deliveries are processed strictly one at a time with a 10s timeout each, so a batch of 50 against slow or unreachable targets can take ~8 minutes per run. One hung target delays every other tenant's delivery, and runs that overlap the scheduler interval re-select the same rows. Consider a small bounded concurrency (or a much smaller batch) so a single slow endpoint cannot stall the queue.

=== END OF REMARKS ===
