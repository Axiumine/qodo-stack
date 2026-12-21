# Judge input item-179

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-179.json. Use only this file and the rubric.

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


## File: 'src/api/payments.ts'

@@ -3,8 +3,11 @@ 
__new hunk__
3  export interface PaymentIntent {
4    id: string
5    redirectUrl: string
6  }
7  
8  export async function createPaymentIntent(amountCents: number, currency: string): Promise<PaymentIntent> {
9 +  if (amountCents <= 0) {
10 +    throw new Error('Nothing to pay')
11 +  }
12    return http.post<PaymentIntent>('/payments/intents', { amount_cents: amountCents, currency })
13  }


## File: 'src/stores/cart.test.ts'

@@ -0,0 +1,58 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import { createPinia, setActivePinia } from 'pinia'
3 +import { MAX_QUANTITY, useCartStore } from './cart'
4 +
5 +describe('cart store', () => {
6 +  beforeEach(() => {
7 +    setActivePinia(createPinia())
8 +  })
9 +
10 +  it('adds products and counts quantities', () => {
11 +    const cart = useCartStore()
12 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
13 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
14 +    cart.add({ id: 'p2', name: 'Lamp', price: 39.9 })
15 +    expect(cart.itemCount).toBe(3)
16 +    expect(cart.total).toBeCloseTo(56.9)
17 +  })
18 +
19 +  it('sorts by name without reordering the stored items', () => {
20 +    const cart = useCartStore()
21 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
22 +    cart.add({ id: 'p2', name: 'Lamp', price: 39.9 })
23 +    expect(cart.sortedItems.map((item) => item.name)).toEqual(['Lamp', 'Mug'])
24 +    expect(cart.items.map((item) => item.name)).toEqual(['Mug', 'Lamp'])
25 +  })
26 +
27 +  it('sets a quantity and removes the line at zero', () => {
28 +    const cart = useCartStore()
29 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
30 +    cart.setQuantity('p1', 4)
31 +    expect(cart.items[0]?.quantity).toBe(4)
32 +    cart.setQuantity('p1', 0)
33 +    expect(cart.items).toEqual([])
34 +  })
35 +
36 +  it('refuses quantities outside the allowed range', () => {
37 +    const cart = useCartStore()
38 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
39 +    expect(() => cart.setQuantity('p1', MAX_QUANTITY + 1)).toThrow(RangeError)
40 +    expect(() => cart.setQuantity('p1', 1.5)).toThrow(RangeError)
41 +    expect(() => cart.setQuantity('p1', -1)).toThrow(RangeError)
42 +  })
43 +
44 +  it('caps repeated adds at the maximum quantity', () => {
45 +    const cart = useCartStore()
46 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
47 +    cart.setQuantity('p1', MAX_QUANTITY)
48 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
49 +    expect(cart.items[0]?.quantity).toBe(MAX_QUANTITY)
50 +  })
51 +
52 +  it('clears the cart', () => {
53 +    const cart = useCartStore()
54 +    cart.add({ id: 'p1', name: 'Mug', price: 8.5 })
55 +    cart.clear()
56 +    expect(cart.itemCount).toBe(0)
57 +  })
58 +})


## File: 'src/stores/cart.ts'

