# Judge input item-406

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-406.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/checkout/checkout.ts
lines: 19-23
header: Possible Bug
content:
Running `reserveStock`, `chargeCustomer` and `createShipment` concurrently in `Promise.all` removes the ordering guarantees the previous sequential flow provided, and the compensation logic was dropped (`refundPayment` is no longer imported). If `reserveStock` rejects (e.g. `OutOfStockError`) after `chargeCustomer` has already captured the card, the customer is charged for an order that never ships and nothing refunds it; the catch block only releases stock. The same applies when `createShipment` fails or `orders.markPaid` throws: a shipment is created and/or payment captured with no cancellation or refund. `Promise.all` also lets the shipment be created before the payment result is known, so a declined payment can still produce a shipment. Restore sequential execution with compensation (re-import `refundPayment`), or at minimum refund/cancel in the catch block based on which steps completed.

--- R02 ---
file: test/checkout/checkout.test.ts
lines: 42-44
header: Test Defect
content:
The out-of-stock test invokes `checkout(order)` twice: once for the `rejects.toBeInstanceOf` assertion and again to inspect the error. This doubles the recorded side effects (`reserveStock`/`chargeCustomer`/`releaseStock` call counts) and makes any future call-count assertion misleading, while the first invocation's result is discarded. Assert on a single invocation and reuse that error.

--- R03 ---
file: src/checkout/checkout.ts
lines: 30-31
header: Error Masking
content:
If `releaseStock` itself rejects (inventory service down, or nothing was ever reserved because `reserveStock` was the failing step), the `await` throws out of the catch block and `CheckoutError` is never constructed. The route's `instanceof CheckoutError` checks then fail and the client gets a generic 500 instead of the mapped 409/402, and the original failure is lost. Guard the release so the wrapping error is always thrown.

=== END OF REMARKS ===
