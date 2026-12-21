# Judge input item-012

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-012.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/invoicing/totals.ts
lines: 13-27
header: Line totals disagree with net
content:
Each line is floored individually (`lineTotal`) while `netCents` is floored from the raw sum, so `lines.reduce(netCents)` can differ from `netCents`. Example: two items at 9.99 each give lines of 998 + 998 = 1996, but net = 19.98 -> netCents 1997. Any consumer summing `lines` (e.g. `describeLines`) will not reconcile with the invoice total.

--- R02 ---
file: src/invoicing/totals.ts
lines: 10
header: Lost Cents
content:
`toCents` applies `Math.floor` directly to a binary floating-point product, so exact cent amounts can lose a whole cent. For example, `19.99 * 100` is `1998.9999999999998`, so `toCents("19.99")` returns 1998, and `"0.29"` gives 28. This affects line totals, `netCents`, `grossCents` and therefore the amount actually charged by `chargeInvoice`. The tests mostly use whole or half amounts and do not catch it. Removing the representation error before flooring keeps the intended truncation of real sub-cent fractions.

--- R03 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Floating-point bug in toCents
content:
`Math.floor(parseFloat(String(amount)) * 100)` is unreliable due to floating-point representation. For example, `0.29 * 100` evaluates to `28.999999999999996` in JavaScript, so `toCents("0.29")` returns 28 instead of 29. The same issue affects `lineTotal` (e.g. `0.29 * 3 = 0.87` → `86.999…` → 86 instead of 87) and any other currency value whose binary representation is slightly below the exact decimal. Using `Math.round` instead of `Math.floor` eliminates the problem because the floating-point error (~1e-14) is far smaller than 0.5, so whole-cent values are always recovered correctly.

--- R04 ---
file: src/invoicing/charge.ts
lines: 9-13
header: Amount now systematically undercharged
content:
The previous code used `Math.round(totals.gross * 100)`; the new code charges `totals.grossCents`, which is floored (and, due to the `toCents` float bug, often one cent lower still). For a 12.20 gross this charges 1219 or 1220 instead of 1220, and for larger invoices the systematic undercharge grows. Fixing `toCents` to round (and deriving `grossCents` from rounded net) resolves this.

--- R05 ---
file: src/invoicing/totals.ts
lines: 10
header: Float floor drops a cent
content:
`toCents` computes `Math.floor(parseFloat(String(amount)) * 100)`. For typical decimal prices the product is slightly below the integer (e.g. 19.99 * 100 = 1998.999...), so floor yields 1998 instead of 1999. The added tests only use exactly-representable values (10.00, 5.50, 2.5), so this slips through. This undercharges customers and makes per-line and total amounts inconsistent.

--- R06 ---
file: src/invoicing/totals.ts
lines: 10
header: Rounding Bug
content:
`toCents` floors the raw floating-point product, so some exact two-decimal amounts lose a cent. For example, `"19.99"` becomes 1998 because `19.99 * 100` is `1998.9999999999998`. The float sum from `sumNet` is affected too: lines of `"0.70"` and `"0.10"` show 70 and 10 cents, but `netCents` is 79. This corrupts line, net and tax values, and the same truncation applies to `grossCents`, the amount charged. Float noise needs to be removed before dropping real sub-cent fractions. The current tests do not use amounts that expose this.

=== END OF REMARKS ===
