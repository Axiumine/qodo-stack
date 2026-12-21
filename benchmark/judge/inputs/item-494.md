# Judge input item-494

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-494.json. Use only this file and the rubric.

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


## File: 'src/coupons/redeem.test.ts'

@@ -0,0 +1,121 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const client = vi.hoisted(() => ({ query: vi.fn(), release: vi.fn() }))
4 +
5 +vi.mock('../db/pool', () => ({ pool: { connect: async () => client } }))
6 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
7 +
8 +import { CouponError, discountFor, redeemCoupon } from './redeem'
9 +
10 +const NOW = new Date('2026-11-20T10:00:00Z')
11 +const order = (status = 'checkout', subtotal = 1999) => ({
12 +  rows: [{ id: 'o1', status, subtotal_cents: subtotal, currency: 'EUR' }],
13 +})
14 +const coupon = (fields: Record<string, unknown> = {}) => ({
15 +  rows: [
16 +    {
17 +      id: 'c1',
18 +      code: 'SPRING-10',
19 +      percent_off: 10,
20 +      amount_off_cents: null,
21 +      max_uses: null,
22 +      used_count: 0,
23 +      expires_at: null,
24 +      ...fields,
25 +    },
26 +  ],
27 +})
28 +const none = { rows: [] }
29 +const ok = { rows: [], rowCount: 1 }
30 +
31 +function statements(): string[] {
32 +  return (client.query.mock.calls as Array<[string]>).map(([text]) => text.trim().split(/\s+/)[0])
33 +}
34 +
35 +beforeEach(() => {
36 +  client.query.mockReset()
37 +  client.release.mockReset()
38 +})
39 +
40 +describe('discountFor', () => {
41 +  it('rounds a percentage down to whole cents', () => {
42 +    expect(discountFor({ percent_off: 10, amount_off_cents: null }, 1999)).toBe(199)
43 +    expect(discountFor({ percent_off: 15, amount_off_cents: null }, 1)).toBe(0)
44 +  })
45 +
46 +  it('never takes off more than the subtotal', () => {
47 +    expect(discountFor({ percent_off: null, amount_off_cents: 500 }, 300)).toBe(300)
48 +    expect(discountFor({ percent_off: null, amount_off_cents: 500 }, 2000)).toBe(500)
49 +  })
50 +})
51 +
52 +describe('redeemCoupon', () => {
53 +  it('records the redemption, counts the use and stores the discount on the order', async () => {
54 +    client.query
55 +      .mockResolvedValueOnce(ok)
56 +      .mockResolvedValueOnce(order())
57 +      .mockResolvedValueOnce(coupon())
58 +      .mockResolvedValueOnce(none)
59 +      .mockResolvedValue(ok)
60 +    await expect(redeemCoupon('t1', 'SPRING-10', 'o1', NOW)).resolves.toEqual({
61 +      code: 'SPRING-10',
62 +      orderId: 'o1',
63 +      discountCents: 199,
64 +      replayed: false,
65 +    })
66 +    expect(statements()).toEqual(['BEGIN', 'SELECT', 'SELECT', 'SELECT', 'INSERT', 'UPDATE', 'UPDATE', 'COMMIT'])
67 +    expect(client.release).toHaveBeenCalledWith(false)
68 +  })
69 +
70 +  it('returns the stored redemption when the same coupon is applied again, even after payment', async () => {
71 +    client.query
72 +      .mockResolvedValueOnce(ok)
73 +      .mockResolvedValueOnce(order('paid'))
74 +      .mockResolvedValueOnce(coupon())
75 +      .mockResolvedValueOnce({ rows: [{ coupon_id: 'c1', discount_cents: 150 }] })
76 +      .mockResolvedValue(ok)
77 +    const result = await redeemCoupon('t1', 'SPRING-10', 'o1', NOW)
78 +    expect(result).toMatchObject({ discountCents: 150, replayed: true })
79 +    expect(statements()).toEqual(['BEGIN', 'SELECT', 'SELECT', 'SELECT', 'COMMIT'])
80 +  })
81 +
82 +  it('treats max_uses 0 as a paused coupon', async () => {
83 +    client.query
84 +      .mockResolvedValueOnce(ok)
85 +      .mockResolvedValueOnce(order())
86 +      .mockResolvedValueOnce(coupon({ max_uses: 0 }))
87 +      .mockResolvedValueOnce(none)
88 +      .mockResolvedValue(ok)
89 +    await expect(redeemCoupon('t1', 'SPRING-10', 'o1', NOW)).rejects.toThrow('coupon fully used')
90 +    expect(statements().at(-1)).toBe('ROLLBACK')
91 +  })
92 +
93 +  it('refuses an expired coupon', async () => {
94 +    client.query
95 +      .mockResolvedValueOnce(ok)
96 +      .mockResolvedValueOnce(order())
97 +      .mockResolvedValueOnce(coupon({ expires_at: new Date('2026-11-20T09:59:59Z') }))
98 +      .mockResolvedValueOnce(none)
99 +      .mockResolvedValue(ok)
100 +    await expect(redeemCoupon('t1', 'SPRING-10', 'o1', NOW)).rejects.toThrow('coupon expired')
101 +  })
102 +
103 +  it('refuses an order that is still a cart', async () => {
104 +    client.query
105 +      .mockResolvedValueOnce(ok)
106 +      .mockResolvedValueOnce(order('cart'))
107 +      .mockResolvedValueOnce(coupon())
108 +      .mockResolvedValueOnce(none)
109 +      .mockResolvedValue(ok)
110 +    await expect(redeemCoupon('t1', 'SPRING-10', 'o1', NOW)).rejects.toBeInstanceOf(CouponError)
111 +  })
112 +
113 +  it('discards the connection when the rollback itself fails', async () => {
114 +    client.query
115 +      .mockResolvedValueOnce(ok)
116 +      .mockRejectedValueOnce(new Error('connection reset'))
117 +      .mockRejectedValueOnce(new Error('connection reset'))
118 +    await expect(redeemCoupon('t1', 'SPRING-10', 'o1', NOW)).rejects.toThrow('connection reset')
119 +    expect(client.release).toHaveBeenCalledWith(true)
120 +  })
121 +})


