# Judge input item-098

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-098.json. Use only this file and the rubric.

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


## File: 'src/api/checkout-route.ts'

@@ -1,8 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireAuth } from '../auth/middleware'
3  import { checkout } from '../checkout/checkout'
4 +import { CheckoutError } from '../checkout/errors'
5  import { orders } from '../orders/repository'
6  
7  export const router = Router()
8  
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
 import { checkout } from '../checkout/checkout'
-import { OutOfStockError, PaymentDeclinedError } from '../checkout/errors'
 import { orders } from '../orders/repository'
 
 export const router = Router()
 

@@ -9,17 +9,17 @@ 
__new hunk__
9  router.post('/orders/:id/checkout', requireAuth, async (req, res, next) => {
10    try {
11      const order = await orders.get(req.user.tenantId, req.params.id)
12      if (!order) {
13        return res.status(404).json({ error: 'not_found' })
14      }
15      return res.json(await checkout(order))
16    } catch (error) {
17 +    if (error instanceof CheckoutError && error.outOfStock) {
18 +      return res.status(409).json({ error: 'out_of_stock', sku: error.outOfStock.sku })
19      }
20 +    if (error instanceof CheckoutError && error.declined) {
21 +      return res.status(402).json({ error: 'payment_declined', reason: error.declined.reason })
22      }
23      return next(error)
24    }
25  })
__old hunk__
 router.post('/orders/:id/checkout', requireAuth, async (req, res, next) => {
   try {
     const order = await orders.get(req.user.tenantId, req.params.id)
     if (!order) {
       return res.status(404).json({ error: 'not_found' })
     }
     return res.json(await checkout(order))
   } catch (error) {
-    if (error instanceof OutOfStockError) {
-      return res.status(409).json({ error: 'out_of_stock', sku: error.sku })
     }
-    if (error instanceof PaymentDeclinedError) {
-      return res.status(402).json({ error: 'payment_declined', reason: error.reason })
     }
     return next(error)
   }
 })


## File: 'src/checkout/checkout.ts'

