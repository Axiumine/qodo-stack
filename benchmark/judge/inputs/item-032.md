# Judge input item-032

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-032.json. Use only this file and the rubric.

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
lines: 24
header: Wrong Rollback
content:
`orders.markPaid` is now inside the `try`. If it fails (e.g. a transient database error) after the charge and shipment have succeeded, the catch block releases stock for a shipment that already exists, so those items can be sold again. Previously this failure did not release stock. Keep `markPaid` failures out of the stock-release path and handle them by retrying or reconciling.

--- R02 ---
file: src/checkout/checkout.ts
lines: 24
header: Wrong Rollback
content:
`orders.markPaid` is now inside the `try` that releases stock. If only this write fails, after the customer was charged and the shipment created, `releaseStock` frees inventory that is already being shipped, so it can be sold again. Handle a `markPaid` failure separately, without releasing the stock.

--- R03 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Race Condition
content:
`Promise.all` rejects on the first failure without waiting for the other calls. If the charge or shipment fails while `reserveStock` is still in flight, `releaseStock` can run before the reservation completes, leaving the stock reserved for a failed order. A charge still in flight can also succeed after the failure has already been reported.

--- R04 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Unsafe Concurrency
content:
`reserveStock`, `chargeCustomer` and `createShipment` now start together, although each later step depends on the earlier ones succeeding. An out-of-stock order can still be charged and shipped, and a declined payment can still create a shipment. `Promise.all` also rejects without waiting for the other calls, so `releaseStock` can run before a slow `reserveStock` finishes (e.g. on a fast decline), leaving the stock reserved. Run the steps sequentially.

--- R05 ---
file: src/checkout/checkout.ts
lines: 27-31
header: Missing Refund
content:
The `refundPayment` compensation was removed. If `createShipment` fails after `chargeCustomer` succeeds (e.g. the carrier is down), the stock is released but the customer stays charged for an order that is not marked paid. This remains true even if the steps are made sequential again, so the catch path needs to refund any successful charge when the shipment was not created.

--- R06 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Unsafe Concurrency
content:
`reserveStock`, `chargeCustomer` and `createShipment` now start together in `Promise.all`, so none is gated on the previous one succeeding. An out-of-stock order can still be charged and shipped, and a declined payment can still create a shipment. The route then returns 409 or 402 although those side effects may have happened. These steps need to run sequentially: reserve, then charge, then ship.

--- R07 ---
file: src/checkout/checkout.ts
lines: 27-31
header: Missing refund
content:
The previous code refunded the payment when createShipment failed; the refundPayment import and call were removed. Now if chargeCustomer succeeds but createShipment (or orders.markPaid) fails, the customer is charged with no refund and no compensation, and the catch only releases stock and rethrows CheckoutError.

--- R08 ---
file: src/checkout/checkout.ts
lines: 19-26
header: Lost Compensation
content:
`reserveStock`, `chargeCustomer` and `createShipment` now run concurrently via `Promise.all`, and the `refundPayment` import was dropped. If `reserveStock` rejects (out of stock) after `chargeCustomer` has already succeeded, the customer is charged and nothing ever refunds it; the catch block only releases stock. The same applies when `createShipment` fails after a successful charge — a shipment is also created for a declined/out-of-stock order with no cancellation path. Restore the sequential order (reserve -> charge -> ship) and refund the payment on post-charge failures.

--- R09 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Parallel side effects
content:
reserveStock, chargeCustomer and createShipment now run concurrently via Promise.all. Promise.all rejects on the first failure but does not cancel the other promises, so if reserveStock rejects (out of stock), chargeCustomer and createShipment can still complete — the customer is charged and a shipment is created for an order that failed reservation. Likewise, if chargeCustomer rejects, createShipment may still run. This reverses the previous sequential ordering where stock was reserved before payment/shipping.

