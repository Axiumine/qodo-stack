# Judge input item-080

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-080.json. Use only this file and the rubric.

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


## File: 'src/dashboard/load.ts'

@@ -1,8 +1,10 @@ 
__new hunk__
1  import { api } from '../api'
2  
3  export async function loadDashboard(userId: string) {
4 +  const [profile, invoices, alerts] = await Promise.all([
5 +    api.profile(userId),
6 +    api.invoices(userId),
7 +    api.alerts(userId),
8 +  ])
9    return { profile, invoices, alerts }
10  }
__old hunk__
 import { api } from '../api'
 
 export async function loadDashboard(userId: string) {
-  const profile = await api.profile(userId)
-  const invoices = await api.invoices(userId)
-  const alerts = await api.alerts(userId)
   return { profile, invoices, alerts }
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (1) ===

--- R01 ---
file: src/dashboard/load.ts
lines: 4-8
header: Partial-failure semantics change
content:
Switching from sequential awaits to Promise.all means all three API calls fire concurrently and all complete even if one rejects. Previously, a failure in api.profile() prevented the invoices and alerts requests from being made at all. If these calls have side effects (rate-limit consumption, logging, billing) or if the caller depends on a specific error (e.g., a profile error), the behavior changes: the thrown error may now come from a different call than before, and extra requests are issued on failure. Worth confirming this is acceptable, or handling partial failures explicitly (e.g., Promise.allSettled) if per-call error handling matters.

=== END OF REMARKS ===