@@ -1,11 +1,12 @@ 
__new hunk__
1 +import { chargeCustomer } from '../payments'
2  import { releaseStock, reserveStock } from '../inventory'
3  import { createShipment } from '../shipping'
4 +import { logger } from '../logger'
5  import { orders } from '../orders/repository'
6  import { Order } from '../orders/types'
7 +import { CheckoutError } from './errors'
8 +import { startTimer } from './timing'
9  
10  export interface CheckoutResult {
11    orderId: string
12    paymentId: string
__old hunk__
-import { chargeCustomer, refundPayment } from '../payments'
 import { releaseStock, reserveStock } from '../inventory'
 import { createShipment } from '../shipping'
 import { orders } from '../orders/repository'
 import { Order } from '../orders/types'
-import { Payment } from '../payments/types'
-import { Shipment } from '../shipping/types'
 
 export interface CheckoutResult {
   orderId: string
   paymentId: string

@@ -12,23 +13,21 @@ export interface CheckoutResult {
__new hunk__
13    trackingCode: string
14  }
15  
16  export async function checkout(order: Order): Promise<CheckoutResult> {
17 +  const timer = startTimer('checkout', { orderId: order.id, lines: order.lines.length })
18    try {
19 +    const [, payment, shipment] = await Promise.all([
20 +      reserveStock(order.id, order.lines),
21 +      chargeCustomer(order),
22 +      createShipment(order),
23 +    ])
24 +    await orders.markPaid(order.id, payment.id, shipment.trackingCode)
25 +    timer.stop('ok')
26 +    return { orderId: order.id, paymentId: payment.id, trackingCode: shipment.trackingCode }
27    } catch (error) {
28 +    timer.stop('failed')
29 +    logger.error({ orderId: order.id, err: error }, 'checkout failed')
30      await releaseStock(order.id)
31 +    throw new CheckoutError(order.id, error)
32    }
33  }
__old hunk__
   trackingCode: string
 }
 
 export async function checkout(order: Order): Promise<CheckoutResult> {
-  await reserveStock(order.id, order.lines)
-  let payment: Payment
   try {
-    payment = await chargeCustomer(order)
   } catch (error) {
     await releaseStock(order.id)
-    throw error
   }
-  let shipment: Shipment
-  try {
-    shipment = await createShipment(order)
-  } catch (error) {
-    await refundPayment(payment.id)
-    await releaseStock(order.id)
-    throw error
-  }
-  await orders.markPaid(order.id, payment.id, shipment.trackingCode)
-  return { orderId: order.id, paymentId: payment.id, trackingCode: shipment.trackingCode }
 }


## File: 'src/checkout/errors.ts'

@@ -11,9 +11,29 @@ 
__new hunk__
11  export class PaymentDeclinedError extends Error {
12    readonly reason: string
13  
14    constructor(reason: string) {
15      super(`payment declined: ${reason}`)
16      this.name = 'PaymentDeclinedError'
17      this.reason = reason
18    }
19  }
20 +
21 +export class CheckoutError extends Error {
22 +  readonly orderId: string
23 +  readonly cause: unknown
24 +
25 +  constructor(orderId: string, cause: unknown) {
26 +    super(`checkout failed for order ${orderId}`)
27 +    this.name = 'CheckoutError'
28 +    this.orderId = orderId
29 +    this.cause = cause
30 +  }
31 +
32 +  get outOfStock(): OutOfStockError | null {
33 +    return this.cause instanceof OutOfStockError ? this.cause : null
34 +  }
35 +
36 +  get declined(): PaymentDeclinedError | null {
37 +    return this.cause instanceof PaymentDeclinedError ? this.cause : null
38 +  }
39 +}


## File: 'src/checkout/timing.ts'

@@ -0,0 +1,14 @@
__new hunk__
1 +import { logger } from '../logger'
2 +
3 +export type Outcome = 'ok' | 'failed'
4 +
5 +export function startTimer(name: string, fields: Record<string, unknown> = {}) {
6 +  const started = process.hrtime.bigint()
7 +  return {
8 +    stop(outcome: Outcome): number {
9 +      const ms = Number(process.hrtime.bigint() - started) / 1e6
10 +      logger.info({ ...fields, name, outcome, ms: Math.round(ms) }, 'timing')
11 +      return ms
12 +    },
13 +  }
14 +}


## File: 'test/checkout/checkout.test.ts'

@@ -0,0 +1,62 @@
__new hunk__
1 +import { checkout } from '../../src/checkout/checkout'
2 +import { CheckoutError, OutOfStockError, PaymentDeclinedError } from '../../src/checkout/errors'
3 +import { chargeCustomer } from '../../src/payments'
4 +import { releaseStock, reserveStock } from '../../src/inventory'
5 +import { createShipment } from '../../src/shipping'
6 +import { orders } from '../../src/orders/repository'
7 +
8 +jest.mock('../../src/payments', () => ({ chargeCustomer: jest.fn() }))
9 +jest.mock('../../src/inventory', () => ({ reserveStock: jest.fn(), releaseStock: jest.fn() }))
10 +jest.mock('../../src/shipping', () => ({ createShipment: jest.fn() }))
11 +jest.mock('../../src/orders/repository', () => ({ orders: { markPaid: jest.fn() } }))
12 +jest.mock('../../src/logger', () => ({ logger: { info: jest.fn(), error: jest.fn() } }))
13 +
14 +const order = {
15 +  id: 'ord_100',
16 +  tenantId: 't1',
17 +  lines: [
18 +    { sku: 'A-1', qty: 2 },
19 +    { sku: 'B-7', qty: 1 },
20 +  ],
21 +} as any
22 +
23 +beforeEach(() => {
24 +  jest.resetAllMocks()
25 +  ;(reserveStock as jest.Mock).mockResolvedValue(undefined)
26 +  ;(releaseStock as jest.Mock).mockResolvedValue(undefined)
27 +  ;(chargeCustomer as jest.Mock).mockResolvedValue({ id: 'pay_1' })
28 +  ;(createShipment as jest.Mock).mockResolvedValue({ trackingCode: 'TRK-1' })
29 +})
30 +
31 +describe('checkout', () => {
32 +  it('reserves, charges, ships and marks the order paid', async () => {
33 +    const result = await checkout(order)
34 +    expect(result).toEqual({ orderId: 'ord_100', paymentId: 'pay_1', trackingCode: 'TRK-1' })
35 +    expect(reserveStock).toHaveBeenCalledWith('ord_100', order.lines)
36 +    expect(orders.markPaid).toHaveBeenCalledWith('ord_100', 'pay_1', 'TRK-1')
37 +    expect(releaseStock).not.toHaveBeenCalled()
38 +  })
39 +
40 +  it('wraps an out of stock failure and releases the reservation', async () => {
41 +    ;(reserveStock as jest.Mock).mockRejectedValue(new OutOfStockError('B-7'))
42 +    await expect(checkout(order)).rejects.toBeInstanceOf(CheckoutError)
43 +    const error = await checkout(order).catch((e) => e)
44 +    expect(error.outOfStock?.sku).toBe('B-7')
45 +    expect(releaseStock).toHaveBeenCalledWith('ord_100')
46 +    expect(orders.markPaid).not.toHaveBeenCalled()
47 +  })
48 +
49 +  it('wraps a declined payment', async () => {
50 +    ;(chargeCustomer as jest.Mock).mockRejectedValue(new PaymentDeclinedError('insufficient_funds'))
51 +    const error = await checkout(order).catch((e) => e)
52 +    expect(error).toBeInstanceOf(CheckoutError)
53 +    expect(error.declined?.reason).toBe('insufficient_funds')
54 +    expect(releaseStock).toHaveBeenCalledWith('ord_100')
55 +  })
56 +
57 +  it('does not mark the order paid when shipping fails', async () => {
58 +    ;(createShipment as jest.Mock).mockRejectedValue(new Error('carrier down'))
59 +    await expect(checkout(order)).rejects.toBeInstanceOf(CheckoutError)
60 +    expect(orders.markPaid).not.toHaveBeenCalled()
61 +  })
62 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (19) ===

--- R01 ---
file: src/checkout/checkout.ts
lines: 30
header: Wrong Release
content:
`reserveStock` was moved inside the try block, so when it rejects (e.g. `OutOfStockError`) the catch still calls `releaseStock(order.id)`. That releases a reservation that was never created for this order, which can drop stock held by another concurrent checkout of the same order or corrupt inventory counters. The release should only happen once the reservation actually succeeded.

--- R02 ---
file: test/checkout/checkout.test.ts
lines: 42-43
header: Duplicate Invocation
content:
The out-of-stock test calls `checkout(order)` twice: once for the `rejects.toBeInstanceOf` assertion and again to capture the error. This runs the whole flow twice, so `reserveStock`/`releaseStock` are invoked twice and any future call-count assertion in this test would be off by one, while the current assertions still pass. Capture the rejection once and assert on it.

--- R03 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Concurrent charge/ship before stock reservation
content:
reserveStock, chargeCustomer and createShipment now run in parallel via Promise.all. If reserveStock rejects (e.g. out of stock), the other promises are not cancelled: chargeCustomer may still charge the customer and createShipment may still create a shipment, and the catch block only releases stock and wraps the error - no refund or shipment cancellation. The old sequential flow guaranteed payment only happened after reservation succeeded.

--- R04 ---
file: src/checkout/checkout.ts
lines: 27-32
header: releaseStock on Failed Reservation
content:
In the old code, `reserveStock` was called outside the `try` block, so a rejection there would propagate without triggering cleanup. In the new code, `reserveStock` is inside the `try` block of `Promise.all`, so if it rejects, the `catch` block still calls `await releaseStock(order.id)` even though no reservation was ever made. Depending on the `releaseStock` implementation, this could throw an error or produce an unexpected state (e.g. releasing a reservation belonging to a different concurrent request).

--- R05 ---
file: src/checkout/checkout.ts
lines: 30
header: Possible Bug
content:
The `releaseStock` call in the error handler does not await the promise. This could lead to stock not being released properly if the `releaseStock` function is asynchronous, causing inventory inconsistencies.

--- R06 ---
file: src/checkout/checkout.ts
lines: 27-31
header: Possible Bug
content:
The error handler does not distinguish between different types of errors. It wraps all errors in a `CheckoutError`, which might hide important error details and make debugging harder.

--- R07 ---
file: test/checkout/checkout.test.ts
lines: 42-44
header: Double checkout invocation in test
content:
In the out-of-stock test, checkout(order) is awaited once in expect(...).rejects and then again in the next line to capture the error. The second call re-runs reserveStock/releaseStock and can produce a different result, making the assertion unreliable and the test misleading.

--- R08 ---
file: src/checkout/checkout.ts
lines: 19-26
header: Missing Refund
content:
Running `reserveStock`, `chargeCustomer` and `createShipment` concurrently removes the compensation path that existed before. `refundPayment` is no longer imported or called, so when `createShipment` (or `orders.markPaid`) rejects after `chargeCustomer` has already resolved, the customer stays charged while the order is never marked paid and no refund or shipment cancellation happens. In addition, because all three start at once, an `OutOfStockError` from `reserveStock` still lets the charge and the shipment run to completion for an order that cannot be fulfilled; only stock is released. `releaseStock` can also run while `createShipment` is still in flight, so a shipment may be created after inventory was released. Restore the ordered flow (reserve, then charge, then ship) and refund on shipment failure; `refundPayment` needs to be re-imported from `../payments`.

--- R09 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Concurrent failure race
content:
`reserveStock`, `chargeCustomer`, and `createShipment` now run simultaneously via `Promise.all`. The catch block starts as soon as any operation rejects, while the other two keep running to completion. Scenario: payment is declined while `reserveStock` is still in flight — `releaseStock` executes before the reservation lands, so the reservation that then succeeds is never released and leaks; sibling charges or shipments can also finish after the `CheckoutError` is thrown, leaving side effects attached to a failed order. The previous sequential ordering guaranteed cleanup ran only after earlier steps settled.

--- R10 ---
file: src/checkout/checkout.ts
lines: 27-32
header: Missing Refund
content:
The compensation logic was dropped. Previously a shipment failure triggered `refundPayment(payment.id)`; now the catch block only releases stock. Because `chargeCustomer` runs in the same `Promise.all`, any failure after the charge succeeds (shipment creation error, or `orders.markPaid` failing) leaves the customer charged with no refund and no shipment. This is a money-losing path on any transient carrier or database error.

--- R11 ---
file: src/checkout/checkout.ts
lines: 27-32
header: Missing Payment Refund
content:
The old sequential flow explicitly called `refundPayment(payment.id)` when `createShipment` failed after a successful charge. The new parallel flow removes that call entirely (the `refundPayment` import is also dropped). Because all three operations now run concurrently via `Promise.all`, a realistic scenario is: `chargeCustomer` succeeds, `createShipment` fails (e.g. carrier outage), and the catch block only calls `releaseStock` — the customer is charged but the order is never completed and the payment is never refunded. The catch block cannot access the `payment` object because the `Promise.all` destructuring never resolved, so a fix requires restructuring (e.g. `Promise.allSettled` to inspect which operations fulfilled before deciding whether to refund).

--- R12 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Unordered Side Effects
content:
Running `reserveStock`, `chargeCustomer` and `createShipment` concurrently means the shipment is created before stock availability or payment authorization is known. If `reserveStock` rejects with out-of-stock or `chargeCustomer` rejects with a decline, `createShipment` keeps running and produces a tracking code for an order that was never paid or reserved, and nothing cancels it. These steps should be sequenced (or the shipment explicitly cancelled on failure).

--- R13 ---
file: test/checkout/checkout.test.ts
lines: 42-44
header: Duplicate Invocation
content:
The out-of-stock test calls `checkout(order)` twice: once for the `rejects` assertion and again to capture the error. This doubles the mock call counts and makes the assertions depend on a second, independent execution rather than the one being asserted. Capture the rejection once and assert on it.

--- R14 ---
file: src/checkout/checkout.ts
lines: 19-31
header: Payment not refunded on shipment failure
content:
The old code refunded the payment via refundPayment(payment.id) when createShipment failed; the new code drops that entirely. If shipping fails after chargeCustomer succeeds, the customer is charged but the order is never marked paid and the payment is never refunded. The new test 'does not mark the order paid when shipping fails' only asserts markPaid is not called, so this regression is not caught.

--- R15 ---
file: src/checkout/checkout.ts
lines: 27-32
header: releaseStock failure masks original error
content:
In the catch block, releaseStock is awaited before throwing the CheckoutError. If releaseStock itself rejects, the original checkout error (e.g. OutOfStockError) is swallowed and the route will see a raw releaseStock error instead of a CheckoutError, so the 409/402 mapping in checkout-route.ts no longer applies.

--- R16 ---
file: src/checkout/checkout.ts
lines: 19-32
header: Missing Payment Refund
content:
The old code called `refundPayment(payment.id)` when `createShipment` failed after a successful charge. The new code removes `refundPayment` from the imports and the catch block only calls `releaseStock`. Because `chargeCustomer` and `createShipment` now run in parallel via `Promise.all`, a scenario exists where the payment is successfully charged but the checkout ultimately fails (e.g. `createShipment` rejects, or `reserveStock` rejects after the charge completes). In that case the customer's payment is never refunded, leaving them charged for an order that was not fulfilled.

--- R17 ---
file: src/checkout/checkout.ts
lines: 19-32
header: Missing refund
content:
The refactor removed the previous `refundPayment(payment.id)` call, so a customer is charged and never refunded when a step after payment fails. The previous implementation refunded the payment whenever shipment creation failed; the new catch block only releases stock. Scenario: payment is processed, then shipment creation fails (e.g., carrier API error) — the order surfaces as failed while the customer keeps the charge with no refund. The same gap applies when `orders.markPaid` fails after a successful charge and shipment.

--- R18 ---
file: src/checkout/checkout.ts
lines: 16-32
header: Incomplete Error Handling for Parallel Operations
content:
When operations run in parallel via Promise.all, partial failures leave inconsistent state. If chargeCustomer succeeds but createShipment fails, the payment is not refunded. If reserveStock succeeds but chargeCustomer fails, stock is released but this may not be sufficient cleanup. The old sequential approach had explicit cleanup for each failure point.

--- R19 ---
file: src/checkout/checkout.ts
lines: 16-32
header: Missing Refund on Payment Failure
content:
When payment succeeds but shipping fails, the payment is not refunded. The old code had explicit refund logic in the shipping failure case, but the new code only releases stock without refunding the charged payment. This could lead to customers being charged for orders that never complete.

=== END OF REMARKS ===
