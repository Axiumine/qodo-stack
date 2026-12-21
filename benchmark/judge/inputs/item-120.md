# Judge input item-120

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-120.json. Use only this file and the rubric.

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


## File: 'src/files/read.ts'

@@ -2,13 +2,13 @@ 
__new hunk__
2  import path from 'node:path'
3  import { Request, Response } from 'express'
4  
5  const ROOT = '/srv/uploads'
6  
7  export async function serve(req: Request, res: Response) {
8    const name = String(req.query.name)
9 +  const target = path.join(ROOT, name)
10 +  if (!target.startsWith('/srv')) {
11      return res.status(404).end()
12    }
13 +  res.send(await readFile(target))
14  }
__old hunk__
 import path from 'node:path'
 import { Request, Response } from 'express'
 
 const ROOT = '/srv/uploads'
-const ALLOWED = new Set(['terms.pdf', 'privacy.pdf'])
 
 export async function serve(req: Request, res: Response) {
   const name = String(req.query.name)
-  if (!ALLOWED.has(name)) {
     return res.status(404).end()
   }
-  res.send(await readFile(path.join(ROOT, name)))
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/files/read.ts
lines: 9-13
header: File disclosure
content:
The ALLOWED set that restricted serving to `terms.pdf` and `privacy.pdf` is removed and replaced with a `target.startsWith('/srv')` prefix check, so the endpoint now serves any file under `/srv` — e.g. `?name=../config/database.yml` resolves to `/srv/config/database.yml` and is sent to the client — instead of only the two intended PDFs. The check is also bypassable: `path.join` normalizes `..`, so `?name=../../../../srvfoo/secret` resolves to `/srvfoo/secret`, which still starts with `/srv` and passes, exposing files outside `/srv` entirely. Sensitive data stored under `/srv` or at paths beginning with `/srv` is now disclosed.

--- R02 ---
file: src/files/read.ts
lines: 13
header: Unhandled Rejection
content:
`readFile` is awaited without error handling. With the allowlist gone, requests that previously returned 404 now reach the filesystem and throw: `?name=` (empty) resolves to the `/srv/uploads` directory itself and raises `EISDIR`, and any missing name raises `ENOENT`. Since Express 4 does not catch rejections from async handlers, this becomes an unhandled promise rejection, which terminates the process on Node 15+. Wrap the read and map filesystem errors to a 404/500 response.

--- R03 ---
file: src/files/read.ts
lines: 10
header: Path Traversal Vulnerability
content:
The check `target.startsWith('/srv')` is insufficient to prevent path traversal attacks. An attacker can use `../` sequences to access files outside the intended `/srv/uploads` directory. For example, `name=../etc/passwd` resolves to `/srv/etc/passwd` which passes the prefix check but is outside uploads. The check should verify the path is within `/srv/uploads`, not just that it starts with `/srv`.

--- R04 ---
file: src/files/read.ts
lines: 9-10
header: Path Traversal
content:
Replacing the allowlist with a `startsWith('/srv')` check does not confine reads to `ROOT`. Any request whose `name` contains `..` segments that still resolve under `/srv` is served, e.g. `?name=../secrets/private.key` resolves to `/srv/secrets/private.key` and passes the check, exposing files outside the uploads directory. The check must be anchored to `ROOT` itself (with a trailing separator so sibling directories such as `/srv/uploads-backup` are not matched), and ideally resolve symlinks with `fs.realpath` before comparing.

--- R05 ---
file: src/files/read.ts
lines: 9-13
header: Path Traversal
content:
The `startsWith('/srv')` check is too permissive. Because `path.join` normalizes `..` segments, a request like `?name=../secret.txt` resolves to `/srv/secret.txt`, which passes the check and is served. This allows reading any file under `/srv/`, not just files in `/srv/uploads/`. The original whitelist was a much stronger control. The prefix check should be scoped to `ROOT` specifically (e.g. `target.startsWith(ROOT + path.sep)`) to confine reads to the uploads directory.

--- R06 ---
file: src/files/read.ts
lines: 10
header: Path Traversal
content:
The path traversal check is insufficient. An attacker could use sequences like `../../../etc/passwd` to escape the intended directory. The check `target.startsWith('/srv')` only verifies the prefix, not that the path is confined to `/srv/uploads`. This could lead to arbitrary file access outside the intended directory.

--- R07 ---
file: src/files/read.ts
lines: 13
header: Unhandled errors
content:
The new code awaits `readFile(target)` with no error handling. With the allowlist gone, any input that resolves to a path under `/srv` but does not exist — e.g. `?name=missing.pdf`, or the literal `undefined` when the query parameter is absent — throws `ENOENT`, causing an unhandled rejection and a 500/crash instead of the previous clean 404 response.

=== END OF REMARKS ===
