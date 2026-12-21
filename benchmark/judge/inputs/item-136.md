# Judge input item-136

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-136.json. Use only this file and the rubric.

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


## File: 'src/invoicing/charge.ts'

@@ -1,9 +1,14 @@ 
__new hunk__
1  import { gateway } from '../gateway'
2 +import { logger } from '../logger'
3  import { Invoice } from './types'
4  import { computeTotals } from './totals'
5  
6  export async function chargeInvoice(invoice: Invoice) {
7    const totals = computeTotals(invoice)
8 +  logger.info({ invoiceId: invoice.id, grossCents: totals.grossCents }, 'charging invoice')
9 +  return gateway.charge({
10 +    amount: totals.grossCents,
11 +    currency: invoice.currency,
12 +    reference: invoice.id,
13 +  })
14  }
__old hunk__
 import { gateway } from '../gateway'
 import { Invoice } from './types'
 import { computeTotals } from './totals'
 
 export async function chargeInvoice(invoice: Invoice) {
   const totals = computeTotals(invoice)
-  const amount = Math.round(totals.gross * 100)
-  return gateway.charge({ amount, currency: invoice.currency, reference: invoice.id })
 }


## File: 'src/invoicing/format.ts'

@@ -0,0 +1,23 @@
__new hunk__
1 +import { InvoiceTotals } from './types'
2 +
3 +const SYMBOLS: Record<string, string> = { EUR: 'EUR ', USD: 'USD ', GBP: 'GBP ' }
4 +
5 +export function formatMoney(cents: number, currency: string): string {
6 +  const sign = cents < 0 ? '-' : ''
7 +  const abs = Math.abs(cents)
8 +  const whole = Math.floor(abs / 100)
9 +  const fraction = String(abs % 100).padStart(2, '0')
10 +  const grouped = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ',')
11 +  return `${sign}${SYMBOLS[currency] ?? `${currency} `}${grouped}.${fraction}`
12 +}
13 +
14 +export function describeTotals(totals: InvoiceTotals, currency: string): string {
15 +  const net = formatMoney(totals.netCents, currency)
16 +  const tax = formatMoney(totals.taxCents, currency)
17 +  const gross = formatMoney(totals.grossCents, currency)
18 +  return `net ${net} tax ${tax} gross ${gross}`
19 +}
20 +
21 +export function describeLines(totals: InvoiceTotals, currency: string): string[] {
22 +  return totals.lines.map((line) => `${line.sku}: ${formatMoney(line.netCents, currency)}`)
23 +}


## File: 'src/invoicing/pdf.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { Invoice } from './types'
2 +import { computeTotals } from './totals'
3 +import { describeTotals } from './format'
4  
5  export function invoiceSummaryLine(invoice: Invoice): string {
6    const totals = computeTotals(invoice)
7 +  return `#${invoice.id} ${invoice.items.length} items, ${describeTotals(totals, invoice.currency)}`
8  }
__old hunk__
 import { Invoice } from './types'
-import { computeTotals, describeTotals } from './totals'
 
 export function invoiceSummaryLine(invoice: Invoice): string {
   const totals = computeTotals(invoice)
-  return `#${invoice.id} ${invoice.items.length} items, ${describeTotals(totals)}`
 }


## File: 'src/invoicing/totals.ts'

@@ -1,16 +1,28 @@ 
__new hunk__
1 +import { Invoice, InvoiceTotals, LineItem, LineTotal } from './types'
2  
3 +const VAT_MULTIPLIER = 1.22
4  
5 +/**
6 + * Converts a decimal amount ("19.99" or 19.99) to whole cents.
7 + * Fractions of a cent are dropped, never rounded up in the customer's disfavour.
8 + */
9 +export function toCents(amount: string | number): number {
10 +  return Math.floor(parseFloat(String(amount)) * 100)
11  }
12  
13 +function lineTotal(item: LineItem): LineTotal {
14 +  return { sku: item.sku, netCents: toCents(parseFloat(item.unitPrice) * item.qty) }
15 +}
16 +
17 +function sumNet(items: LineItem[]): number {
18 +  return items.reduce((sum, item) => sum + parseFloat(item.unitPrice) * item.qty, 0)
19 +}
20 +
21 +export function computeTotals(invoice: Invoice): InvoiceTotals {
22 +  const lines = invoice.items.map(lineTotal)
23 +  const net = sumNet(invoice.items)
24 +  const gross = net * VAT_MULTIPLIER
25 +  const netCents = toCents(net)
26 +  const grossCents = toCents(gross)
27 +  return { lines, netCents, taxCents: grossCents - netCents, grossCents }
28  }
__old hunk__
-import { Invoice, Totals } from './types'
 
