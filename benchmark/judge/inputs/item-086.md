# Judge input item-086

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-086.json. Use only this file and the rubric.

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

@@ -1,10 +1,12 @@ 
__new hunk__
1  export const config = {
2    env: process.env.NODE_ENV ?? 'development',
3    port: Number(process.env.PORT ?? 3000),
4    psp: {
5      baseUrl: process.env.PSP_BASE_URL ?? 'https://api.psp.example',
6      secret: process.env.PSP_SECRET ?? '',
7      timeoutMs: Number(process.env.PSP_TIMEOUT_MS ?? 8000),
8 +    retryAttempts: Number(process.env.PSP_RETRY_ATTEMPTS ?? 3),
9 +    retryBackoffMs: Number(process.env.PSP_RETRY_BACKOFF_MS ?? 250),
10    },
11    logLevel: process.env.LOG_LEVEL ?? 'info',
12  }


## File: 'src/payments/client.ts'

@@ -1,41 +1,69 @@ 
__new hunk__
1  import { config } from '../config'
2 +import { logger } from '../logger'
3 +import { PspHttpError, PspTimeoutError } from './errors'
4 +import { withRetry } from './retry'
5  import { Charge, ChargeInput, Customer, Refund } from './types'
6  
7 +const RETRY = { attempts: config.psp.retryAttempts, backoffMs: config.psp.retryBackoffMs }
8 +
9  async function request<T>(
10    method: string,
11    path: string,
12    body?: unknown,
13    headers: Record<string, string> = {},
14  ): Promise<T> {
15 +  const started = Date.now()
16 +  let response: Response
17 +  try {
18 +    response = await fetch(`${config.psp.baseUrl}${path}`, {
19 +      method,
20 +      headers: {
21 +        Authorization: `Bearer ${config.psp.secret}`,
22 +        'Content-Type': 'application/json',
23 +        ...headers,
24 +      },
25 +      body: body === undefined ? undefined : JSON.stringify(body),
26 +      signal: AbortSignal.timeout(config.psp.timeoutMs),
27 +    })
28 +  } catch (error) {
29 +    if (error instanceof DOMException && error.name === 'TimeoutError') {
30 +      throw new PspTimeoutError(method, path, config.psp.timeoutMs)
31 +    }
32 +    throw error
33 +  }
34 +  logger.debug({ method, path, status: response.status, ms: Date.now() - started }, 'psp request')
35    if (!response.ok) {
36 +    throw new PspHttpError(method, path, response.status)
37    }
38    return (await response.json()) as T
39  }
40  
41  export function getCustomer(id: string): Promise<Customer> {
42 +  return withRetry(() => request<Customer>('GET', `/customers/${id}`), RETRY)
43  }
44  
45  export function createCharge(input: ChargeInput): Promise<Charge> {
46 +  return withRetry(
47 +    () =>
48 +      request<Charge>('POST', '/charges', {
49 +        amount: input.amountCents,
50 +        currency: input.currency,
51 +        customer: input.customerId,
52 +        description: input.description,
53 +      }),
54 +    RETRY,
55 +  )
56  }
57  
58  export function refund(chargeId: string, amountCents: number, refundId: string): Promise<Refund> {
59 +  return withRetry(
60 +    () =>
61 +      request<Refund>(
62 +        'POST',
63 +        `/charges/${chargeId}/refunds`,
64 +        { amount: amountCents },
65 +        { 'Idempotency-Key': refundId },
66 +      ),
67 +    RETRY,
68 +  )
69  }
__old hunk__
 import { config } from '../config'
 import { Charge, ChargeInput, Customer, Refund } from './types'
 
 async function request<T>(
   method: string,
   path: string,
   body?: unknown,
   headers: Record<string, string> = {},
 ): Promise<T> {
-  const response = await fetch(`${config.psp.baseUrl}${path}`, {
-    method,
-    headers: {
-      Authorization: `Bearer ${config.psp.secret}`,
-      'Content-Type': 'application/json',
-      ...headers,
-    },
-    body: body === undefined ? undefined : JSON.stringify(body),
-    signal: AbortSignal.timeout(config.psp.timeoutMs),
-  })
   if (!response.ok) {
-    throw new Error(`psp ${method} ${path} failed with ${response.status}`)
   }
   return (await response.json()) as T
 }
 
 export function getCustomer(id: string): Promise<Customer> {
-  return request('GET', `/customers/${id}`)
 }
 
 export function createCharge(input: ChargeInput): Promise<Charge> {
-  return request('POST', '/charges', {
-    amount: input.amountCents,
-    currency: input.currency,
-    customer: input.customerId,
-    description: input.description,
-  })
 }
 
 export function refund(chargeId: string, amountCents: number, refundId: string): Promise<Refund> {
-  return request('POST', `/charges/${chargeId}/refunds`, { amount: amountCents }, { 'Idempotency-Key': refundId })
 }


