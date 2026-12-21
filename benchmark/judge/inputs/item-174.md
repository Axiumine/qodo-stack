# Judge input item-174

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-174.json. Use only this file and the rubric.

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


## File: 'src/billing/billing.test.ts'

@@ -0,0 +1,100 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, jest } from '@jest/globals'
2 +import { chargeInvoice } from './charge'
3 +import type { Invoice } from './charge'
4 +import { addCents, assertCents, formatCents } from './money'
5 +import { daysInPeriod, periodFor, previousPeriod, prorateCents } from './period'
6 +import { psp, PspError } from './psp'
7 +
8 +jest.mock('../config', () => ({ config: { pspUrl: 'https://psp.example.test', pspKey: 'test-key' } }))
9 +jest.mock('./psp', () => {
10 +  const actual = jest.requireActual('./psp')
11 +  return { ...actual, psp: { get: jest.fn(), post: jest.fn() } }
12 +})
13 +
14 +const post = jest.mocked(psp.post)
15 +const noPause = async () => undefined
16 +const invoice: Invoice = { id: 'inv_1', customerId: 'cus_1', currency: 'EUR', totalCents: 1999, chargeNumber: 1 }
17 +const succeeded = { id: 'ch_1', amount: 1999, status: 'succeeded' }
18 +
19 +describe('periods', () => {
20 +  it('covers one calendar month in UTC', () => {
21 +    const period = periodFor(new Date('2026-03-15T10:30:00Z'))
22 +    expect(period.start.toISOString()).toBe('2026-03-01T00:00:00.000Z')
23 +    expect(period.end.toISOString()).toBe('2026-04-01T00:00:00.000Z')
24 +  })
25 +
26 +  it('rolls December over into January', () => {
27 +    const period = periodFor(new Date('2026-12-31T23:59:59Z'))
28 +    expect(period.end.toISOString()).toBe('2027-01-01T00:00:00.000Z')
29 +  })
30 +
31 +  it('counts whole days, including February of a leap year', () => {
32 +    expect(daysInPeriod(periodFor(new Date('2028-02-10T00:00:00Z')))).toBe(29)
33 +    expect(daysInPeriod(periodFor(new Date('2026-10-20T00:00:00Z')))).toBe(31)
34 +  })
35 +
36 +  it('finds the previous period', () => {
37 +    const period = previousPeriod(periodFor(new Date('2026-01-05T00:00:00Z')))
38 +    expect(period.start.toISOString()).toBe('2025-12-01T00:00:00.000Z')
39 +  })
40 +
41 +  it('prorates by whole UTC days', () => {
42 +    const period = periodFor(new Date('2026-04-01T00:00:00Z'))
43 +    expect(prorateCents(3000, new Date('2026-04-01T08:00:00Z'), period)).toBe(3000)
44 +    expect(prorateCents(3000, new Date('2026-04-16T23:59:00Z'), period)).toBe(1500)
45 +    expect(() => prorateCents(3000, new Date('2026-05-01T00:00:00Z'), period)).toThrow(RangeError)
46 +  })
47 +})
48 +
49 +describe('money', () => {
50 +  it('formats integer cents for display', () => {
51 +    expect(formatCents(0)).toBe('0.00 EUR')
52 +    expect(formatCents(5)).toBe('0.05 EUR')
53 +    expect(formatCents(1999, 'USD')).toBe('19.99 USD')
54 +    expect(formatCents(-250)).toBe('-2.50 EUR')
55 +    expect(formatCents(10_000_000)).toBe('100000.00 EUR')
56 +  })
57 +
58 +  it('rejects amounts that are not integer cents', () => {
59 +    expect(() => assertCents(19.99)).toThrow(RangeError)
60 +    expect(() => assertCents(Number.NaN)).toThrow(RangeError)
61 +    expect(() => assertCents(2_000_000_000_000)).toThrow(RangeError)
62 +  })
63 +
64 +  it('adds integer cents', () => {
65 +    expect(addCents(1999, 1)).toBe(2000)
66 +  })
67 +})
68 +
69 +describe('chargeInvoice', () => {
70 +  beforeEach(() => post.mockReset())
71 +
72 +  it('sends the idempotency key with the charge', async () => {
73 +    post.mockResolvedValueOnce(succeeded)
74 +    await expect(chargeInvoice(invoice, noPause)).resolves.toMatchObject({ id: 'ch_1' })
75 +    expect(post).toHaveBeenCalledWith(
76 +      '/charges',
77 +      { amount: 1999, currency: 'EUR', customer: 'cus_1' },
78 +      { headers: { 'Idempotency-Key': 'invoice-inv_1-charge-1' } },
79 +    )
80 +  })
81 +
82 +  it('retries a timeout with the same key', async () => {
83 +    post.mockRejectedValueOnce(new PspError(0, 'timed out', true)).mockResolvedValueOnce(succeeded)
84 +    await chargeInvoice(invoice, noPause)
85 +    expect(post).toHaveBeenCalledTimes(2)
86 +    expect(post.mock.calls[1][2]).toEqual(post.mock.calls[0][2])
87 +  })
88 +
89 +  it('does not retry a client error', async () => {
90 +    post.mockRejectedValueOnce(new PspError(402, 'card declined'))
91 +    await expect(chargeInvoice(invoice, noPause)).rejects.toThrow('card declined')
92 +    expect(post).toHaveBeenCalledTimes(1)
93 +  })
94 +
95 +  it('gives up after three attempts', async () => {
96 +    post.mockRejectedValue(new PspError(503, 'unavailable'))
97 +    await expect(chargeInvoice(invoice, noPause)).rejects.toThrow('unavailable')
98 +    expect(post).toHaveBeenCalledTimes(3)
99 +  })
100 +})