## File: 'src/coupons/redeem.ts'

@@ -0,0 +1,119 @@
__new hunk__
1 +import type { PoolClient } from 'pg'
2 +import { pool } from '../db/pool'
3 +import { lockOrder, setOrderDiscount } from '../orders/repository'
4 +
5 +export class CouponError extends Error {
6 +  constructor(
7 +    readonly status: 404 | 409 | 422,
8 +    message: string,
9 +  ) {
10 +    super(message)
11 +    this.name = 'CouponError'
12 +  }
13 +}
14 +
15 +export interface Redemption {
16 +  code: string
17 +  orderId: string
18 +  discountCents: number
19 +  replayed: boolean
20 +}
21 +
22 +interface CouponRow {
23 +  id: string
24 +  code: string
25 +  percent_off: number | null
26 +  amount_off_cents: number | null
27 +  max_uses: number | null
28 +  used_count: number
29 +  expires_at: Date | null
30 +}
31 +
32 +export function discountFor(
33 +  coupon: Pick<CouponRow, 'percent_off' | 'amount_off_cents'>,
34 +  subtotalCents: number,
35 +): number {
36 +  if (coupon.percent_off !== null) {
37 +    return Math.floor((subtotalCents * coupon.percent_off) / 100)
38 +  }
39 +  return Math.min(coupon.amount_off_cents ?? 0, subtotalCents)
40 +}
41 +
42 +async function inTransaction<T>(fn: (client: PoolClient) => Promise<T>): Promise<T> {
43 +  const client = await pool.connect()
44 +  let broken = false
45 +  try {
46 +    await client.query('BEGIN')
47 +    const result = await fn(client)
48 +    await client.query('COMMIT')
49 +    return result
50 +  } catch (error) {
51 +    try {
52 +      await client.query('ROLLBACK')
53 +    } catch {
54 +      broken = true
55 +    }
56 +    throw error
57 +  } finally {
58 +    client.release(broken)
59 +  }
60 +}
61 +
62 +/**
63 + * Applies a coupon to an order at checkout. The order row is locked first and the coupon row second, always in
64 + * that order. Applying the same coupon to the same order again returns the stored redemption.
65 + */
66 +export async function redeemCoupon(
67 +  tenantId: string,
68 +  code: string,
69 +  orderId: string,
70 +  now: Date = new Date(),
71 +): Promise<Redemption> {
72 +  return inTransaction(async (client) => {
73 +    const order = await lockOrder(client, tenantId, orderId)
74 +    if (order === null) {
75 +      throw new CouponError(404, 'unknown order')
76 +    }
77 +    const { rows } = await client.query<CouponRow>(
78 +      `SELECT id, code, percent_off, amount_off_cents, max_uses, used_count, expires_at
79 +         FROM coupons
80 +        WHERE tenant_id = $1 AND code = $2
81 +        FOR UPDATE`,
82 +      [tenantId, code],
83 +    )
84 +    const coupon = rows[0]
85 +    if (coupon === undefined) {
86 +      throw new CouponError(404, 'unknown coupon')
87 +    }
88 +    const prior = await client.query<{ coupon_id: string; discount_cents: number }>(
89 +      'SELECT coupon_id, discount_cents FROM coupon_redemptions WHERE tenant_id = $1 AND order_id = $2',
90 +      [tenantId, orderId],
91 +    )
92 +    const existing = prior.rows[0]
93 +    if (existing !== undefined) {
94 +      if (existing.coupon_id !== coupon.id) {
95 +        throw new CouponError(409, 'the order already has another coupon')
96 +      }
97 +      return { code: coupon.code, orderId, discountCents: existing.discount_cents, replayed: true }
98 +    }
99 +    if (order.status !== 'checkout') {
100 +      throw new CouponError(409, 'coupons can only be applied at checkout')
101 +    }
102 +    if (coupon.expires_at !== null && coupon.expires_at <= now) {
103 +      throw new CouponError(422, 'coupon expired')
104 +    }
105 +    if (coupon.max_uses != null) {
106 +      if (coupon.used_count >= coupon.max_uses) {
107 +        throw new CouponError(409, 'coupon fully used')
108 +      }
109 +    }
110 +    const discountCents = discountFor(coupon, order.subtotalCents)
111 +    await client.query(
112 +      'INSERT INTO coupon_redemptions (tenant_id, order_id, coupon_id, discount_cents) VALUES ($1, $2, $3, $4)',
113 +      [tenantId, orderId, coupon.id, discountCents],
114 +    )
115 +    await client.query('UPDATE coupons SET used_count = used_count + 1 WHERE id = $1', [coupon.id])
116 +    await setOrderDiscount(client, tenantId, orderId, discountCents)
117 +    return { code: coupon.code, orderId, discountCents, replayed: false }
118 +  })
119 +}