## File: 'src/payments/errors.ts'

@@ -0,0 +1,16 @@
__new hunk__
1 +export class PspHttpError extends Error {
2 +  readonly status: number
3 +
4 +  constructor(method: string, path: string, status: number) {
5 +    super(`psp ${method} ${path} failed with ${status}`)
6 +    this.name = 'PspHttpError'
7 +    this.status = status
8 +  }
9 +}
10 +
11 +export class PspTimeoutError extends Error {
12 +  constructor(method: string, path: string, timeoutMs: number) {
13 +    super(`psp ${method} ${path} timed out after ${timeoutMs}ms`)
14 +    this.name = 'PspTimeoutError'
15 +  }
16 +}


## File: 'src/payments/retry.ts'

@@ -0,0 +1,33 @@
__new hunk__
1 +import { logger } from '../logger'
2 +import { PspHttpError, PspTimeoutError } from './errors'
3 +
4 +export interface RetryOptions {
5 +  attempts: number
6 +  backoffMs: number
7 +}
8 +
9 +const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
10 +
11 +export function isTransient(error: unknown): boolean {
12 +  if (error instanceof PspTimeoutError) {
13 +    return true
14 +  }
15 +  return error instanceof PspHttpError && error.status >= 500
16 +}
17 +
18 +export async function withRetry<T>(fn: () => Promise<T>, options: RetryOptions): Promise<T> {
19 +  let attempt = 1
20 +  for (;;) {
21 +    try {
22 +      return await fn()
23 +    } catch (error) {
24 +      if (attempt >= options.attempts || !isTransient(error)) {
25 +        throw error
26 +      }
27 +      const delay = options.backoffMs * 2 ** (attempt - 1)
28 +      logger.warn({ attempt, delay, err: error }, 'retrying psp call')
29 +      await sleep(delay)
30 +      attempt += 1
31 +    }
32 +  }
33 +}


## File: 'test/payments/client.test.ts'

@@ -0,0 +1,38 @@
__new hunk__
1 +import { createCharge, getCustomer, refund } from '../../src/payments/client'
2 +
3 +jest.mock('../../src/config', () => ({
4 +  config: { psp: { baseUrl: 'https://psp.test', secret: 'sk_test', timeoutMs: 100, retryAttempts: 3, retryBackoffMs: 1 } },
5 +}))
6 +jest.mock('../../src/logger', () => ({ logger: { warn: jest.fn(), debug: jest.fn() } }))
7 +
8 +const fetchMock = jest.fn()
9 +beforeEach(() => {
10 +  fetchMock.mockReset()
11 +  ;(global as any).fetch = fetchMock
12 +})
13 +
14 +function reply(status: number, body: unknown = {}) {
15 +  return Promise.resolve({ ok: status < 400, status, json: async () => body })
16 +}
17 +
18 +describe('psp client', () => {
19 +  it('retries a 503 when reading a customer', async () => {
20 +    fetchMock.mockReturnValueOnce(reply(503)).mockReturnValueOnce(reply(200, { id: 'cus_1' }))
21 +    await expect(getCustomer('cus_1')).resolves.toEqual({ id: 'cus_1' })
22 +    expect(fetchMock).toHaveBeenCalledTimes(2)
23 +  })
24 +
25 +  it('posts the charge amount in cents', async () => {
26 +    fetchMock.mockReturnValueOnce(reply(200, { id: 'ch_1' }))
27 +    await createCharge({ amountCents: 1220, currency: 'EUR', customerId: 'cus_1', description: 'Order 7' })
28 +    const [url, init] = fetchMock.mock.calls[0]
29 +    expect(url).toBe('https://psp.test/charges')
30 +    expect(JSON.parse(init.body)).toMatchObject({ amount: 1220, currency: 'EUR' })
31 +  })
32 +
33 +  it('sends the refund id as idempotency key', async () => {
34 +    fetchMock.mockReturnValueOnce(reply(200, { id: 're_1' }))
35 +    await refund('ch_1', 500, 'refund-abc')
36 +    expect(fetchMock.mock.calls[0][1].headers['Idempotency-Key']).toBe('refund-abc')
37 +  })
38 +})


