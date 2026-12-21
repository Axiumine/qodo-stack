# Judge input item-085

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-085.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: src/documents/download.ts
lines: 11
header: Missing await on async call
content:
`canAccess` is an async function returning `Promise<boolean>`, but it is called without `await`. A Promise is always truthy, so `!canAccess(req.user, doc)` is always `false`, meaning the 403 check never fires. Any authenticated user can download any document regardless of ownership or share status. This is a critical access-control bypass.

--- R02 ---
file: src/documents/download.ts
lines: 11
header: Missing await on permission check
content:
`canAccess` is async and returns a Promise, but the download handler never awaits it. Because a Promise is always truthy, `!canAccess(req.user, doc)` is always false, so the 403 branch never executes and the permission check is a no-op. Trigger: any authenticated request to download a document the user neither owns nor has a share for — the content is streamed instead of being rejected with 403.

--- R03 ---
file: src/documents/download.ts
lines: 11
header: Authorization Bypass
content:
`canAccess` is async but is called without `await`. It returns a Promise, which is always truthy, so `!canAccess(...)` is always false and the 403 branch never runs. Any user who reaches this handler with a valid document ID can download the file, even if they neither own it nor have a share. A rejection from `findShare` would also go unhandled while the file is still streamed.

--- R04 ---
file: src/documents/download.ts
lines: 11
header: Missing await on async permission check
content:
The canAccess() function is async but is called without await. Since a Promise is always truthy, the condition `if (!canAccess(req.user, doc))` will always evaluate to false, meaning the 403 response is never returned. This completely bypasses the permission system and allows any user to download any document, creating a critical security vulnerability.

--- R05 ---
file: src/documents/permissions.ts
lines: 9
header: Loose null check on share
content:
`findShare` may return `undefined` (or a falsy value) rather than `null` when no share exists; `share !== null` would then evaluate to true and grant access. Use a truthiness check (`return share != null` or `return !!share`) to be safe.

--- R06 ---
file: src/documents/download.ts
lines: 11
header: Broken Access Control
content:
`canAccess` is an async function returning a `Promise<boolean>`, but the result is used without `await`. A Promise object is always truthy, so `!canAccess(...)` is always `false` and the 403 branch is never taken. Any authenticated user can download any document by ID, including documents they do not own and have no share for — a regression from the previous `doc.ownerId !== req.user.id` check.

--- R07 ---
file: src/documents/download.ts
lines: 11
header: Authorization Bypass
content:
`canAccess` is `async` but is called without `await`. It returns a Promise, which is always truthy, so `!canAccess(...)` is always false and the 403 branch never runs. Any user who reaches this handler can download any existing document by ID, even if they neither own it nor have a share for it.

--- R08 ---
file: src/documents/permissions.ts
lines: 4-10
header: Possible Bug
content:
The `canAccess` function does not handle the case where `findShare` might throw an error. If `findShare` throws an exception, the function will not return a boolean as promised, potentially causing issues in the calling code.

--- R09 ---
file: src/documents/download.ts
lines: 11
header: Missing await on canAccess
content:
`canAccess` is async and returns a Promise<boolean>, but it is used synchronously in the condition. A Promise is always truthy, so `!canAccess(...)` is always false and the 403 branch is never reached. Any authenticated user can download any document, bypassing the owner check that was previously enforced.

--- R10 ---
file: src/documents/download.ts
lines: 11
header: Security: Access check bypassed
content:
`canAccess` is an async function returning `Promise<boolean>`, but it is called without `await` on line 11. A Promise object is always truthy, so `!canAccess(req.user, doc)` is always `false`, meaning the 403 branch is never reached. This effectively removes all access control on the download endpoint, allowing any authenticated user to download any document.

=== END OF REMARKS ===
