# Judge input item-510

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-510.json. Use only this file and the rubric.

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


## File: 'src/api/orders.test.ts'

@@ -0,0 +1,77 @@
__new hunk__
1 +import { fetchOrderEvents, isOrderStatus, latestEvent, parseOrderEvents } from './orders'
2 +
3 +jest.mock('../config', () => ({ API_BASE: 'https://api.example.test' }))
4 +
5 +const fetchMock = jest.fn()
6 +global.fetch = fetchMock as unknown as typeof fetch
7 +
8 +beforeEach(() => {
9 +  fetchMock.mockReset()
10 +})
11 +
12 +describe('isOrderStatus', () => {
13 +  it('accepts the four known statuses only', () => {
14 +    expect(isOrderStatus('placed')).toBe(true)
15 +    expect(isOrderStatus('delivered')).toBe(true)
16 +    expect(isOrderStatus('lost')).toBe(false)
17 +    expect(isOrderStatus(3)).toBe(false)
18 +  })
19 +})
20 +
21 +describe('parseOrderEvents', () => {
22 +  it('returns typed events', () => {
23 +    const events = parseOrderEvents([{ status: 'packed', at: '2026-12-01T10:00:00Z', extra: 1 }])
24 +    expect(events).toEqual([{ status: 'packed', at: '2026-12-01T10:00:00Z' }])
25 +  })
26 +
27 +  it('orders the events oldest first', () => {
28 +    const events = parseOrderEvents([
29 +      { status: 'shipped', at: '2026-12-02T08:00:00Z' },
30 +      { status: 'placed', at: '2026-12-01T09:00:00Z' },
31 +    ])
32 +    expect(events.map((event) => event.status)).toEqual(['placed', 'shipped'])
33 +  })
34 +
35 +  it('rejects a timestamp that is not a date', () => {
36 +    expect(() => parseOrderEvents([{ status: 'placed', at: 'yesterday' }])).toThrow('unexpected shape')
37 +  })
38 +
39 +  it('rejects a body that is not a list', () => {
40 +    expect(() => parseOrderEvents({ status: 'packed' })).toThrow('not a list')
41 +  })
42 +
43 +  it('rejects an event with an unknown status or a missing time', () => {
44 +    expect(() => parseOrderEvents([{ status: 'lost', at: 'x' }])).toThrow('unexpected shape')
45 +    expect(() => parseOrderEvents([{ status: 'placed' }])).toThrow('unexpected shape')
46 +    expect(() => parseOrderEvents([null])).toThrow('unexpected shape')
47 +  })
48 +})
49 +
50 +describe('latestEvent', () => {
51 +  it('returns null for an empty list and the last event otherwise', () => {
52 +    expect(latestEvent([])).toBeNull()
53 +    const first = { status: 'placed' as const, at: 'a' }
54 +    const second = { status: 'packed' as const, at: 'b' }
55 +    expect(latestEvent([first, second])).toBe(second)
56 +  })
57 +})
58 +
59 +describe('fetchOrderEvents', () => {
60 +  it('requests the events of one order and parses them', async () => {
61 +    const okResponse: any = {
62 +      ok: true,
63 +      status: 200,
64 +      json: async () => [{ status: 'placed', at: '2026-12-01T10:00:00Z' }],
65 +    }
66 +    fetchMock.mockResolvedValue(okResponse)
67 +    const signal = new AbortController().signal
68 +    const events = await fetchOrderEvents('a/b', signal)
69 +    expect(fetchMock).toHaveBeenCalledWith('https://api.example.test/orders/a%2Fb/events', { signal })
70 +    expect(events).toEqual([{ status: 'placed', at: '2026-12-01T10:00:00Z' }])
71 +  })
72 +
73 +  it('throws when the server answers with an error status', async () => {
74 +    fetchMock.mockResolvedValue({ ok: false, status: 503 })
75 +    await expect(fetchOrderEvents('o1')).rejects.toThrow('order events request failed with 503')
76 +  })
77 +})


