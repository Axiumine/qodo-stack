# Judge input item-143

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-143.json. Use only this file and the rubric.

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


## File: 'src/billing/charge.ts'

@@ -1,11 +1,14 @@ 
__new hunk__
1  import { locks } from '../locks'
2  import { gateway } from './gateway'
3 +import { balances } from './balances'
4  
5  export async function charge(accountId: string, cents: number) {
6    const release = await locks.acquire(accountId)
7 +  const balance = await balances.get(accountId)
8 +  if (balance.frozen) {
9 +    throw new Error('account frozen')
10    }
11 +  const receipt = await gateway.charge(accountId, cents)
12 +  release()
13 +  return receipt
14  }
__old hunk__
 import { locks } from '../locks'
 import { gateway } from './gateway'
 
 export async function charge(accountId: string, cents: number) {
   const release = await locks.acquire(accountId)
-  try {
-    return await gateway.charge(accountId, cents)
-  } finally {
-    release()
   }
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/billing/charge.ts
lines: 5-14
header: Lock Leak
content:
The `try/finally` that guaranteed `release()` was removed, so the account lock is now only released on the success path. Any throw after `locks.acquire` — `balances.get` failing, the `account frozen` error, or `gateway.charge` rejecting/timeout — leaves the lock held forever, permanently blocking all subsequent charges for that account (and any retry logic will hang on `locks.acquire`). Restore the `finally` block so the lock is always released.

--- R02 ---
file: src/billing/charge.ts
lines: 5-13
header: Lock leak on error paths
content:
The PR removes the try/finally that previously guaranteed release() ran after locks.acquire(). Any failure after the lock is acquired — balances.get throwing, or the frozen-account check throwing — skips release(), leaking the per-account lock. A subsequent charge call for the same account blocks indefinitely (deadlock / resource leak). Trigger: calling charge on a frozen account, or when the balance lookup or gateway.charge errors.

--- R03 ---
file: src/billing/charge.ts
lines: 11-13
header: Resource Leak
content:
The try/finally block was removed, so if gateway.charge() throws an error, the lock acquired via locks.acquire() will never be released. This can cause deadlocks or resource exhaustion in production.

--- R04 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak
content:
The lock acquired at the start is not released if `balances.get`, the frozen-account check, or `gateway.charge` throws. This can leave the account locked for subsequent charges.

--- R05 ---
file: src/billing/charge.ts
lines: 7-10
header: Missing Error Handling
content:
If balances.get(accountId) throws an error, the lock is acquired but never released since there's no try/finally to ensure cleanup.

--- R06 ---
file: src/billing/charge.ts
lines: 5-13
header: Possible Bug
content:
The new code does not handle the case where `gateway.charge` throws an error. If `gateway.charge` throws, the lock will not be released, leading to a deadlock. The old code used a try-finally block to ensure the lock was released in all cases.

=== END OF REMARKS ===
