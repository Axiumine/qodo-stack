# Judge input item-249

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-249.json. Use only this file and the rubric.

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

@@ -2,18 +2,30 @@ 
__new hunk__
2  import { pool } from './pool'
3  
4  export type Tx = Pick<PoolClient, 'query'>
5  
6 +export interface TransactionOptions {
7 +  lockTimeoutMs?: number
8 +}
9 +
10 +export async function withTransaction<T>(fn: (tx: Tx) => Promise<T>, options: TransactionOptions = {}): Promise<T> {
11    const client = await pool.connect()
12 +  let discard = false
13    try {
14      await client.query('BEGIN')
15 +    if (options.lockTimeoutMs !== undefined) {
16 +      await client.query("SELECT set_config('lock_timeout', $1, true)", [`${options.lockTimeoutMs}ms`])
17 +    }
18      const result = await fn(client)
19      await client.query('COMMIT')
20      return result
21    } catch (error) {
22 +    try {
23 +      await client.query('ROLLBACK')
24 +    } catch {
25 +      discard = true
26 +    }
27      throw error
28    } finally {
29 +    client.release(discard)
30    }
31  }
__old hunk__
 import { pool } from './pool'
 
 export type Tx = Pick<PoolClient, 'query'>
 
-export async function withTransaction<T>(fn: (tx: Tx) => Promise<T>): Promise<T> {
   const client = await pool.connect()
   try {
     await client.query('BEGIN')
     const result = await fn(client)
     await client.query('COMMIT')
     return result
   } catch (error) {
-    await client.query('ROLLBACK')
     throw error
   } finally {
-    client.release()
   }
 }


## File: 'src/inventory/errors.ts'

@@ -0,0 +1,9 @@
__new hunk__
1 +export class InsufficientStockError extends Error {
2 +  readonly sku: string
3 +
4 +  constructor(sku: string) {
5 +    super(`not enough stock for ${sku}`)
6 +    this.name = 'InsufficientStockError'
7 +    this.sku = sku
8 +  }
9 +}


## File: 'src/inventory/reserve.test.ts'

@@ -0,0 +1,67 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const tx = vi.hoisted(() => ({ query: vi.fn() }))
4 +
5 +vi.mock('../db/tx', () => ({
6 +  withTransaction: async (fn: (client: typeof tx) => Promise<unknown>) => fn(tx),
7 +}))
8 +
9 +import { InsufficientStockError } from './errors'
10 +import { reserveStock } from './reserve'
11 +
12 +const rows = (...entries: Array<[string, number]>) => ({
13 +  rows: entries.map(([sku, qty]) => ({ order_id: 'o1', sku, qty })),
14 +  rowCount: entries.length,
15 +})
16 +const done = (rowCount: number) => ({ rows: [], rowCount })
17 +
18 +function statements(): string[] {
19 +  return (tx.query.mock.calls as Array<[string, unknown[]]>).map(([text]) => text.trim().split(/\s+/)[0])
20 +}
21 +
22 +beforeEach(() => {
23 +  tx.query.mockReset()
24 +})
25 +
26 +describe('reserveStock', () => {
27 +  it('returns the existing reservations without touching stock', async () => {
28 +    tx.query.mockResolvedValueOnce(rows(['A', 2]))
29 +    await expect(reserveStock('t1', 'o1', [{ sku: 'A', qty: 2 }])).resolves.toEqual({
30 +      reservations: [{ orderId: 'o1', sku: 'A', qty: 2 }],
31 +      created: false,
32 +    })
33 +    expect(statements()).toEqual(['SELECT'])
34 +  })
35 +
36 +  it('reserves the lines in sku order', async () => {
37 +    tx.query
38 +      .mockResolvedValueOnce(done(0))
39 +      .mockResolvedValueOnce(done(1))
40 +      .mockResolvedValueOnce(done(1))
41 +      .mockResolvedValueOnce(done(1))
42 +      .mockResolvedValueOnce(done(1))
43 +      .mockResolvedValueOnce(rows(['A', 1], ['B', 3]))
44 +    const result = await reserveStock('t1', 'o1', [
45 +      { sku: 'B', qty: 3 },
46 +      { sku: 'A', qty: 1 },
47 +    ])
48 +    expect(result.created).toBe(true)
49 +    expect(result.reservations.map((r) => r.sku)).toEqual(['A', 'B'])
50 +    const calls = tx.query.mock.calls as Array<[string, unknown[]]>
51 +    expect(calls[1][1]).toEqual(['t1', 'o1', 'A', 1])
52 +    expect(calls[3][1]).toEqual(['t1', 'o1', 'B', 3])
53 +    expect(statements()).toEqual(['SELECT', 'INSERT', 'UPDATE', 'INSERT', 'UPDATE', 'SELECT'])
54 +  })
55 +
56 +  it('fails when the conditional update finds too little stock', async () => {
57 +    tx.query.mockResolvedValueOnce(done(0)).mockResolvedValueOnce(done(1)).mockResolvedValueOnce(done(0))
58 +    await expect(reserveStock('t1', 'o1', [{ sku: 'A', qty: 5 }])).rejects.toBeInstanceOf(InsufficientStockError)
59 +  })
60 +
61 +  it('does not take stock again for a line another request already reserved', async () => {
62 +    tx.query.mockResolvedValueOnce(done(0)).mockResolvedValueOnce(done(0)).mockResolvedValueOnce(rows(['A', 2]))
63 +    const result = await reserveStock('t1', 'o1', [{ sku: 'A', qty: 2 }])
64 +    expect(result.created).toBe(false)
65 +    expect(statements()).toEqual(['SELECT', 'INSERT', 'SELECT'])
66 +  })
67 +})


