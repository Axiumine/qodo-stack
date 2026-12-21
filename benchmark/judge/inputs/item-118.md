# Judge input item-118

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-118.json. Use only this file and the rubric.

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


## File: 'src/billing/invoice.ts'

@@ -1,18 +1,44 @@ 
__new hunk__
1  import { Order } from '../orders/repository'
2 +import { formatCents, sumCents, toCents, vatCents } from './money'
3 +
4 +export const VAT_RATE_BP = 2200
5  
6  export interface InvoiceLine {
7    sku: string
8    qty: number
9 +  unitCents: number
10 +  netCents: number
11 +}
12 +
13 +export interface Invoice {
14 +  orderId: string
15 +  currency: string
16 +  lines: InvoiceLine[]
17 +  netCents: number
18 +  vatCents: number
19 +  totalCents: number
20 +}
21 +
22 +export function buildInvoice(order: Order): Invoice {
23 +  const lines: InvoiceLine[] = order.lines.map((line) => {
24 +    const unitCents = toCents(line.unitPrice)
25 +    return { sku: line.sku, qty: line.qty, unitCents, netCents: unitCents * line.qty }
26 +  })
27 +  const netCents = sumCents(lines.map((line) => line.netCents))
28 +  const vat = vatCents(netCents, VAT_RATE_BP)
29 +  return {
30 +    orderId: order.id,
31 +    currency: order.currency,
32 +    lines,
33 +    netCents,
34 +    vatCents: vat,
35 +    totalCents: netCents + vat,
36 +  }
37  }
38  
39 +export function describeInvoice(invoice: Invoice): string {
40 +  const net = formatCents(invoice.netCents, invoice.currency)
41 +  const vat = formatCents(invoice.vatCents, invoice.currency)
42 +  const total = formatCents(invoice.totalCents, invoice.currency)
43 +  return `net ${net}, VAT ${vat}, total ${total}`
44  }
__old hunk__
 import { Order } from '../orders/repository'
 
 export interface InvoiceLine {
   sku: string
   qty: number
-  unitPrice: number
 }
 
-export function buildInvoice(order: Order) {
-  const lines: InvoiceLine[] = order.lines.map((line) => ({
-    sku: line.sku,
-    qty: line.qty,
-    unitPrice: parseFloat(line.unitPrice),
-  }))
-  const net = lines.reduce((sum, line) => sum + line.unitPrice * line.qty, 0)
-  const vat = net * 0.22
-  return { orderId: order.id, currency: order.currency, lines, net, vat, total: net + vat }
 }


## File: 'src/billing/money.ts'

@@ -0,0 +1,51 @@
__new hunk__
1 +/**
2 + * Money is a whole number of cents everywhere in the code base.
3 + * Decimals exist only at the edges: parsed from the database or the API with toCents, printed with formatCents.
4 + */
5 +
6 +const DECIMAL_AMOUNT = /^(\d{1,9})(?:\.(\d{1,2}))?$/
7 +
8 +// 10 billion in cents. With a rate of at most 50% the product in vatCents stays below Number.MAX_SAFE_INTEGER.
9 +export const MAX_CENTS = 1_000_000_000_000
10 +const MAX_RATE_BP = 5000
11 +
12 +export function assertCents(value: number): void {
13 +  if (!Number.isSafeInteger(value) || value < 0 || value > MAX_CENTS) {
14 +    throw new RangeError(`not a valid amount in cents: ${value}`)
15 +  }
16 +}
17 +
18 +/** "19.99" -> 1999, "5.5" -> 550, "7" -> 700. Anything else ("1e3", "1.234", "-1", " ") throws. */
19 +export function toCents(decimal: string): number {
20 +  const match = DECIMAL_AMOUNT.exec(decimal.trim())
21 +  if (match === null) {
22 +    throw new RangeError(`invalid amount: ${JSON.stringify(decimal)}`)
23 +  }
24 +  const whole = parseInt(match[1], 10)
25 +  const fraction = parseInt((match[2] ?? '').padEnd(2, '0'), 10)
26 +  return whole * 100 + fraction
27 +}
28 +
29 +export function sumCents(values: number[]): number {
30 +  const total = values.reduce((sum, value) => sum + value, 0)
31 +  assertCents(total)
32 +  return total
33 +}
34 +
35 +/**
36 + * VAT for a net amount, rate in basis points (2200 = 22%).
37 + * Rounding rule: half up, applied once to the invoice net total and never per line.
38 + */
39 +export function vatCents(netCents: number, rateBp: number): number {
40 +  assertCents(netCents)
41 +  if (!Number.isInteger(rateBp) || rateBp < 0 || rateBp > MAX_RATE_BP) {
42 +    throw new RangeError(`invalid rate: ${rateBp}`)
43 +  }
44 +  return Math.round((netCents * rateBp) / 10000)
45 +}
46 +
47 +/** Display only. Never feed the result back into a calculation. */
48 +export function formatCents(cents: number, currency: string): string {
49 +  assertCents(cents)
50 +  return `${(cents / 100).toFixed(2)} ${currency}`
51 +}