@@ -3,21 +3,28 @@ 
__new hunk__
3  export interface CartItem {
4    productId: string
5    name: string
6    // unit price in euros, as returned by /products
7    price: number
8    quantity: number
9  }
10  
11 +export const MAX_QUANTITY = 99
12 +
13  export const useCartStore = defineStore('cart', {
14    state: () => ({
15      items: [] as CartItem[],
16    }),
17 +  getters: {
18 +    sortedItems: (state): CartItem[] => [...state.items].sort((a, b) => a.name.localeCompare(b.name)),
19 +    itemCount: (state): number => state.items.reduce((count, item) => count + item.quantity, 0),
20 +    total: (state): number => state.items.reduce((sum, item) => sum + item.price * item.quantity, 0),
21 +  },
22    actions: {
23      add(product: { id: string; name: string; price: number }) {
24        const existing = this.items.find((item) => item.productId === product.id)
25        if (existing) {
26 +        existing.quantity = Math.min(existing.quantity + 1, MAX_QUANTITY)
27        } else {
28          this.items.push({ productId: product.id, name: product.name, price: product.price, quantity: 1 })
29        }
30      },
__old hunk__
 export interface CartItem {
   productId: string
   name: string
   // unit price in euros, as returned by /products
   price: number
   quantity: number
 }
 
 export const useCartStore = defineStore('cart', {
   state: () => ({
     items: [] as CartItem[],
   }),
   actions: {
     add(product: { id: string; name: string; price: number }) {
       const existing = this.items.find((item) => item.productId === product.id)
       if (existing) {
-        existing.quantity += 1
       } else {
         this.items.push({ productId: product.id, name: product.name, price: product.price, quantity: 1 })
       }
     },

@@ -24,5 +31,21 @@ export const useCartStore = defineStore('cart', {
__new hunk__
31      remove(productId: string) {
32        this.items = this.items.filter((item) => item.productId !== productId)
33      },
34 +    setQuantity(productId: string, quantity: number) {
35 +      if (!Number.isInteger(quantity) || quantity < 0 || quantity > MAX_QUANTITY) {
36 +        throw new RangeError(`quantity must be an integer between 0 and ${MAX_QUANTITY}`)
37 +      }
38 +      if (quantity === 0) {
39 +        this.remove(productId)
40 +        return
41 +      }
42 +      const item = this.items.find((entry) => entry.productId === productId)
43 +      if (item) {
44 +        item.quantity = quantity
45 +      }
46 +    },
47 +    clear() {
48 +      this.items = []
49 +    },
50    },
51  })


## File: 'src/utils/money.ts'

@@ -0,0 +1,5 @@
__new hunk__
1 +const euro = new Intl.NumberFormat('en-IE', { style: 'currency', currency: 'EUR' })
2 +
3 +export function formatEuro(amount: number): string {
4 +  return euro.format(amount)
5 +}


## File: 'src/components/CartLine.vue'

@@ -0,0 +1,46 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { ref, watch } from 'vue'
3 +import { MAX_QUANTITY, useCartStore, type CartItem } from '../stores/cart'
4 +import { formatEuro } from '../utils/money'
5 +
6 +const QUANTITY_PATTERN = /^\d{1,2}$/
7 +
8 +const props = defineProps<{ item: CartItem }>()
9 +const cart = useCartStore()
10 +const draft = ref(String(props.item.quantity))
11 +const invalid = ref(false)
12 +
13 +watch(
14 +  () => props.item.quantity,
15 +  (quantity) => {
16 +    draft.value = String(quantity)
17 +  },
18 +)
19 +
20 +function commit() {
21 +  const raw = draft.value.trim()
22 +  if (!QUANTITY_PATTERN.test(raw) || Number(raw) > MAX_QUANTITY) {
23 +    invalid.value = true
24 +    return
25 +  }
26 +  invalid.value = false
27 +  cart.setQuantity(props.item.productId, Number(raw))
28 +}
29 +</script>
30 +
31 +<template>
32 +  <li class="cart-line">
33 +    <span class="cart-line__name">{{ item.name }}</span>
34 +    <input
35 +      v-model="draft"
36 +      class="cart-line__qty"
37 +      inputmode="numeric"
38 +      :aria-invalid="invalid"
39 +      :aria-label="`Quantity of ${item.name}`"
40 +      @change="commit"
41 +    />
42 +    <span class="cart-line__price">{{ formatEuro(item.price * item.quantity) }}</span>
43 +    <button type="button" class="cart-line__remove" @click="cart.remove(item.productId)">Remove</button>
44 +    <p v-if="invalid" class="cart-line__hint">Enter a whole number from 0 to {{ MAX_QUANTITY }}.</p>
45 +  </li>
46 +</template>


## File: 'src/views/CheckoutView.vue'

@@ -0,0 +1,41 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { ref } from 'vue'
3 +import CartLine from '../components/CartLine.vue'
4 +import { createPaymentIntent } from '../api/payments'
5 +import { useCartStore } from '../stores/cart'
6 +import { formatEuro } from '../utils/money'
7 +
8 +const cart = useCartStore()
9 +const paying = ref(false)
10 +const error = ref<string | null>(null)
11 +
12 +async function pay() {
13 +  if (paying.value || cart.items.length === 0) {
14 +    return
15 +  }
16 +  paying.value = true
17 +  error.value = null
18 +  try {
19 +    const intent = await createPaymentIntent(cart.total * 100, 'EUR')
20 +    window.location.assign(intent.redirectUrl)
21 +  } catch (err) {
22 +    error.value = err instanceof Error ? err.message : 'The payment could not be started'
23 +    paying.value = false
24 +  }
25 +}
26 +</script>
27 +
28 +<template>
29 +  <section class="checkout">
30 +    <h1>Your cart ({{ cart.itemCount }})</h1>
31 +    <p v-if="cart.items.length === 0" class="checkout__empty">Your cart is empty.</p>
32 +    <ul v-else class="checkout__lines">
33 +      <CartLine v-for="item in cart.sortedItems" :key="item.productId" :item="item" />
34 +    </ul>
35 +    <p class="checkout__total">Total: {{ formatEuro(cart.total) }}</p>
36 +    <button type="button" :disabled="paying || cart.items.length === 0" @click="pay">
37 +      {{ paying ? 'Redirecting…' : 'Pay now' }}
38 +    </button>
39 +    <p v-if="error" class="checkout__error" role="alert">{{ error }}</p>
40 +  </section>
41 +</template>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/views/CheckoutView.vue
lines: 19
header: Possible Bug
content:
`cart.total` is a float sum of euro prices, so multiplying by 100 produces a non-integer number of cents due to binary floating point. For the cart used in the new tests (2 x 8.50 + 39.90) the value sent is `5689.999999999999` instead of `5690`, and the API receives a fractional `amount_cents`. Round the result to whole cents before creating the intent.

--- R02 ---
file: src/api/payments.ts
lines: 9-11
header: Validation Gap
content:
The new guard only rejects values `<= 0`, so `NaN` passes it (`NaN <= 0` is false) and fractional values also pass. If a product price is missing/undefined, `cart.total` becomes `NaN` and the request is sent with `amount_cents: null` (JSON serialisation of NaN), which the backend will either reject with an opaque error or, worse, interpret unexpectedly. Validate that the amount is a finite integer.

--- R03 ---
file: src/views/CheckoutView.vue
lines: 19
header: Floating-point payment amount
content:
`cart.total * 100` can produce a non-integer value due to floating-point arithmetic (e.g. a single item priced at 39.9 yields `39.9 * 100 === 3990.0000000000005`). This non-integer is sent as `amount_cents` to the payment API, which expects a whole number of cents, potentially causing a rejected or incorrect-amount charge. Wrap the multiplication in `Math.round` to guarantee an integer.

--- R04 ---
file: src/views/CheckoutView.vue
lines: 19
header: Fractional Cents
content:
`cart.total` is a floating-point euro sum, and `cart.total * 100` is passed to `createPaymentIntent` without rounding. Many totals do not convert to whole cents. For example, a single item priced `0.57` gives `56.99999999999999`, and `1.15` gives `114.99999999999999`. The request then sends a non-integer `amount_cents`. The payment backend may reject it or truncate it, so the charge can be one cent short. The new guard in `createPaymentIntent` only rejects `<= 0`, so it does not catch this. Round to an integer before calling the API.

--- R05 ---
file: src/views/CheckoutView.vue
lines: 19
header: Floating-point amount
content:
`cart.total * 100` is sent as `amount_cents` without rounding. Prices are fractional euros, so the product is often not an integer. For example, 8.5*2 + 39.9 = 56.9, and 56.9*100 evaluates to 5690.000000000001. A payments API that expects integer minor units may reject the request or charge the wrong amount. The new guard in `createPaymentIntent` only checks `<= 0` and does not catch this. Round to an integer before sending.

=== END OF REMARKS ===
