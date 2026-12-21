# Judge input item-488

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-488.json. Use only this file and the rubric.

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


## File: 'src/app.ts'

@@ -1,13 +1,15 @@ 
__new hunk__
1  import express from 'express'
2  import type { NextFunction, Request, Response } from 'express'
3  import { db } from './db'
4  import { HttpError } from './http/errors'
5 +import { ledgerRoutes } from './ledger/receiver'
6  import { logger } from './logger'
7  import { apiRoutes } from './routes'
8  
9  export const app = express()
10  app.disable('x-powered-by')
11 +app.use(ledgerRoutes)
12  app.use(express.json({ limit: '100kb' }))
13  app.use('/api', apiRoutes)
14  app.get('/health', async (_req, res, next) => {
15    try {


## File: 'src/config.ts'

@@ -1,11 +1,14 @@ 
__new hunk__
1  /**
2   * Environment of the API. Required variables stop the process at start-up when they are missing.
3   *   DATABASE_URL           Postgres connection string
4   *   SESSION_SECRET         key that signs session cookies
5   *   PORT                   listening port, default 3000
6 + *   LEDGER_URL             base URL of the ledger service, e.g. https://ledger.internal
7 + *   LEDGER_WEBHOOK_SECRET  shared HMAC key; the same value on the API and on the ledger service
8 + *   LEDGER_TIMEOUT_MS      timeout of one delivery attempt to the ledger, default 5000
9   */
10 +const required = ['DATABASE_URL', 'SESSION_SECRET', 'LEDGER_URL', 'LEDGER_WEBHOOK_SECRET'] as const
11  
12  for (const name of required) {
13    if (!process.env[name]) {
14      throw new Error(`${name} must be set`)
__old hunk__
 /**
  * Environment of the API. Required variables stop the process at start-up when they are missing.
  *   DATABASE_URL           Postgres connection string
  *   SESSION_SECRET         key that signs session cookies
  *   PORT                   listening port, default 3000
  */
-const required = ['DATABASE_URL', 'SESSION_SECRET'] as const
 
 for (const name of required) {
   if (!process.env[name]) {
     throw new Error(`${name} must be set`)

@@ -12,8 +15,23 @@ for (const name of required) {
__new hunk__
15    }
16  }
17  
18 +function positiveInt(name: string, fallback: number): number {
19 +  const raw = process.env[name]
20 +  if (raw === undefined || raw === '') {
21 +    return fallback
22 +  }
23 +  const value = Number(raw)
24 +  if (!Number.isInteger(value) || value <= 0) {
25 +    throw new Error(`${name} must be a positive integer`)
26 +  }
27 +  return value
28 +}
29 +
30  export const config = {
31    databaseUrl: process.env.DATABASE_URL as string,
32    sessionSecret: process.env.SESSION_SECRET as string,
33    port: Number(process.env.PORT ?? 3000),
34 +  ledgerUrl: (process.env.LEDGER_URL as string).replace(/\/+$/, ''),
35 +  ledgerWebhookSecret: process.env.LEDGER_WEBHOOK_SECRET as string,
36 +  ledgerTimeoutMs: positiveInt('LEDGER_TIMEOUT_MS', 5000),
37  }


## File: 'src/events/ledgerClient.test.ts'

@@ -0,0 +1,90 @@
__new hunk__
1 +import { afterEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../config', () => ({
4 +  config: { ledgerUrl: 'http://ledger.test', ledgerWebhookSecret: 'shh', ledgerTimeoutMs: 1000 },
5 +}))
6 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
7 +
8 +import { LedgerRejectedError, backoffMs, createLedgerClient, signPayload } from './ledgerClient'
9 +import { verifySignature } from '../ledger/receiver'
10 +
11 +const EVENT = {
12 +  id: '6f1c2a54-3b7e-4c1d-9a8e-2f4b6d8c0e11',
13 +  type: 'invoice.paid' as const,
14 +  accountId: '0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b',
15 +  amountCents: 4200,
16 +}
17 +const sleep = async () => {}
18 +
19 +afterEach(() => {
20 +  vi.unstubAllGlobals()
21 +})
22 +
23 +describe('ledger client', () => {
24 +  it('retries a 503 with the same body and idempotency key', async () => {
25 +    const fetchMock = vi
26 +      .fn()
27 +      .mockResolvedValueOnce(new Response('busy', { status: 503 }))
28 +      .mockResolvedValueOnce(new Response('{}', { status: 201 }))
29 +    vi.stubGlobal('fetch', fetchMock)
30 +    await createLedgerClient({ sleep })(EVENT)
31 +    expect(fetchMock).toHaveBeenCalledTimes(2)
32 +    const [first, second] = fetchMock.mock.calls.map(([, init]) => init as RequestInit)
33 +    expect(first.body).toBe(second.body)
34 +    expect((first.headers as Record<string, string>)['Idempotency-Key']).toBe(EVENT.id)
35 +    expect((second.headers as Record<string, string>)['Idempotency-Key']).toBe(EVENT.id)
36 +  })
37 +
38 +  it('does not retry an event the ledger refuses', async () => {
39 +    const fetchMock = vi.fn().mockResolvedValue(new Response('bad', { status: 400 }))
40 +    vi.stubGlobal('fetch', fetchMock)
41 +    await expect(createLedgerClient({ sleep })(EVENT)).rejects.toBeInstanceOf(LedgerRejectedError)
42 +    expect(fetchMock).toHaveBeenCalledTimes(1)
43 +  })
44 +
45 +  it('gives up after maxAttempts network errors', async () => {
46 +    const fetchMock = vi.fn().mockRejectedValue(new TypeError('fetch failed'))
47 +    vi.stubGlobal('fetch', fetchMock)
48 +    await expect(createLedgerClient({ sleep, maxAttempts: 3 })(EVENT)).rejects.toThrow('not delivered after 3 attempts')
49 +    expect(fetchMock).toHaveBeenCalledTimes(3)
50 +  })
51 +
52 +  it('refuses a zero or negative timeout', () => {
53 +    expect(() => createLedgerClient({ timeoutMs: 0 })).toThrow(RangeError)
54 +    expect(() => createLedgerClient({ maxAttempts: -1 })).toThrow(RangeError)
55 +  })
56 +
57 +  it('keeps the backoff between half and all of the capped exponential delay', () => {
58 +    for (let attempt = 0; attempt < 10; attempt += 1) {
59 +      const ceiling = Math.min(30_000, 500 * 2 ** attempt)
60 +      const delay = backoffMs(attempt)
61 +      expect(delay).toBeGreaterThanOrEqual(ceiling / 2)
62 +      expect(delay).toBeLessThanOrEqual(ceiling)
63 +    }
64 +  })
65 +})
66 +
67 +describe('verifySignature', () => {
68 +  const body = Buffer.from(JSON.stringify(EVENT))
69 +  const now = 1_790_000_000_000
70 +  const timestamp = Math.floor(now / 1000)
71 +  const signature = signPayload('shh', timestamp, body.toString('utf8'))
72 +
73 +  it('accepts what the client signs', () => {
74 +    expect(verifySignature('shh', String(timestamp), signature, body, now)).toBe(true)
75 +  })
76 +
77 +  it('refuses an old timestamp, another body, another secret or a malformed signature', () => {
78 +    for (const skewed of [timestamp - 301, timestamp + 301]) {
79 +      const signed = signPayload('shh', skewed, body.toString('utf8'))
80 +      expect(verifySignature('shh', String(skewed), signed, body, now)).toBe(false)
81 +    }
82 +    const edge = timestamp - 300
83 +    expect(verifySignature('shh', String(edge), signPayload('shh', edge, body.toString('utf8')), body, now)).toBe(true)
84 +    expect(verifySignature('shh', String(timestamp), signature, Buffer.from('{}'), now)).toBe(false)
85 +    expect(verifySignature('other', String(timestamp), signature, body, now)).toBe(false)
86 +    expect(verifySignature('shh', String(timestamp), 'abc', body, now)).toBe(false)
87 +    expect(verifySignature('shh', String(timestamp), `${signature}zz`, body, now)).toBe(false)
88 +    expect(verifySignature('shh', undefined, signature, body, now)).toBe(false)
89 +  })
90 +})


## File: 'src/events/ledgerClient.ts'

@@ -0,0 +1,90 @@
__new hunk__
1 +import { createHmac } from 'node:crypto'
2 +import { config } from '../config'
3 +
4 +export interface LedgerEvent {
5 +  id: string
6 +  type: 'invoice.paid' | 'invoice.refunded'
7 +  accountId: string
8 +  amountCents: number
9 +}
10 +
11 +export interface LedgerClientOptions {
12 +  timeoutMs?: number
13 +  maxAttempts?: number
14 +  sleep?: (ms: number) => Promise<void>
15 +}
16 +
17 +const BASE_DELAY_MS = 500
18 +const MAX_DELAY_MS = 30_000
19 +const RETRYABLE = new Set([408, 425, 429, 500, 502, 503, 504])
20 +
21 +export class LedgerRejectedError extends Error {
22 +  constructor(readonly status: number) {
23 +    super(`ledger rejected the event with ${status}`)
24 +    this.name = 'LedgerRejectedError'
25 +  }
26 +}
27 +
28 +export function signPayload(secret: string, timestamp: number, body: string): string {
29 +  return createHmac('sha256', secret).update(`${timestamp}.${body}`).digest('hex')
30 +}
31 +
32 +export function backoffMs(attempt: number): number {
33 +  const ceiling = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** attempt)
34 +  return Math.round(ceiling / 2 + Math.random() * (ceiling / 2))
35 +}
36 +
37 +const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
38 +
39 +function checkPositive(value: number | undefined, field: string): void {
40 +  if (value !== undefined && (!Number.isInteger(value) || value <= 0)) {
41 +    throw new RangeError(`${field} must be a positive integer`)
42 +  }
43 +}
44 +
45 +/** Returns a function that delivers one event to the ledger service, retrying network errors and 5xx answers. */
46 +export function createLedgerClient(options: LedgerClientOptions = {}) {
47 +  checkPositive(options.timeoutMs, 'timeoutMs')
48 +  checkPositive(options.maxAttempts, 'maxAttempts')
49 +  const timeoutMs = options.timeoutMs || config.ledgerTimeoutMs
50 +  const maxAttempts = options.maxAttempts ?? 5
51 +  const sleep = options.sleep ?? wait
52 +
53 +  return async function send(event: LedgerEvent): Promise<void> {
54 +    const body = JSON.stringify(event)
55 +    let lastError: unknown
56 +    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
57 +      if (attempt > 0) {
58 +        await sleep(backoffMs(attempt - 1))
59 +      }
60 +      const timestamp = Math.floor(Date.now() / 1000)
61 +      try {
62 +        const response = await fetch(`${config.ledgerUrl}/ledger/events`, {
63 +          method: 'POST',
64 +          headers: {
65 +            'Content-Type': 'application/json',
66 +            'Idempotency-Key': event.id,
67 +            'X-Ledger-Timestamp': String(timestamp),
68 +            'X-Ledger-Signature': signPayload(config.ledgerWebhookSecret, timestamp, body),
69 +          },
70 +          body,
71 +          signal: AbortSignal.timeout(timeoutMs),
72 +        })
73 +        await response.arrayBuffer()
74 +        if (response.ok) {
75 +          return
76 +        }
77 +        if (!RETRYABLE.has(response.status)) {
78 +          throw new LedgerRejectedError(response.status)
79 +        }
80 +        lastError = new Error(`ledger answered ${response.status}`)
81 +      } catch (error) {
82 +        if (error instanceof LedgerRejectedError) {
83 +          throw error
84 +        }
85 +        lastError = error
86 +      }
87 +    }
88 +    throw new Error(`ledger event ${event.id} not delivered after ${maxAttempts} attempts`, { cause: lastError })
89 +  }
90 +}


## File: 'src/ledger/receiver.ts'

@@ -0,0 +1,88 @@
__new hunk__
1 +import { timingSafeEqual } from 'node:crypto'
2 +import express, { Router } from 'express'
3 +import { config } from '../config'
4 +import { db } from '../db'
5 +import { signPayload } from '../events/ledgerClient'
6 +import type { LedgerEvent } from '../events/ledgerClient'
7 +import { HttpError } from '../http/errors'
8 +
9 +const MAX_SKEW_SECONDS = 300
10 +const MAX_AMOUNT_CENTS = 1_000_000_000
11 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
12 +const TYPES = new Set<string>(['invoice.paid', 'invoice.refunded'])
13 +
14 +export const ledgerRoutes = Router()
15 +
16 +export function verifySignature(
17 +  secret: string,
18 +  timestampHeader: string | undefined,
19 +  signatureHeader: string | undefined,
20 +  body: Buffer,
21 +  nowMs: number = Date.now(),
22 +): boolean {
23 +  if (timestampHeader === undefined || signatureHeader === undefined || !/^\d{1,12}$/.test(timestampHeader)) {
24 +    return false
25 +  }
26 +  if (!/^[0-9a-f]{64}$/i.test(signatureHeader)) {
27 +    return false
28 +  }
29 +  const timestamp = Number(timestampHeader)
30 +  if (Math.abs(nowMs / 1000 - timestamp) > MAX_SKEW_SECONDS) {
31 +    return false
32 +  }
33 +  const expected = Buffer.from(signPayload(secret, timestamp, body.toString('utf8')), 'hex')
34 +  const given = Buffer.from(signatureHeader, 'hex')
35 +  return given.length === expected.length && timingSafeEqual(given, expected)
36 +}
37 +
38 +export function parseEvent(body: Buffer): LedgerEvent {
39 +  let raw: unknown
40 +  try {
41 +    raw = JSON.parse(body.toString('utf8'))
42 +  } catch {
43 +    throw new HttpError(400, 'body is not JSON')
44 +  }
45 +  const { id, type, accountId, amountCents } = (raw ?? {}) as Record<string, unknown>
46 +  if (typeof id !== 'string' || !UUID.test(id) || typeof accountId !== 'string' || !UUID.test(accountId)) {
47 +    throw new HttpError(400, 'id and accountId must be uuids')
48 +  }
49 +  if (typeof type !== 'string' || !TYPES.has(type)) {
50 +    throw new HttpError(400, 'unknown event type')
51 +  }
52 +  if (typeof amountCents !== 'number' || !Number.isInteger(amountCents) || amountCents < 1 || amountCents > MAX_AMOUNT_CENTS) {
53 +    throw new HttpError(400, 'amountCents must be a positive integer')
54 +  }
55 +  return { id, type: type as LedgerEvent['type'], accountId, amountCents }
56 +}
57 +
58 +ledgerRoutes.post('/ledger/events', express.raw({ type: 'application/json', limit: '16kb' }), async (req, res, next) => {
59 +  try {
60 +    const body: unknown = req.body
61 +    const signed =
62 +      Buffer.isBuffer(body) &&
63 +      verifySignature(config.ledgerWebhookSecret, req.get('X-Ledger-Timestamp'), req.get('X-Ledger-Signature'), body)
64 +    if (!signed) {
65 +      throw new HttpError(401, 'invalid signature')
66 +    }
67 +    const event = parseEvent(body as Buffer)
68 +    if (req.get('Idempotency-Key') !== event.id) {
69 +      throw new HttpError(400, 'Idempotency-Key must equal the event id')
70 +    }
71 +    const amount = event.type === 'invoice.refunded' ? -event.amountCents : event.amountCents
72 +    const applied = await db.query<{ event_id: string }>(
73 +      `WITH fresh AS (
74 +         INSERT INTO ledger_events (event_id, type)
75 +         VALUES ($1, $2)
76 +         ON CONFLICT (event_id) DO NOTHING
77 +         RETURNING event_id
78 +       )
79 +       INSERT INTO ledger_entries (event_id, account_id, amount_cents)
80 +       SELECT event_id, $3::uuid, $4::bigint FROM fresh
81 +       RETURNING event_id`,
82 +      [event.id, event.type, event.accountId, amount],
83 +    )
84 +    res.status(applied.length === 1 ? 201 : 200).json({ applied: applied.length === 1 })
85 +  } catch (error) {
86 +    next(error)
87 +  }
88 +})


## File: 'db/migrations/0091_ledger_events.sql'

@@ -0,0 +1,13 @@
__new hunk__
1 +CREATE TABLE ledger_events (
2 +  event_id     uuid PRIMARY KEY,
3 +  type         text NOT NULL CHECK (type IN ('invoice.paid', 'invoice.refunded')),
4 +  received_at  timestamptz NOT NULL DEFAULT now()
5 +);
6 +
7 +CREATE TABLE ledger_entries (
8 +  id            bigserial PRIMARY KEY,
9 +  event_id      uuid NOT NULL UNIQUE REFERENCES ledger_events (event_id),
10 +  account_id    uuid NOT NULL,
11 +  amount_cents  bigint NOT NULL CHECK (amount_cents <> 0),
12 +  created_at    timestamptz NOT NULL DEFAULT now()
13 +);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/ledger/receiver.ts
lines: 72-84
header: Silent Conflict
content:
Deduplication is keyed only on `event_id`, so a request that reuses an existing id with a different `accountId`, `type` or `amountCents` matches the `ON CONFLICT (event_id) DO NOTHING` branch, inserts nothing, and is answered with `200 {applied: false}`. The client treats any 2xx as delivered, so the conflicting event disappears with no error and no log entry. This triggers whenever a producer bug re-emits a corrected amount under the same id, or when two different events are accidentally assigned the same id. Consider detecting the mismatch (e.g. compare against the stored `ledger_entries` row for that `event_id`) and returning 409 or at least logging a warning, instead of reporting success.

--- R02 ---
file: src/events/ledgerClient.ts
lines: 73-80
header: Lost Error Detail
content:
The response body is consumed with `await response.arrayBuffer()` and then discarded, so a non-retryable answer only produces `LedgerRejectedError` carrying the status code. The receiver returns actionable messages such as `amountCents must be a positive integer` or `id and accountId must be uuids`, but a caller seeing "ledger rejected the event with 400" has no way to tell which validation failed, and the same applies to the retryable path where `lastError` is set to `ledger answered ${status}`. Reading the body with `response.text()` (still draining the connection) and including a truncated excerpt in the thrown error / `lastError` would keep the diagnosis possible; this requires an optional detail parameter on `LedgerRejectedError`.

=== END OF REMARKS ===
