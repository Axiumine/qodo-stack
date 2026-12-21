# Judge input item-130

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-130.json. Use only this file and the rubric.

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


## File: 'src/api/orders.ts'

@@ -4,12 +4,17 @@ 
__new hunk__
4  export const PAGE_SIZE = 20
5  
6  export type OrderStatusFilter = OrderStatus | 'all'
7  
8 +export async function loadOrders(
9 +  customerId: string,
10 +  status: OrderStatusFilter,
11 +  page: number,
12 +  signal?: AbortSignal,
13 +): Promise<Order[]> {
14    const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
15    if (status !== 'all') {
16      params.status = status
17    }
18 +  const response = await http.get(`/customers/${customerId}/orders`, { params, signal })
19    return response.data.orders
20  }
__old hunk__
 export const PAGE_SIZE = 20
 
 export type OrderStatusFilter = OrderStatus | 'all'
 
-export async function loadOrders(customerId: string, status: OrderStatusFilter, page: number): Promise<Order[]> {
   const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
   if (status !== 'all') {
     params.status = status
   }
-  const response = await http.get(`/customers/${customerId}/orders`, { params })
   return response.data.orders
 }


## File: 'src/hooks/useOrders.test.ts'

@@ -0,0 +1,98 @@
__new hunk__
1 +import { act, renderHook, waitFor } from '@testing-library/react-native'
2 +import { loadOrders, PAGE_SIZE } from '../api/orders'
3 +import type { OrderStatusFilter } from '../api/orders'
4 +import type { Order } from '../types'
5 +import { useOrders } from './useOrders'
6 +
7 +jest.mock('../api/orders', () => ({
8 +  ...jest.requireActual('../api/orders'),
9 +  loadOrders: jest.fn(),
10 +}))
11 +
12 +const mockLoad = jest.mocked(loadOrders)
13 +
14 +function makeOrders(prefix: string, count: number): Order[] {
15 +  return Array.from({ length: count }, (_, index) => ({
16 +    id: `${prefix}-${index}`,
17 +    reference: `${prefix.toUpperCase()}-${index}`,
18 +    status: 'open',
19 +    total: `${10 + index}.00`,
20 +  })) as Order[]
21 +}
22 +
23 +function deferred<T>() {
24 +  let resolve: (value: T) => void = () => {}
25 +  const promise = new Promise<T>((done) => {
26 +    resolve = done
27 +  })
28 +  return { promise, resolve }
29 +}
30 +
31 +function render(initial: { status: OrderStatusFilter; page: number }) {
32 +  return renderHook(({ status, page }) => useOrders('c-1', status, page), { initialProps: initial })
33 +}
34 +
35 +describe('useOrders', () => {
36 +  beforeEach(() => {
37 +    mockLoad.mockReset()
38 +  })
39 +
40 +  it('loads the first page', async () => {
41 +    mockLoad.mockResolvedValueOnce(makeOrders('a', 3))
42 +    const { result } = render({ status: 'all', page: 1 })
43 +    expect(result.current.loading).toBe(true)
44 +    await waitFor(() => expect(result.current.loading).toBe(false))
45 +    expect(result.current.orders.map((o) => o.id)).toEqual(['a-0', 'a-1', 'a-2'])
46 +    expect(result.current.hasMore).toBe(false)
47 +    expect(mockLoad).toHaveBeenCalledWith('c-1', 'all', 1, expect.anything())
48 +  })
49 +
50 +  it('appends later pages and knows when a full page came back', async () => {
51 +    mockLoad.mockResolvedValueOnce(makeOrders('a', PAGE_SIZE)).mockResolvedValueOnce(makeOrders('b', 2))
52 +    const { result, rerender } = render({ status: 'all', page: 1 })
53 +    await waitFor(() => expect(result.current.hasMore).toBe(true))
54 +    rerender({ status: 'all', page: 2 })
55 +    await waitFor(() => expect(result.current.orders).toHaveLength(PAGE_SIZE + 2))
56 +    expect(result.current.hasMore).toBe(false)
57 +  })
58 +
59 +  it('fetches again when the status changes, even on the first page', async () => {
60 +    mockLoad.mockResolvedValueOnce(makeOrders('a', 2)).mockResolvedValueOnce(makeOrders('p', 1))
61 +    const { result, rerender } = render({ status: 'all', page: 1 })
62 +    await waitFor(() => expect(result.current.orders).toHaveLength(2))
63 +    rerender({ status: 'paid', page: 1 })
64 +    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['p-0']))
65 +    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'paid', 1, expect.anything())
66 +  })
67 +
68 +  it('drops the answer of a superseded request', async () => {
69 +    const first = deferred<Order[]>()
70 +    mockLoad.mockReturnValueOnce(first.promise).mockResolvedValueOnce(makeOrders('p', 1))
71 +    const { result, rerender } = render({ status: 'all', page: 1 })
72 +    rerender({ status: 'paid', page: 1 })
73 +    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['p-0']))
74 +    await act(async () => {
75 +      first.resolve(makeOrders('old', 3))
76 +    })
77 +    expect(result.current.orders.map((o) => o.id)).toEqual(['p-0'])
78 +    expect(result.current.loading).toBe(false)
79 +  })
80 +
81 +  it('reloads the current page', async () => {
82 +    mockLoad.mockResolvedValueOnce(makeOrders('a', 1)).mockResolvedValueOnce(makeOrders('r', 2))
83 +    const { result } = render({ status: 'all', page: 1 })
84 +    await waitFor(() => expect(result.current.orders).toHaveLength(1))
85 +    act(() => {
86 +      result.current.reload()
87 +    })
88 +    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['r-0', 'r-1']))
89 +    expect(mockLoad).toHaveBeenCalledTimes(2)
90 +  })
91 +
92 +  it('reports a failed request', async () => {
93 +    mockLoad.mockRejectedValueOnce(new Error('offline'))
94 +    const { result } = render({ status: 'all', page: 1 })
95 +    await waitFor(() => expect(result.current.error?.message).toBe('offline'))
96 +    expect(result.current.loading).toBe(false)
97 +  })
98 +})


