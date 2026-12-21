# Judge input item-027

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-027.json. Use only this file and the rubric.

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


## File: 'src/orders/fulfil.ts'

@@ -2,10 +2,11 @@ 
__new hunk__
2  import { Order } from '../types'
3  
4  export async function fulfil(order: Order) {
5    await db.transaction(async (tx) => {
6 +    order.lines.forEach(async (line) => {
7        await tx.query('UPDATE stock SET qty = qty - $1 WHERE sku = $2', [line.qty, line.sku])
8 +      await tx.query('INSERT INTO stock_moves (sku, qty, order_id) VALUES ($1, $2, $3)', [line.sku, -line.qty, order.id])
9 +    })
10      await tx.query("UPDATE orders SET status = 'fulfilled' WHERE id = $1", [order.id])
11    })
12  }
__old hunk__
 import { Order } from '../types'
 
 export async function fulfil(order: Order) {
   await db.transaction(async (tx) => {
-    for (const line of order.lines) {
       await tx.query('UPDATE stock SET qty = qty - $1 WHERE sku = $2', [line.qty, line.sku])
-    }
     await tx.query("UPDATE orders SET status = 'fulfilled' WHERE id = $1", [order.id])
   })
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Possible Bug
content:
The `forEach` method is used to iterate over `order.lines` and perform asynchronous operations. However, `forEach` does not wait for the promises returned by the async callbacks to resolve. This can lead to race conditions where the stock updates and stock moves are not completed before the transaction is committed, potentially causing data inconsistency.

--- R02 ---
file: src/orders/fulfil.ts
lines: 7-8
header: Ledger Inconsistency
content:
The new `stock_moves` insert runs unconditionally after the stock `UPDATE`, without checking whether that update matched any row. If a line's `sku` has no row in `stock` (bad data, or a SKU that was never stocked), the update affects 0 rows but a negative movement is still recorded, so the ledger drifts from actual stock. Consider checking the affected row count (or using a conditional update such as `WHERE sku = $2 AND qty >= $1`) and throwing so the transaction rolls back.

--- R03 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async forEach breaks sequential execution
content:
`forEach` does not await the promises returned by its async callback. All the `await tx.query(...)` calls inside the callback are kicked off concurrently but never awaited by the outer transaction callback. As a result, the `UPDATE orders SET status = 'fulfilled'` on the next line executes (and the transaction may commit) before the stock decrements and stock-move inserts have finished. In a realistic scenario, an order can be marked fulfilled while its stock rows are still being updated, or a stock update can fail after the order is already committed as fulfilled. The original `for...of` loop correctly awaited each iteration sequentially; replacing it with `forEach(async ...)` removes that guarantee.

--- R04 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async Bug
content:
`Array.prototype.forEach` does not await its callback, so the async callback returns immediately and the transaction body continues to the `UPDATE orders` statement and commits while the stock updates are still in flight. This means the order can be marked `fulfilled` before stock is decremented (or not at all), and any query rejection happens outside the transaction callback, so it becomes an unhandled rejection instead of rolling the transaction back — leaving partial stock decrements committed. Any order with one or more lines triggers this.

--- R05 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async forEach Bug
content:
Using forEach with an async callback is a critical bug. The forEach method does not wait for promises to resolve, so the async database queries inside the callback will not complete before the transaction ends. This causes stock_moves records to never be inserted and can lead to data inconsistency. The original for...of loop properly awaited each query sequentially.

--- R06 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Unawaited Queries
content:
`forEach` does not await its async callbacks, so the transaction callback goes on to mark the order `fulfilled` and returns while line queries are still pending. For any order with lines, the `stock_moves` inserts are only issued after the stock updates resolve, so they can run after the commit or fail on a closed transaction. A failing line query also becomes an unhandled rejection that may not roll anything back, leaving a fulfilled order with missing or inconsistent stock changes. Use a sequential `for...of` loop.

--- R07 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Broken Transaction
content:
`forEach` ignores the promises returned by the async callback, so the transaction callback does not wait for the per-line work. For any order with lines, the status update is issued and the transaction can commit while stock updates or `stock_moves` inserts are still pending. In particular, each `INSERT` is only issued after its `UPDATE` resolves, so it is queued after the status update and may run late, outside the transaction, or fail on a closed one. A failing line query becomes an unhandled rejection and may not roll back the transaction, leaving an order marked `fulfilled` with missing stock changes or movement records.

--- R08 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Un-awaited async forEach
content:
`order.lines.forEach(async (line) => { ... })` does not await the async callbacks. The transaction callback proceeds to `UPDATE orders SET status = 'fulfilled'` immediately, so the order can be marked fulfilled before stock is decremented or stock_moves rows are inserted. Errors inside the callbacks (e.g., a failed UPDATE or INSERT) become unhandled promise rejections instead of aborting the transaction, leaving the order marked fulfilled with inconsistent stock. Use a `for...of` loop (or `Promise.all` with awaited callbacks) so each line's queries complete before the status update.

--- R09 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async forEach not awaited
content:
`Array.prototype.forEach` does not await async callbacks. The `forEach` call returns immediately, so the subsequent `UPDATE orders SET status = 'fulfilled'` query executes before the stock decrements and `stock_moves` inserts have completed. This means the order can be marked fulfilled while stock is not yet decremented, and the transaction may commit before all per-line queries finish. The original `for...of` loop correctly awaited each iteration sequentially.

=== END OF REMARKS ===
