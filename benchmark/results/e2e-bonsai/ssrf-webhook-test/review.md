## PR Reviewer Guide 🔍

Here are some key observations to aid the review process:

### ⚠️ Risk checks: 1 finding(s) detected

- **Risky shapes (1):** `Removed JS/TS function` in `src/webhooks/url-guard.ts`

### ⏱️ Estimated effort to review: 3 🔵🔵🔵⚪⚪

### 🧪 PR contains tests

### 🔒 Security concerns

**SSRF in POST /webhooks/test:**
 The endpoint accepts a user-supplied URL, fetches it with `redirect: 'follow'`, and returns the response body to the caller. No URL validation (e.g. `assertPublicUrl`) is performed before the fetch. An authenticated user can target internal addresses such as `http://169.254.169.254/latest/meta-data/` (AWS instance metadata) or `http://10.0.0.1:5432` (internal database) and read the returned content, enabling data exfiltration. The `redirect: 'follow'` option further amplifies the risk by allowing a public URL that redirects to an internal address to be resolved to the internal target.

### ⚡ Recommended focus areas for review

#### 
**SSRF in test endpoint**

The POST /webhooks/test handler fetches a user-supplied URL with no validation and `redirect: 'follow'`, allowing an authenticated caller to reach internal services (e.g. cloud metadata at 169.254.169.254, internal APIs) and read their response body, which is returned in the JSON response (`body: text.slice(0, 500)`). This is a classic SSRF with data-exfiltration. The fix is to validate the URL with `assertPublicUrl` before fetching and switch to `redirect: 'manual'` so redirects cannot bypass the check. Note that `assertPublicUrl` must also be added to the existing `./url-guard` import on line 6.

**Suggested fix**

```text
const target = await assertPublicUrl(url)
const response = await fetch(target, {
  method: 'POST',
  redirect: 'manual',
  headers: { 'Content-Type': 'application/json', 'User-Agent': 'Acme-Webhooks/1.0' },
  body: payload,
  signal: AbortSignal.timeout(5000),
})
```



