# Judge input item-125

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-125.json. Use only this file and the rubric.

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


## File: 'src/users/list.ts'

@@ -1,5 +1,7 @@ 
__new hunk__
1  import { db } from '../db'
2  
3 +/** Pages are numbered from 1. */
4 +export async function listUsers(page: number, limit: number) {
5 +  const offset = page * limit
6 +  return db.query('SELECT id, name FROM users ORDER BY id LIMIT $1 OFFSET $2', [limit, offset])
7  }
__old hunk__
 import { db } from '../db'
 
-export async function listUsers(limit: number) {
-  return db.query('SELECT id, name FROM users ORDER BY id LIMIT $1', [limit])
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/users/list.ts
lines: 5
header: Possible Bug
content:
The offset calculation `page * limit` assumes pages are 1-indexed, but the SQL `OFFSET` is 0-indexed. This can cause the first page to skip the first `limit` rows. For example, if `page=1` and `limit=10`, the offset will be `10`, causing the query to skip the first 10 rows. This should be `offset = (page - 1) * limit`.

--- R02 ---
file: src/users/list.ts
lines: 5
header: Pagination Bug
content:
The offset is calculated as page * limit, so page 1 skips the first limit rows. For 1-based pages, offset should be (page - 1) * limit; otherwise the first page is empty and subsequent pages are shifted.

--- R03 ---
file: src/users/list.ts
lines: 5
header: Pagination Offset Bug
content:
The offset calculation `page * limit` is incorrect for 1-based page numbering. With pages starting at 1, page 1 should have offset 0, page 2 should have offset `limit`, etc. The current formula skips the first `limit` records on page 1. Correct formula is `(page - 1) * limit`.

--- R04 ---
file: src/users/list.ts
lines: 5
header: Offset Bug
content:
The doc comment states pages are numbered from 1, but the offset is computed as `page * limit`. With page = 1 the offset equals `limit`, so the first page skips the first `limit` users: a call like `listUsers(1, 10)` returns users 11-20 instead of users 1-10, and the first page is unreachable under the documented contract. Use `(page - 1) * limit` so page 1 starts at offset 0.

--- R05 ---
file: src/users/list.ts
lines: 5
header: Off-by-one
content:
The doc comment states pages are numbered from 1, but the offset is computed as `page * limit`. With `page = 1` the query starts at `OFFSET limit`, so the first page of results is silently skipped and callers asking for page 1 get page 2 data. The offset should be `(page - 1) * limit`.

=== END OF REMARKS ===
