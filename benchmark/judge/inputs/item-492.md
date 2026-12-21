# Judge input item-492

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-492.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/config.ts
lines: 8-9
header: Unvalidated Retry Config
content:
`Number()` on an environment variable yields `NaN` for any non-numeric value (e.g. `PSP_RETRY_ATTEMPTS=three`), and `??` does not protect against an empty string either. With `retryAttempts` as `NaN`, the guard `attempt >= options.attempts` in `withRetry` is always false, so the client retries forever against the PSP; with `retryBackoffMs` as `NaN` the computed delay is `NaN`, `setTimeout` fires immediately, and the loop becomes a tight hammering loop. Parse and clamp both values so a bad deployment value degrades to the default instead of an unbounded retry loop.

--- R02 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charges
content:
`createCharge` is now wrapped in `withRetry`, which retries on `PspTimeoutError` and on any 5xx. A timeout or a 502/503 is ambiguous: the PSP may already have accepted and recorded the charge. Because the POST to `/charges` carries no `Idempotency-Key` (unlike `refund`, which sends one), every retry can create a second, separate charge for the same order. With the default of 3 attempts this can produce up to 3 real charges whenever the PSP is slow or degraded. Add an idempotency key generated once per logical charge (e.g. `randomUUID()` outside the retry closure, or a caller-supplied order reference) and send it as the `Idempotency-Key` header, or exclude non-idempotent charge creation from automatic retries.

--- R03 ---
file: src/payments/client.ts
lines: 29-31
header: Timeout Detection
content:
The timeout branch relies on `error instanceof DOMException`. Depending on the runtime/fetch implementation (undici vs. other fetch polyfills, cross-realm/worker contexts, or a jsdom test environment) the abort rejection may not be an instance of the global `DOMException`, in which case the check silently fails, a raw abort error is rethrown, and `isTransient` classifies it as non-transient so timeouts are never retried. Matching on the error name is runtime-agnostic and keeps the timeout path working.

=== END OF REMARKS ===