## File: 'src/billing/charge.ts'

@@ -0,0 +1,41 @@
__new hunk__
1 +import { assertCents } from './money'
2 +import { psp, PspError } from './psp'
3 +
4 +export interface Invoice {
5 +  id: string
6 +  customerId: string
7 +  currency: string
8 +  totalCents: number
9 +  chargeNumber: number
10 +}
11 +
12 +export interface Charge {
13 +  id: string
14 +  amount: number
15 +  status: 'succeeded' | 'pending' | 'failed'
16 +}
17 +
18 +const MAX_ATTEMPTS = 3
19 +const BACKOFF_MS = [250, 1000]
20 +
21 +const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
22 +
23 +function isRetryable(error: unknown): boolean {
24 +  return error instanceof PspError && (error.timedOut || error.status >= 500)
25 +}
26 +
27 +export async function chargeInvoice(invoice: Invoice, pause: (ms: number) => Promise<void> = sleep): Promise<Charge> {
28 +  assertCents(invoice.totalCents)
29 +  const idempotencyKey = `invoice-${invoice.id}-charge-${invoice.chargeNumber}`
30 +  const body = { amount: invoice.totalCents, currency: invoice.currency, customer: invoice.customerId }
31 +  for (let attempt = 1; ; attempt += 1) {
32 +    try {
33 +      return await psp.post<Charge>('/charges', body, { headers: { 'Idempotency-Key': idempotencyKey } })
34 +    } catch (error) {
35 +      if (attempt >= MAX_ATTEMPTS || !isRetryable(error)) {
36 +        throw error
37 +      }
38 +      await pause(BACKOFF_MS[attempt - 1])
39 +    }
40 +  }
41 +}


## File: 'src/billing/money.ts'

@@ -1,7 +1,23 @@ 
__new hunk__
1 +export const MAX_CENTS = 1_000_000_000_000
2 +
3 +export function assertCents(value: number): void {
4 +  if (!Number.isInteger(value) || Math.abs(value) > MAX_CENTS) {
5 +    throw new RangeError(`not a valid amount in cents: ${value}`)
6 +  }
7 +}
8 +
9  export function addCents(a: number, b: number): number {
10 +  assertCents(a)
11 +  assertCents(b)
12    return a + b
13  }
14  
15 +export function formatCents(cents: number, currency = 'EUR'): string {
16 +  assertCents(cents)
17 +  const sign = cents < 0 ? '-' : ''
18 +  return `${sign}${(Math.abs(cents) / 100).toFixed(2)} ${currency}`
19 +}
20 +
21  export function sumCents(values: number[]): number {
22    return values.reduce(addCents, 0)
23  }


