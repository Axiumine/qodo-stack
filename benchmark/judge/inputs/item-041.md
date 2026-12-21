# Judge input item-041

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-041.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: src/users/list.ts
lines: 5
header: Off-by-one page offset
content:
The doc comment says pages are numbered from 1, but the offset is computed as `page * limit`, so page 1 returns rows starting at `limit`, skipping the first page entirely. For page 1 with limit 10, the first 10 users are never returned. The offset should be `(page - 1) * limit`.

--- R02 ---
file: src/users/list.ts
lines: 5
header: Wrong Offset for First Page
content:
The doc comment states that pages are numbered from 1, but the offset is computed as `page * limit`. Calling `listUsers(1, limit)` therefore skips the first `limit` rows and returns the second page's data, while only page 0 returns rows from the start. Compute the offset as `(page - 1) * limit` so that page 1 begins at offset 0, matching the documented 1-based paging contract.

--- R03 ---
file: src/users/list.ts
lines: 5
header: Off-by-one pagination
content:
The comment states pages are numbered from 1, but the offset is computed as `page * limit`. For page 1 this yields `offset = limit`, which skips the first page of results entirely. The first `limit` rows are never returned by any page. The correct formula for 1-based page numbering is `(page - 1) * limit`.

--- R04 ---
file: src/users/list.ts
lines: 5
header: Possible Bug
content:
The calculation of `offset` as `page * limit` assumes pages are 0-indexed, but the comment states pages are numbered from 1. This will cause incorrect pagination (e.g., page 1 will skip the first `limit` records). The offset should be `(page - 1) * limit` to align with 1-based indexing.

--- R05 ---
file: src/users/list.ts
lines: 5
header: Pagination Bug
content:
The offset calculation is incorrect. With pages numbered from 1, page 1 should start at offset 0, but the current formula `page * limit` gives offset = limit for page 1, causing the first page to skip the first `limit` records. The correct formula should be `(page - 1) * limit`.

--- R06 ---
file: src/users/list.ts
lines: 5
header: Off-by-one
content:
Pages are documented as numbered from 1, but the offset is computed as `page * limit`. Requesting page 1 skips the first `limit` users and returns the second page, so the first page is unreachable through valid page numbers.

--- R07 ---
file: src/users/list.ts
lines: 5
header: Off-by-one
content:
The doc comment states pages are numbered from 1, but the offset is computed as `page * limit`. With this, `listUsers(1, 20)` returns rows 21-40 and the first page of results is never reachable. The offset should be `(page - 1) * limit`. Note also that a negative `page` (or `limit`) would produce a negative OFFSET/LIMIT and cause the query to fail, so validating the inputs would be worthwhile.

--- R08 ---
file: src/users/list.ts
lines: 5
header: Off-by-one pagination
content:
The comment states pages are numbered from 1, but `offset = page * limit` skips `limit` rows on page 1. For example, with `page=1, limit=10`, the offset is 10 instead of 0, so the first 10 users are never returned. The correct formula is `(page - 1) * limit`.

--- R09 ---
file: src/users/list.ts
lines: 5
header: Off-by-one Pagination
content:
Pages are documented as numbered from 1, but the offset is computed as `page * limit`. Requesting page 1 skips the first `limit` users and returns the second page, so every page is shifted by one and the first `limit` users are unreachable through any valid page number.

=== END OF REMARKS ===