## File: 'src/hooks/useOrders.ts'

@@ -0,0 +1,63 @@
__new hunk__
1 +import { useCallback, useEffect, useState } from 'react'
2 +import { loadOrders, PAGE_SIZE } from '../api/orders'
3 +import type { OrderStatusFilter } from '../api/orders'
4 +import type { Order } from '../types'
5 +
6 +interface State {
7 +  orders: Order[]
8 +  loading: boolean
9 +  hasMore: boolean
10 +  error: Error | null
11 +}
12 +
13 +const INITIAL: State = { orders: [], loading: false, hasMore: true, error: null }
14 +
15 +function toError(value: unknown): Error {
16 +  return value instanceof Error ? value : new Error(String(value))
17 +}
18 +
19 +function mergeById(current: Order[], incoming: Order[]): Order[] {
20 +  const seen = new Set(current.map((order) => order.id))
21 +  return [...current, ...incoming.filter((order) => !seen.has(order.id))]
22 +}
23 +
24 +/**
25 + * Orders of a customer, one page at a time. Page 1 replaces the list, later pages are merged in by id. A request that
26 + * is superseded by a newer one (other customer, status or page, or a reload) is aborted and its answer is dropped.
27 + */
28 +export function useOrders(customerId: string, status: OrderStatusFilter, page: number) {
29 +  const [state, setState] = useState<State>(INITIAL)
30 +  const [reloadToken, setReloadToken] = useState(0)
31 +
32 +  useEffect(() => {
33 +    const controller = new AbortController()
34 +    setState((prev) => ({ ...prev, loading: true, error: null }))
35 +    loadOrders(customerId, status, page, controller.signal)
36 +      .then((next) => {
37 +        if (controller.signal.aborted) {
38 +          return
39 +        }
40 +        setState((prev) => ({
41 +          orders: page === 1 ? next : mergeById(prev.orders, next),
42 +          loading: false,
43 +          hasMore: next.length === PAGE_SIZE,
44 +          error: null,
45 +        }))
46 +      })
47 +      .catch((error: unknown) => {
48 +        if (controller.signal.aborted) {
49 +          return
50 +        }
51 +        setState((prev) => ({ ...prev, loading: false, error: toError(error) }))
52 +      })
53 +    return () => {
54 +      controller.abort()
55 +    }
56 +  }, [customerId, status, page, reloadToken])
57 +
58 +  const reload = useCallback(() => {
59 +    setReloadToken((token) => token + 1)
60 +  }, [])
61 +
62 +  return { ...state, reload }
63 +}


## File: 'src/screens/OrdersScreen.tsx'

