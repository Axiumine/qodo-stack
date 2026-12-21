## PR Reviewer Guide 🔍

Here are some key observations to aid the review process:

### ⚠️ Risk checks: 2 finding(s) detected

- **Sensitive paths (2):** `package.json`, `server/db/migrations/0031_notes_client_key.sql`

### ⏱️ Estimated effort to review: 3 🔵🔵🔵⚪⚪

### 🧪 PR contains tests

### 🔒 No security concerns identified

### ⚡ Recommended focus areas for review

#### 
**Null header check**

req.get('Idempotency-Key') returns null (not undefined) in some Express versions when the header is absent. The guard clientKey !== undefined would then pass null into CLIENT_KEY.test(null), which coerces to the string "null" and fails the regex, causing a 400 for every request that omits the header. Use clientKey == null (or check for both null and undefined) to safely skip validation when the header is not provided.

**Suggested fix**

```text
if (clientKey != null && !CLIENT_KEY.test(clientKey)) {
```



