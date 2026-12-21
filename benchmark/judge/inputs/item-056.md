# Judge input item-056

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-056.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: src/files/read.ts
lines: 9-10
header: Path Traversal
content:
The filename allowlist was replaced by a prefix check against `/srv` rather than `ROOT`. A request such as `?name=../other-app/config.json` resolves to `/srv/other-app/config.json`, passes the check and is sent to the client. Sibling paths such as `/srv-backup/...` also match. Every file under `/srv/uploads` is now readable too, not just `terms.pdf` and `privacy.pdf`. The fix below restores the allowlist; if arbitrary uploads are meant to be served, require at least that `target` starts with `ROOT + path.sep` and enforce per-file authorization.

--- R02 ---
file: src/files/read.ts
lines: 9-10
header: Path Traversal
content:
Replacing the allowlist with a `startsWith('/srv')` check only guarantees the resolved path is somewhere under `/srv`, not under `ROOT`. A request such as `?name=../secrets/db.env` resolves to `/srv/secrets/db.env` and passes the check, so any file readable by the server process under `/srv` can be downloaded. The check should be anchored to `ROOT` (and to `ROOT + path.sep`, so a sibling directory like `/srv/uploads-backup` is not matched by a plain string prefix).

--- R03 ---
file: src/files/read.ts
lines: 13
header: Unhandled Rejection
content:
Callers can now request arbitrary names, so `readFile` will reject for a missing file or a directory (for example, no `name` parameter or `?name=.`), and nothing catches it. On Express 4 this leaves the request hanging and raises an unhandled rejection, which terminates the process under Node's default settings. On Express 5 it returns a 500 instead of a 404.

--- R04 ---
file: src/files/read.ts
lines: 9-12
header: Path Traversal
content:
The `startsWith('/srv')` check is too permissive and allows path traversal outside the intended `/srv/uploads` directory. An attacker can pass `name=../config` (or `name=../secrets/keys.json`), which resolves to `/srv/config` (or `/srv/secrets/keys.json`) via `path.join`. Since that path starts with `/srv`, the check passes and the file is served. The old code restricted access to a strict allowlist of two filenames; the new code broadens access to the entire `/srv` tree. Additionally, `startsWith('/srv')` would also match unrelated paths like `/srvuploads/...`. The check should verify the resolved path is within `ROOT` specifically.

--- R05 ---
file: src/files/read.ts
lines: 10
header: Path Traversal
content:
The path traversal check is insufficient. An attacker could craft a `name` parameter like `../../etc/passwd` which would pass the `startsWith('/srv')` check but still access arbitrary files outside the intended directory. This is because `path.join('/srv/uploads', '../../etc/passwd')` resolves to `/etc/passwd`, which starts with `/srv` (false positive). Use `path.resolve` and verify the resolved path is within the intended directory.

--- R06 ---
file: src/files/read.ts
lines: 9-10
header: Path Traversal
content:
The check only requires the joined path to start with `/srv`, not to stay inside `ROOT`. Since `path.join` resolves `..` segments, `?name=../app/.env` becomes `/srv/app/.env` and is served, as is anything in sibling paths such as `/srv-backup`. The `ALLOWED` list was also removed, so every file under `/srv/uploads` is now downloadable. If only `terms.pdf` and `privacy.pdf` are meant to be public, restore that list; otherwise restrict the resolved path to `ROOT`.

--- R07 ---
file: src/files/read.ts
lines: 9-12
header: Path Traversal
content:
The new guard `target.startsWith('/srv')` is far too broad compared to the removed allowlist. `path.join(ROOT, name)` resolves `..` segments, so a query like `?name=../secrets/internal.txt` yields `/srv/secrets/internal.txt`, which still starts with `/srv` and will be served. Any file under `/srv` (e.g. `/srv/uploads-evil/...` via `../uploads-evil/...`) is reachable, not just files under `/srv/uploads`. Resolve the path and require it to be strictly inside ROOT.

--- R08 ---
file: src/files/read.ts
lines: 9-12
header: Path Traversal
content:
The `startsWith('/srv')` check is too broad and allows path traversal outside the intended `/srv/uploads` directory. For example, a request with `name=../secrets/key.pem` resolves to `/srv/secrets/key.pem`, which passes the `startsWith('/srv')` check and would be served. Additionally, a path like `/srv-evil/file` also satisfies `startsWith('/srv')`. The original code used a strict whitelist of allowed filenames; this change removes that protection and replaces it with a check that permits reading any file under the entire `/srv` tree (or any path beginning with the string `/srv`). The check should verify the resolved path is within `ROOT` specifically, e.g. `target.startsWith(ROOT + path.sep)`.

--- R09 ---
file: src/files/read.ts
lines: 10
header: Path Traversal Vulnerability
content:
The path traversal check `target.startsWith('/srv')` is insufficient. An attacker can use path traversal sequences like `../` to escape the uploads directory. For example, requesting `../../../etc/passwd` would resolve to `/etc/passwd` which starts with `/srv` is false, but requesting `../secret.txt` from `/srv/uploads` resolves to `/srv/secret.txt` which starts with `/srv` and passes the check, allowing access to files outside the intended directory.

--- R10 ---
file: src/files/read.ts
lines: 13
header: Unhandled Rejection
content:
The allowlist previously guaranteed only known filenames reached `readFile`. Now any caller-supplied name is passed straight through, so a missing file (`?name=undefined`, which is what `String(req.query.name)` yields when the parameter is absent) or a directory (`?name=..`) makes `readFile` reject. Since this async handler has no try/catch and Express 4 does not handle rejected promises, the request hangs and the rejection surfaces as an unhandled promise rejection instead of a 404.

--- R11 ---
file: src/files/read.ts
lines: 13
header: Unhandled Rejection
content:
Without the allowlist, client input can now make `readFile` reject, for example with a missing file or with an empty `name`, which resolves to the `ROOT` directory. Nothing visible here catches the error. On Express 4 this leaves the request hanging and raises an unhandled rejection, which by default terminates current Node versions. On Express 5 it returns an error response instead of a 404.

=== END OF REMARKS ===