@@ -1,10 +1,11 @@ 
__new hunk__
1 +import React, { useCallback, useRef, useState } from 'react'
2  import { ActivityIndicator, FlatList, Text, View } from 'react-native'
3  import type { NativeStackScreenProps } from '@react-navigation/native-stack'
4  import type { OrderStatusFilter } from '../api/orders'
5 +import { useOrders } from '../hooks/useOrders'
6  import type { Order, RootStackParamList } from '../types'
7 +import { OrderRow } from './orders/OrderRow'
8  import { StatusChips } from './orders/StatusChips'
9  import { styles } from './orders/styles'
10  
11  type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>
__old hunk__
-import React, { useEffect, useState } from 'react'
 import { ActivityIndicator, FlatList, Text, View } from 'react-native'
 import type { NativeStackScreenProps } from '@react-navigation/native-stack'
-import { loadOrders, PAGE_SIZE } from '../api/orders'
 import type { OrderStatusFilter } from '../api/orders'
 import type { Order, RootStackParamList } from '../types'
 import { StatusChips } from './orders/StatusChips'
 import { styles } from './orders/styles'
 
 type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>

@@ -12,32 +13,27 @@ 
__new hunk__
13  export function OrdersScreen({ route }: Props) {
14    const { customerId } = route.params
15    const [status, setStatus] = useState<OrderStatusFilter>('all')
16    const [page, setPage] = useState(1)
17 +  const listRef = useRef<FlatList<Order>>(null)
18 +  const { orders, loading, hasMore, reload } = useOrders(customerId, status, page)
19  
20 +  const onSelectStatus = useCallback((next: OrderStatusFilter) => {
21      setStatus(next)
22      setPage(1)
23 +    listRef.current?.scrollToOffset({ offset: 0, animated: false })
24 +  }, [])
25  
26 +  const onEndReached = useCallback(() => {
27      if (!loading && hasMore) {
28 +      setPage((current) => current + 1)
29      }
30 +  }, [loading, hasMore])
31 +
32 +  const onRefresh = useCallback(() => {
33 +    setPage(1)
34 +    reload()
35 +  }, [reload])
36  
37    return (
38      <View style={styles.container}>
39        <StatusChips value={status} onChange={onSelectStatus} />
__old hunk__
 export function OrdersScreen({ route }: Props) {
   const { customerId } = route.params
   const [status, setStatus] = useState<OrderStatusFilter>('all')
   const [page, setPage] = useState(1)
-  const [orders, setOrders] = useState<Order[]>([])
-  const [loading, setLoading] = useState(false)
-  const [hasMore, setHasMore] = useState(true)
 
-  useEffect(() => {
-    setLoading(true)
-    loadOrders(customerId, status, page)
-      .then((next) => {
-        setOrders((prev) => (page === 1 ? next : [...prev, ...next]))
-        setHasMore(next.length === PAGE_SIZE)
-      })
-      .finally(() => setLoading(false))
-  }, [customerId, status, page])
-
-  const onSelectStatus = (next: OrderStatusFilter) => {
     setStatus(next)
     setPage(1)
-  }
 
-  const onEndReached = () => {
     if (!loading && hasMore) {
-      setPage(page + 1)
     }
-  }
 
   return (
     <View style={styles.container}>
       <StatusChips value={status} onChange={onSelectStatus} />

@@ -44,17 +40,15 @@ export function OrdersScreen({ route }: Props) {
__new hunk__
40        <Text style={styles.header} testID="orders-header">
41          {`${orders.length} orders`}
42        </Text>
43        <FlatList
44 +        ref={listRef}
45          testID="orders-list"
46          data={orders}
47          keyExtractor={(item) => item.id}
48 +        renderItem={({ item }) => <OrderRow order={item} />}
49 +        refreshing={loading && page === 1}
50 +        onRefresh={onRefresh}
51          onEndReached={onEndReached}
52          onEndReachedThreshold={0.4}
53          ListFooterComponent={loading ? <ActivityIndicator testID="orders-spinner" /> : null}
54        />
__old hunk__
       <Text style={styles.header} testID="orders-header">
         {`${orders.length} orders`}
       </Text>
       <FlatList
         testID="orders-list"
         data={orders}
         keyExtractor={(item) => item.id}
-        renderItem={({ item }) => (
-          <View style={styles.row}>
-            <Text style={styles.title}>{item.reference}</Text>
-            <Text>{item.total}</Text>
-          </View>
-        )}
         onEndReached={onEndReached}
         onEndReachedThreshold={0.4}
         ListFooterComponent={loading ? <ActivityIndicator testID="orders-spinner" /> : null}
       />


## File: 'src/screens/orders/OrderRow.tsx'

@@ -0,0 +1,22 @@
__new hunk__
1 +import React, { memo } from 'react'
2 +import { Text, View } from 'react-native'
3 +import type { Order } from '../../types'
4 +import { styles } from './styles'
5 +
6 +interface Props {
7 +  order: Order
8 +}
9 +
10 +export const OrderRow = memo(function OrderRow({ order }: Props) {
11 +  return (
12 +    <View
13 +      style={styles.row}
14 +      testID={`order-${order.id}`}
15 +      accessible
16 +      accessibilityLabel={`Order ${order.reference}, ${order.status}`}
17 +    >
18 +      <Text style={styles.title}>{order.reference}</Text>
19 +      <Text>{order.total}</Text>
20 +    </View>
21 +  )
22 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/hooks/useOrders.ts
lines: 20-22
header: Possible Bug
content:
The `mergeById` function does not handle the case where `current` or `incoming` arrays might be undefined or null, which could lead to a runtime error if the state is not properly initialized.

--- R02 ---
file: src/screens/OrdersScreen.tsx
lines: 49
header: Refresh Spinner
content:
`refreshing={loading && page === 1}` is true during the initial mount fetch and during every page-1 fetch
(including right after a status filter change), so the pull-to-refresh spinner appears without the user having
pulled. Track an explicit refreshing flag set only in `onRefresh` instead of deriving it from `loading`.

--- R03 ---
file: src/hooks/useOrders.ts
lines: 40-45
header: Stale Data Merge
content:
The accumulated list is only replaced when `page === 1`, but it is never cleared when `customerId` changes. React Navigation keeps the screen mounted when only route params change, so navigating from customer A to customer B while `page` is greater than 1 re-runs this effect with the new customer and merges the new customer's page N into the previous customer's orders (and keeps the old `hasMore`/count). The hook's own doc comment lists "other customer" as a superseding condition, so this path is expected to be handled. Either reset `orders` (and `hasMore`) when `customerId` changes, or have the caller reset `page` to 1 on customer change.

--- R04 ---
file: src/screens/OrdersScreen.tsx
lines: 18
header: Silent Failures
content:
The hook now returns an `error` (and the new tests cover it), but this screen destructures only `orders`, `loading`, `hasMore` and `reload`, so a failed request leaves the list unchanged with the spinner simply stopping and no indication to the user that loading failed. Surface the error (message plus a retry action wired to `reload`) so failures are visible.

--- R05 ---
file: src/api/orders.ts
lines: 19
header: Possible Bug
content:
The `loadOrders` function does not handle the case where the response data might not contain the `orders` field, which could lead to a runtime error if the API response structure changes or is malformed.

--- R06 ---
file: src/screens/OrdersScreen.tsx
lines: 26-30
header: Possible Bug
content:
`onEndReached` now uses the functional form `setPage((current) => current + 1)`, but the only guard is the
`loading` state, which is not set until the effect runs after a re-render. FlatList can invoke `onEndReached`
more than once before that re-render happens (e.g. on rapid scrolling or a content-size change), and each call
now increments the page, so a page of orders is silently skipped. The previous `setPage(page + 1)` was
idempotent within a single batch. Guard the increment with a ref that is set synchronously in the handler and
cleared when `loading` goes back to false (and reset it in `onSelectStatus`/`onRefresh`).

--- R07 ---
file: src/screens/OrdersScreen.tsx
lines: 18
header: Error Not Surfaced
content:
`useOrders` tracks an `error` state, but the screen never destructures or renders it. When a request fails
(offline, 5xx), the user sees either an empty list or the previous status filter's orders with no indication
that anything went wrong and no way to retry other than pulling to refresh. Since the hook now exposes the
error, it should be rendered (e.g. a footer/error banner with a retry button wired to `reload`).

--- R08 ---
file: src/screens/OrdersScreen.tsx
lines: 26-30
header: Skipped Page
content:
`onEndReached` advances `page` before the fetch happens, and nothing rolls it back when the request fails. If loading page N+1 fails (offline, 5xx), `page` stays at N+1 while `hasMore` remains true, so the next `onEndReached` jumps to N+2 and page N+1 is never loaded again - the list silently skips a page. The new `error` state from the hook is not used to recover here; the failed page should be retried (or `page` rolled back) instead of advancing.

=== END OF REMARKS ===
