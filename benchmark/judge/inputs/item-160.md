# Judge input item-160

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-160.json. Use only this file and the rubric.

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


## File: 'src/api/orders.ts'

@@ -3,14 +3,21 @@ 
__new hunk__
3  export interface OrderRow {
4    id: string
5    number: string
6    customerName: string
7    status: 'pending' | 'paid' | 'shipped' | 'cancelled'
8    totalCents: number
9    currency: 'EUR' | 'USD' | 'GBP'
10    createdAt: string
11  }
12  
13 +export const STATUS_LABELS: Record<OrderRow['status'], string> = {
14 +  pending: 'Pending',
15 +  paid: 'Paid',
16 +  shipped: 'Shipped',
17 +  cancelled: 'Cancelled',
18 +}
19 +
20  export interface OrderPage {
21    items: OrderRow[]
22    nextCursor: string | null
23  }


## File: 'src/utils/csv.test.ts'

@@ -0,0 +1,71 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { csvField, toCsv, type CsvColumn } from './csv'
3 +import { localDateStamp } from './download'
4 +
5 +interface Row {
6 +  name: string
7 +  amount: number
8 +  note: string | null
9 +}
10 +
11 +const COLUMNS: CsvColumn<Row>[] = [
12 +  { header: 'Name', value: (row) => row.name },
13 +  { header: 'Amount', value: (row) => row.amount },
14 +  { header: 'Note', value: (row) => row.note },
15 +]
16 +
17 +describe('csvField', () => {
18 +  it('leaves plain text alone', () => {
19 +    expect(csvField('Acme Ltd')).toBe('Acme Ltd')
20 +  })
21 +
22 +  it('quotes fields with commas and doubles embedded quotes (RFC 4180)', () => {
23 +    expect(csvField('Smith, John')).toBe('"Smith, John"')
24 +    expect(csvField('The "Big" Shop')).toBe('"The ""Big"" Shop"')
25 +  })
26 +
27 +  it('quotes fields with line breaks', () => {
28 +    expect(csvField('line one\nline two')).toBe('"line one\nline two"')
29 +  })
30 +
31 +  it('writes null as an empty field', () => {
32 +    expect(csvField(null)).toBe('')
33 +  })
34 +
35 +  it('neutralises text that a spreadsheet would run as a formula', () => {
36 +    expect(csvField('=HYPERLINK("http://x")')).toBe(`"'=HYPERLINK(""http://x"")"`)
37 +    expect(csvField('@SUM(A1)')).toBe("'@SUM(A1)")
38 +  })
39 +
40 +  it('keeps negative numbers as numbers', () => {
41 +    expect(csvField(-5)).toBe('-5')
42 +  })
43 +})
44 +
45 +describe('toCsv', () => {
46 +  it('starts with a UTF-8 byte order mark so Excel reads accents correctly', () => {
47 +    const csv = toCsv([{ name: 'Café', amount: 1, note: null }], COLUMNS)
48 +    expect(csv.charCodeAt(0)).toBe(0xfeff)
49 +  })
50 +
51 +  it('writes a header and one CRLF-terminated line per row', () => {
52 +    const csv = toCsv(
53 +      [
54 +        { name: 'Acme', amount: 12, note: null },
55 +        { name: 'Smith, John', amount: 3, note: 'paid "late"' },
56 +      ],
57 +      COLUMNS,
58 +    )
59 +    expect(csv.slice(1)).toBe('Name,Amount,Note\r\nAcme,12,\r\n"Smith, John",3,"paid ""late"""\r\n')
60 +  })
61 +
62 +  it('writes only the header for no rows', () => {
63 +    expect(toCsv([], COLUMNS).slice(1)).toBe('Name,Amount,Note\r\n')
64 +  })
65 +})
66 +
67 +describe('localDateStamp', () => {
68 +  it('uses the local calendar date', () => {
69 +    expect(localDateStamp(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05')
70 +  })
71 +})


## File: 'src/utils/csv.ts'

@@ -0,0 +1,28 @@
__new hunk__
1 +export type CsvValue = string | number | null
2 +
3 +export interface CsvColumn<T> {
4 +  header: string
5 +  value: (row: T) => CsvValue
6 +}
7 +
8 +const NEEDS_QUOTES = /[",\r\n]/
9 +const FORMULA_START = /^[=+\-@\t\r]/
10 +
11 +export function csvField(value: CsvValue): string {
12 +  if (value === null) {
13 +    return ''
14 +  }
15 +  let text = String(value)
16 +  if (typeof value === 'string' && FORMULA_START.test(text)) {
17 +    text = `'${text}`
18 +  }
19 +  return NEEDS_QUOTES.test(text) ? `"${text.replace(/"/g, '""')}"` : text
20 +}
21 +
22 +export function toCsv<T>(rows: readonly T[], columns: readonly CsvColumn<T>[]): string {
23 +  const lines = [columns.map((column) => csvField(column.header)).join(',')]
24 +  for (const row of rows) {
25 +    lines.push(columns.map((column) => csvField(column.value(row))).join(','))
26 +  }
27 +  return '﻿' + lines.join('\r\n') + '\r\n'
28 +}


## File: 'src/utils/download.ts'

@@ -0,0 +1,22 @@
__new hunk__
1 +const REVOKE_AFTER_MS = 30_000
2 +
3 +export function downloadText(filename: string, text: string, mimeType: string): void {
4 +  const blob = new Blob([text], { type: mimeType })
5 +  const url = URL.createObjectURL(blob)
6 +  const link = document.createElement('a')
7 +  link.href = url
8 +  link.download = filename
9 +  link.style.display = 'none'
10 +  document.body.appendChild(link)
11 +  try {
12 +    link.click()
13 +  } finally {
14 +    link.remove()
15 +    window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_AFTER_MS)
16 +  }
17 +}
18 +
19 +export function localDateStamp(now: Date): string {
20 +  const pad = (part: number) => String(part).padStart(2, '0')
21 +  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
22 +}


## File: 'src/components/OrdersExportButton.vue'

@@ -0,0 +1,72 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { ref } from 'vue'
3 +import { fetchOrderPage, STATUS_LABELS, type OrderRow } from '../api/orders'
4 +import { toCsv, type CsvColumn } from '../utils/csv'
5 +import { downloadText, localDateStamp } from '../utils/download'
6 +
7 +const MAX_PAGES = 200
8 +
9 +const COLUMNS: CsvColumn<OrderRow>[] = [
10 +  { header: 'Number', value: (order) => order.number },
11 +  { header: 'Customer', value: (order) => order.customerName },
12 +  { header: 'Status', value: (order) => STATUS_LABELS[order.status] },
13 +  { header: 'Total', value: (order) => (order.totalCents / 100).toFixed(2) },
14 +  { header: 'Currency', value: (order) => order.currency },
15 +  { header: 'Created (UTC)', value: (order) => new Date(order.createdAt).toISOString() },
16 +]
17 +
18 +const exporting = ref(false)
19 +const error = ref<string | null>(null)
20 +
21 +async function collectOrders(): Promise<OrderRow[]> {
22 +  const rows: OrderRow[] = []
23 +  let cursor: string | null = null
24 +  for (let page = 0; page < MAX_PAGES; page++) {
25 +    const result = await fetchOrderPage(cursor)
26 +    rows.push(...result.items)
27 +    if (result.nextCursor === null) {
28 +      return rows
29 +    }
30 +    cursor = result.nextCursor
31 +  }
32 +  throw new Error('Too many orders to export from the browser at once')
33 +}
34 +
35 +async function exportCsv() {
36 +  if (exporting.value) {
37 +    return
38 +  }
39 +  exporting.value = true
40 +  error.value = null
41 +  try {
42 +    const rows = await collectOrders()
43 +    downloadText(`orders-${localDateStamp(new Date())}.csv`, toCsv(rows, COLUMNS), 'text/csv;charset=utf-8')
44 +  } catch (err) {
45 +    error.value = err instanceof Error ? err.message : 'Could not export the orders'
46 +  } finally {
47 +    exporting.value = false
48 +  }
49 +}
50 +</script>
51 +
52 +<template>
53 +  <div class="orders-export">
54 +    <button type="button" :disabled="exporting" @click="exportCsv">
55 +      {{ exporting ? 'Exporting…' : 'Export CSV' }}
56 +    </button>
57 +    <p v-if="error" class="orders-export__error" role="alert">{{ error }}</p>
58 +  </div>
59 +</template>
60 +
61 +<style scoped>
62 +.orders-export {
63 +  display: inline-flex;
64 +  align-items: center;
65 +  gap: 0.5rem;
66 +}
67 +
68 +.orders-export__error {
69 +  color: var(--color-danger);
70 +  margin: 0;
71 +}
72 +</style>


## File: 'src/views/OrdersView.vue'

@@ -1,16 +1,10 @@ 
__new hunk__
1  <script setup lang="ts">
2  import { onMounted, ref } from 'vue'
3 +import OrdersExportButton from '../components/OrdersExportButton.vue'
4 +import { fetchOrderPage, STATUS_LABELS, type OrderRow } from '../api/orders'
5  import { formatMoney } from '../utils/money'
6  
7  const orders = ref<OrderRow[]>([])
8  const nextCursor = ref<string | null>(null)
9  const loading = ref(false)
10  const error = ref<string | null>(null)
__old hunk__
 <script setup lang="ts">
 import { onMounted, ref } from 'vue'
-import { fetchOrderPage, type OrderRow } from '../api/orders'
 import { formatMoney } from '../utils/money'
 
-const STATUS_LABELS: Record<OrderRow['status'], string> = {
-  pending: 'Pending',
-  paid: 'Paid',
-  shipped: 'Shipped',
-  cancelled: 'Cancelled',
-}
-
 const orders = ref<OrderRow[]>([])
 const nextCursor = ref<string | null>(null)
 const loading = ref(false)
 const error = ref<string | null>(null)

@@ -32,11 +26,12 @@ 
__new hunk__
26  onMounted(loadMore)
27  </script>
28  
29  <template>
30    <section class="orders">
31      <header class="orders__header">
32        <h1>Orders</h1>
33 +      <OrdersExportButton />
34      </header>
35      <table class="orders__table">
36        <thead>
37          <tr>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/components/OrdersExportButton.vue
lines: 25
header: Type Circularity
content:
In `collectOrders`, `result` is initialised from `fetchOrderPage(cursor)`, while `cursor` is reassigned from `result.nextCursor` later in the same loop. TypeScript has to know `cursor`'s narrowed type to check the call, and that depends on `result`. This circular inference commonly gives TS7022 ("`result` implicitly has type 'any' ... referenced in its own initializer") under `strict`/`noImplicitAny`, which would fail a `vue-tsc` type-check or build. If the project's compiler settings accept it this is harmless, but an explicit annotation on `result` removes the risk.

--- R02 ---
file: src/components/OrdersExportButton.vue
lines: 15
header: Possible Bug
content:
`new Date(order.createdAt).toISOString()` throws a `RangeError` when `createdAt` is empty or not a parseable date. Because the mapper runs inside `toCsv`, a single malformed row aborts the whole export and surfaces the raw engine message ("Invalid time value") in the error banner, with no indication of which order caused it. Guarding the conversion keeps the export working and emits an empty cell instead.

--- R03 ---
file: src/components/OrdersExportButton.vue
lines: 13
header: Possible Bug
content:
The `Total` column returns a string from `toFixed(2)`. `csvField` only skips formula neutralisation for `number` values, so a negative total (for example a credit or refund order) is exported as `'-5.00`. The leading apostrophe turns the cell into text, which defeats the "keeps negative numbers as numbers" behaviour the new tests cover. This only matters if `totalCents` can be negative. Returning the number keeps the cell numeric.

--- R04 ---
file: src/utils/csv.ts
lines: 16-18
header: Possible Bug
content:
The formula-injection guard treats any string starting with `-` as a formula, so legitimate negative numeric strings get a stray apostrophe prefix. `OrdersExportButton` builds the Total column with `(order.totalCents / 100).toFixed(2)`, which is a string, so a credit/refund order with a negative total is exported as `'-5.00` instead of `-5.00`. That value is then text in the spreadsheet and will not aggregate, which contradicts the intent expressed by the "keeps negative numbers as numbers" test (that test only covers the numeric type). Excluding plain numeric strings from the guard fixes it.

--- R05 ---
file: src/utils/download.ts
lines: 15
header: Download Abort Risk
content:
The object URL is released on a fixed 30 second timer regardless of download state. For a large export (up to 200 pages of orders) started on a slow connection, some browsers abort an in-progress blob download once the URL is revoked, so the user gets a failed or truncated file with no feedback. Consider revoking only after the download has had time to complete, or keeping the URL alive for the page lifetime, rather than using a fixed short delay.

--- R06 ---
file: src/utils/csv.ts
lines: 9-17
header: Negative numbers quoted as text
content:
The `Total` column in `OrdersExportButton.vue` uses `(order.totalCents / 100).toFixed(2)`, which produces a string like `"-123.45"` for negative totals. Because `csvField` applies formula-injection protection to any string starting with `-`, the result becomes `'-123.45` in the CSV. Excel then treats the cell as text rather than a number, so users cannot sum or average the Total column when any order has a negative total (e.g. a refund). The fix is to skip the single-quote prefix when the string is purely numeric.

--- R07 ---
file: src/utils/csv.ts
lines: 16
header: Negative numbers mangled
content:
The `FORMULA_START` regex includes `-`, so any string value that begins with a minus sign gets a leading `'` prepended. In `OrdersExportButton.vue` the `Total` column is produced via `(order.totalCents / 100).toFixed(2)`, which returns a *string*. For any order with a negative total (refunds, credits), the exported CSV cell becomes `'-123.45` instead of `-123.45`, causing the spreadsheet to treat it as text rather than a number. The existing test only covers the numeric type (`csvField(-5)`), which bypasses the string check, so this path is untested.

=== END OF REMARKS ===