## File: 'src/inventory/reserve.ts'

@@ -0,0 +1,75 @@
__new hunk__
1 +import { withTransaction } from '../db/tx'
2 +import type { Tx } from '../db/tx'
3 +import { InsufficientStockError } from './errors'
4 +
5 +export interface ReservationLine {
6 +  sku: string
7 +  qty: number
8 +}
9 +
10 +export interface Reservation extends ReservationLine {
11 +  orderId: string
12 +}
13 +
14 +export interface ReservationResult {
15 +  reservations: Reservation[]
16 +  created: boolean
17 +}
18 +
19 +const LOCK_TIMEOUT_MS = 3000
20 +
21 +interface ReservationRow {
22 +  order_id: string
23 +  sku: string
24 +  qty: number
25 +}
26 +
27 +function toReservation(row: ReservationRow): Reservation {
28 +  return { orderId: row.order_id, sku: row.sku, qty: row.qty }
29 +}
30 +
31 +async function loadReservations(tx: Tx, tenantId: string, orderId: string): Promise<Reservation[]> {
32 +  const { rows } = await tx.query<ReservationRow>(
33 +    'SELECT order_id, sku, qty FROM reservations WHERE tenant_id = $1 AND order_id = $2 ORDER BY sku',
34 +    [tenantId, orderId],
35 +  )
36 +  return rows.map(toReservation)
37 +}
38 +
39 +/**
40 + * Reserves stock for an order, all lines or none. Calling it again for the same order returns the reservations that
41 + * exist with created false. Lines are handled in sku order so concurrent orders take their row locks in the same
42 + * order, and a lock wait is cut off after LOCK_TIMEOUT_MS.
43 + */
44 +export async function reserveStock(tenantId: string, orderId: string, lines: ReservationLine[]): Promise<ReservationResult> {
45 +  const ordered = [...lines].sort((a, b) => (a.sku < b.sku ? -1 : a.sku > b.sku ? 1 : 0))
46 +  return withTransaction(async (tx) => {
47 +    const existing = await loadReservations(tx, tenantId, orderId)
48 +    if (existing.length > 0) {
49 +      return { reservations: existing, created: false }
50 +    }
51 +    let placed = 0
52 +    for (const line of ordered) {
53 +      const inserted = await tx.query(
54 +        `INSERT INTO reservations (tenant_id, order_id, sku, qty)
55 +         VALUES ($1, $2, $3, $4)
56 +         ON CONFLICT (tenant_id, order_id, sku) DO NOTHING`,
57 +        [tenantId, orderId, line.sku, line.qty],
58 +      )
59 +      if (inserted.rowCount === 0) {
60 +        continue
61 +      }
62 +      const taken = await tx.query(
63 +        `UPDATE stock
64 +            SET qty = qty - $3
65 +          WHERE tenant_id = $1 AND sku = $2 AND qty >= $3`,
66 +        [tenantId, line.sku, line.qty],
67 +      )
68 +      if (taken.rowCount === 0) {
69 +        throw new InsufficientStockError(line.sku)
70 +      }
71 +      placed += 1
72 +    }
73 +    return { reservations: await loadReservations(tx, tenantId, orderId), created: placed > 0 }
74 +  }, { lockTimeoutMs: LOCK_TIMEOUT_MS })
75 +}


## File: 'src/inventory/routes.ts'