## File: 'src/orders/repository.ts'

@@ -1,7 +1,10 @@ 
__new hunk__
1  import { db } from '../db'
2 +import type { PoolClient } from 'pg'
3  import { pool } from '../db/pool'
4  
5 +type Querier = Pick<PoolClient, 'query'>
6 +
7  export type OrderStatus = 'cart' | 'checkout' | 'paid' | 'cancelled'
8  
9  export interface Order {
10    id: string

@@ -48,8 +51,29 @@ export async function startCheckout(tenantId: string, orderId: string): Promise<
__new hunk__
51      return rowCount === 1
52    } catch (error) {
53      await client.query('ROLLBACK')
54      throw error
55    } finally {
56      client.release()
57    }
58  }
59 +
60 +export async function lockOrder(client: Querier, tenantId: string, orderId: string): Promise<Order | null> {
61 +  const { rows } = await client.query<OrderRow>(
62 +    'SELECT id, status, subtotal_cents, currency FROM orders WHERE tenant_id = $1 AND id = $2 FOR UPDATE',
63 +    [tenantId, orderId],
64 +  )
65 +  return rows[0] ? toOrder(rows[0]) : null
66 +}
67 +
68 +export async function setOrderDiscount(
69 +  client: Querier,
70 +  tenantId: string,
71 +  orderId: string,
72 +  discountCents: number,
73 +): Promise<void> {
74 +  await client.query('UPDATE orders SET discount_cents = $3 WHERE tenant_id = $1 AND id = $2', [
75 +    tenantId,
76 +    orderId,
77 +    discountCents,
78 +  ])
79 +}