## File: 'src/billing/routes.ts'

@@ -1,18 +1,24 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireAuth } from '../auth/middleware'
3 +import { parseOrderId } from '../orders/ids'
4  import { getOrder } from '../orders/repository'
5 +import { buildInvoice, describeInvoice } from './invoice'
6  
7  export const router = Router()
8  
9  router.get('/orders/:id/invoice', requireAuth, async (req, res, next) => {
10    try {
11 +    const id = parseOrderId(req.params.id)
12 +    if (id === null) {
13 +      return res.status(400).json({ error: 'invalid_order_id' })
14 +    }
15 +    const order = await getOrder(req.user.tenantId, id)
16      if (!order) {
17        return res.status(404).json({ error: 'not_found' })
18      }
19 +    const invoice = buildInvoice(order)
20 +    return res.json({ ...invoice, summary: describeInvoice(invoice) })
21    } catch (error) {
22      return next(error)
23    }
24  })
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
 import { getOrder } from '../orders/repository'
-import { buildInvoice } from './invoice'
 
 export const router = Router()
 
 router.get('/orders/:id/invoice', requireAuth, async (req, res, next) => {
   try {
-    const order = await getOrder(req.user.tenantId, Number(req.params.id))
     if (!order) {
       return res.status(404).json({ error: 'not_found' })
     }
-    return res.json(buildInvoice(order))
   } catch (error) {
     return next(error)
   }
 })


## File: 'src/orders/ids.ts'

@@ -0,0 +1,11 @@
__new hunk__
1 +// Order ids are bigint columns. They travel as decimal strings and are never converted to Number,
2 +// which would silently corrupt every id above 2^53.
3 +const ORDER_ID = /^[1-9]\d{0,18}$/
4 +const MAX_BIGINT = 9223372036854775807n
5 +
6 +export function parseOrderId(raw: string): string | null {
7 +  if (!ORDER_ID.test(raw)) {
8 +    return null
9 +  }
10 +  return BigInt(raw) <= MAX_BIGINT ? raw : null
11 +}


## File: 'src/orders/repository.ts'

