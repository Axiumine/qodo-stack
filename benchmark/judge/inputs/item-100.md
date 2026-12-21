# Judge input item-100

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-100.json. Use only this file and the rubric.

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


## File: 'src/documents/download.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import { Request, Response } from 'express'
2  import { findDocument } from './repository'
3 +import { canAccess } from './permissions'
4  import { storage } from '../storage'
5  
6  export async function download(req: Request, res: Response) {
7    const doc = await findDocument(req.params.id)

@@ -7,8 +8,8 @@ export async function download(req: Request, res: Response) {
__new hunk__
8    if (!doc) {
9      return res.status(404).end()
10    }
11 +  if (!canAccess(req.user, doc)) {
12      return res.status(403).end()
13    }
14    const stream = await storage.read(doc.path)
15    stream.pipe(res)
__old hunk__
   if (!doc) {
     return res.status(404).end()
   }
-  if (doc.ownerId !== req.user.id) {
     return res.status(403).end()
   }
   const stream = await storage.read(doc.path)
   stream.pipe(res)


## File: 'src/documents/permissions.ts'

@@ -0,0 +1,10 @@
__new hunk__
1 +import { findShare } from './repository'
2 +import { Doc, User } from '../types'
3 +
4 +export async function canAccess(user: User, doc: Doc): Promise<boolean> {
5 +  if (doc.ownerId === user.id) {
6 +    return true
7 +  }
8 +  const share = await findShare(doc.id, user.id)
9 +  return share !== null
10 +}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/documents/permissions.ts
lines: 8
header: Possible Bug
content:
The `findShare` function is called without error handling, which could lead to unhandled exceptions if the function throws. Consider wrapping the call in a try-catch block or ensuring `findShare` handles its own errors.

--- R02 ---
file: src/documents/permissions.ts
lines: 9
header: Share check may grant universal access
content:
canAccess treats a missing share as denied only when findShare resolves to exactly null; `share !== null` is also true for undefined. If findShare resolves undefined when no share exists (a common repository convention), every non-owner passes the check and canAccess effectively grants universal access. Verify findShare's return contract or use a nullish comparison so a missing share means no access.

--- R03 ---
file: src/documents/download.ts
lines: 11
header: Missing await on permission check
content:
canAccess is async and returns a Promise<boolean>, so `!canAccess(req.user, doc)` always evaluates to false because a Promise is truthy. The 403 branch is dead code: any authenticated user can download any document they neither own nor have a share to. Trigger: a download request for a document id belonging to another user, with no share record for the requester.

--- R04 ---
file: src/documents/download.ts
lines: 11-13
header: Authorization Bypass
content:
`canAccess` is an async function returning `Promise<boolean>`, but it is used here without `await`. A Promise object is always truthy, so `!canAccess(...)` is always `false` and the 403 branch is dead code. Any authenticated user can download any document by ID, including documents they neither own nor have a share for — a regression versus the previous `doc.ownerId !== req.user.id` check.

--- R05 ---
file: src/documents/download.ts
lines: 11
header: Missing await
content:
The `canAccess` function is async and returns a Promise<boolean>, but it's called without `await`. This causes the condition to always evaluate to true (since Promise objects are truthy), bypassing the permission check entirely. Any user could download any document regardless of ownership or sharing status.

--- R06 ---
file: src/documents/download.ts
lines: 11
header: Possible Bug
content:
The `canAccess` function is called without checking if `req.user` exists, which could lead to a runtime error if `req.user` is undefined or null. This should be validated before calling `canAccess`.

--- R07 ---
file: src/documents/download.ts
lines: 11
header: Authorization bypass
content:
canAccess is async, but the result is not awaited. The if condition checks a Promise object, which is always truthy, so the 403 check is skipped for non-owners. A user without access can still download a document.

=== END OF REMARKS ===
