# Judge input item-189

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-189.json. Use only this file and the rubric.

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


## File: 'src/db/tx.ts'

@@ -2,16 +2,21 @@ 
__new hunk__
2  import { pool } from './pool'
3  
4  export async function withTransaction<T>(work: (client: PoolClient) => Promise<T>): Promise<T> {
5    const client = await pool.connect()
6 +  let broken: Error | undefined
7    try {
8      await client.query('BEGIN')
9      const result = await work(client)
10      await client.query('COMMIT')
11      return result
12    } catch (error) {
13 +    try {
14 +      await client.query('ROLLBACK')
15 +    } catch (rollbackError) {
16 +      broken = rollbackError instanceof Error ? rollbackError : new Error(String(rollbackError))
17 +    }
18      throw error
19    } finally {
20 +    client.release(broken)
21    }
22  }
__old hunk__
 import { pool } from './pool'
 
 export async function withTransaction<T>(work: (client: PoolClient) => Promise<T>): Promise<T> {
   const client = await pool.connect()
   try {
     await client.query('BEGIN')
     const result = await work(client)
     await client.query('COMMIT')
     return result
   } catch (error) {
-    await client.query('ROLLBACK')
     throw error
   } finally {
-    client.release()
   }
 }


## File: 'src/orders/checkout.test.ts'

@@ -0,0 +1,73 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const client = { query: vi.fn() }
4 +vi.mock('../db/tx', () => ({ withTransaction: (work: (c: unknown) => unknown) => work(client) }))
5 +
6 +import { checkout } from './service'
7 +
8 +const KEY = '0b3f6a52-4d1e-4c55-9a7e-2f0a8f9d1c11'
9 +const LINES = [
10 +  { sku: 'A-1', qty: 2, price_cents: 1250 },
11 +  { sku: 'B-7', qty: 1, price_cents: 499 },
12 +]
13 +
14 +function sql(index: number): string {
15 +  return String(client.query.mock.calls[index][0])
16 +}
17 +
18 +beforeEach(() => {
19 +  client.query.mockReset()
20 +})
21 +
22 +describe('checkout', () => {
23 +  it('returns the earlier order for a repeated key without touching the cart or the stock', async () => {
24 +    client.query.mockResolvedValueOnce({ rows: [{ id: 'o9', total_cents: '2999' }] })
25 +    await expect(checkout('t1', 'c1', KEY)).resolves.toEqual({ orderId: 'o9', totalCents: 2999, replayed: true })
26 +    expect(client.query).toHaveBeenCalledTimes(1)
27 +  })
28 +
29 +  it('tells a missing cart from an empty one', async () => {
30 +    client.query.mockResolvedValueOnce({ rows: [] }).mockResolvedValueOnce({ rows: [] }).mockResolvedValueOnce({ rowCount: 0 })
31 +    await expect(checkout('t1', 'c1', KEY)).rejects.toMatchObject({ status: 404 })
32 +    client.query.mockResolvedValueOnce({ rows: [] }).mockResolvedValueOnce({ rows: [] }).mockResolvedValueOnce({ rowCount: 1 })
33 +    await expect(checkout('t1', 'c1', KEY)).rejects.toMatchObject({ status: 409 })
34 +  })
35 +
36 +  it('places the order, takes the stock, writes the lines and empties the cart', async () => {
37 +    client.query
38 +      .mockResolvedValueOnce({ rows: [] })
39 +      .mockResolvedValueOnce({ rows: LINES })
40 +      .mockResolvedValueOnce({ rows: [{ id: 'o1' }] })
41 +      .mockResolvedValueOnce({ rows: [{ qty: 5 }] })
42 +      .mockResolvedValueOnce({ rowCount: 1 })
43 +      .mockResolvedValueOnce({ rows: [{ qty: 1 }] })
44 +      .mockResolvedValue({ rowCount: 1 })
45 +    await expect(checkout('t1', 'c1', KEY)).resolves.toEqual({ orderId: 'o1', totalCents: 2999, replayed: false })
46 +    expect(client.query.mock.calls[2][1]).toEqual(['t1', 2999, KEY])
47 +    expect(client.query.mock.calls[4][1]).toEqual([3, 't1', 'A-1'])
48 +    expect(client.query.mock.calls[6][1]).toEqual([0, 't1', 'B-7'])
49 +    expect(sql(7)).toContain('INSERT INTO order_lines')
50 +    expect(client.query.mock.calls[7][1]).toEqual(['o1', ['A-1', 'B-7'], [2, 1], [1250, 499]])
51 +    expect(sql(8)).toBe('DELETE FROM cart_items WHERE cart_id = $1')
52 +    expect(client.query).toHaveBeenCalledTimes(9)
53 +  })
54 +
55 +  it('refuses a line with too little stock', async () => {
56 +    client.query
57 +      .mockResolvedValueOnce({ rows: [] })
58 +      .mockResolvedValueOnce({ rows: LINES })
59 +      .mockResolvedValueOnce({ rows: [{ id: 'o1' }] })
60 +      .mockResolvedValueOnce({ rows: [{ qty: 1 }] })
61 +    await expect(checkout('t1', 'c1', KEY)).rejects.toMatchObject({ status: 409 })
62 +  })
63 +
64 +  it('returns the order of a concurrent request that used the same key first', async () => {
65 +    client.query
66 +      .mockResolvedValueOnce({ rows: [] })
67 +      .mockResolvedValueOnce({ rows: LINES })
68 +      .mockResolvedValueOnce({ rows: [] })
69 +      .mockResolvedValueOnce({ rows: [{ id: 'o2', total_cents: '2999' }] })
70 +    await expect(checkout('t1', 'c1', KEY)).resolves.toEqual({ orderId: 'o2', totalCents: 2999, replayed: true })
71 +    expect(client.query).toHaveBeenCalledTimes(4)
72 +  })
73 +})


