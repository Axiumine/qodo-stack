# Judge input item-202

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-202.json. Use only this file and the rubric.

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


## File: 'src/api/auth.ts'

@@ -3,9 +3,16 @@ 
__new hunk__
3  export interface TokenPair {
4    accessToken: string
5    refreshToken: string
6  }
7  
8 +export class UnauthorizedError extends Error {
9 +  constructor(message = 'signed out') {
10 +    super(message)
11 +    this.name = 'UnauthorizedError'
12 +  }
13 +}
14 +
15  export async function login(email: string, password: string): Promise<TokenPair> {
16    const response = await fetch(`${API_BASE}/auth/login`, {
17      method: 'POST',
18      headers: { 'Content-Type': 'application/json' },

@@ -20,11 +27,18 @@ 
__new hunk__
27  export async function refreshSession(refreshToken: string): Promise<TokenPair> {
28    const response = await fetch(`${API_BASE}/auth/refresh`, {
29      method: 'POST',
30      headers: { 'Content-Type': 'application/json' },
31      body: JSON.stringify({ refreshToken }),
32    })
33 +  if (response.status === 401) {
34 +    throw new UnauthorizedError('refresh token rejected')
35 +  }
36    if (!response.ok) {
37      throw new Error(`refresh failed with ${response.status}`)
38    }
39 +  const body = (await response.json()) as { accessToken?: unknown; refreshToken?: unknown }
40 +  if (typeof body.accessToken !== 'string' || typeof body.refreshToken !== 'string') {
41 +    throw new Error('refresh response has an unexpected shape')
42 +  }
43 +  return { accessToken: body.accessToken, refreshToken: body.refreshToken }
44  }
__old hunk__
 export async function refreshSession(refreshToken: string): Promise<TokenPair> {
   const response = await fetch(`${API_BASE}/auth/refresh`, {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify({ refreshToken }),
   })
   if (!response.ok) {
     throw new Error(`refresh failed with ${response.status}`)
   }
-  return (await response.json()) as TokenPair
 }


## File: 'src/api/client.test.ts'

@@ -0,0 +1,111 @@
__new hunk__
1 +import * as SecureStore from 'expo-secure-store'
2 +import { apiFetch, UnauthorizedError } from './client'
3 +import { expiresWithin, readExpiry } from './jwt'
4 +import { getAccessToken, saveTokens } from './tokens'
5 +
6 +jest.mock('../config', () => ({ API_BASE: 'https://api.example.test' }))
7 +jest.mock('expo-secure-store', () => {
8 +  const store = new Map<string, string>()
9 +  return {
10 +    getItemAsync: jest.fn(async (key: string) => store.get(key) ?? null),
11 +    setItemAsync: jest.fn(async (key: string, value: string) => {
12 +      store.set(key, value)
13 +    }),
14 +    deleteItemAsync: jest.fn(async (key: string) => {
15 +      store.delete(key)
16 +    }),
17 +  }
18 +})
19 +
20 +const fetchMock = jest.fn()
21 +global.fetch = fetchMock as unknown as typeof fetch
22 +
23 +function makeToken(exp: number): string {
24 +  const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
25 +  return `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode({ sub: 'u1', exp })}.signature`
26 +}
27 +
28 +function reply(status: number, body: unknown = {}) {
29 +  return { ok: status >= 200 && status < 300, status, json: async () => body }
30 +}
31 +
32 +const NOW = 1_800_000_000_000
33 +const fresh = makeToken(NOW / 1000 + 3600)
34 +const expiring = makeToken(NOW / 1000 + 30)
35 +
36 +beforeEach(async () => {
37 +  fetchMock.mockReset()
38 +  jest.spyOn(Date, 'now').mockReturnValue(NOW)
39 +  await SecureStore.deleteItemAsync('auth.accessToken')
40 +  await SecureStore.deleteItemAsync('auth.refreshToken')
41 +})
42 +
43 +afterEach(() => {
44 +  jest.mocked(Date.now).mockRestore()
45 +})
46 +
47 +describe('jwt helpers', () => {
48 +  it('reads exp in seconds and compares it with milliseconds', () => {
49 +    expect(readExpiry(fresh)).toBe(NOW / 1000 + 3600)
50 +    expect(expiresWithin(fresh, 60_000, NOW)).toBe(false)
51 +    expect(expiresWithin(expiring, 60_000, NOW)).toBe(true)
52 +  })
53 +
54 +  it('treats an unreadable token as expiring', () => {
55 +    expect(readExpiry('garbage')).toBeNull()
56 +    expect(expiresWithin('a.b.c', 60_000, NOW)).toBe(true)
57 +  })
58 +})
59 +
60 +describe('getAccessToken', () => {
61 +  it('returns a fresh token without refreshing', async () => {
62 +    await saveTokens(fresh, 'r1')
63 +    expect(await getAccessToken(NOW)).toBe(fresh)
64 +    expect(fetchMock).not.toHaveBeenCalled()
65 +  })
66 +
67 +  it('refreshes once for concurrent callers when the token is about to expire', async () => {
68 +    await saveTokens(expiring, 'r1')
69 +    fetchMock.mockResolvedValue(reply(200, { accessToken: fresh, refreshToken: 'r2' }))
70 +    const tokens = await Promise.all([getAccessToken(NOW), getAccessToken(NOW)])
71 +    expect(tokens).toEqual([fresh, fresh])
72 +    expect(fetchMock).toHaveBeenCalledTimes(1)
73 +    expect(await SecureStore.getItemAsync('auth.refreshToken')).toBe('r2')
74 +  })
75 +
76 +  it('keeps the current token when the refresh fails for a network reason', async () => {
77 +    await saveTokens(expiring, 'r1')
78 +    fetchMock.mockRejectedValue(new TypeError('Network request failed'))
79 +    expect(await getAccessToken(NOW)).toBe(expiring)
80 +  })
81 +})
82 +
83 +describe('apiFetch', () => {
84 +  it('sends the bearer token', async () => {
85 +    await saveTokens(fresh, 'r1')
86 +    fetchMock.mockResolvedValue(reply(200))
87 +    await apiFetch('/me')
88 +    expect(fetchMock).toHaveBeenCalledWith('https://api.example.test/me', expect.anything())
89 +    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
90 +    expect(new Headers(init.headers).get('Authorization')).toBe(`Bearer ${fresh}`)
91 +  })
92 +
93 +  it('refreshes and retries once when the server answers 401', async () => {
94 +    await saveTokens(fresh, 'r1')
95 +    fetchMock
96 +      .mockResolvedValueOnce(reply(401))
97 +      .mockResolvedValueOnce(reply(200, { accessToken: makeToken(NOW / 1000 + 7200), refreshToken: 'r2' }))
98 +      .mockResolvedValueOnce(reply(200, { id: 'me' }))
99 +    const response = await apiFetch('/me')
100 +    expect(response.status).toBe(200)
101 +    expect(fetchMock).toHaveBeenCalledTimes(3)
102 +    expect(fetchMock).toHaveBeenNthCalledWith(2, 'https://api.example.test/auth/refresh', expect.anything())
103 +  })
104 +
105 +  it('signs out when the refresh token is rejected', async () => {
106 +    await saveTokens(fresh, 'r1')
107 +    fetchMock.mockResolvedValueOnce(reply(401)).mockResolvedValueOnce(reply(401))
108 +    await expect(apiFetch('/me')).rejects.toBeInstanceOf(UnauthorizedError)
109 +    expect(await SecureStore.getItemAsync('auth.accessToken')).toBeNull()
110 +  })
111 +})


## File: 'src/api/client.ts'

@@ -1,18 +1,28 @@ 
__new hunk__
1  import { API_BASE } from '../config'
2 +import { UnauthorizedError } from './auth'
3 +import { clearTokens, getAccessToken, refreshTokens } from './tokens'
4  
5 +export { UnauthorizedError }
6  
7  export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
8 +  const url = `${API_BASE}${path}`
9    const headers = new Headers(init.headers)
10 +  const token = await getAccessToken()
11 +  if (token !== null) {
12      headers.set('Authorization', `Bearer ${token}`)
13    }
14 +  const request: RequestInit = { ...init, headers }
15 +  const first = await fetch(url, request)
16 +  if (first.status !== 401) {
17 +    return first
18    }
19 +  if (token !== null) {
20 +    await refreshTokens()
21 +    const retried = await fetch(url, request)
22 +    if (retried.status !== 401) {
23 +      return retried
24 +    }
25 +  }
26 +  await clearTokens()
27 +  throw new UnauthorizedError('signed out')
28  }
__old hunk__
 import { API_BASE } from '../config'
-import { clearTokens, readAccessToken } from './tokens'
 
-export class UnauthorizedError extends Error {}
 
 export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
   const headers = new Headers(init.headers)
-  const token = await readAccessToken()
-  if (token) {
     headers.set('Authorization', `Bearer ${token}`)
   }
-  const response = await fetch(`${API_BASE}${path}`, { ...init, headers })
-  if (response.status === 401) {
-    await clearTokens()
-    throw new UnauthorizedError('signed out')
   }
-  return response
 }


## File: 'src/api/jwt.ts'

@@ -0,0 +1,27 @@
__new hunk__
1 +function base64UrlDecode(segment: string): string {
2 +  const base64 = segment.replace(/-/g, '+').replace(/_/g, '/')
3 +  const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
4 +  return atob(padded)
5 +}
6 +
7 +export function readExpiry(token: string): number | null {
8 +  const part = token.split('.')[1]
9 +  if (part === undefined || part === '') {
10 +    return null
11 +  }
12 +  try {
13 +    const payload: unknown = JSON.parse(base64UrlDecode(part))
14 +    const exp = typeof payload === 'object' && payload !== null ? (payload as { exp?: unknown }).exp : undefined
15 +    return typeof exp === 'number' && Number.isFinite(exp) ? exp : null
16 +  } catch {
17 +    return null
18 +  }
19 +}
20 +
21 +export function expiresWithin(token: string, marginMs: number, now: number): boolean {
22 +  const exp = readExpiry(token)
23 +  if (exp === null) {
24 +    return true
25 +  }
26 +  return exp * 1000 - now <= marginMs
27 +}


## File: 'src/api/tokens.ts'

@@ -1,8 +1,13 @@ 
__new hunk__
1  import * as SecureStore from 'expo-secure-store'
2 +import { UnauthorizedError, refreshSession } from './auth'
3 +import { expiresWithin } from './jwt'
4  
5  const ACCESS_KEY = 'auth.accessToken'
6  const REFRESH_KEY = 'auth.refreshToken'
7 +const REFRESH_MARGIN_MS = 60_000
8 +
9 +let refreshing: Promise<string> | null = null
10  
11  export async function saveTokens(access: string, refresh: string): Promise<void> {
12    await SecureStore.setItemAsync(ACCESS_KEY, access)
13    await SecureStore.setItemAsync(REFRESH_KEY, refresh)

@@ -19,4 +24,45 @@ 
__new hunk__
24  export async function clearTokens(): Promise<void> {
25    await SecureStore.deleteItemAsync(ACCESS_KEY)
26    await SecureStore.deleteItemAsync(REFRESH_KEY)
27  }
28 +
29 +async function requestNewTokens(): Promise<string> {
30 +  const refreshToken = await readRefreshToken()
31 +  if (refreshToken === null) {
32 +    throw new UnauthorizedError('no refresh token')
33 +  }
34 +  try {
35 +    const pair = await refreshSession(refreshToken)
36 +    await saveTokens(pair.accessToken, pair.refreshToken)
37 +    return pair.accessToken
38 +  } catch (error) {
39 +    if (error instanceof UnauthorizedError) {
40 +      await clearTokens()
41 +    }
42 +    throw error
43 +  }
44 +}
45 +
46 +export function refreshTokens(): Promise<string> {
47 +  if (refreshing === null) {
48 +    refreshing = requestNewTokens().finally(() => {
49 +      refreshing = null
50 +    })
51 +  }
52 +  return refreshing
53 +}
54 +
55 +export async function getAccessToken(now: number = Date.now()): Promise<string | null> {
56 +  const token = await readAccessToken()
57 +  if (token === null || !expiresWithin(token, REFRESH_MARGIN_MS, now)) {
58 +    return token
59 +  }
60 +  try {
61 +    return await refreshTokens()
62 +  } catch (error) {
63 +    if (error instanceof UnauthorizedError || expiresWithin(token, 0, now)) {
64 +      throw error
65 +    }
66 +    return token
67 +  }
68 +}


## File: 'package.json'

@@ -2,13 +2,17 @@ 
__new hunk__
2    "name": "ledger-mobile",
3    "version": "2.4.0",
4    "private": true,
5    "main": "expo/AppEntry.js",
6    "scripts": {
7      "start": "expo start",
8      "ios": "expo run:ios",
9      "android": "expo run:android",
10 +    "lint": "eslint .",
11 +    "test": "jest"
12 +  },
13 +  "jest": {
14 +    "preset": "jest-expo"
15    },
16    "dependencies": {
17      "expo": "~52.0.11",
18      "expo-secure-store": "~14.0.0",
__old hunk__
   "name": "ledger-mobile",
   "version": "2.4.0",
   "private": true,
   "main": "expo/AppEntry.js",
   "scripts": {
     "start": "expo start",
     "ios": "expo run:ios",
     "android": "expo run:android",
-    "lint": "eslint ."
   },
   "dependencies": {
     "expo": "~52.0.11",
     "expo-secure-store": "~14.0.0",

@@ -15,10 +19,13 @@ 
__new hunk__
19      "expo-status-bar": "~2.0.0",
20      "react": "18.3.1",
21      "react-native": "0.76.3"
22    },
23    "devDependencies": {
24      "@babel/core": "^7.25.2",
25 +    "@types/jest": "^29.5.14",
26      "@types/react": "~18.3.12",
27 +    "jest": "^29.7.0",
28 +    "jest-expo": "~52.0.2",
29      "typescript": "~5.3.3"
30    }
31  }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/api/client.test.ts
lines: 101-102
header: Test Misses Header
content:
The "refreshes and retries once when the server answers 401" test only checks the call count and the status. It does not check that the retried request carries the newly issued access token. This is why the stale-`Authorization`-header bug in `apiFetch` passes unnoticed. Assert on `fetchMock.mock.calls[2][1].headers`.

--- R02 ---
file: src/api/client.ts
lines: 20-21
header: Stale Token On Retry
content:
After a 401, `refreshTokens()` stores a new access token, but the retry reuses `request`. Its `headers` object still holds the old `Authorization: Bearer <old token>` set before the first call, and the new token that `refreshTokens()` returns is discarded. If the server rejected the old token, the retry gets 401 again. Then `clearTokens()` runs and `UnauthorizedError` is thrown, so the user is signed out even though the refresh succeeded. This hits every request whose access token is rejected despite looking valid locally (revoked, server-side expiry, clock skew). The test "refreshes and retries once when the server answers 401" does not catch it, because the mocked third response is 200 whatever header is sent and the test never checks the retried request's `Authorization` header.

--- R03 ---
file: src/api/client.ts
lines: 19-25
header: Stale Token On Retry
content:
The result of `refreshTokens()` is discarded, and the retry is issued with the same `request` object whose `Authorization` header still carries the access token that just received a 401. In production the retried call will therefore be rejected again with 401, and the user gets signed out (`clearTokens()` + `UnauthorizedError`) even though the refresh succeeded. The new test "refreshes and retries once when the server answers 401" only passes because the fetch mock ignores request headers; it should assert the `Authorization` header of the third call.

--- R04 ---
file: src/api/client.ts
lines: 19-25
header: Stale token on retry
content:
After a 401, `apiFetch` calls `refreshTokens()` which saves a new access token to SecureStore, but then retries with the same `request` object that still carries the old (expired) `Authorization` header. The retry will almost certainly receive another 401, causing the user to be signed out even though the refresh succeeded. The `headers` object (which `request.headers` references) needs to be updated with the new token before the retry.

--- R05 ---
file: src/api/client.ts
lines: 20-21
header: Refresh Errors Escape
content:
`await refreshTokens()` is unguarded, so any refresh failure that is not a 401 (device offline, refresh endpoint returning 5xx, timeout) rejects `apiFetch` with that raw error, e.g. `TypeError: Network request failed`, and the original 401 `Response` is dropped. Callers that only branch on `UnauthorizedError` to route to the sign-in screen will see an unexpected exception type instead, and the 401 information is lost. Consider catching non-401 refresh failures and returning the original 401 response, or rethrowing a consistent error type.

--- R06 ---
file: src/api/client.ts
lines: 19-24
header: Stale token on retry
content:
After `refreshTokens()` succeeds, the retry call `fetch(url, request)` still uses the original `request` object whose `Authorization` header contains the old (rejected) access token. The new token is persisted in SecureStore but never applied to the outgoing request, so the retry will send the same stale token, almost certainly receiving a second 401 and triggering an unnecessary sign-out. The test for this path only asserts the call count and the refresh URL, not the Authorization header on the retry, so it passes despite the bug.

--- R07 ---
file: src/api/client.ts
lines: 20-21
header: Stale Token On Retry
content:
On a 401, `refreshTokens()` obtains a new access token, but the retry reuses the `request` object built earlier. Its `headers` still hold the old `Authorization: Bearer <old token>`. The retry is therefore sent with the rejected token and very likely returns 401 again. The code then calls `clearTokens()` and throws `UnauthorizedError`, so a user with a valid refresh token is signed out. This happens whenever the server rejects an access token that still looks fresh, for example after server-side revocation or clock skew. The retry-after-401 path never works as intended. The test does not catch it because it never checks the header on the retried call.

=== END OF REMARKS ===
