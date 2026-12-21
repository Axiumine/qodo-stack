# Judge input item-225

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-225.json. Use only this file and the rubric.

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


## File: 'src/orders/api.ts'

@@ -9,15 +9,49 @@ 
__new hunk__
9  export interface OrderLine {
10    sku: string
11    quantity: number
12  }
13  
14 +export class HttpError extends Error {
15 +  constructor(
16 +    readonly status: number,
17 +    message: string,
18 +  ) {
19 +    super(message)
20 +    this.name = 'HttpError'
21    }
22 +}
23 +
24 +const RETRY_DELAYS_MS = [300, 1000]
25 +
26 +function isRetryable(error: unknown): boolean {
27 +  return error instanceof TypeError || (error instanceof HttpError && error.status >= 500)
28 +}
29 +
30 +const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
31 +
32 +export async function withRetry<T>(load: () => Promise<T>): Promise<T> {
33 +  for (let attempt = 0; ; attempt++) {
34 +    try {
35 +      return await load()
36 +    } catch (error) {
37 +      const delay = RETRY_DELAYS_MS[attempt]
38 +      if (delay === undefined || !isRetryable(error)) {
39 +        throw error
40 +      }
41 +      await sleep(delay)
42 +    }
43 +  }
44 +}
45 +
46 +export async function fetchProducts(): Promise<Product[]> {
47 +  return withRetry(async () => {
48 +    const response = await apiFetch('/products')
49 +    if (!response.ok) {
50 +      throw new HttpError(response.status, `products request failed with ${response.status}`)
51 +    }
52 +    return (await response.json()) as Product[]
53 +  })
54  }
55  
56  export async function createOrder(lines: OrderLine[], note: string): Promise<{ id: string }> {
57    const response = await apiFetch('/orders', {
__old hunk__
 export interface OrderLine {
   sku: string
   quantity: number
 }
 
-export async function fetchProducts(): Promise<Product[]> {
-  const response = await apiFetch('/products')
-  if (!response.ok) {
-    throw new Error(`products request failed with ${response.status}`)
   }
-  return (await response.json()) as Product[]
 }
 
 export async function createOrder(lines: OrderLine[], note: string): Promise<{ id: string }> {
   const response = await apiFetch('/orders', {


## File: 'src/orders/cart.test.ts'

@@ -0,0 +1,71 @@
__new hunk__
1 +import { cartTotalCents, formatCents, removeLine, setLine, toOrderLines } from './cart'
2 +import { parseQuantity } from './quantity'
3 +import { HttpError, withRetry } from './api'
4 +
5 +jest.mock('../api/client', () => ({ apiFetch: jest.fn() }))
6 +
7 +const products = [
8 +  { sku: 'A-1', name: 'Apples', priceCents: 249 },
9 +  { sku: 'B-2', name: 'Bread', priceCents: 1999 },
10 +]
11 +
12 +describe('parseQuantity', () => {
13 +  it('accepts one to three digits', () => {
14 +    expect(parseQuantity('3')).toBe(3)
15 +    expect(parseQuantity(' 012 ')).toBe(12)
16 +    expect(parseQuantity('999')).toBe(999)
17 +    expect(parseQuantity('0')).toBe(0)
18 +  })
19 +
20 +  it('rejects everything else', () => {
21 +    for (const text of ['', '1000', '-1', '1.5', '1e3', '0x10', 'abc']) {
22 +      expect(parseQuantity(text)).toBeNull()
23 +    }
24 +  })
25 +})
26 +
27 +describe('cart lines', () => {
28 +  it('sets and removes lines without touching the previous object', () => {
29 +    const empty = {}
30 +    const one = setLine(empty, 'A-1', 2)
31 +    const two = setLine(one, 'B-2', 1)
32 +    const back = removeLine(two, 'A-1')
33 +    expect(empty).toEqual({})
34 +    expect(two).toEqual({ 'A-1': 2, 'B-2': 1 })
35 +    expect(back).toEqual({ 'B-2': 1 })
36 +  })
37 +
38 +  it('totals integer cents and formats them for display', () => {
39 +    const total = cartTotalCents({ 'A-1': 3, 'B-2': 2 }, products)
40 +    expect(total).toBe(4745)
41 +    expect(formatCents(total)).toBe('€47.45')
42 +    expect(formatCents(10)).toBe('€0.10')
43 +  })
44 +
45 +  it('turns the cart into order lines', () => {
46 +    expect(toOrderLines({ 'A-1': 3 })).toEqual([{ sku: 'A-1', quantity: 3 }])
47 +  })
48 +})
49 +
50 +describe('withRetry', () => {
51 +  beforeEach(() => jest.useFakeTimers())
52 +  afterEach(() => jest.useRealTimers())
53 +
54 +  it('retries server errors and network failures, then gives up', async () => {
55 +    const load = jest.fn()
56 +    load
57 +      .mockRejectedValueOnce(new TypeError('Network request failed'))
58 +      .mockRejectedValueOnce(new HttpError(503, 'busy'))
59 +      .mockResolvedValueOnce('ok')
60 +    const result = withRetry(load)
61 +    await jest.runAllTimersAsync()
62 +    await expect(result).resolves.toBe('ok')
63 +    expect(load).toHaveBeenCalledTimes(3)
64 +  })
65 +
66 +  it('does not retry client errors', async () => {
67 +    const load = jest.fn().mockRejectedValue(new HttpError(404, 'gone'))
68 +    await expect(withRetry(load)).rejects.toThrow('gone')
69 +    expect(load).toHaveBeenCalledTimes(1)
70 +  })
71 +})


## File: 'src/orders/cart.ts'

@@ -0,0 +1,30 @@
__new hunk__
1 +import type { OrderLine, Product } from './api'
2 +
3 +export type CartLines = Readonly<Record<string, number>>
4 +
5 +export function setLine(lines: CartLines, sku: string, quantity: number): CartLines {
6 +  return { ...lines, [sku]: quantity }
7 +}
8 +
9 +export function removeLine(lines: CartLines, sku: string): CartLines {
10 +  const next: Record<string, number> = { ...lines }
11 +  delete next[sku]
12 +  return next
13 +}
14 +
15 +export function cartTotalCents(lines: CartLines, products: readonly Product[]): number {
16 +  const prices = new Map(products.map((product) => [product.sku, product.priceCents]))
17 +  let total = 0
18 +  for (const [sku, quantity] of Object.entries(lines)) {
19 +    total += (prices.get(sku) ?? 0) * quantity
20 +  }
21 +  return total
22 +}
23 +
24 +export function formatCents(cents: number): string {
25 +  return `€${(cents / 100).toFixed(2)}`
26 +}
27 +
28 +export function toOrderLines(lines: CartLines): OrderLine[] {
29 +  return Object.entries(lines).map(([sku, quantity]) => ({ sku, quantity }))
30 +}


## File: 'src/orders/quantity.ts'

@@ -0,0 +1,11 @@
__new hunk__
1 +const QUANTITY_PATTERN = /^\d{1,3}$/
2 +
3 +export const MAX_QUANTITY = 999
4 +
5 +export function parseQuantity(text: string): number | null {
6 +  const trimmed = text.trim()
7 +  if (!QUANTITY_PATTERN.test(trimmed)) {
8 +    return null
9 +  }
10 +  return Number(trimmed)
11 +}


## File: 'src/screens/OrderFormScreen.tsx'

@@ -0,0 +1,118 @@
__new hunk__
1 +import React, { useEffect, useState } from 'react'
2 +import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
3 +import { createOrder, fetchProducts } from '../orders/api'
4 +import type { Product } from '../orders/api'
5 +import { cartTotalCents, formatCents, removeLine, setLine, toOrderLines } from '../orders/cart'
6 +import type { CartLines } from '../orders/cart'
7 +import { parseQuantity } from '../orders/quantity'
8 +
9 +export function OrderFormScreen({ onPlaced }: { onPlaced: (orderId: string) => void }) {
10 +  const [products, setProducts] = useState<Product[]>([])
11 +  const [loadError, setLoadError] = useState<string | null>(null)
12 +  const [lines, setLines] = useState<CartLines>({})
13 +  const [quantityText, setQuantityText] = useState<Record<string, string>>({})
14 +  const [note, setNote] = useState('')
15 +  const [submitting, setSubmitting] = useState(false)
16 +  const [submitError, setSubmitError] = useState<string | null>(null)
17 +
18 +  useEffect(() => {
19 +    let cancelled = false
20 +    fetchProducts()
21 +      .then((items) => {
22 +        if (!cancelled) {
23 +          setProducts(items)
24 +        }
25 +      })
26 +      .catch(() => {
27 +        if (!cancelled) {
28 +          setLoadError('Could not load the products')
29 +        }
30 +      })
31 +    return () => {
32 +      cancelled = true
33 +    }
34 +  }, [])
35 +
36 +  const changeQuantity = (sku: string, text: string) => {
37 +    setQuantityText((previous) => ({ ...previous, [sku]: text }))
38 +    const quantity = parseQuantity(text)
39 +    setLines((previous) =>
40 +      quantity === null || quantity === 0 ? removeLine(previous, sku) : setLine(previous, sku, quantity),
41 +    )
42 +  }
43 +
44 +  const hasInvalid = Object.values(quantityText).some((text) => text.trim() !== '' && parseQuantity(text) === null)
45 +  const canSubmit = Object.keys(lines).length > 0 && !hasInvalid
46 +  const total = cartTotalCents(lines, products)
47 +
48 +  const submit = async () => {
49 +    setSubmitting(true)
50 +    setSubmitError(null)
51 +    try {
52 +      const order = await createOrder(toOrderLines(lines), note.trim())
53 +      onPlaced(order.id)
54 +    } catch {
55 +      setSubmitError('The order could not be placed, try again')
56 +    } finally {
57 +      setSubmitting(false)
58 +    }
59 +  }
60 +
61 +  if (loadError) {
62 +    return <Text style={styles.error}>{loadError}</Text>
63 +  }
64 +
65 +  return (
66 +    <View style={styles.container}>
67 +      <FlatList
68 +        data={products}
69 +        keyExtractor={(product) => product.sku}
70 +        renderItem={({ item }) => (
71 +          <View style={styles.row}>
72 +            <View style={styles.product}>
73 +              <Text style={styles.name}>{item.name}</Text>
74 +              <Text style={styles.price}>{formatCents(item.priceCents)}</Text>
75 +            </View>
76 +            <TextInput
77 +              style={styles.quantity}
78 +              keyboardType="number-pad"
79 +              maxLength={3}
80 +              value={quantityText[item.sku] ?? ''}
81 +              onChangeText={(text: string) => changeQuantity(item.sku, text)}
82 +              placeholder="0"
83 +            />
84 +          </View>
85 +        )}
86 +      />
87 +      <TextInput style={styles.note} value={note} onChangeText={setNote} placeholder="Note for the warehouse" />
88 +      {hasInvalid ? <Text style={styles.error}>Quantities must be whole numbers up to 999</Text> : null}
89 +      {submitError ? <Text style={styles.error}>{submitError}</Text> : null}
90 +      <Pressable
91 +        accessibilityRole="button"
92 +        style={[styles.submit, !canSubmit && styles.disabled]}
93 +        disabled={!canSubmit}
94 +        onPress={() => void submit()}
95 +      >
96 +        {submitting ? (
97 +          <ActivityIndicator color="#ffffff" />
98 +        ) : (
99 +          <Text style={styles.submitText}>Place order · {formatCents(total)}</Text>
100 +        )}
101 +      </Pressable>
102 +    </View>
103 +  )
104 +}
105 +
106 +const styles = StyleSheet.create({
107 +  container: { flex: 1, padding: 16 },
108 +  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8 },
109 +  product: { flex: 1 },
110 +  name: { fontSize: 16 },
111 +  price: { color: '#666' },
112 +  quantity: { width: 56, borderWidth: 1, borderColor: '#ccc', borderRadius: 6, padding: 6, textAlign: 'center' },
113 +  note: { borderWidth: 1, borderColor: '#ccc', borderRadius: 6, padding: 8, marginVertical: 12 },
114 +  error: { color: '#b00020', marginBottom: 8 },
115 +  submit: { backgroundColor: '#1f6feb', borderRadius: 8, padding: 14, alignItems: 'center' },
116 +  disabled: { opacity: 0.5 },
117 +  submitText: { color: '#ffffff', fontWeight: '600' },
118 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/screens/OrderFormScreen.tsx
lines: 92-94
header: Duplicate Orders
content:
The submit button is only disabled by `canSubmit`, which stays true while a request is in flight (`submitting` only swaps the label for an `ActivityIndicator`). Tapping the button again before `createOrder` resolves fires a second POST to `/orders`, so a double tap or an impatient user on a slow network creates duplicate orders. Include `submitting` in the disabled condition (and optionally early-return in `submit` when `submitting` is true).

--- R02 ---
file: src/screens/OrderFormScreen.tsx
lines: 45
header: Duplicate Orders
content:
The submit button is only disabled by `canSubmit`, which ignores `submitting`. While `createOrder` is in flight the button stays enabled, so a second tap on a slow connection calls `submit` again and places a duplicate order. `createOrder` is not idempotent here.

--- R03 ---
file: src/orders/api.ts
lines: 26-28
header: Broad TypeError catch
content:
`isRetryable` treats every `TypeError` as retryable, not just network-originated ones. `withRetry` is exported and generic, so if a future caller passes a function that throws a `TypeError` due to a programming bug (e.g. calling a method on `undefined`), it will be silently retried up to two extra times before surfacing, delaying error reporting by ~1.3 s and potentially repeating side effects. In the current codebase it is only used with `fetchProducts`, so the risk is limited, but the exported API invites misuse.

--- R04 ---
file: src/screens/OrderFormScreen.tsx
lines: 45
header: Double Submission
content:
The submit button is not disabled while an order request is in flight. `canSubmit` only checks that lines exist and quantities are valid, so a user who taps "Place order" and taps again before the first `createOrder` call resolves will trigger a second `createOrder`, potentially creating a duplicate order. The `submitting` state is set but never consulted in the disabled condition.

--- R05 ---
file: src/orders/cart.ts
lines: 16
header: Type Error
content:
The callback passed to `map` returns an array literal, so TypeScript infers `(string | number)[][]`, which is not assignable to the `Map` constructor's `readonly (readonly [K, V])[]` parameter. This fails to compile under `tsc`. Annotate the tuple with `as const` (or type the callback return explicitly) so the entries are inferred as `[string, number]`.

--- R06 ---
file: src/screens/OrderFormScreen.tsx
lines: 45
header: Duplicate Order Submit
content:
`canSubmit` does not take `submitting` into account, so the submit `Pressable` stays enabled while `createOrder` is in flight. The spinner replaces the label but the button still accepts presses. A double tap, or a tap on a slow network, calls `submit()` again and posts the same order twice. `createOrder` is not idempotent and there is no other guard. Disable the button while `submitting` is true.

=== END OF REMARKS ===
