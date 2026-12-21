# Judge input item-019

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-019.json. Use only this file and the rubric.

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


## File: 'app/scheduler.py'

@@ -1,10 +1,10 @@ 
__new hunk__
1  from app.queue import queue
2  
3  
4  def register(tenants):
5      for tenant in tenants:
6 +        queue.every_hour(lambda: sync_tenant(tenant))
7  
8  
9  def sync_tenant(tenant):
10      tenant.sync()
__old hunk__
 from app.queue import queue
 
 
 def register(tenants):
     for tenant in tenants:
-        queue.run_now(sync_tenant, tenant)
 
 
 def sync_tenant(tenant):
     tenant.sync()
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: app/scheduler.py
lines: 6
header: Closure captures loop variable
content:
The lambda `lambda: sync_tenant(tenant)` closes over the loop variable `tenant` by reference, not by value. After the loop finishes, every scheduled job will reference the final tenant, so all hourly jobs will sync the same (last) tenant instead of each tenant. Fix by binding the value as a default argument, e.g. `lambda tenant=tenant: sync_tenant(tenant)`.

--- R02 ---
file: app/scheduler.py
lines: 6
header: Late-binding closure bug
content:
The lambda `lambda: sync_tenant(tenant)` captures the loop variable `tenant` by reference. Since `queue.every_hour` schedules the callback to run later, by the time any of the scheduled tasks execute, `tenant` will hold the value from the last iteration of the `for` loop. This means every scheduled task will sync the last tenant instead of its own. The fix is to bind the current value via a default argument: `lambda t=tenant: sync_tenant(t)`.

--- R03 ---
file: app/scheduler.py
lines: 6
header: Lambda Closure Bug
content:
The lambda captures `tenant` by reference, not by value. When the scheduled task executes later, all lambdas will reference the final value of `tenant` from the loop, causing all tenants to sync with the last tenant in the list instead of their respective tenants.

--- R04 ---
file: app/scheduler.py
lines: 6
header: Late Binding
content:
The lambda looks up `tenant` when the job runs, not when it is registered. Since the hourly jobs run after the loop in `register` has finished, every job syncs the last tenant in `tenants`, and the other tenants are never synced. This happens whenever more than one tenant is registered. Bind the current value as a default argument.

--- R05 ---
file: app/scheduler.py
lines: 6
header: Possible Bug
content:
The change from `queue.run_now(sync_tenant, tenant)` to `queue.every_hour(lambda: sync_tenant(tenant))` may introduce a bug if the `queue.every_hour` method does not properly handle the tenant parameter. If `queue.every_hour` expects a different signature or does not pass the tenant correctly, the `sync_tenant` function may not receive the tenant argument, leading to a failure or incorrect behavior.

--- R06 ---
file: app/scheduler.py
lines: 6
header: Late Binding Bug
content:
The lambda captures the loop variable `tenant` by reference, not by value. Since `tenant` is rebound on each iteration, every job scheduled by `every_hour` will resolve to the last tenant in the list once the loop finishes, so all tenants end up syncing the same (last) tenant and the others are never synced. Bind the current value as a default argument so each closure keeps its own tenant.

--- R07 ---
file: app/scheduler.py
lines: 6
header: Late Binding
content:
The lambda captures the loop variable `tenant` by reference, not its value at registration time. The hourly jobs run after `register` has looped through the tenants, so with two or more tenants every job syncs the last one and the others are never synced.

--- R08 ---
file: app/scheduler.py
lines: 6
header: Late-binding closure bug
content:
The lambda `lambda: sync_tenant(tenant)` captures the loop variable `tenant` by reference. After the `for` loop finishes, `tenant` holds the last value from the iterable. When the scheduled tasks fire (every hour), every registered task will call `sync_tenant` with only the last tenant, silently skipping all others. The previous code (`queue.run_now(sync_tenant, tenant)`) passed the value eagerly, so it was unaffected. Fix by binding the value at definition time via a default argument.

--- R09 ---
file: app/scheduler.py
lines: 6
header: Behavioral Change
content:
The scheduling behavior changed from immediate execution (`run_now`) to hourly execution (`every_hour`). This changes when tenant synchronization happens, which may not be the intended behavior for a registration function that should likely sync tenants immediately.

=== END OF REMARKS ===