## File: 'src/orders/routes.ts'

@@ -1,10 +1,12 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3 +import { CouponError, redeemCoupon } from '../coupons/redeem'
4  import { HttpError } from '../http/errors'
5  import { getOrder, startCheckout } from './repository'
6  
7  const ORDER_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
8 +const COUPON_CODE = /^[A-Z0-9-]{3,32}$/
9  
10  export const orderRoutes = Router()
11  
12  orderRoutes.get('/orders/:orderId', requireTenant, async (req, res, next) => {

@@ -25,13 +27,34 @@ 
__new hunk__
27  orderRoutes.post('/orders/:orderId/checkout', requireTenant, async (req, res, next) => {
28    try {
29      if (!ORDER_ID.test(req.params.orderId)) {
30        throw new HttpError(400, 'orderId must be a uuid')
31      }
32      if (!(await startCheckout(req.tenant.id, req.params.orderId))) {
33        throw new HttpError(409, 'only a cart can move to checkout')
34      }
35      res.status(204).end()
36    } catch (error) {
37      next(error)
38    }
39  })
40 +
41 +orderRoutes.post('/orders/:orderId/coupon', requireTenant, async (req, res, next) => {
42 +  try {
43 +    if (!ORDER_ID.test(req.params.orderId)) {
44 +      throw new HttpError(400, 'orderId must be a uuid')
45 +    }
46 +    const raw = (req.body as { code?: unknown } | undefined)?.code
47 +    const code = typeof raw === 'string' ? raw.trim().toUpperCase() : ''
48 +    if (!COUPON_CODE.test(code)) {
49 +      throw new HttpError(400, 'code must be 3 to 32 letters, digits or dashes')
50 +    }
51 +    const redemption = await redeemCoupon(req.tenant.id, code, req.params.orderId)
52 +    res.status(redemption.replayed ? 200 : 201).json(redemption)
53 +  } catch (error) {
54 +    if (error instanceof CouponError) {
55 +      res.status(error.status).json({ error: error.message })
56 +      return
57 +    }
58 +    next(error)
59 +  }
60 +})


## File: 'docs/coupons.md'

@@ -0,0 +1,26 @@
__new hunk__
1 +# Coupons
2 +
3 +A coupon belongs to one tenant and is identified by its code. Codes are stored and matched in upper case; the API
4 +upper-cases what the customer typed.
5 +
6 +## Applying a coupon
7 +
8 +`POST /orders/:orderId/coupon` with `{ "code": "SPRING-10" }`.
9 +
10 +- Only an order in `checkout` can get a coupon: its lines and subtotal no longer change at that point.
11 +- An order has at most one coupon. Applying the same coupon to the same order again answers `200` with the stored
12 +  redemption, also after the order was paid; the first application answers `201`.
13 +- A percentage coupon takes `percent_off` percent of the subtotal, **rounded down to whole cents**. An amount coupon
14 +  takes `amount_off_cents`, never more than the subtotal.
15 +- `max_uses` empty means unlimited. `max_uses = 0` pauses a coupon without deleting it.
16 +
17 +| Status | Meaning |
18 +|---|---|
19 +| 404 | unknown order or coupon |
20 +| 409 | coupon fully used, order already has another coupon, or order not in checkout |
21 +| 422 | coupon expired |
22 +
23 +## Concurrency
24 +
25 +The order row and then the coupon row are locked (`FOR UPDATE`) in one transaction, always in that order, so two
26 +checkouts cannot both take the last use of a coupon and one order cannot receive two coupons.


## File: 'db/migrations/0090_coupons.sql'

@@ -0,0 +1,24 @@
__new hunk__
1 +CREATE TABLE coupons (
2 +  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
3 +  tenant_id         uuid NOT NULL,
4 +  code              text NOT NULL CHECK (code = upper(code)),
5 +  percent_off       integer CHECK (percent_off BETWEEN 1 AND 100),
6 +  amount_off_cents  integer CHECK (amount_off_cents > 0),
7 +  max_uses          integer CHECK (max_uses >= 0),
8 +  used_count        integer NOT NULL DEFAULT 0,
9 +  expires_at        timestamptz,
10 +  created_at        timestamptz NOT NULL DEFAULT now(),
11 +  UNIQUE (tenant_id, code),
12 +  CHECK ((percent_off IS NULL) <> (amount_off_cents IS NULL))
13 +);
14 +
15 +CREATE TABLE coupon_redemptions (
16 +  tenant_id       uuid NOT NULL,
17 +  order_id        uuid NOT NULL,
18 +  coupon_id       uuid NOT NULL REFERENCES coupons (id),
19 +  discount_cents  integer NOT NULL CHECK (discount_cents >= 0),
20 +  redeemed_at     timestamptz NOT NULL DEFAULT now(),
21 +  PRIMARY KEY (tenant_id, order_id)
22 +);
23 +
24 +ALTER TABLE orders ADD COLUMN discount_cents integer NOT NULL DEFAULT 0 CHECK (discount_cents >= 0);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: db/migrations/0090_coupons.sql
lines: 15-22
header: Missing Foreign Keys
content:
`coupon_redemptions.order_id` has no foreign key to `orders`, so redemption rows can outlive (or reference)
orders that do not exist, and `coupon_id` only references `coupons(id)` without tying it to `tenant_id`. A row
can therefore record a redemption against a coupon belonging to a different tenant; nothing in the schema
prevents it, only the application query. Adding the `orders` FK (and a composite FK on
`(tenant_id, coupon_id)` backed by a unique index on `coupons (tenant_id, id)`) would make the tenant
invariant enforced rather than assumed.

--- R02 ---
file: src/coupons/redeem.ts
lines: 5-13
header: instanceof Risk
content:
`CouponError` subclasses a built-in. If the build target is ES5 (or anything that downlevels `class` to a
function), `super(message)` does not restore the prototype chain, so `error instanceof CouponError` in the new
route handler evaluates to false and every 404/409/422 falls through to `next(error)` and is returned as a 500.
The vitest suite runs on ESM/ESNext so it would not catch this. Only relevant if the compiled target is below
ES2015; the one-line prototype fix makes it safe either way.

--- R03 ---
file: src/coupons/redeem.ts
lines: 110-116
header: Zero-Value Redemption
content:
A redemption is recorded (and `used_count` incremented) even when the computed discount is 0. Because
`coupon_redemptions` has a primary key on `(tenant_id, order_id)`, that zero-value row permanently binds the
order to this coupon: any later attempt to apply a different coupon hits the `existing.coupon_id !== coupon.id`
branch and returns 409. Trigger: a 15% coupon on a 5-cent order (the test itself asserts `discountFor` returns 0
for that case), or any amount coupon on a zero-subtotal order. It also burns one of a limited coupon's uses for
no benefit. Consider rejecting zero-value redemptions before writing anything.

--- R04 ---
file: db/migrations/0090_coupons.sql
lines: 24
header: Locking Migration
content:
Adding a column with an inline `CHECK` in one statement takes `ACCESS EXCLUSIVE` on `orders` and, because the
constraint must be validated, scans the whole table while holding that lock. On a large `orders` table this
blocks all reads and writes for the duration of the migration. Splitting it into an additive column change plus
`ADD CONSTRAINT ... NOT VALID` followed by a separate `VALIDATE CONSTRAINT` avoids the long lock.

=== END OF REMARKS ===