## File: 'src/api/orders.ts'

@@ -1,16 +1,45 @@ 
__new hunk__
1  import { API_BASE } from '../config'
2  
3 +export const ORDER_STATUSES = ['placed', 'packed', 'shipped', 'delivered'] as const
4 +export type OrderStatus = (typeof ORDER_STATUSES)[number]
5  
6  export interface OrderEvent {
7    status: OrderStatus
8    at: string
9  }
10  
11 +export function isOrderStatus(value: unknown): value is OrderStatus {
12 +  return typeof value === 'string' && (ORDER_STATUSES as readonly string[]).includes(value)
13 +}
14 +
15 +export function parseOrderEvents(body: unknown): OrderEvent[] {
16 +  if (!Array.isArray(body)) {
17 +    throw new Error('order events response is not a list')
18 +  }
19 +  const events = body.map((item: unknown) => {
20 +    if (typeof item !== 'object' || item === null) {
21 +      throw new Error('order event has an unexpected shape')
22 +    }
23 +    const { status, at } = item as { status?: unknown; at?: unknown }
24 +    if (!isOrderStatus(status) || typeof at !== 'string' || Number.isNaN(Date.parse(at))) {
25 +      throw new Error('order event has an unexpected shape')
26 +    }
27 +    return { status, at }
28 +  })
29 +  return events.sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
30 +}
31 +
32 +export function latestEvent(events: OrderEvent[]): OrderEvent | null {
33 +  if (events.length === 0) {
34 +    return null
35 +  }
36 +  return events[events.length - 1]!
37 +}
38 +
39 +export async function fetchOrderEvents(orderId: string, signal?: AbortSignal): Promise<OrderEvent[]> {
40 +  const response = await fetch(`${API_BASE}/orders/${encodeURIComponent(orderId)}/events`, { signal })
41    if (!response.ok) {
42      throw new Error(`order events request failed with ${response.status}`)
43    }
44 +  return parseOrderEvents(await response.json())
45  }
__old hunk__
 import { API_BASE } from '../config'
 
-export type OrderStatus = 'placed' | 'packed' | 'shipped' | 'delivered'
 
 export interface OrderEvent {
   status: OrderStatus
   at: string
 }
 
-export async function fetchOrderEvents(orderId: string): Promise<OrderEvent[]> {
-  const response = await fetch(`${API_BASE}/orders/${orderId}/events`)
   if (!response.ok) {
     throw new Error(`order events request failed with ${response.status}`)
   }
-  return response.json()
 }


## File: 'src/hooks/useOrderEvents.ts'

@@ -0,0 +1,43 @@
__new hunk__
1 +import { useEffect, useState } from 'react'
2 +import { fetchOrderEvents } from '../api/orders'
3 +import type { OrderEvent } from '../api/orders'
4 +
5 +interface OrderEventsState {
6 +  events: OrderEvent[]
7 +  loading: boolean
8 +  error: string | null
9 +}
10 +
11 +export function useOrderEvents(orderId: string): OrderEventsState {
12 +  const [state, setState] = useState<OrderEventsState>({ events: [], loading: true, error: null })
13 +
14 +  useEffect(() => {
15 +    let aborted = false
16 +    const controller = new AbortController()
17 +    setState((previous) => ({ ...previous, loading: true, error: null }))
18 +    void (async () => {
19 +      try {
20 +        const events = await fetchOrderEvents(orderId, controller.signal)
21 +        if (aborted) {
22 +          return
23 +        }
24 +        setState({ events, loading: false, error: null })
25 +      } catch (error) {
26 +        if (aborted) {
27 +          return
28 +        }
29 +        setState({
30 +          events: [],
31 +          loading: false,
32 +          error: error instanceof Error ? error.message : 'Could not load the order',
33 +        })
34 +      }
35 +    })()
36 +    return () => {
37 +      aborted = true
38 +      controller.abort()
39 +    }
40 +  }, [orderId])
41 +
42 +  return state
43 +}


