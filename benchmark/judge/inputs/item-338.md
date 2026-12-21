# Judge input item-338

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-338.json. Use only this file and the rubric.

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


## File: 'src/auth/session.ts'

@@ -25,18 +25,22 @@ 
__new hunk__
25  async function findSession(token: string): Promise<Session | null> {
26    const rows = await db.query<Session>(
27      `SELECT s.user_id AS "userId", u.workspace_id AS "workspaceId", u.display_name AS "name"
28         FROM sessions s
29         JOIN users u ON u.id = s.user_id
30        WHERE s.token = $1 AND s.expires_at > now()`,
31      [token],
32    )
33    return rows[0] ?? null
34  }
35  
36 +export async function sessionFromCookieHeader(header: string | undefined): Promise<Session | null> {
37 +  const token = readCookie(header, COOKIE)
38 +  return token ? findSession(token) : null
39 +}
40 +
41  export async function requireSession(req: Request, res: Response, next: NextFunction): Promise<void> {
42 +  const session = await sessionFromCookieHeader(req.headers.cookie)
43    if (!session) {
44      res.status(401).json({ error: 'not signed in' })
45      return
46    }
__old hunk__
 async function findSession(token: string): Promise<Session | null> {
   const rows = await db.query<Session>(
     `SELECT s.user_id AS "userId", u.workspace_id AS "workspaceId", u.display_name AS "name"
        FROM sessions s
        JOIN users u ON u.id = s.user_id
       WHERE s.token = $1 AND s.expires_at > now()`,
     [token],
   )
   return rows[0] ?? null
 }
 
 export async function requireSession(req: Request, res: Response, next: NextFunction): Promise<void> {
-  const token = readCookie(req.headers.cookie, COOKIE)
-  const session = token ? await findSession(token) : null
   if (!session) {
     res.status(401).json({ error: 'not signed in' })
     return
   }


## File: 'src/presence/registry.test.ts'

@@ -0,0 +1,62 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { parseStatus, PresenceRegistry } from './registry'
3 +
4 +describe('PresenceRegistry', () => {
5 +  it('reports only the first connection of a user as coming online', () => {
6 +    const registry = new PresenceRegistry<string>()
7 +    expect(registry.add('w1', 'u1', 'Ada', 'tab-1')).toBe(true)
8 +    expect(registry.add('w1', 'u1', 'Ada', 'tab-2')).toBe(false)
9 +    expect(registry.members('w1')).toEqual([{ userId: 'u1', name: 'Ada', status: 'active' }])
10 +    expect(registry.sockets('w1')).toEqual(['tab-1', 'tab-2'])
11 +  })
12 +
13 +  it('reports a user offline only when the last connection closes', () => {
14 +    const registry = new PresenceRegistry<string>()
15 +    registry.add('w1', 'u1', 'Ada', 'tab-1')
16 +    registry.add('w1', 'u1', 'Ada', 'tab-2')
17 +    expect(registry.remove('w1', 'u1', 'tab-1')).toBe(false)
18 +    expect(registry.members('w1')).toHaveLength(1)
19 +    expect(registry.remove('w1', 'u1', 'tab-2')).toBe(true)
20 +    expect(registry.members('w1')).toEqual([])
21 +    expect(registry.sockets('w1')).toEqual([])
22 +  })
23 +
24 +  it('ignores a connection it does not know', () => {
25 +    const registry = new PresenceRegistry<string>()
26 +    registry.add('w1', 'u1', 'Ada', 'tab-1')
27 +    expect(registry.remove('w1', 'u1', 'other')).toBe(false)
28 +    expect(registry.remove('w2', 'u1', 'tab-1')).toBe(false)
29 +    expect(registry.members('w1')).toHaveLength(1)
30 +  })
31 +
32 +  it('keeps workspaces apart', () => {
33 +    const registry = new PresenceRegistry<string>()
34 +    registry.add('w1', 'u1', 'Ada', 'a')
35 +    registry.add('w2', 'u2', 'Grace', 'b')
36 +    expect(registry.members('w1').map((m) => m.userId)).toEqual(['u1'])
37 +    expect(registry.sockets('w2')).toEqual(['b'])
38 +  })
39 +
40 +  it('changes the status of all connections of a user once', () => {
41 +    const registry = new PresenceRegistry<string>()
42 +    registry.add('w1', 'u1', 'Ada', 'tab-1')
43 +    expect(registry.setStatus('w1', 'u1', 'away')).toBe(true)
44 +    expect(registry.setStatus('w1', 'u1', 'away')).toBe(false)
45 +    expect(registry.setStatus('w1', 'u9', 'away')).toBe(false)
46 +    expect(registry.members('w1')[0]?.status).toBe('away')
47 +  })
48 +})
49 +
50 +describe('parseStatus', () => {
51 +  it('accepts the known statuses', () => {
52 +    expect(parseStatus({ type: 'status', status: 'busy' })).toBe('busy')
53 +  })
54 +
55 +  it('rejects anything else', () => {
56 +    expect(parseStatus({ type: 'status', status: 'invisible' })).toBeUndefined()
57 +    expect(parseStatus({ type: 'typing', status: 'away' })).toBeUndefined()
58 +    expect(parseStatus({ type: 'status', status: 3 })).toBeUndefined()
59 +    expect(parseStatus(null)).toBeUndefined()
60 +    expect(parseStatus('away')).toBeUndefined()
61 +  })
62 +})


## File: 'src/presence/registry.ts'

@@ -0,0 +1,85 @@
__new hunk__
1 +export const PRESENCE_STATUSES = ['active', 'away', 'busy'] as const
2 +export type PresenceStatus = (typeof PRESENCE_STATUSES)[number]
3 +
4 +export interface Member {
5 +  userId: string
6 +  name: string
7 +  status: PresenceStatus
8 +}
9 +
10 +interface Entry<S> {
11 +  name: string
12 +  status: PresenceStatus
13 +  sockets: Set<S>
14 +}
15 +
16 +export function parseStatus(message: unknown): PresenceStatus | undefined {
17 +  if (typeof message !== 'object' || message === null) {
18 +    return undefined
19 +  }
20 +  const { type, status } = message as { type?: unknown; status?: unknown }
21 +  if (type !== 'status' || typeof status !== 'string') {
22 +    return undefined
23 +  }
24 +  return PRESENCE_STATUSES.find((known) => known === status)
25 +}
26 +
27 +export class PresenceRegistry<S> {
28 +  private readonly workspaces = new Map<string, Map<string, Entry<S>>>()
29 +
30 +  /** Adds a connection; true when it is the user's first open connection in the workspace. */
31 +  add(workspaceId: string, userId: string, name: string, socket: S): boolean {
32 +    let members = this.workspaces.get(workspaceId)
33 +    if (!members) {
34 +      members = new Map()
35 +      this.workspaces.set(workspaceId, members)
36 +    }
37 +    const entry = members.get(userId)
38 +    if (entry) {
39 +      entry.sockets.add(socket)
40 +      return false
41 +    }
42 +    members.set(userId, { name, status: 'active', sockets: new Set([socket]) })
43 +    return true
44 +  }
45 +
46 +  /** Removes a connection; true when the user has no connection left in the workspace. */
47 +  remove(workspaceId: string, userId: string, socket: S): boolean {
48 +    const members = this.workspaces.get(workspaceId)
49 +    const entry = members?.get(userId)
50 +    if (!members || !entry || !entry.sockets.delete(socket)) {
51 +      return false
52 +    }
53 +    if (entry.sockets.size > 0) {
54 +      return false
55 +    }
56 +    members.delete(userId)
57 +    if (members.size === 0) {
58 +      this.workspaces.delete(workspaceId)
59 +    }
60 +    return true
61 +  }
62 +
63 +  /** Sets the status shared by all connections of a user; true when it changed. */
64 +  setStatus(workspaceId: string, userId: string, status: PresenceStatus): boolean {
65 +    const entry = this.workspaces.get(workspaceId)?.get(userId)
66 +    if (!entry || entry.status === status) {
67 +      return false
68 +    }
69 +    entry.status = status
70 +    return true
71 +  }
72 +
73 +  members(workspaceId: string): Member[] {
74 +    const members = this.workspaces.get(workspaceId)
75 +    if (!members) {
76 +      return []
77 +    }
78 +    return [...members].map(([userId, entry]) => ({ userId, name: entry.name, status: entry.status }))
79 +  }
80 +
81 +  sockets(workspaceId: string): S[] {
82 +    const members = this.workspaces.get(workspaceId)
83 +    return members ? [...members.values()].flatMap((entry) => [...entry.sockets]) : []
84 +  }
85 +}


## File: 'src/presence/socket.ts'

@@ -0,0 +1,115 @@
__new hunk__
1 +import type { IncomingMessage, Server } from 'node:http'
2 +import type { Duplex } from 'node:stream'
3 +import { WebSocket, WebSocketServer } from 'ws'
4 +import { sessionFromCookieHeader, type Session } from '../auth/session'
5 +import { logger } from '../logger'
6 +import { parseStatus, PresenceRegistry } from './registry'
7 +
8 +export const PRESENCE_PATH = '/ws/presence'
9 +const HEARTBEAT_MS = 30_000
10 +const MAX_MESSAGE_BYTES = 1024
11 +
12 +export interface PresenceOptions {
13 +  allowedOrigin: string
14 +}
15 +
16 +function onSocketError(err: Error): void {
17 +  logger.warn({ err }, 'presence upgrade socket error')
18 +}
19 +
20 +function reject(socket: Duplex, status: string): void {
21 +  socket.once('finish', () => socket.destroy())
22 +  socket.end(`HTTP/1.1 ${status}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`)
23 +}
24 +
25 +export function attachPresence(server: Server, options: PresenceOptions): PresenceRegistry<WebSocket> {
26 +  const registry = new PresenceRegistry<WebSocket>()
27 +  const wss = new WebSocketServer({ noServer: true, maxPayload: MAX_MESSAGE_BYTES })
28 +
29 +  function broadcast(workspaceId: string, message: object, except?: WebSocket): void {
30 +    const text = JSON.stringify(message)
31 +    for (const socket of registry.sockets(workspaceId)) {
32 +      if (socket !== except && socket.readyState === WebSocket.OPEN) {
33 +        socket.send(text)
34 +      }
35 +    }
36 +  }
37 +
38 +  function onConnection(ws: WebSocket, session: Session): void {
39 +    const { workspaceId, userId, name } = session
40 +    const first = registry.add(workspaceId, userId, name, ws)
41 +    ws.send(JSON.stringify({ type: 'snapshot', users: registry.members(workspaceId) }))
42 +    if (first) {
43 +      broadcast(workspaceId, { type: 'online', user: { userId, name, status: 'active' } }, ws)
44 +    }
45 +
46 +    let alive = true
47 +    ws.on('pong', () => {
48 +      alive = true
49 +    })
50 +    const heartbeat = setInterval(() => {
51 +      if (!alive) {
52 +        ws.terminate()
53 +        return
54 +      }
55 +      alive = false
56 +      ws.ping()
57 +    }, HEARTBEAT_MS)
58 +
59 +    ws.on('message', (data, isBinary) => {
60 +      if (isBinary) {
61 +        return
62 +      }
63 +      let message: unknown
64 +      try {
65 +        message = JSON.parse(data.toString())
66 +      } catch {
67 +        return
68 +      }
69 +      const status = parseStatus(message)
70 +      if (status !== undefined && registry.setStatus(workspaceId, userId, status)) {
71 +        broadcast(workspaceId, { type: 'status', userId, status })
72 +      }
73 +    })
74 +
75 +    ws.on('error', (err) => {
76 +      logger.warn({ err, userId }, 'presence socket error')
77 +    })
78 +
79 +    ws.on('close', () => {
80 +      clearInterval(heartbeat)
81 +      if (registry.remove(workspaceId, userId, ws)) {
82 +        broadcast(workspaceId, { type: 'offline', userId })
83 +      }
84 +    })
85 +  }
86 +
87 +  server.on('upgrade', (req: IncomingMessage, socket: Duplex, head: Buffer) => {
88 +    socket.on('error', onSocketError)
89 +    const path = (req.url ?? '').split('?')[0]
90 +    if (path !== PRESENCE_PATH) {
91 +      socket.destroy()
92 +      return
93 +    }
94 +    if (req.headers.origin !== options.allowedOrigin) {
95 +      reject(socket, '403 Forbidden')
96 +      return
97 +    }
98 +    sessionFromCookieHeader(req.headers.cookie).then(
99 +      (session) => {
100 +        if (!session) {
101 +          reject(socket, '401 Unauthorized')
102 +          return
103 +        }
104 +        socket.removeListener('error', onSocketError)
105 +        wss.handleUpgrade(req, socket, head, (ws) => onConnection(ws, session))
106 +      },
107 +      (err: unknown) => {
108 +        logger.warn({ err }, 'presence session lookup failed')
109 +        reject(socket, '503 Service Unavailable')
110 +      },
111 +    )
112 +  })
113 +
114 +  return registry
115 +}


## File: 'src/server.ts'

@@ -3,8 +3,9 @@ 
__new hunk__
3  import cors from 'cors'
4  import { requireSession } from './auth/session'
5  import { documentsRouter } from './documents/routes'
6  import { logger } from './logger'
7 +import { attachPresence } from './presence/socket'
8  
9  const webOrigin = process.env.WEB_ORIGIN
10  if (!webOrigin) {
11    throw new Error('WEB_ORIGIN must be set to the origin of the web app, for example https://app.example.com')

@@ -15,8 +16,9 @@ 
__new hunk__
16  app.use(express.json({ limit: '1mb' }))
17  app.use('/api/documents', requireSession, documentsRouter)
18  
19  const server = http.createServer(app)
20 +attachPresence(server, { allowedOrigin: webOrigin })
21  const port = Number(process.env.PORT ?? 3000)
22  server.listen(port, () => {
23    logger.info({ port }, 'listening')
24  })


## File: 'package.json'

@@ -6,19 +6,21 @@ 
__new hunk__
6      "build": "tsc -p .",
7      "start": "node dist/server.js",
8      "test": "vitest run"
9    },
10    "dependencies": {
11      "cors": "^2.8.5",
12      "express": "^5.1.0",
13      "pg": "^8.16.0",
14 +    "pino": "^9.7.0",
15 +    "ws": "^8.18.2"
16    },
17    "devDependencies": {
18      "@types/cors": "^2.8.19",
19      "@types/express": "^5.0.3",
20      "@types/node": "^22.15.0",
21      "@types/pg": "^8.15.4",
22 +    "@types/ws": "^8.18.1",
23      "typescript": "^5.8.3",
24      "vitest": "^3.2.0"
25    }
26  }
__old hunk__
     "build": "tsc -p .",
     "start": "node dist/server.js",
     "test": "vitest run"
   },
   "dependencies": {
     "cors": "^2.8.5",
     "express": "^5.1.0",
     "pg": "^8.16.0",
-    "pino": "^9.7.0"
   },
   "devDependencies": {
     "@types/cors": "^2.8.19",
     "@types/express": "^5.0.3",
     "@types/node": "^22.15.0",
     "@types/pg": "^8.15.4",
     "typescript": "^5.8.3",
     "vitest": "^3.2.0"
   }
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/presence/socket.ts
lines: 50-57
header: Heartbeat interval not cleared on terminate
content:
When the heartbeat interval detects a dead connection it calls ws.terminate() but does not clear the interval itself. Cleanup relies on the subsequent 'close' event to call clearInterval. If 'close' is not emitted (e.g. socket in an unexpected state), the interval keeps firing and calling ws.terminate() every 30 seconds, a minor resource leak. Adding clearInterval(heartbeat) before ws.terminate() makes cleanup deterministic.

