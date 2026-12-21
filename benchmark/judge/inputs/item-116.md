# Judge input item-116

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-116.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async forEach Bug
content:
Using forEach with an async callback is a critical bug. The forEach method does not wait for async callbacks to complete, so the database queries inside the callback will execute asynchronously but the transaction will not wait for them. This causes the order to be marked as fulfilled before stock updates and stock_moves inserts complete, leading to data inconsistency.

--- R02 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Async forEach Bug
content:
`Array.prototype.forEach` does not await its callback, so the promises returned by the async callback are dropped. The transaction body therefore continues immediately to `UPDATE orders SET status = 'fulfilled'` and can commit before any of the stock decrements or `stock_moves` inserts run, leaving orders marked fulfilled with unchanged stock. It also means query failures become unhandled rejections instead of propagating to `db.transaction`, so the transaction will not roll back on a failed line. Any order with at least one line triggers this. Restore the awaited `for...of` loop.

--- R03 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Unawaited Async Work
content:
`forEach` with an `async` callback does not await the per-line database queries. The transaction can mark the order fulfilled and commit before stock updates and stock moves finish, and failures inside the callback may not roll back the transaction.

--- R04 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Possible Bug
content:
The `forEach` method is used to iterate over `order.lines`, but it does not wait for the asynchronous operations inside the loop to complete. This can lead to race conditions where the stock updates and stock moves are not properly synchronized, potentially causing data inconsistencies.

--- R05 ---
file: src/orders/fulfil.ts
lines: 6-9
header: Unawaited async forEach
content:
Calling `forEach` with an async callback drops the promises it returns, so the stock decrement and stock_moves insert for each line are never awaited by the transaction. The transaction resolves after only the order-status update, so it can commit or roll back while those queries are still pending: stock decrements may be lost or executed outside the transaction while the order is already marked fulfilled, and query failures inside the callback surface as unhandled promise rejections. Lines also run concurrently, interleaving updates for multi-line orders and racing when the same SKU appears on more than one line. Trigger: fulfilling any order with at least one line. Restore the previously-correct sequential `for...of` loop with awaits.

=== END OF REMARKS ===