## File: 'src/screens/OrderTrackerScreen.tsx'

@@ -1,33 +1,36 @@ 
__new hunk__
1 +import React from 'react'
2  import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native'
3 +import { latestEvent } from '../api/orders'
4  import type { OrderEvent } from '../api/orders'
5 +import { useOrderEvents } from '../hooks/useOrderEvents'
6  
7  export function OrderTrackerScreen({ orderId }: { orderId: string }) {
8 +  const { events, loading, error } = useOrderEvents(orderId)
9 +  const latest = latestEvent(events)
10  
11    if (loading) {
12      return <ActivityIndicator style={styles.center} />
13    }
14  
15 +  if (error) {
16 +    return (
17 +      <View style={styles.container}>
18 +        <Text style={styles.error}>{error}</Text>
19 +      </View>
20 +    )
21 +  }
22 +
23    return (
24      <View style={styles.container}>
25 +      <Text style={styles.summary}>{latest ? `Latest: ${latest.status}` : 'No updates yet'}</Text>
26        <FlatList
27          data={events}
28 +        keyExtractor={(event: OrderEvent) => `${event.status}-${event.at}`}
29          renderItem={({ item }) => (
30            <View style={styles.row}>
31              <Text style={styles.status}>{item.status}</Text>
32 +            <Text style={styles.time}>{new Date(item.at).toLocaleString()}</Text>
33            </View>
34          )}
35        />
36      </View>
__old hunk__
-import React, { useEffect, useState } from 'react'
 import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native'
-import { fetchOrderEvents } from '../api/orders'
 import type { OrderEvent } from '../api/orders'
 
 export function OrderTrackerScreen({ orderId }: { orderId: string }) {
-  const [events, setEvents] = useState<OrderEvent[]>([])
-  const [loading, setLoading] = useState(true)
-
-  useEffect(() => {
-    fetchOrderEvents(orderId).then((result) => {
-      setEvents(result)
-      setLoading(false)
-    })
-  }, [orderId])
 
   if (loading) {
     return <ActivityIndicator style={styles.center} />
   }
 
   return (
     <View style={styles.container}>
       <FlatList
         data={events}
-        keyExtractor={(event) => event.status}
         renderItem={({ item }) => (
           <View style={styles.row}>
             <Text style={styles.status}>{item.status}</Text>
-            <Text style={styles.time}>{item.at}</Text>
           </View>
         )}
       />
     </View>

@@ -34,10 +37,12 @@ export function OrderTrackerScreen({ orderId }: { orderId: string }) {
__new hunk__
37    )
38  }
39  
40  const styles = StyleSheet.create({
41    center: { flex: 1 },
42    container: { flex: 1, padding: 16 },
43 +  summary: { fontSize: 16, marginBottom: 12 },
44 +  error: { color: '#b00020' },
45    row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 8 },
46    status: { fontWeight: '600' },
47    time: { color: '#666' },
48  })
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/hooks/useOrderEvents.ts
lines: 11-17
header: Stale Data
content:
When `orderId` changes, the hook keeps the previous order's `events` in state and only flips `loading` to `true` inside the effect, which runs after the commit/paint. The screen therefore renders one frame with the previous order's events and its `Latest: <status>` summary before the spinner appears. This is visible as a flash of the wrong order's data when navigating between orders. Resetting the state (or tagging the state with the `orderId` it belongs to and treating a mismatch as "loading") would avoid showing another order's events.

--- R02 ---
file: src/screens/OrderTrackerScreen.tsx
lines: 28
header: Duplicate Keys
content:
The key is built from `status` plus the raw timestamp, so two events returned by the API with the same status and the same `at` value (duplicate/retried records are common in event feeds) produce identical keys. React then logs duplicate-key warnings and FlatList may reuse the wrong row. Appending the list index (or a server-provided id if available) makes the key unique.

=== END OF REMARKS ===
