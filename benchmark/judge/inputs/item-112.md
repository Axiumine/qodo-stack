# Judge input item-112

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-112.json. Use only this file and the rubric.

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


## File: 'src/http/client.ts'

@@ -1,12 +1,15 @@ 
__new hunk__
1  export interface Options {
2 +  /** 0 disables retries, required for non-idempotent calls. */
3    retries?: number
4 +  method?: string
5  }
6  
7  export async function request(url: string, options: Options = {}) {
8 +  const retries = options.retries || 3
9 +  const method = options.method ?? 'GET'
10    for (let attempt = 0; attempt <= retries; attempt++) {
11 +    const res = await fetch(url, { method })
12      if (res.ok) {
13        return res
14      }
15    }
__old hunk__
 export interface Options {
   retries?: number
 }
 
 export async function request(url: string, options: Options = {}) {
-  const retries = options.retries ?? 3
   for (let attempt = 0; attempt <= retries; attempt++) {
-    const res = await fetch(url)
     if (res.ok) {
       return res
     }
   }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/http/client.ts
lines: 10
header: Possible Bug
content:
The `retries` logic has a potential off-by-one error. The loop condition `attempt <= retries` means the code will attempt `retries + 1` times (initial attempt + retries). This could lead to more retry attempts than intended, especially if `retries` is set to 0 for non-idempotent calls.

--- R02 ---
file: src/http/client.ts
lines: 8
header: Retry Bug
content:
The comment says retries: 0 disables retries, but options.retries || 3 treats 0 as falsy and falls back to 3. A caller passing retries: 0 for a non-idempotent request will still get three attempts, potentially causing duplicate side effects.

--- R03 ---
file: src/http/client.ts
lines: 8
header: Retries zero no longer disables retries
content:
The PR changes `options.retries ?? 3` to `options.retries || 3`, so a retry count of `0` falls back to the default of `3` instead of being honored. This directly contradicts the newly added doc comment stating that `0` disables retries, meaning callers making non-idempotent requests cannot turn retries off and the request will be attempted 4 times instead of once.

--- R04 ---
file: src/http/client.ts
lines: 8
header: Logic Bug
content:
The retries logic uses || instead of ?? for the default value. The comment states "0 disables retries, required for non-idempotent calls", but || treats 0 as falsy, causing it to fall back to 3 retries instead of respecting the 0 value. This breaks the intended behavior where retries: 0 should disable retries.

--- R05 ---
file: src/http/client.ts
lines: 8
header: Possible Bug
content:
Changing the default from `??` to `||` makes an explicit `retries: 0` fall back to 3, because `0` is falsy. This directly contradicts the new doc comment on `Options.retries` ("0 disables retries, required for non-idempotent calls"): a caller issuing a POST/PUT with `retries: 0` will now retry up to 3 times on any non-ok response, duplicating side effects. Use `??` so only `undefined` triggers the default.

=== END OF REMARKS ===