--- R02 ---
file: src/presence/socket.ts
lines: 98-105
header: Handshake Race
content:
The upgrade handler performs an async session lookup before touching the socket, but never checks whether the client is still connected when the promise settles. If the client aborts during the DB round trip (page navigation, flaky network, proxy timeout), `reject()` writes to an already destroyed socket and `wss.handleUpgrade()` runs the handshake on it. Additionally, `socket.removeListener('error', onSocketError)` is dropped before the handshake completes, so if `handleUpgrade` aborts (e.g. missing/invalid `Sec-WebSocket-Key`) and the socket then errors, there is no error listener and the unhandled 'error' event can crash the process. Guard on `socket.destroyed` and keep the error listener attached.

--- R03 ---
file: src/presence/socket.ts
lines: 27
header: No Shutdown Path
content:
`WebSocketServer` is created locally and never exposed or closed, and each connection installs a 30s `setInterval` heartbeat. `server.close()` does not terminate upgraded connections, so a graceful shutdown (rolling deploy, SIGTERM handler) will hang until every WebSocket client happens to disconnect, and the heartbeat timers keep the event loop alive. Return or expose a close function that calls `wss.close()` and terminates tracked sockets, and call it from the server shutdown path.

--- R04 ---
file: src/presence/socket.ts
lines: 38-44
header: Stale Session
content:
The session is validated only once, at upgrade time. The resulting WebSocket stays open for the lifetime of the process, so a user whose session expires, is revoked, or who logs out keeps receiving workspace presence broadcasts and can keep sending status messages until the TCP connection drops. Since `findSession` does not select `expires_at`, there is currently no way to re-check. Consider selecting the session expiry and terminating the socket from the heartbeat tick (or on logout) once it has passed.

=== END OF REMARKS ===