## File: 'src/orders/routes.ts'

@@ -1,11 +1,29 @@ 
__new hunk__
1  import { Router, type ErrorRequestHandler } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { HttpError } from '../http/errors'
4 +import { cancelOrder, checkout } from './service'
5  
6  export const orderRoutes = Router()
7  
8 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
9 +
10 +orderRoutes.post('/carts/:cartId/checkout', requireTenant, async (req, res, next) => {
11 +  try {
12 +    const key = req.get('Idempotency-Key')
13 +    if (key === undefined || !UUID.test(key)) {
14 +      throw new HttpError(400, 'the Idempotency-Key header must be a UUID')
15 +    }
16 +    if (!UUID.test(req.params.cartId)) {
17 +      throw new HttpError(404, 'cart not found')
18 +    }
19 +    const result = await checkout(req.tenant.id, req.params.cartId, key.toLowerCase())
20 +    res.status(result.replayed ? 200 : 201).json(result)
21 +  } catch (error) {
22 +    next(error)
23 +  }
24 +})
25 +
26  orderRoutes.post('/orders/:id/cancel', requireTenant, async (req, res, next) => {
27    try {
28      await cancelOrder(req.tenant.id, req.params.id)
29      res.status(204).end()
__old hunk__
 import { Router, type ErrorRequestHandler } from 'express'
 import { requireTenant } from '../auth/tenant'
 import { HttpError } from '../http/errors'
-import { cancelOrder } from './service'
 
 export const orderRoutes = Router()
 
 orderRoutes.post('/orders/:id/cancel', requireTenant, async (req, res, next) => {
   try {
     await cancelOrder(req.tenant.id, req.params.id)
     res.status(204).end()


## File: 'src/orders/service.ts'

@@ -43,12 +43,86 @@ export async function cancelOrder(tenantId: string, orderId: string): Promise<vo
__new hunk__
43          tenantId,
44          line.sku,
45        ])
46      }
47      await client.query("UPDATE orders SET status = 'cancelled' WHERE id = $1", [orderId])
48    })
49  }
50  
51 +export interface CheckoutResult {
52 +  orderId: string
53 +  totalCents: number
54 +  replayed: boolean
55 +}
56 +
57 +async function findByKey(client: PoolClient, tenantId: string, key: string): Promise<CheckoutResult | undefined> {
58 +  const { rows } = await client.query<{ id: string; total_cents: string }>(
59 +    'SELECT id, total_cents FROM orders WHERE tenant_id = $1 AND idempotency_key = $2',
60 +    [tenantId, key],
61 +  )
62 +  if (rows.length === 0) {
63 +    return undefined
64 +  }
65 +  return { orderId: rows[0].id, totalCents: Number(rows[0].total_cents), replayed: true }
66 +}
67 +
68 +export async function checkout(tenantId: string, cartId: string, idempotencyKey: string): Promise<CheckoutResult> {
69 +  return withTransaction(async (client) => {
70 +    const previous = await findByKey(client, tenantId, idempotencyKey)
71 +    if (previous !== undefined) {
72 +      return previous
73 +    }
74 +
75 +    const lines = await cartLines(client, tenantId, cartId)
76 +    if (lines.length === 0) {
77 +      const cart = await client.query('SELECT 1 FROM carts WHERE tenant_id = $1 AND id = $2', [tenantId, cartId])
78 +      throw cart.rowCount === 0 ? new HttpError(404, 'cart not found') : new HttpError(409, 'the cart is empty')
79 +    }
80 +    const totalCents = lines.reduce((sum, line) => sum + line.price_cents * line.qty, 0)
81 +
82 +    const inserted = await client.query<{ id: string }>(
83 +      `INSERT INTO orders (tenant_id, status, total_cents, idempotency_key)
84 +       VALUES ($1, 'placed', $2, $3)
85 +       ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
86 +       RETURNING id`,
87 +      [tenantId, totalCents, idempotencyKey],
88 +    )
89 +    if (inserted.rows.length === 0) {
90 +      const winner = await findByKey(client, tenantId, idempotencyKey)
91 +      if (winner === undefined) {
92 +        throw new Error('idempotency key conflict without an order')
93 +      }
94 +      return winner
95 +    }
96 +    const orderId = inserted.rows[0].id
97 +
98 +    for (const line of lines) {
99 +      const stock = await client.query<{ qty: number }>('SELECT qty FROM stock WHERE tenant_id = $1 AND sku = $2', [
100 +        tenantId,
101 +        line.sku,
102 +      ])
103 +      const available = stock.rows[0]?.qty ?? 0
104 +      if (available < line.qty) {
105 +        throw new HttpError(409, `not enough stock for ${line.sku}`)
106 +      }
107 +      await client.query('UPDATE stock SET qty = $1 WHERE tenant_id = $2 AND sku = $3', [
108 +        available - line.qty,
109 +        tenantId,
110 +        line.sku,
111 +      ])
112 +    }
113 +
114 +    await client.query(
115 +      `INSERT INTO order_lines (order_id, sku, qty, unit_price_cents)
116 +       SELECT $1, l.sku, l.qty, l.unit_price_cents
117 +         FROM unnest($2::text[], $3::int[], $4::int[]) AS l (sku, qty, unit_price_cents)`,
118 +      [orderId, lines.map((line) => line.sku), lines.map((line) => line.qty), lines.map((line) => line.price_cents)],
119 +    )
120 +    await client.query('DELETE FROM cart_items WHERE cart_id = $1', [cartId])
121 +    return { orderId, totalCents, replayed: false }
122 +  })
123 +}
124 +
125  export interface OrderDetails {
126    id: string
127    status: string
128    total_cents: string


## File: 'docs/checkout.md'

@@ -0,0 +1,18 @@
__new hunk__
1 +# Checkout
2 +
3 +`POST /carts/:cartId/checkout` turns a cart of the caller's tenant into an order.
4 +
5 +The request must carry an `Idempotency-Key` header with a UUID chosen by the client, one per checkout attempt.
6 +Sending the same request again with the same key (after a timeout, for example) returns the order created the
7 +first time instead of creating a second one:
8 +
9 +| Status | Meaning |
10 +|---|---|
11 +| `201` | a new order was placed; the body is `{ orderId, totalCents, replayed: false }` |
12 +| `200` | the key was already used; the body describes that earlier order with `replayed: true` |
13 +| `400` | the header is missing or not a UUID |
14 +| `404` | the cart does not exist |
15 +| `409` | the cart is empty, or a product does not have enough stock |
16 +
17 +Placing an order takes the ordered quantities out of `stock`; a cancelled order puts them back. Prices are taken
18 +from `products` at checkout time and stored on each order line, so later price changes do not alter the order.


## File: 'db/migrations/0104_orders_idempotency_key.sql'

@@ -0,0 +1,3 @@
__new hunk__
1 +ALTER TABLE orders ADD COLUMN idempotency_key uuid;
2 +
3 +CREATE UNIQUE INDEX orders_tenant_idempotency_key_idx ON orders (tenant_id, idempotency_key);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/orders/service.ts
lines: 99
header: Stock Race
content:
Stock is read with a plain `SELECT` and written back as `available - line.qty` with no row lock, so the check-then-write is not atomic. Under the default READ COMMITTED level, two concurrent checkouts of the same SKU (for example stock 5, each ordering 3) both read 5, both pass the check, and both write 2. Six units are sold and stock shows 2. A restock from a concurrent `cancelOrder` that lands between the read and the write is overwritten the same way. Lock the row with `FOR UPDATE`, or use an atomic `SET qty = qty - $1 ... AND qty >= $1` and check `rowCount`. Also process the lines in a stable order (for example sorted by `sku`), because two carts that list the same SKUs in opposite order can deadlock on these row locks.

--- R02 ---
file: src/orders/service.ts
lines: 98-112
header: Stock overselling race
content:
The stock check uses a SELECT-then-UPDATE pattern that is not atomic under concurrent transactions. With PostgreSQL's default READ COMMITTED isolation, two concurrent checkouts for the same SKU can both read the same committed quantity, both pass the `available < line.qty` check, and both issue their UPDATE. The second UPDATE blocks on the row lock held by the first, then overwrites it once the first commits, so the final quantity reflects only one decrement instead of both. Example: stock = 3, two checkouts each for qty 2 — both read 3, both pass, both set qty to 1, and 4 units are sold from 3 in stock. Replace the two queries with a single conditional UPDATE that atomically decrements and checks availability in one statement.

--- R03 ---
file: src/orders/service.ts
lines: 75-76
header: Duplicate Orders
content:
Nothing serialises checkouts of the same cart. Two concurrent requests carrying different
`Idempotency-Key` values (double submit, or a client that regenerates the key on retry) both read the
same cart lines before either reaches the final `DELETE FROM cart_items`, so both insert an order and
the customer is charged twice. Lock the cart row at the start of the transaction (e.g.
`SELECT 1 FROM carts WHERE tenant_id = $1 AND id = $2 FOR UPDATE`) or consume the cart items before
creating the order.

--- R04 ---
file: src/orders/service.ts
lines: 107-111
header: Stock Race
content:
The stock check and the decrement are two separate statements: `SELECT qty` reads the quantity and the
following `UPDATE` writes an absolute value computed in JavaScript. Two concurrent checkouts of the same
SKU can both read the same quantity and both write `available - qty`, so the second write overwrites the
first and stock is oversold (e.g. qty 5 with two orders of 3 each ends at qty 2 instead of the second
order failing with 409). Decrement atomically and use the predicate to detect insufficient stock.

--- R05 ---
file: db/migrations/0104_orders_idempotency_key.sql
lines: 3
header: Locking Migration
content:
`CREATE UNIQUE INDEX` without `CONCURRENTLY` holds a write-blocking lock on `orders` for the whole
build, so every insert/update into `orders` stalls for the duration of the migration on a large table.
If the migration runner does not wrap statements in a transaction, build the index concurrently and
keep it separate from the `ALTER TABLE`.

--- R06 ---
file: src/orders/service.ts
lines: 99-111
header: Stock Race
content:
Stock is read with a plain `SELECT` and then written back as `available - line.qty` computed in application code, with no row lock and no guard in the `UPDATE`. Under READ COMMITTED, two concurrent checkouts (different carts or keys) for the same SKU both read the same `qty`. Each passes the availability check and writes its own result, so one decrement is lost and the shop oversells. For example, with stock 5, two checkouts of 3 both succeed and leave stock at 2 instead of failing the second. Make the decrement atomic in SQL, or lock the row with `FOR UPDATE`.

--- R07 ---
file: src/orders/service.ts
lines: 99-111
header: Race Condition
content:
The stock check (`SELECT qty`) and the stock decrement (`UPDATE stock SET qty = $1`) are two separate queries. Under the default READ COMMITTED isolation, two concurrent checkouts for the same SKU can both read the same quantity, both pass the `available < line.qty` check, and both write their computed value back, resulting in overselling (e.g. two requests each take 3 from a stock of 5, leaving qty=2 instead of -1 or an error). Replace the read-then-write with a single conditional `UPDATE ... SET qty = qty - $1 WHERE qty >= $1` and check `rowCount` to atomically claim the stock.

=== END OF REMARKS ===
