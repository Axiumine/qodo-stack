# Judge input item-432

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-432.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/invoicing/totals.ts
lines: 9-11
header: Rounding Bug
content:
`toCents` multiplies a binary float by 100 and then floors it, so any value whose exact decimal representation lands just below the integer boundary loses a whole cent. For example `toCents('1.15')` computes `1.15 * 100 === 114.99999999999999` and returns 114, and `toCents('8.20')` returns 819. This is not a sub-cent truncation as the doc comment claims; it silently under-bills. Because `chargeInvoice` now charges `totals.grossCents` directly (previously `Math.round`), every invoice containing such a price is charged one cent short, and `taxCents` inherits the error.

--- R02 ---
file: src/invoicing/totals.ts
lines: 22-26
header: Inconsistent Totals
content:
`netCents` is derived by flooring the unrounded sum of the lines, while each `LineTotal.netCents` is floored individually. Whenever a unit price carries sub-cent precision the two disagree, so the per-line amounts rendered by `describeLines` do not add up to the net shown by `describeTotals` on the same invoice (e.g. three lines of "1.005" render as 1.00 + 1.00 + 1.00 = 3.00 while the net prints as 3.01). Deriving the net from the already-rounded line totals keeps the invoice internally consistent.

=== END OF REMARKS ===