@@ -1,11 +1,37 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { pool } from '../db/pool'
4  import { HttpError } from '../http/errors'
5 +import { InsufficientStockError } from './errors'
6 +import { reserveStock } from './reserve'
7 +import type { ReservationLine } from './reserve'
8 +
9 +const ORDER_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
10 +const MAX_LINES = 50
11 +const MAX_QTY = 10_000
12  
13  export const inventoryRoutes = Router()
14  
15 +function parseLines(body: unknown): ReservationLine[] {
16 +  const raw = (body as { lines?: unknown } | null)?.lines
17 +  if (!Array.isArray(raw) || raw.length === 0 || raw.length > MAX_LINES) {
18 +    throw new HttpError(400, `lines must be a list of 1 to ${MAX_LINES} entries`)
19 +  }
20 +  const seen = new Set<string>()
21 +  return raw.map((entry) => {
22 +    const { sku, qty } = (entry ?? {}) as { sku?: unknown; qty?: unknown }
23 +    if (typeof sku !== 'string' || sku === '' || seen.has(sku)) {
24 +      throw new HttpError(400, 'each line needs a distinct sku')
25 +    }
26 +    if (typeof qty !== 'number' || !Number.isInteger(qty) || qty < 1 || qty > MAX_QTY) {
27 +      throw new HttpError(400, `qty must be an integer between 1 and ${MAX_QTY}`)
28 +    }
29 +    seen.add(sku)
30 +    return { sku, qty }
31 +  })
32 +}
33 +
34  inventoryRoutes.get('/stock/:sku', requireTenant, async (req, res, next) => {
35    try {
36      const { rows } = await pool.query<{ sku: string; qty: number }>(
37        'SELECT sku, qty FROM stock WHERE tenant_id = $1 AND sku = $2',

@@ -14,8 +40,24 @@ inventoryRoutes.get('/stock/:sku', requireTenant, async (req, res, next) => {
__new hunk__
40      if (rows.length === 0) {
41        throw new HttpError(404, `unknown sku ${req.params.sku}`)
42      }
43      res.json(rows[0])
44    } catch (error) {
45      next(error)
46    }
47  })
48 +
49 +inventoryRoutes.post('/orders/:orderId/reservations', requireTenant, async (req, res, next) => {
50 +  try {
51 +    if (!ORDER_ID.test(req.params.orderId)) {
52 +      throw new HttpError(400, 'orderId must be a uuid')
53 +    }
54 +    const { reservations, created } = await reserveStock(req.tenant.id, req.params.orderId, parseLines(req.body))
55 +    res.status(created ? 201 : 200).json({ reservations })
56 +  } catch (error) {
57 +    if (error instanceof InsufficientStockError) {
58 +      res.status(409).json({ error: 'insufficient_stock', sku: error.sku })
59 +      return
60 +    }
61 +    next(error)
62 +  }
63 +})


## File: 'db/migrations/0073_reservations.sql'

@@ -0,0 +1,8 @@
__new hunk__
1 +CREATE TABLE reservations (
2 +  tenant_id  uuid NOT NULL,
3 +  order_id   uuid NOT NULL,
4 +  sku        text NOT NULL,
5 +  qty        integer NOT NULL CHECK (qty > 0),
6 +  created_at timestamptz NOT NULL DEFAULT now(),
7 +  PRIMARY KEY (tenant_id, order_id, sku)
8 +);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/db/tx.ts
lines: 16
header: Unvalidated lockTimeoutMs
content:
The lockTimeoutMs option is interpolated directly into a string without validation. If a caller passes a non-numeric, negative, or NaN value, the resulting string (e.g. "NaNms", "-5ms") will be rejected by PostgreSQL with an unhandled error. Since withTransaction is exported and the option is part of the public API, this could surface as a 500 error in any future caller.

--- R02 ---
file: src/inventory/reserve.ts
lines: 47-50
header: Silent Partial Reservation
content:
The idempotency check returns the stored reservations for an order whenever any row exists, without comparing them to the requested lines. If a client retries the same `orderId` with a changed cart (e.g. first posts `[{sku:'A',qty:2}]`, then posts `[{sku:'A',qty:2},{sku:'B',qty:1}]`), the second call returns 200 with only the old reservations and line `B` is never reserved or charged against stock, with no signal to the caller. The same happens under concurrency when two requests for one order post different quantities: the loser skips the conflicting insert (`rowCount === 0` -> `continue`) and reports the winner's quantities as if they were its own.

--- R03 ---
file: src/inventory/reserve.ts
lines: 52-72
header: Per-Line Round Trips
content:
Each line costs three sequential queries (SELECT for the order, INSERT, UPDATE stock), so a request at `MAX_LINES = 50` issues ~150 round trips while holding row locks on up to 50 `stock` rows for the whole transaction. Under concurrent ordering on popular SKUs this lengthens lock hold time and makes the 3s `lock_timeout` fire far more often than necessary; a single set-based INSERT...SELECT plus one UPDATE (or a CTE) would collapse this to two statements.

--- R04 ---
file: src/inventory/routes.ts
lines: 56-62
header: Lock Timeout Handling
content:
This PR deliberately introduces a 3s `lock_timeout` for the reservation transaction, but the route only maps `InsufficientStockError`. When a lock wait exceeds `LOCK_TIMEOUT_MS` (Postgres `55P03`, or deadlock `40P01`) the error falls through to `next(error)` and the client gets a generic 500 instead of a retryable conflict, which also makes contention look like a server fault in monitoring.

=== END OF REMARKS ===