@@ -9,17 +9,18 @@ 
__new hunk__
9  export interface Order {
10    id: string
11    tenantId: string
12    currency: string
13    lines: OrderLine[]
14  }
15  
16 +/** `id` is the decimal string of the bigint key, see parseOrderId. */
17 +export async function getOrder(tenantId: string, id: string): Promise<Order | null> {
18    const { rows } = await db.query(
19 +    `SELECT o.id::text AS id, o.currency, l.sku, l.qty, l.unit_price::text AS "unitPrice"
20         FROM orders o
21         JOIN order_lines l ON l.order_id = o.id
22 +      WHERE o.tenant_id = $1 AND o.id = $2::bigint
23        ORDER BY l.position`,
24      [tenantId, id],
25    )
26    if (rows.length === 0) {
__old hunk__
 export interface Order {
   id: string
   tenantId: string
   currency: string
   lines: OrderLine[]
 }
 
-export async function getOrder(tenantId: string, id: number): Promise<Order | null> {
   const { rows } = await db.query(
-    `SELECT o.id, o.currency, l.sku, l.qty, l.unit_price AS "unitPrice"
        FROM orders o
        JOIN order_lines l ON l.order_id = o.id
-      WHERE o.tenant_id = $1 AND o.id = $2
       ORDER BY l.position`,
     [tenantId, id],
   )
   if (rows.length === 0) {

@@ -26,8 +27,8 @@ export async function getOrder(tenantId: string, id: number): Promise<Order | nu
__new hunk__
27      return null
28    }
29    return {
30 +    id: rows[0].id,
31      tenantId,
32      currency: rows[0].currency,
33      lines: rows.map((row) => ({ sku: row.sku, qty: row.qty, unitPrice: row.unitPrice })),
34    }
__old hunk__
     return null
   }
   return {
-    id: String(rows[0].id),
     tenantId,
     currency: rows[0].currency,
     lines: rows.map((row) => ({ sku: row.sku, qty: row.qty, unitPrice: row.unitPrice })),
   }


## File: 'test/billing/invoice.test.ts'

@@ -0,0 +1,101 @@
__new hunk__
1 +import { buildInvoice, describeInvoice } from '../../src/billing/invoice'
2 +import { MAX_CENTS, formatCents, sumCents, toCents, vatCents } from '../../src/billing/money'
3 +import { parseOrderId } from '../../src/orders/ids'
4 +
5 +describe('toCents', () => {
6 +  it.each([
7 +    ['19.99', 1999],
8 +    ['5.5', 550],
9 +    ['7', 700],
10 +    ['0.05', 5],
11 +    [' 12.30 ', 1230],
12 +    ['999999999.99', 99999999999],
13 +  ])('parses %s', (input, expected) => {
14 +    expect(toCents(input)).toBe(expected)
15 +  })
16 +
17 +  it.each(['1e3', '1.234', '-1', '', ' ', '1,50', '.5', '12.', '0x10', '1234567890'])('rejects %j', (input) => {
18 +    expect(() => toCents(input)).toThrow(RangeError)
19 +  })
20 +})
21 +
22 +describe('sumCents', () => {
23 +  it('adds exact integers', () => {
24 +    expect(sumCents([10, 20])).toBe(30)
25 +    expect(sumCents([])).toBe(0)
26 +  })
27 +
28 +  it('rejects fractions, negatives and absurd totals', () => {
29 +    expect(() => sumCents([0.5])).toThrow(RangeError)
30 +    expect(() => sumCents([-1])).toThrow(RangeError)
31 +    expect(() => sumCents([MAX_CENTS, 1])).toThrow(RangeError)
32 +  })
33 +})
34 +
35 +describe('vatCents', () => {
36 +  it('rounds half up', () => {
37 +    expect(vatCents(125, 1000)).toBe(13)
38 +    expect(vatCents(1, 5000)).toBe(1)
39 +    expect(vatCents(1999, 2200)).toBe(440)
40 +    expect(vatCents(2, 2200)).toBe(0)
41 +  })
42 +
43 +  it('is exact on large amounts', () => {
44 +    expect(vatCents(1_000_000_000_000, 2200)).toBe(220_000_000_000)
45 +  })
46 +
47 +  it('rejects a rate that is not whole basis points', () => {
48 +    expect(() => vatCents(100, 22.5)).toThrow(RangeError)
49 +    expect(() => vatCents(100, -1)).toThrow(RangeError)
50 +  })
51 +})
52 +
53 +describe('formatCents', () => {
54 +  it('prints two decimals for display', () => {
55 +    expect(formatCents(1999, 'EUR')).toBe('19.99 EUR')
56 +    expect(formatCents(5, 'USD')).toBe('0.05 USD')
57 +    expect(formatCents(100000, 'EUR')).toBe('1000.00 EUR')
58 +  })
59 +})
60 +
61 +describe('buildInvoice', () => {
62 +  const order = {
63 +    id: '9007199254740993',
64 +    tenantId: 't1',
65 +    currency: 'EUR',
66 +    lines: [
67 +      { sku: 'A-1', qty: 2, unitPrice: '19.99' },
68 +      { sku: 'B-2', qty: 1, unitPrice: '5.50' },
69 +    ],
70 +  }
71 +
72 +  it('computes every amount in integer cents', () => {
73 +    const invoice = buildInvoice(order)
74 +    expect(invoice.lines.map((line) => line.netCents)).toEqual([3998, 550])
75 +    expect(invoice.netCents).toBe(4548)
76 +    expect(invoice.vatCents).toBe(1001)
77 +    expect(invoice.totalCents).toBe(5549)
78 +  })
79 +
80 +  it('keeps the bigint order id as the exact string', () => {
81 +    expect(buildInvoice(order).orderId).toBe('9007199254740993')
82 +  })
83 +
84 +  it('describes the invoice for display', () => {
85 +    expect(describeInvoice(buildInvoice(order))).toBe('net 45.48 EUR, VAT 10.01 EUR, total 55.49 EUR')
86 +  })
87 +})
88 +
89 +describe('parseOrderId', () => {
90 +  it('returns ids above 2^53 unchanged', () => {
91 +    expect(parseOrderId('9007199254740993')).toBe('9007199254740993')
92 +    expect(parseOrderId('9223372036854775807')).toBe('9223372036854775807')
93 +  })
94 +
95 +  it.each(['0', '-1', '01', '1e3', '12abc', ' 12', '1.5', '', '9223372036854775808', '99999999999999999999'])(
96 +    'rejects %j',
97 +    (raw) => {
98 +      expect(parseOrderId(raw)).toBeNull()
99 +    },
100 +  )
101 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: src/billing/invoice.ts
lines: 23-26
header: Unvalidated line qty
content:
buildInvoice multiplies unitCents by line.qty without checking qty. A fractional qty (e.g. 0.5 with unitCents 200) yields an integer netCents and passes sumCents, producing a nonsensical invoice line; a negative qty can also slip through if it cancels with other lines. Validate qty as a positive integer per line before computing netCents.

--- R02 ---
file: src/billing/money.ts
lines: 29-33
header: Validation Gap
content:
`sumCents` only validates the accumulated total, so individual elements are never checked. `sumCents([0.5, 0.5])` returns 1 and `sumCents([-100, 200])` returns 100, silently accepting fractional or negative amounts. Because `buildInvoice` derives each line's `netCents` from `unitCents * qty` without validating `qty`, a fractional or negative quantity slips through whenever the total still happens to be a non-negative safe integer, and the resulting invoice carries invalid line amounts.

--- R03 ---
file: src/billing/money.ts
lines: 29-33
header: Partial Validation
content:
`sumCents` validates only the accumulated total, not the individual values. A negative or non-integer
element can be masked by other positive elements (e.g. `sumCents([-500, 600])` returns 100 and passes
`assertCents`), so a corrupt line amount silently produces a wrong invoice total instead of failing.
Validating each element (or asserting each value before adding) would make the guard meaningful.

--- R04 ---
file: src/billing/invoice.ts
lines: 24-25
header: Strict Parsing
content:
`toCents` only accepts non-negative strings with at most two decimal digits, and `assertCents` rejects
negative values. Any order line whose `unit_price` is a credit/refund (negative) or stored with more than
two decimals (e.g. `numeric(12,4)` yielding "19.9900", or a 10-digit whole part) now makes `buildInvoice`
throw a RangeError, which the route forwards via `next(error)` as a 500. Previously `parseFloat` handled
these. If negative or higher-precision amounts are possible in `order_lines`, this needs explicit handling
(or a mapped 4xx/422 error) rather than an unhandled throw.

--- R05 ---
file: src/billing/invoice.ts
lines: 25
header: Unvalidated Qty
content:
`buildInvoice` multiplies `unitCents` by `line.qty` with no check on `qty`. A negative quantity (credit/refund line) or a fractional quantity yields a negative or fractional `netCents` for that line; nothing downstream rejects it, since `sumCents` only asserts on the total and `vatCents` only asserts on the net. The invoice is then emitted with line amounts that violate the "whole number of cents, never negative" invariant stated in `money.ts`.

--- R06 ---
file: src/billing/invoice.ts
lines: 35
header: Total Overflow
content:
`totalCents` is `netCents + vatCents`, but `MAX_CENTS` (1e12) is only enforced on the net amount.
For any order whose net total is above roughly 8.2e11 cents (e.g. netCents = 1_000_000_000_000 with
VAT_RATE_BP = 2200 gives totalCents = 1_220_000_000_000), `describeInvoice` calls `formatCents` on the
total, which runs `assertCents` and throws a RangeError. Since `buildInvoice`/`describeInvoice` run inside
the route handler, this turns a valid invoice into a 500 instead of a response. Either raise the ceiling
for totals (keeping the vatCents product within Number.MAX_SAFE_INTEGER) or stop asserting on the derived
total in the display path.

--- R07 ---
file: src/billing/invoice.ts
lines: 24
header: Possible Regression
content:
`toCents` rejects any amount with more than two decimal places (and throws a TypeError on a NULL/empty `unit_price`, since `decimal.trim()` is called on it). If `order_lines.unit_price` is stored with a higher scale (common for per-unit surcharges) or is nullable, `buildInvoice` now throws for rows that previously rendered fine with `parseFloat`, and the route forwards the error via `next(error)` as an opaque 500 on `/orders/:id/invoice`. Worth confirming the column scale/nullability, or mapping this failure to an explicit error instead of a 500.

--- R08 ---
file: src/billing/invoice.ts
lines: 22-26
header: Possible Bug
content:
The `buildInvoice` function does not validate that `line.qty` is a non-negative integer, which could lead to incorrect calculations or negative amounts if invalid data is provided.

--- R09 ---
file: src/billing/money.ts
lines: 19-26
header: Possible Bug
content:
The `toCents` function does not handle the case where the input string is an empty string or contains only whitespace, which could lead to unexpected behavior.

--- R10 ---
file: src/billing/money.ts
lines: 29-33
header: Unvalidated elements in sumCents
content:
sumCents only asserts the final total, not each element. Fractional or out-of-range values can cancel or sum to a valid total and slip through: sumCents([0.5, 0.5]) returns 1, and sumCents([1e16, -1e16]) returns 0, both instead of throwing. Validate each value with assertCents before reducing.

=== END OF REMARKS ===
