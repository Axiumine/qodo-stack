# Judge input item-199

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-199.json. Use only this file and the rubric.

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


## File: 'src/chat/api.ts'

@@ -1,5 +1,6 @@ 
__new hunk__
1  import { apiFetch } from '../api/client'
2 +import { isChatMessage } from './messages'
3  
4  export interface ChatMessage {
5    id: string
6    roomId: string

@@ -11,10 +12,14 @@ 
__new hunk__
12  export async function fetchHistory(roomId: string): Promise<ChatMessage[]> {
13    const response = await apiFetch(`/rooms/${encodeURIComponent(roomId)}/messages?limit=50`)
14    if (!response.ok) {
15      throw new Error(`history request failed with ${response.status}`)
16    }
17 +  const body: unknown = await response.json()
18 +  if (!Array.isArray(body)) {
19 +    throw new Error('history response is not a list')
20 +  }
21 +  return body.filter(isChatMessage)
22  }
23  
24  export async function sendMessage(roomId: string, body: string): Promise<void> {
25    const response = await apiFetch(`/rooms/${encodeURIComponent(roomId)}/messages`, {
__old hunk__
 export async function fetchHistory(roomId: string): Promise<ChatMessage[]> {
   const response = await apiFetch(`/rooms/${encodeURIComponent(roomId)}/messages?limit=50`)
   if (!response.ok) {
     throw new Error(`history request failed with ${response.status}`)
   }
-  return (await response.json()) as ChatMessage[]
 }
 
 export async function sendMessage(roomId: string, body: string): Promise<void> {
   const response = await apiFetch(`/rooms/${encodeURIComponent(roomId)}/messages`, {


## File: 'src/chat/chat.test.ts'

@@ -0,0 +1,122 @@
__new hunk__
1 +import { mergeMessages, isChatMessage } from './messages'
2 +import { ChatSocket, reconnectDelay } from './socket'
3 +import type { ChatMessage } from './api'
4 +
5 +jest.mock('../config', () => ({ WS_BASE: 'wss://chat.example.test' }))
6 +jest.mock('../auth/tokens', () => ({ readAccessToken: jest.fn(async () => 'token-1') }))
7 +
8 +class FakeWebSocket {
9 +  static instances: FakeWebSocket[] = []
10 +  onopen: (() => void) | null = null
11 +  onmessage: ((event: { data: string }) => void) | null = null
12 +  onclose: (() => void) | null = null
13 +  sent: string[] = []
14 +  closed = false
15 +
16 +  constructor(readonly url: string) {
17 +    FakeWebSocket.instances.push(this)
18 +  }
19 +
20 +  send(data: string) {
21 +    this.sent.push(data)
22 +  }
23 +
24 +  close() {
25 +    this.closed = true
26 +    this.onclose?.()
27 +  }
28 +}
29 +
30 +const message = (id: string, sentAt: string, roomId = 'r1'): ChatMessage => ({
31 +  id,
32 +  roomId,
33 +  author: 'ana',
34 +  body: `hello ${id}`,
35 +  sentAt,
36 +})
37 +
38 +async function settle() {
39 +  for (let i = 0; i < 10; i++) {
40 +    await Promise.resolve()
41 +  }
42 +}
43 +
44 +beforeEach(() => {
45 +  FakeWebSocket.instances = []
46 +  ;(global as unknown as { WebSocket: unknown }).WebSocket = FakeWebSocket
47 +})
48 +
49 +describe('isChatMessage', () => {
50 +  it('accepts complete messages only', () => {
51 +    expect(isChatMessage(message('1', '2026-12-01T10:00:00Z'))).toBe(true)
52 +    expect(isChatMessage({ id: '1', roomId: 'r1' })).toBe(false)
53 +    expect(isChatMessage('hello')).toBe(false)
54 +    expect(isChatMessage(null)).toBe(false)
55 +  })
56 +})
57 +
58 +describe('mergeMessages', () => {
59 +  it('drops duplicates and sorts by time', () => {
60 +    const a = message('a', '2026-12-01T10:00:00Z')
61 +    const b = message('b', '2026-12-01T10:01:00Z')
62 +    const merged = mergeMessages([b], [a, b])
63 +    expect(merged.map((m) => m.id)).toEqual(['a', 'b'])
64 +  })
65 +
66 +  it('compares times rather than strings', () => {
67 +    const early = message('x', '2026-12-01T11:00:00+02:00')
68 +    const late = message('y', '2026-12-01T09:30:00Z')
69 +    expect(mergeMessages([late], [early]).map((m) => m.id)).toEqual(['x', 'y'])
70 +  })
71 +})
72 +
73 +describe('reconnectDelay', () => {
74 +  it('grows exponentially, keeps half of the ceiling and stops at 30 seconds', () => {
75 +    expect(reconnectDelay(0, () => 0)).toBe(250)
76 +    expect(reconnectDelay(0, () => 1)).toBe(500)
77 +    expect(reconnectDelay(3, () => 1)).toBe(4000)
78 +    expect(reconnectDelay(20, () => 1)).toBe(30_000)
79 +  })
80 +})
81 +
82 +describe('ChatSocket', () => {
83 +  it('authenticates after opening and passes valid messages to handlers', async () => {
84 +    const socket = new ChatSocket('wss://chat.example.test/chat', async () => 'token-1')
85 +    const handler = jest.fn()
86 +    socket.on(handler)
87 +    socket.connect()
88 +    await settle()
89 +    const ws = FakeWebSocket.instances[0]!
90 +    ws.onopen?.()
91 +    expect(JSON.parse(ws.sent[0]!)).toEqual({ type: 'auth', token: 'token-1' })
92 +    ws.onmessage?.({ data: 'not json' })
93 +    ws.onmessage?.({ data: JSON.stringify({ id: 'only-id' }) })
94 +    ws.onmessage?.({ data: JSON.stringify(message('m1', '2026-12-01T10:00:00Z')) })
95 +    expect(handler).toHaveBeenCalledTimes(1)
96 +    socket.close()
97 +  })
98 +
99 +  it('does not reconnect after close', async () => {
100 +    jest.useFakeTimers()
101 +    const socket = new ChatSocket('wss://chat.example.test/chat', async () => 'token-1')
102 +    socket.connect()
103 +    await settle()
104 +    socket.close()
105 +    jest.runOnlyPendingTimers()
106 +    expect(FakeWebSocket.instances).toHaveLength(1)
107 +    expect(FakeWebSocket.instances[0]!.closed).toBe(true)
108 +    jest.useRealTimers()
109 +  })
110 +
111 +  it('stops delivering to a handler after it unsubscribes', async () => {
112 +    const socket = new ChatSocket('wss://chat.example.test/chat', async () => 'token-1')
113 +    const handler = jest.fn()
114 +    const unsubscribe = socket.on(handler)
115 +    socket.connect()
116 +    await settle()
117 +    unsubscribe()
118 +    FakeWebSocket.instances[0]!.onmessage?.({ data: JSON.stringify(message('m2', '2026-12-01T10:00:00Z')) })
119 +    expect(handler).not.toHaveBeenCalled()
120 +    socket.close()
121 +  })
122 +})


## File: 'src/chat/messages.ts'

@@ -0,0 +1,24 @@
__new hunk__
1 +import type { ChatMessage } from './api'
2 +
3 +const FIELDS = ['id', 'roomId', 'author', 'body', 'sentAt'] as const
4 +
5 +export function isChatMessage(value: unknown): value is ChatMessage {
6 +  if (typeof value !== 'object' || value === null) {
7 +    return false
8 +  }
9 +  const record = value as Record<string, unknown>
10 +  return FIELDS.every((field) => typeof record[field] === 'string')
11 +}
12 +
13 +export function mergeMessages(current: readonly ChatMessage[], incoming: readonly ChatMessage[]): ChatMessage[] {
14 +  const byId = new Map<string, ChatMessage>()
15 +  for (const message of current) {
16 +    byId.set(message.id, message)
17 +  }
18 +  for (const message of incoming) {
19 +    byId.set(message.id, message)
20 +  }
21 +  return [...byId.values()].sort(
22 +    (a, b) => Date.parse(a.sentAt) - Date.parse(b.sentAt) || a.id.localeCompare(b.id),
23 +  )
24 +}


## File: 'src/chat/socket.ts'

@@ -0,0 +1,106 @@
__new hunk__
1 +import { WS_BASE } from '../config'
2 +import { readAccessToken } from '../auth/tokens'
3 +import type { ChatMessage } from './api'
4 +import { isChatMessage } from './messages'
5 +
6 +type MessageHandler = (message: ChatMessage) => void
7 +
8 +const BASE_DELAY_MS = 500
9 +const MAX_DELAY_MS = 30_000
10 +
11 +export function reconnectDelay(attempt: number, random: () => number = Math.random): number {
12 +  const ceiling = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** attempt)
13 +  return Math.round(ceiling * (0.5 + random() / 2))
14 +}
15 +
16 +export class ChatSocket {
17 +  private ws: WebSocket | null = null
18 +  private readonly handlers = new Set<MessageHandler>()
19 +  private attempt = 0
20 +  private generation = 0
21 +  private wanted = false
22 +  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
23 +
24 +  constructor(
25 +    private readonly url: string,
26 +    private readonly getToken: () => Promise<string | null>,
27 +  ) {}
28 +
29 +  connect(): void {
30 +    if (this.wanted) {
31 +      return
32 +    }
33 +    this.wanted = true
34 +    void this.open(this.generation)
35 +  }
36 +
37 +  close(): void {
38 +    this.wanted = false
39 +    this.generation += 1
40 +    if (this.reconnectTimer !== null) {
41 +      clearTimeout(this.reconnectTimer)
42 +      this.reconnectTimer = null
43 +    }
44 +    const ws = this.ws
45 +    this.ws = null
46 +    ws?.close()
47 +  }
48 +
49 +  on(handler: MessageHandler): () => void {
50 +    this.handlers.add(handler)
51 +    return () => {
52 +      this.handlers.delete(handler)
53 +    }
54 +  }
55 +
56 +  private async open(generation: number): Promise<void> {
57 +    try {
58 +      const token = await this.getToken()
59 +      if (generation !== this.generation) {
60 +        return
61 +      }
62 +      const ws = new WebSocket(this.url)
63 +      this.ws = ws
64 +      ws.onopen = () => {
65 +        ws.send(JSON.stringify({ type: 'auth', token }))
66 +      }
67 +      ws.onmessage = (event) => {
68 +        if (this.ws !== ws) {
69 +          return
70 +        }
71 +        let payload: unknown
72 +        try {
73 +          payload = JSON.parse(String(event.data))
74 +        } catch {
75 +          return
76 +        }
77 +        if (isChatMessage(payload)) {
78 +          this.attempt = 0
79 +          this.handlers.forEach((handler) => handler(payload))
80 +        }
81 +      }
82 +      ws.onclose = () => {
83 +        if (this.ws === ws) {
84 +          this.ws = null
85 +          this.scheduleReconnect(generation)
86 +        }
87 +      }
88 +    } catch {
89 +      this.scheduleReconnect(generation)
90 +    }
91 +  }
92 +
93 +  private scheduleReconnect(generation: number): void {
94 +    if (!this.wanted || generation !== this.generation || this.reconnectTimer !== null) {
95 +      return
96 +    }
97 +    const delay = reconnectDelay(this.attempt)
98 +    this.attempt += 1
99 +    this.reconnectTimer = setTimeout(() => {
100 +      this.reconnectTimer = null
101 +      void this.open(generation)
102 +    }, delay)
103 +  }
104 +}
105 +
106 +export const chatSocket = new ChatSocket(`${WS_BASE}/chat`, readAccessToken)


## File: 'src/chat/useChatMessages.ts'

@@ -0,0 +1,45 @@
__new hunk__
1 +import { useEffect, useState } from 'react'
2 +import { fetchHistory } from './api'
3 +import type { ChatMessage } from './api'
4 +import { mergeMessages } from './messages'
5 +import { chatSocket } from './socket'
6 +
7 +export function useChatMessages(roomId: string): { messages: ChatMessage[]; error: string | null } {
8 +  const [messages, setMessages] = useState<ChatMessage[]>([])
9 +  const [error, setError] = useState<string | null>(null)
10 +
11 +  useEffect(() => {
12 +    chatSocket.connect()
13 +    return () => chatSocket.close()
14 +  }, [])
15 +
16 +  useEffect(() => {
17 +    let cancelled = false
18 +    setMessages([])
19 +    setError(null)
20 +    fetchHistory(roomId)
21 +      .then((history) => {
22 +        if (!cancelled) {
23 +          setMessages((previous) => mergeMessages(previous, history))
24 +        }
25 +      })
26 +      .catch(() => {
27 +        if (!cancelled) {
28 +          setError('Could not load earlier messages')
29 +        }
30 +      })
31 +    return () => {
32 +      cancelled = true
33 +    }
34 +  }, [roomId])
35 +
36 +  useEffect(() => {
37 +    chatSocket.on((message) => {
38 +      if (message.roomId === roomId) {
39 +        setMessages((previous) => mergeMessages(previous, [message]))
40 +      }
41 +    })
42 +  }, [roomId])
43 +
44 +  return { messages, error }
45 +}


## File: 'src/screens/ChatScreen.tsx'

@@ -1,42 +1,41 @@ 
__new hunk__
1 +import React, { useRef, useState } from 'react'
2  import { FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
3 +import { sendMessage } from '../chat/api'
4 +import { useChatMessages } from '../chat/useChatMessages'
5  
6  export function ChatScreen({ roomId }: { roomId: string }) {
7 +  const { messages, error } = useChatMessages(roomId)
8    const [draft, setDraft] = useState('')
9 +  const [sending, setSending] = useState(false)
10 +  const [sendError, setSendError] = useState<string | null>(null)
11 +  const sendingRef = useRef(false)
12  
13 +  const send = async () => {
14 +    const body = draft.trim()
15 +    if (body === '' || sendingRef.current) {
16 +      return
17      }
18 +    sendingRef.current = true
19 +    setSending(true)
20 +    setSendError(null)
21 +    try {
22 +      await sendMessage(roomId, body)
23 +      setDraft('')
24 +    } catch {
25 +      setSendError('Message not sent, try again')
26 +    } finally {
27 +      sendingRef.current = false
28 +      setSending(false)
29      }
30    }
31  
32    return (
33      <View style={styles.container}>
34 +      {error ? <Text style={styles.error}>{error}</Text> : null}
35        <FlatList
36 +        inverted
37 +        data={[...messages].reverse()}
38          keyExtractor={(item) => item.id}
39          renderItem={({ item }) => (
40            <View style={styles.message}>
41              <Text style={styles.author}>{item.author}</Text>
__old hunk__
-import React, { useEffect, useState } from 'react'
 import { FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
-import { WS_BASE } from '../config'
-import { readAccessToken } from '../auth/tokens'
-import { fetchHistory, sendMessage } from '../chat/api'
-import type { ChatMessage } from '../chat/api'
 
 export function ChatScreen({ roomId }: { roomId: string }) {
-  const [messages, setMessages] = useState<ChatMessage[]>([])
   const [draft, setDraft] = useState('')
 
-  useEffect(() => {
-    fetchHistory(roomId).then(setMessages).catch(() => setMessages([]))
-  }, [roomId])
-
-  useEffect(() => {
-    const ws = new WebSocket(`${WS_BASE}/chat`)
-    ws.onopen = async () => {
-      ws.send(JSON.stringify({ type: 'auth', token: await readAccessToken() }))
     }
-    ws.onmessage = (event) => {
-      const message = JSON.parse(event.data) as ChatMessage
-      if (message.roomId === roomId) {
-        setMessages((previous) => [...previous, message])
-      }
     }
-    return () => ws.close()
-  }, [roomId])
-
-  const send = async () => {
-    await sendMessage(roomId, draft)
-    setDraft('')
   }
 
   return (
     <View style={styles.container}>
       <FlatList
-        data={messages}
         keyExtractor={(item) => item.id}
         renderItem={({ item }) => (
           <View style={styles.message}>
             <Text style={styles.author}>{item.author}</Text>

@@ -43,11 +42,22 @@ export function ChatScreen({ roomId }: { roomId: string }) {
__new hunk__
42              <Text>{item.body}</Text>
43            </View>
44          )}
45        />
46 +      {sendError ? <Text style={styles.error}>{sendError}</Text> : null}
47        <View style={styles.composer}>
48 +        <TextInput
49 +          style={styles.input}
50 +          value={draft}
51 +          onChangeText={setDraft}
52 +          placeholder="Message"
53 +          editable={!sending}
54 +        />
55 +        <Pressable
56 +          accessibilityRole="button"
57 +          disabled={sending || draft.trim() === ''}
58 +          onPress={() => void send()}
59 +        >
60            <Text style={styles.send}>Send</Text>
61          </Pressable>
62        </View>
63      </View>
__old hunk__
             <Text>{item.body}</Text>
           </View>
         )}
       />
       <View style={styles.composer}>
-        <TextInput style={styles.input} value={draft} onChangeText={setDraft} placeholder="Message" />
-        <Pressable accessibilityRole="button" onPress={send}>
           <Text style={styles.send}>Send</Text>
         </Pressable>
       </View>
     </View>

@@ -54,9 +64,10 @@ export function ChatScreen({ roomId }: { roomId: string }) {
__new hunk__
64    )
65  }
66  
67  const styles = StyleSheet.create({
68    container: { flex: 1 },
69 +  error: { color: '#b00020', paddingHorizontal: 16, paddingVertical: 6 },
70    message: { paddingHorizontal: 16, paddingVertical: 8 },
71    author: { fontWeight: '600', marginBottom: 2 },
72    composer: { flexDirection: 'row', alignItems: 'center', padding: 8, borderTopWidth: 1, borderColor: '#ddd' },
73    input: { flex: 1, paddingHorizontal: 12, paddingVertical: 8 },
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: src/chat/messages.ts
lines: 10
header: Possible Bug
content:
`isChatMessage` accepts any string for `sentAt`, so a message with an unparseable timestamp passes validation. In `mergeMessages`, `Date.parse` then returns `NaN`, which is falsy, and the comparator falls back to comparing ids. Mixing such messages with valid ones gives an inconsistent, non-transitive ordering. This only happens if the server sends a malformed `sentAt`, but this PR adds the validator to guard against malformed payloads, so it should check the timestamp too.

--- R02 ---
file: src/chat/useChatMessages.ts
lines: 11-14
header: Shared Socket Lifecycle
content:
The hook connects and closes the same singleton `chatSocket` from its mount effect. With a navigator that keeps screens mounted (e.g. pushing a second ChatScreen from the first), the second mount's `connect()` is a no-op because `wanted` is already true, and when that second screen unmounts it calls `close()`, killing the connection for the still-mounted screen. That screen never calls `connect()` again, so it silently stops receiving messages. Either give each hook instance its own `ChatSocket` or reference-count connect/close.

--- R03 ---
file: src/chat/useChatMessages.ts
lines: 37
header: Handler Leak
content:
`chatSocket.on(...)` returns an unsubscribe function, but the effect does not return it, so the handler is never removed. The handler is added to the shared `chatSocket` singleton and stays there after unmount or when `roomId` changes. If `ChatScreen` stays mounted and `roomId` changes from A to B, the old handler for A still fires. It keeps merging room A's live messages into the `messages` state that now shows room B. Remounting the screen also leaves duplicate handlers that call `setMessages` on unmounted components and keep their closures alive. The `on()` return value was added and tested in this PR, but the only caller ignores it.

--- R04 ---
file: src/chat/socket.ts
lines: 37-38
header: Backoff Not Reset
content:
`close()` does not reset `attempt`, which is only cleared when a valid message arrives. After a session with repeated failed reconnects (attempt grown to the 30s ceiling), closing and reopening the chat means the very first reconnect failure waits up to 30 seconds instead of starting from the base delay.

--- R05 ---
file: src/chat/useChatMessages.ts
lines: 36-42
header: Missing Handler Cleanup
content:
The effect that subscribes to `chatSocket.on()` does not return the unsubscribe function, so handlers are never removed when `roomId` changes. Each room navigation adds another handler to the `handlers` Set. Beyond the memory leak, the old handlers still hold a stale `roomId` in their closure: if a message arrives for a previously visited room, that stale handler will call `setMessages` and merge the message into the *current* room's state, corrupting the message list.

--- R06 ---
file: src/chat/useChatMessages.ts
lines: 36-42
header: Handler Leak
content:
The effect calls `chatSocket.on(...)` but discards the returned unsubscribe function and has no cleanup. `chatSocket` is a shared singleton, so every `roomId` change and every unmount leaves the old handler registered. After switching from room A to room B, the room A handler still runs for room A messages and calls `setMessages`. Those messages are merged into the room B list, so the user sees messages from the wrong room. After unmount, the handlers keep calling the state setter, and they accumulate across mounts.

--- R07 ---
file: src/screens/ChatScreen.tsx
lines: 37
header: List Re-render
content:
`data={[...messages].reverse()}` builds a new array on every render. Since `draft`/`sending` state lives in the same component, every keystroke in the composer produces a fresh `data` reference and forces the inverted FlatList to re-diff and re-render its rows. Memoize the reversed array on `messages` to avoid this.

--- R08 ---
file: src/chat/messages.ts
lines: 21-23
header: Invalid Timestamps
content:
`isChatMessage` only checks that `sentAt` is a string, so values like `"yesterday"` pass validation. `Date.parse` then returns `NaN`, making the comparator return `NaN`, which leaves `Array.sort` ordering unspecified and can scramble the message list whenever the server sends a malformed timestamp.

--- R09 ---
file: src/chat/useChatMessages.ts
lines: 36-42
header: Subscription Leak
content:
The socket subscription effect ignores the unsubscribe function returned by `chatSocket.on` and returns no cleanup. Because `chatSocket` is a module-level singleton, every `roomId` change and every remount adds another permanent handler. Old handlers keep firing with a stale `roomId` closure and are never released, so listeners accumulate for the lifetime of the app and each incoming message is processed by an ever-growing set of callbacks.

--- R10 ---
file: src/chat/useChatMessages.ts
lines: 36-42
header: Missing cleanup
content:
The third `useEffect` subscribes a handler to `chatSocket` but does not return the unsubscribe function. When `roomId` changes (e.g. the user navigates from room A to room B while the same `ChatScreen` instance is reused), the old handler—still capturing the old `roomId` in its closure—remains in the `handlers` set. Any subsequent message for the old room will pass the `message.roomId === roomId` check inside that stale handler and be merged into the current room's message list, causing cross-room message leakage.

=== END OF REMARKS ===
