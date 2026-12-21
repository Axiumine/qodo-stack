# Judge input item-063

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-063.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/billing/charge.ts
lines: 11-13
header: Resource Leak
content:
The try/finally block was removed, causing the lock to never be released if gateway.charge() throws an error. This creates a resource leak where locks remain held indefinitely on failure.

--- R02 ---
file: src/billing/charge.ts
lines: 7-13
header: Lock Leak
content:
Removing the `try/finally` means `release()` now runs only on success. If `balances.get` rejects, the account is frozen (the new `throw`), or `gateway.charge` rejects (e.g. a declined payment or network timeout), the lock for `accountId` is never released. Later `charge` calls for that account can then block in `locks.acquire`, even after the failure is resolved or the account is unfrozen.

--- R03 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak
content:
The `try/finally` that guaranteed `release()` was removed, so the account lock is now only released on the success path. Any throw between acquiring the lock and the `release()` call — `balances.get` failing, `balance` being undefined so `balance.frozen` raises a TypeError, the frozen-account `Error`, or `gateway.charge` rejecting (network/timeout/decline) — leaves the lock held forever, deadlocking every subsequent charge for that `accountId`. Restore the `finally` block so release happens regardless of outcome.

--- R04 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak
content:
The lock acquired via `locks.acquire(accountId)` is never released if an exception is thrown. In the old code, `release()` was in a `finally` block guaranteeing cleanup. In the new code, `release()` is only called on the happy path after `gateway.charge()` succeeds. If `balances.get()` throws, the frozen-account check throws, or `gateway.charge()` throws, the lock is leaked permanently, causing subsequent calls for that account to deadlock or starve.

--- R05 ---
file: src/billing/charge.ts
lines: 5-13
header: Possible Bug
content:
The new code does not handle the case where `gateway.charge` throws an error. If `gateway.charge` throws, the lock will not be released, leading to a deadlock. The old code used a try-finally block to ensure the lock was always released.

--- R06 ---
file: src/billing/charge.ts
lines: 7-13
header: Lock Leak
content:
Removing the `try/finally` means `release()` runs only on success. A frozen account, or a rejection from `balances.get` or `gateway.charge` (e.g. a declined card or network error), exits the function with the account lock still held. Later charges for that `accountId` can then block or fail until the lock expires, if it ever does.

--- R07 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock leak on error
content:
The `try/finally` that guaranteed `release()` is called has been removed. If `balances.get()` or `gateway.charge()` throws (or the account is frozen and the `throw` on line 9 fires), the lock acquired on line 6 is never released. This will permanently block all subsequent `charge` calls for that account, effectively a deadlock. The fix is to restore the `try/finally` around the body after acquiring the lock.

--- R08 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak on Error
content:
The PR removed the try/finally around the charge path. If `balances.get` throws, if the account is frozen (the new throw at line 9), or if `gateway.charge` rejects, `release()` is never called and the per-account lock is held indefinitely, blocking all future charges for that account. The old code released the lock in a finally block; the new code must do the same.

=== END OF REMARKS ===