## File: 'src/billing/period.ts'

@@ -0,0 +1,35 @@
__new hunk__
1 +import { assertCents } from './money'
2 +
3 +const MS_PER_DAY = 24 * 60 * 60 * 1000
4 +
5 +export interface BillingPeriod {
6 +  start: Date
7 +  end: Date
8 +}
9 +
10 +export function periodFor(instant: Date): BillingPeriod {
11 +  const year = instant.getUTCFullYear()
12 +  const month = instant.getUTCMonth()
13 +  return {
14 +    start: new Date(Date.UTC(year, month, 1)),
15 +    end: new Date(Date.UTC(year, month + 1, 1)),
16 +  }
17 +}
18 +
19 +export function previousPeriod(period: BillingPeriod): BillingPeriod {
20 +  return periodFor(new Date(period.start.getTime() - 1))
21 +}
22 +
23 +export function daysInPeriod(period: BillingPeriod): number {
24 +  return (period.end.getTime() - period.start.getTime()) / MS_PER_DAY
25 +}
26 +
27 +export function prorateCents(monthlyCents: number, from: Date, period: BillingPeriod): number {
28 +  assertCents(monthlyCents)
29 +  const startOfDay = Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate())
30 +  if (startOfDay < period.start.getTime() || startOfDay >= period.end.getTime()) {
31 +    throw new RangeError('date is outside the billing period')
32 +  }
33 +  const remainingDays = (period.end.getTime() - startOfDay) / MS_PER_DAY
34 +  return Math.round((monthlyCents * remainingDays) / daysInPeriod(period))
35 +}


## File: 'src/billing/psp.ts'

@@ -1,27 +1,47 @@ 
__new hunk__
1  import { config } from '../config'
2  
3  export class PspError extends Error {
4    status: number
5 +  timedOut: boolean
6  
7 +  constructor(status: number, message: string, timedOut = false) {
8      super(message)
9      this.status = status
10 +    this.timedOut = timedOut
11    }
12  }
13  
14 +interface RequestOptions {
15 +  headers?: Record<string, string>
16 +}
17 +
18 +const TIMEOUT_MS = 10_000
19 +
20 +async function request<T>(method: string, path: string, body?: unknown, options: RequestOptions = {}): Promise<T> {
21 +  try {
22 +    const response = await fetch(`${config.pspUrl}${path}`, {
23 +      method,
24 +      headers: {
25 +        ...options.headers,
26 +        Authorization: `Bearer ${config.pspKey}`,
27 +        'Content-Type': 'application/json',
28 +      },
29 +      body: body === undefined ? undefined : JSON.stringify(body),
30 +      signal: AbortSignal.timeout(TIMEOUT_MS),
31 +    })
32 +    if (!response.ok) {
33 +      throw new PspError(response.status, `psp ${method} ${path} failed with ${response.status}`)
34 +    }
35 +    return (await response.json()) as T
36 +  } catch (error) {
37 +    if (error instanceof Error && error.name === 'TimeoutError') {
38 +      throw new PspError(0, `psp ${method} ${path} timed out`, true)
39 +    }
40 +    throw error
41    }
42  }
43  
44  export const psp = {
45    get: <T>(path: string) => request<T>('GET', path),
46 +  post: <T>(path: string, body: unknown, options?: RequestOptions) => request<T>('POST', path, body, options),
47  }
__old hunk__
 import { config } from '../config'
 
 export class PspError extends Error {
   status: number
 
-  constructor(status: number, message: string) {
     super(message)
     this.status = status
   }
 }
 
-async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
-  const response = await fetch(`${config.pspUrl}${path}`, {
-    method,
-    headers: { Authorization: `Bearer ${config.pspKey}`, 'Content-Type': 'application/json' },
-    body: body === undefined ? undefined : JSON.stringify(body),
-  })
-  if (!response.ok) {
-    throw new PspError(response.status, `psp ${method} ${path} failed with ${response.status}`)
   }