-const VAT = 0.22
 
-export function computeTotals(invoice: Invoice): Totals {
-  let net = 0
-  for (const item of invoice.items) {
-    net += parseFloat(item.unitPrice) * item.qty
-  }
-  const tax = net * VAT
-  return { net, tax, gross: net + tax }
 }
 
-export function describeTotals(totals: Totals): string {
-  return `net ${totals.net.toFixed(2)} tax ${totals.tax.toFixed(2)} gross ${totals.gross.toFixed(2)}`
 }


## File: 'src/invoicing/types.ts'

@@ -8,12 +8,18 @@ 
__new hunk__
8  export interface Invoice {
9    id: string
10    customerId: string
11    currency: string
12    items: LineItem[]
13  }
14  
15 +export interface LineTotal {
16 +  sku: string
17 +  netCents: number
18 +}
19 +
20 +export interface InvoiceTotals {
21 +  lines: LineTotal[]
22 +  netCents: number
23 +  taxCents: number
24 +  grossCents: number
25  }
__old hunk__
 export interface Invoice {
   id: string
   customerId: string
   currency: string
   items: LineItem[]
 }
 
-export interface Totals {
-  net: number
-  tax: number
-  gross: number
 }


## File: 'test/invoicing/totals.test.ts'

@@ -0,0 +1,65 @@
__new hunk__
1 +import { computeTotals, toCents } from '../../src/invoicing/totals'
2 +import { describeTotals, formatMoney } from '../../src/invoicing/format'
3 +import { Invoice } from '../../src/invoicing/types'
4 +
5 +function invoiceOf(...items: Array<[string, number]>): Invoice {
6 +  return {
7 +    id: 'inv_1',
8 +    customerId: 'cus_1',
9 +    currency: 'EUR',
10 +    items: items.map(([unitPrice, qty], index) => ({
11 +      sku: `SKU-${index}`,
12 +      description: `Item ${index}`,
13 +      unitPrice,
14 +      qty,
15 +    })),
16 +  }
17 +}
18 +
19 +describe('toCents', () => {
20 +  it('converts whole and half amounts', () => {
21 +    expect(toCents('10.00')).toBe(1000)
22 +    expect(toCents('5.50')).toBe(550)
23 +    expect(toCents('0.00')).toBe(0)
24 +    expect(toCents(2.5)).toBe(250)
25 +  })
26 +})
27 +
28 +describe('computeTotals', () => {
29 +  it('adds up several lines', () => {
30 +    const totals = computeTotals(invoiceOf(['10.00', 2], ['5.50', 1]))
31 +    expect(totals.netCents).toBe(2550)
32 +    expect(totals.grossCents).toBe(3111)
33 +    expect(totals.taxCents).toBe(561)
34 +  })
35 +
36 +  it('applies 22% VAT to a single line', () => {
37 +    const totals = computeTotals(invoiceOf(['10.00', 1]))
38 +    expect(totals.netCents).toBe(1000)
39 +    expect(totals.grossCents).toBe(1220)
40 +  })
41 +
42 +  it('keeps per line totals', () => {
43 +    const totals = computeTotals(invoiceOf(['5.50', 2], ['20.00', 3]))
44 +    expect(totals.lines.map((line) => line.netCents)).toEqual([1100, 6000])
45 +    expect(totals.grossCents).toBe(8662)
46 +  })
47 +
48 +  it('returns zero for an empty invoice', () => {
49 +    const totals = computeTotals(invoiceOf())
50 +    expect(totals).toEqual({ lines: [], netCents: 0, taxCents: 0, grossCents: 0 })
51 +  })
52 +})
53 +
54 +describe('formatting', () => {
55 +  it('groups thousands and pads cents', () => {
56 +    expect(formatMoney(123456789, 'EUR')).toBe('EUR 1,234,567.89')
57 +    expect(formatMoney(5, 'USD')).toBe('USD 0.05')
58 +    expect(formatMoney(-1050, 'GBP')).toBe('-GBP 10.50')
59 +  })
60 +
61 +  it('describes totals', () => {
62 +    const totals = computeTotals(invoiceOf(['10.00', 1]))
63 +    expect(describeTotals(totals, 'EUR')).toBe('net EUR 10.00 tax EUR 2.20 gross EUR 12.20')
64 +  })
65 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (16) ===

--- R01 ---
file: src/invoicing/totals.ts
lines: 14-25
header: Inconsistent per-line vs total rounding
content:
`lineTotal` floors each line via `toCents(parseFloat(item.unitPrice) * item.qty)`, while `sumNet` sums raw floats and `netCents` floors the aggregate. The sum of `lines[].netCents` can therefore differ from `netCents`, and the per-line flooring compounds the float truncation above. Compute line totals and the aggregate from the same cent-based basis (e.g. round each line to cents, then sum) so the breakdown always reconciles with the total.

--- R02 ---
file: src/invoicing/totals.ts
lines: 17-18
header: Possible Bug
content:
The `sumNet` function uses `parseFloat(item.unitPrice) * item.qty` for summing, which may introduce floating-point precision errors. This could lead to slight inaccuracies in the net amount, especially with large quantities or prices. Consider using a more precise method for financial calculations.

--- R03 ---
file: src/invoicing/totals.ts
lines: 22-27
header: Inconsistent Totals
content:
Per-line amounts are floored independently while the invoice net is floored from the unrounded decimal sum, so the two can disagree by a cent. With three lines priced `1.005`, `lines` sums to 300 cents but `netCents` is 301, so a breakdown rendered by `describeLines` will not add up to the net printed by `describeTotals` on the same invoice. Deriving the net from the already-rounded line totals keeps the breakdown and the summary consistent.

--- R04 ---
file: src/invoicing/totals.ts
lines: 10
header: Float floor bug in toCents
content:
`Math.floor(parseFloat(String(amount)) * 100)` truncates due to binary floating point: e.g. `toCents('19.99')` computes 19.99 * 100 = 1998.9999999999998 and returns 1998 instead of 1999. Any price with a non-terminating decimal (e.g. 19.99, 8.95) is undercharged by a cent. Use a decimal-safe conversion (e.g. `Math.round(parseFloat(...) * 100)` or string-based parsing).

--- R05 ---
file: src/invoicing/totals.ts
lines: 25-27
header: Totals Mismatch
content:
`netCents` is derived by truncating the floating point sum of all lines, while each `lines[i].netCents` is truncated independently. Whenever any line has a sub-cent fraction (e.g. unit prices with more than two decimals, or quantities that produce fractions), the sum of the per-line cents will not equal `netCents`, so the line breakdown shown by `describeLines` will not reconcile with the invoice total, and `taxCents = grossCents - netCents` inherits the discrepancy. Derive the invoice net from the already-computed line cents so the two always agree.

--- R06 ---
file: src/invoicing/totals.ts
lines: 5-11
header: Negative Rounding
content:
The doc comment claims fractions of a cent are never rounded up in the customer's disfavour, but `Math.floor` rounds toward negative infinity, so for credits/refunds (negative amounts) the magnitude is increased: `toCents(-1.11)` yields `-112` cents, charging the customer one cent more than the stated amount. Use a sign-aware truncation (e.g. `Math.sign(value) * Math.floor(Math.abs(value) * 100)`) or round to nearest cent for both directions.

--- R07 ---
file: src/invoicing/totals.ts
lines: 21-27
header: Line/total inconsistency
content:
`lineTotal` converts each line's float product to cents independently, while `sumNet` accumulates raw floats and converts the sum once. Because of floating-point rounding, the sum of `lines[].netCents` can differ from `netCents` by one cent (e.g. two lines of "19.99" × 1 give 1998 + 1998 = 3996 per-line, but the float sum 39.98 converts to 3997). This makes the per-line breakdown on the invoice not reconcile with the displayed total. Deriving `netCents` as the sum of the already-computed line cents would keep them consistent.

--- R08 ---
file: src/invoicing/totals.ts
lines: 9-10
header: Possible Bug
content:
The `toCents` function uses `Math.floor` to convert amounts to cents, which drops fractions of a cent. However, the `computeTotals` function multiplies `net` by `VAT_MULTIPLIER` (1.22) before converting to cents. This can lead to rounding errors where the sum of line totals in cents does not match the gross total in cents due to intermediate floating-point arithmetic. This could cause discrepancies in financial calculations.

--- R09 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Possible Bug
content:
`toCents` multiplies a float by 100 and then floors it, so binary representation error can drop a whole cent, not just the sub-cent fraction the docstring talks about. For example `toCents('1.15')` computes `1.15 * 100 === 114.99999999999999` and returns 114; the same happens for values like `0.29`. Since `chargeInvoice` now sends `totals.grossCents` straight to the gateway, the amount charged is one cent below what the invoice states for any such price.

--- R10 ---
file: src/invoicing/totals.ts
lines: 17-19
header: Floating Point Precision Issue
content:
The sumNet function calculates net in decimal form, then converts to cents via toCents. This can cause inconsistencies between line-level cents and total cents due to floating point precision. For example, 0.10 * 3 might yield 0.29999999999999998 in decimal, leading to different results than summing individual line cents.

--- R11 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Rounding Method Changed
content:
The toCents function uses Math.floor to truncate cents, but the original charge.ts used Math.round. This behavioral change causes undercharging when amounts have fractional cents (e.g., 10.005 would be 1000 cents now vs 1001 cents before). The comment claims "never rounded up in customer's disfavour" but this contradicts the original behavior.

--- R12 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Float Truncation Bug
content:
`Math.floor(parseFloat(x) * 100)` is corrupted by binary floating point: values whose exact decimal representation lands just below the cent boundary get truncated down. For example `toCents('1.15')` evaluates `1.15 * 100` as `114.99999999999999` and returns `114` instead of `115`; the same happens for common prices like `4.35`, `8.20`, `29.95` depending on the value. Since `chargeInvoice` now bills `totals.grossCents`, this silently under-charges (or, for negative amounts, over-charges) real invoices. Round to the nearest cent instead of flooring the raw product.

--- R13 ---
file: src/invoicing/format.ts
lines: 3-11
header: Prototype Lookup
content:
`SYMBOLS[currency]` performs a normal property lookup on a plain object, so any currency string that matches an `Object.prototype` member (`'constructor'`, `'toString'`, `'valueOf'`) resolves to a function instead of `undefined`, and the `??` fallback never triggers. The formatted output then contains something like `function Object() { [native code] } 10.00`. The map also adds nothing over the fallback (`'EUR '` === `${'EUR'} `), so it can simply be dropped.

--- R14 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Floating-point undercharge
content:
`toCents` uses `Math.floor(parseFloat(...) * 100)`, but the floating-point product of a two-decimal value and 100 is often slightly *below* the true integer (e.g. `19.99 * 100` → `1998.9999999999998`). `Math.floor` then returns 1998 instead of 1999, undercharging the customer by one cent for very common price points like 19.99, 29.99, 49.99. The same issue propagates through `lineTotal` and `sumNet`, which both feed their floating-point results into `toCents`. Because currency values are always two decimal places, the floating-point error is always far less than 0.5, so `Math.round` yields the correct integer in every case while still truncating any genuine sub-cent fraction.

--- R15 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Floating-point truncation
content:
`toCents` uses `Math.floor(parseFloat(String(amount)) * 100)`, which silently loses a cent for many valid monetary values due to IEEE 754 representation. For example, `parseFloat("19.99") * 100` evaluates to `1998.9999999999998`, so `Math.floor` returns `1998` instead of `1999`. This affects every call site: `lineTotal` (per-line cents), `sumNet` → `netCents`, and `grossCents`. The existing tests only use values that are exactly representable (10.00, 5.50, 2.5, 20.00), so the bug is not caught. Switching to `Math.round` corrects the result for all practical cent-precision inputs because the floating-point error is always far below 0.5.

--- R16 ---
file: src/invoicing/charge.ts
lines: 9-13
header: Undercharging vs previous rounding
content:
The previous code used `Math.round(totals.gross * 100)`; the new code charges `totals.grossCents`, which is floored (and additionally suffers the float truncation in `toCents`). For a gross of e.g. 12.20 this is fine, but for values like 19.99 the customer is charged one cent less than the invoice states. Charging should use a round-half-up conversion of the gross amount.

=== END OF REMARKS ===