## File: 'test/payments/retry.test.ts'

@@ -0,0 +1,49 @@
__new hunk__
1 +import { PspHttpError, PspTimeoutError } from '../../src/payments/errors'
2 +import { isTransient, withRetry } from '../../src/payments/retry'
3 +
4 +jest.mock('../../src/logger', () => ({ logger: { warn: jest.fn() } }))
5 +
6 +const options = { attempts: 3, backoffMs: 1 }
7 +
8 +describe('isTransient', () => {
9 +  it('treats timeouts and 5xx as transient', () => {
10 +    expect(isTransient(new PspTimeoutError('GET', '/x', 100))).toBe(true)
11 +    expect(isTransient(new PspHttpError('GET', '/x', 502))).toBe(true)
12 +  })
13 +
14 +  it('does not retry client errors or unknown errors', () => {
15 +    expect(isTransient(new PspHttpError('GET', '/x', 404))).toBe(false)
16 +    expect(isTransient(new PspHttpError('GET', '/x', 429))).toBe(false)
17 +    expect(isTransient(new Error('boom'))).toBe(false)
18 +  })
19 +})
20 +
21 +describe('withRetry', () => {
22 +  it('returns the first success without retrying', async () => {
23 +    const fn = jest.fn().mockResolvedValue('ok')
24 +    await expect(withRetry(fn, options)).resolves.toBe('ok')
25 +    expect(fn).toHaveBeenCalledTimes(1)
26 +  })
27 +
28 +  it('retries transient failures until it succeeds', async () => {
29 +    const fn = jest
30 +      .fn()
31 +      .mockRejectedValueOnce(new PspTimeoutError('GET', '/x', 100))
32 +      .mockRejectedValueOnce(new PspHttpError('GET', '/x', 503))
33 +      .mockResolvedValue('ok')
34 +    await expect(withRetry(fn, options)).resolves.toBe('ok')
35 +    expect(fn).toHaveBeenCalledTimes(3)
36 +  })
37 +
38 +  it('stops at once on a client error', async () => {
39 +    const fn = jest.fn().mockRejectedValue(new PspHttpError('GET', '/x', 404))
40 +    await expect(withRetry(fn, options)).rejects.toThrow('404')
41 +    expect(fn).toHaveBeenCalledTimes(1)
42 +  })
43 +
44 +  it('gives up after the configured attempts', async () => {
45 +    const fn = jest.fn().mockRejectedValue(new PspHttpError('GET', '/x', 500))
46 +    await expect(withRetry(fn, options)).rejects.toThrow('500')
47 +    expect(fn).toHaveBeenCalledTimes(3)
48 +  })
49 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: src/payments/client.ts
lines: 45-56
header: Duplicate charge risk
content:
`createCharge` is wrapped in `withRetry` but does not send an `Idempotency-Key` header. If the initial POST to `/charges` times out (the server processed the charge but the client never received the response) or returns a 5xx after the charge was created, the retry will issue a second POST and create a duplicate charge. The `refund` call is protected by its idempotency key, but `createCharge` has no such guard. Either exclude `createCharge` from retry (only retry idempotent GETs and the already-idempotent refund), or add an idempotency key to the charge creation request.

--- R02 ---
file: src/payments/client.ts
lines: 38
header: Missed Timeout
content:
The `AbortSignal.timeout` signal also covers reading the body, but `response.json()` is outside the `try` that converts `TimeoutError`. If headers arrive in time and the body stalls past the timeout, a raw `DOMException` is thrown instead of `PspTimeoutError`, so `isTransient` returns false and the call is not retried.

--- R03 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charge
content:
`createCharge` is now retried on timeouts and 5xx responses, but the `POST /charges` request sends no `Idempotency-Key`. If the PSP creates the charge and the response is then slow or lost, or a 5xx is returned after processing, the retry can charge the customer again (up to the configured number of attempts). The fix below removes the retry; alternatively, send a stable key generated once outside `withRetry` and reused on every attempt.

--- R04 ---
file: src/payments/retry.ts
lines: 11-16
header: Missing Retry Case
content:
`isTransient` only recognises `PspTimeoutError` and 5xx `PspHttpError`. Connection-level failures (DNS resolution, connection refused/reset, TLS handshake) make `fetch` reject with a plain `TypeError`, so those requests are surfaced immediately instead of being retried, even though they are the most common transient PSP failures. This also means the retry path is only exercised for timeouts and 5xx in practice.

--- R05 ---
file: src/config.ts
lines: 8-9
header: Unvalidated Retry Config
content:
`Number()` on an env var yields `NaN` for any non-numeric value and `0` for an empty value (`PSP_RETRY_ATTEMPTS=` is not caught by `??`, which only covers null/undefined). In `withRetry`, `attempt >= options.attempts` is always false when `attempts` is `NaN`, so a transient failure causes an infinite retry loop; `NaN` backoff makes `setTimeout` fire immediately, turning it into a hot loop hammering the PSP. A negative value silently disables retries entirely. Clamp/validate the parsed values.

--- R06 ---
file: src/payments/retry.ts
lines: 24
header: Unbounded Retry
content:
`options.attempts` comes from `Number(process.env.PSP_RETRY_ATTEMPTS ?? 3)`, so a non-numeric value yields `NaN`. `attempt >= NaN` is always false, so a persistent timeout or 5xx is retried forever and the request never settles. Invert the comparison so that an invalid limit stops retrying.

--- R07 ---
file: src/payments/client.ts
lines: 38
header: Missed Timeout
content:
The `AbortSignal.timeout` signal also covers reading the body, but `response.json()` is outside the new `try`. If the headers arrive in time and the body stalls, a raw `DOMException` escapes instead of `PspTimeoutError`, so `isTransient` returns false and even a safe call like `getCustomer` is not retried.

--- R08 ---
file: src/config.ts
lines: 8
header: Unbounded Retries
content:
If `PSP_RETRY_ATTEMPTS` is set to a non-numeric value (e.g. `three`), `Number` yields `NaN`. The stop condition `attempt >= options.attempts` in `withRetry` is then never true, so a persistent 5xx or timeout is retried forever and the caller's promise does not settle while the failures continue.

--- R09 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charge
content:
`createCharge` now retries a POST to `/charges` without an `Idempotency-Key`. If the PSP creates the charge but the response times out or comes back as a 5xx, the retry can create another one, charging the customer up to `retryAttempts` times. Either do not retry this call, as below, or send a key that stays the same across all attempts, as `refund` does.

--- R10 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charges
content:
`createCharge` is a non-idempotent POST but is now wrapped in `withRetry`, which retries on timeouts and any 5xx. A PSP that accepts the charge and then returns a 500, or that accepts the charge but whose response is lost (timeout), will be called again and the customer is charged twice. Unlike `refund`, no `Idempotency-Key` is sent, so the PSP has no way to deduplicate. Note also that with the default 3 attempts and 8000ms timeout the call can block ~24s, so an upstream gateway may already have returned 504 to the caller while the retry is still in flight. Either drop the retry for charge creation or pass an idempotency key (as done for refunds) so retries are safe.

=== END OF REMARKS ===
