# Judge input item-129

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-129.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: src/payments/client.ts
lines: 34-38
header: Possible Bug
content:
The `request` function does not handle the case where `response.json()` might throw an error (e.g., if the response body is not valid JSON). This could lead to unhandled promise rejections.

--- R02 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charges
content:
`createCharge` is a non-idempotent POST but is now wrapped in `withRetry`, which retries on timeouts and 5xx responses. A timeout or 500 after the PSP has already accepted the charge (the response is lost, the charge is created) causes the whole request to be re-sent, producing a duplicate charge for the customer. `refund` is protected by an `Idempotency-Key` header, but `createCharge` sends none. Either pass a stable idempotency key for charge creation (e.g. one generated by the caller and reused across retries) or exclude `createCharge` from automatic retries.

--- R03 ---
file: src/payments/client.ts
lines: 45-56
header: Duplicate Charge Risk
content:
`createCharge` is now wrapped in `withRetry`, but unlike `refund` it does not send an `Idempotency-Key` header. If the initial `POST /charges` request times out (the server processed it but the response was lost over the network), `withRetry` treats the `PspTimeoutError` as transient and retries, issuing a second `POST /charges` with no idempotency key. This results in a duplicate charge being created for the same order. The idempotency key must be generated once before the retry loop and reused on every attempt so the PSP can deduplicate.

--- R04 ---
file: src/payments/client.ts
lines: 16-36
header: Missing Response Variable Initialization
content:
The `response` variable is declared with `let` but only assigned inside the try block. If fetch throws synchronously (before the promise resolves), the variable remains undefined, and the subsequent code at line 35 will fail with a reference error or use an undefined response.

--- R05 ---
file: src/payments/client.ts
lines: 45-56
header: Unsafe retry of non-idempotent charge
content:
createCharge is wrapped in withRetry, but POST /charges has no idempotency key (unlike refund). If the request times out or the server returns a 5xx after actually creating the charge, the retry will submit a second charge for the same customer. Retrying GETs and idempotency-keyed refunds is fine; retrying charge creation is not.

--- R06 ---
file: src/payments/retry.ts
lines: 11-16
header: Retry Coverage Gap
content:
`isTransient` only recognises `PspTimeoutError` and 5xx `PspHttpError`. The most common transient PSP failure — a connection-level error (ECONNRESET, DNS failure, socket hang up) — makes `fetch` reject with a `TypeError`, which is rethrown immediately without any retry. Note that widening this to all `TypeError`s is broad; narrow it if other type errors can escape the request callback.

--- R07 ---
file: src/config.ts
lines: 8-9
header: Unvalidated Retry Config
content:
`PSP_RETRY_ATTEMPTS` and `PSP_RETRY_BACKOFF_MS` are parsed with `Number()` and never validated. If the variable is set to a non-numeric value (e.g. `PSP_RETRY_ATTEMPTS=three`), the result is `NaN`, and in `withRetry` the guard `attempt >= options.attempts` is always false for `NaN`, so transient failures are retried forever; a `NaN` backoff also makes `setTimeout` fire immediately, turning it into a hot loop against the PSP. An empty-string value yields `0`, which silently disables retries entirely. Clamp/validate the parsed values.

--- R08 ---
file: src/payments/client.ts
lines: 45-56
header: Duplicate charge risk
content:
`createCharge` is a POST that creates a charge, but unlike `refund` it sends no `Idempotency-Key` header. It is wrapped in `withRetry`, so if the first attempt times out (the server created the charge but the response was lost) or returns a 5xx, the retry will issue a second POST and create a duplicate charge. In a payment system this is a correctness bug, not just a resilience concern. The `refund` function already demonstrates the pattern: it passes an `Idempotency-Key` header, making its retry safe. `createCharge` needs the same treatment—either accept an idempotency key in `ChargeInput` and send it as a header, or exclude it from retry on timeout.

--- R09 ---
file: src/payments/retry.ts
lines: 18-32
header: Possible Bug
content:
The `withRetry` function does not handle the case where the `fn` parameter is not a function. This could lead to a runtime error if called incorrectly.

--- R10 ---
file: src/config.ts
lines: 8-9
header: NaN retry config causes infinite loop
content:
Number(process.env.PSP_RETRY_ATTEMPTS ?? 3) yields NaN if the env var is set to a non-numeric value. In withRetry, `attempt >= options.attempts` is always false for NaN, so a persistent transient failure (e.g. repeated 500s) retries forever with exponentially growing backoff instead of giving up. Validate/clamp the parsed values.

--- R11 ---
file: src/payments/client.ts
lines: 35-36
header: HTTP Error Handling Outside Try-Catch
content:
The HTTP error check (`!response.ok`) is placed outside the try-catch block, so HTTP errors won't be caught by the retry logic. Only timeout errors will trigger retries, but 5xx HTTP errors will not be retried because the PspHttpError is thrown outside the try block where withRetry expects to catch errors.

--- R12 ---
file: src/payments/client.ts
lines: 46-55
header: Duplicate Charges
content:
`createCharge` now wraps the `POST /charges` call in `withRetry`, which retries on timeouts and 5xx responses. A charge request that times out client-side (or returns a 5xx after the PSP already accepted it) may still have been processed, and the retry has no `Idempotency-Key`, so the PSP can create a second charge for the same order. `refund` already sends an idempotency key; the charge path does not. Either stop retrying the charge POST or pass a stable idempotency key for it.

--- R13 ---
file: src/config.ts
lines: 8-9
header: Unvalidated Retry Config
content:
`Number()` on an env var yields `NaN` for any non-numeric value (e.g. `PSP_RETRY_ATTEMPTS=three`) and `0` for an empty string (`PSP_RETRY_ATTEMPTS=`). With `attempts = NaN`, the guard `attempt >= options.attempts` in `withRetry` is never true, so a transient failure loops forever; with `backoffMs = NaN`, `setTimeout` fires immediately, turning that into a tight loop hammering the PSP. Negative values behave the same way. Validate and clamp both values (falling back to the defaults) instead of coercing blindly.

--- R14 ---
file: src/payments/client.ts
lines: 29-31
header: Timeout Detection
content:
The timeout branch requires `error instanceof DOMException`. Depending on the runtime/HTTP stack the abort can surface as a plain `Error`-like object with `name === 'TimeoutError'` (or as an `AbortError`), in which case the check fails, the raw error is rethrown, and `isTransient` classifies it as non-transient — silently disabling retries for exactly the timeout case this PR adds. Matching on the error `name` is more portable.

=== END OF REMARKS ===