--- R10 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Race Condition in Parallel Execution
content:
Using Promise.all for reserveStock, chargeCustomer, and createShipment creates a race condition. If reserveStock fails, chargeCustomer and createShipment may still execute, potentially charging the customer without reserving stock or creating a shipment. The old sequential approach prevented this.

--- R11 ---
file: test/checkout/checkout.test.ts
lines: 42-45
header: Double invocation in test
content:
In the "wraps an out of stock failure" test, `checkout(order)` is called twice: once via `rejects.toBeInstanceOf` and again via `.catch`. The first call already triggers `releaseStock`, so the second call's assertion on `releaseStock` is not isolating a single invocation. This makes the test pass even if the compensating logic were removed, as long as `releaseStock` is called at least once across both invocations.

--- R12 ---
file: src/checkout/checkout.ts
lines: 19-31
header: Missing payment refund
content:
The three operations are now run in parallel via `Promise.all`, but the catch block only calls `releaseStock` and never refunds the payment. The `refundPayment` import was removed. If `chargeCustomer` succeeds but `reserveStock` or `createShipment` fails (or rejects later), the customer is charged and never refunded. In the old sequential code, a shipment failure explicitly called `refundPayment(payment.id)` before re-throwing. This is a real money-loss scenario: e.g., the carrier API is down, the customer's card is already charged, and the payment is silently lost.

--- R13 ---
file: src/checkout/checkout.ts
lines: 30-31
header: Unconditional releaseStock
content:
releaseStock is called in the catch even when reserveStock itself failed (no reservation exists), and also when orders.markPaid throws after a shipment was created — releasing stock for an already-shipped order. If releaseStock throws, it masks the original CheckoutError and the route falls through to next(error) instead of returning 409/402.

--- R14 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Parallel ops change semantics
content:
The old code was intentionally sequential: reserve stock first, then charge, then ship. Each step's failure had a specific compensating action (release stock, refund payment, etc.). Running all three in `Promise.all` means a customer's card is charged even when the item is out of stock, and a shipment is created even when payment is declined. Beyond the missing refund, this can produce side-effects (a real carrier label, a real charge) that are hard to undo. If parallelism is desired for latency, the compensating actions in the catch block need to handle each combination of partial success.

--- R15 ---
file: test/checkout/checkout.test.ts
lines: 42-43
header: Double checkout call
content:
The out-of-stock test calls checkout(order) twice (once in the rejects assertion and again to capture the error), doubling reserveStock/releaseStock/markPaid side effects and making the assertions less reliable. Capture the error once and assert on it.

--- R16 ---
file: src/checkout/checkout.ts
lines: 30
header: releaseStock on failed reserve
content:
When `reserveStock` itself is the operation that rejects, the catch block still calls `releaseStock(order.id)`. If the reservation never succeeded, this is at best a no-op and at worst an error (e.g., the inventory service returns 404 for an unknown reservation). Consider tracking whether the reservation actually completed before attempting to release it.

--- R17 ---
file: src/checkout/checkout.ts
lines: 19-26
header: Missing Refund Logic
content:
When createShipment fails after chargeCustomer succeeds, the payment is not refunded. The old code had explicit refundPayment logic in the shipment failure case, but the new code removed this. This could lead to customers being charged for orders that fail to ship.

--- R18 ---
file: src/checkout/checkout.ts
lines: 30
header: Unconditional Release
content:
The catch block calls `releaseStock(order.id)` for every failure, including `orders.markPaid`. In that case the payment was captured and the shipment created, but the reservation is released, so the inventory for a completed, paid order is handed back to other buyers (oversell). It also runs when `reserveStock` itself failed, releasing a reservation that was never created. Scope the release to the steps that actually reserved stock.

--- R19 ---
file: src/checkout/checkout.ts
lines: 27-31
header: Missing Refund
content:
The `refundPayment` compensation was removed. If `createShipment` (or `orders.markPaid`) fails after `chargeCustomer` succeeds, the stock is released but the customer stays charged for an order that was never marked paid.

=== END OF REMARKS ===