-  return (await response.json()) as T
 }
 
 export const psp = {
   get: <T>(path: string) => request<T>('GET', path),
-  post: <T>(path: string, body: unknown) => request<T>('POST', path, body),
 }


## File: 'docs/billing.md'

@@ -0,0 +1,19 @@
__new hunk__
1 +# Billing
2 +
3 +## Periods
4 +
5 +A billing period is a calendar month in UTC for every account, whatever the time zone of the customer. `periodFor`
6 +returns `[start, end)` with both bounds at 00:00 UTC, so every period is a whole number of 24-hour days.
7 +
8 +## Amounts
9 +
10 +Amounts are integer cents everywhere (`totalCents`, `monthlyCents`) and are limited to `MAX_CENTS`. They are turned
11 +into a decimal string only for display, with `formatCents`.
12 +
13 +## Charging
14 +
15 +`chargeInvoice` sends `POST /charges` with the header `Idempotency-Key: invoice-<id>-charge-<chargeNumber>`. The caller
16 +raises `chargeNumber` for every new payment attempt of an invoice, for example after a declined card. The PSP stores
17 +the response to the first request with a given key for 24 hours and replays it for later requests with the same key.
18 +Timeouts and 5xx answers are tried again with the same key, up to 3 attempts in total with pauses of 250 ms and 1 s;
19 +every other error is thrown to the caller.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/billing/money.ts
lines: 9-13
header: Missing result validation
content:
`addCents` validates both inputs with `assertCents` but does not validate the sum. Two valid inputs can produce a result that exceeds `MAX_CENTS` (e.g. `addCents(999_999_999_999, 2)` returns `1_000_000_000_001`). Because `sumCents` uses `addCents` as its reducer, summing several valid values can silently yield an out-of-range total that is only caught later if the caller happens to pass it through another `assertCents`-guarded function.

--- R02 ---
file: src/billing/charge.ts
lines: 23-25
header: Retry Gap
content:
`isRetryable` only recognises `PspError`, but `psp.request` lets every non-timeout failure pass through untouched. When `fetch` fails at the connection level (DNS blip, ECONNRESET, ECONNREFUSED) it rejects with a plain `TypeError`, so `isRetryable` returns false and `chargeInvoice` gives up on the first attempt. This is exactly the transient class of failure the retry loop exists for, and retrying is safe here because the request carries an `Idempotency-Key`. It also means callers that only catch `PspError` will see an unexpected `TypeError` for these charges.

--- R03 ---
file: src/billing/charge.ts
lines: 28
header: Missing Validation
content:
`assertCents` accepts zero and negative values (it only rejects non-integers and values above `MAX_CENTS`), so an invoice with `totalCents: 0` or a negative total is posted to the PSP as `amount: 0` / a negative amount. That produces a rejected or meaningless charge instead of failing fast locally. A charge should require a strictly positive amount.

--- R04 ---
file: src/billing/money.ts
lines: 9-13
header: Missing Result Validation
content:
`addCents` validates that each input is within `MAX_CENTS` but does not validate the sum. Two individually valid amounts can produce a result that exceeds `MAX_CENTS` (e.g. `addCents(600_000_000_000, 600_000_000_000)` returns `1_200_000_000_000`). Because `sumCents` builds on `addCents` via `reduce`, a list of valid amounts whose total exceeds the limit would silently produce an invalid amount that downstream code (e.g. `chargeInvoice`) would then send to the PSP without a guard.

--- R05 ---
file: src/billing/charge.ts
lines: 24
header: Ineffective Retry
content:
Per `docs/billing.md`, the PSP stores the response to the first request for a given idempotency key for 24 hours and replays it for later requests with that key. If the first attempt gets a 5xx answer, the retries reuse the same key, so the PSP can replay the stored 5xx. All three attempts then fail with the same error, and the backoff only adds delay. Timeouts are different, since no response was stored yet. A 5xx retry only works if the PSP does not store 5xx responses. Either confirm that behavior or stop retrying 5xx with the same key.

=== END OF REMARKS ===
