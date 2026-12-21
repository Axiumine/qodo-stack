# Judge input item-115

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-115.json. Use only this file and the rubric.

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

@@ -1,11 +1,17 @@ 
__new hunk__
1  import { http } from './http'
2 +import type { Order, OrderStatus } from '../types'
3  
4 +export const PAGE_SIZE = 20
5 +
6 +export type OrderStatusFilter = OrderStatus | 'all'
7 +
8 +export async function loadOrders(customerId: string, status: OrderStatusFilter, page: number): Promise<Order[]> {
9 +  const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
10 +  if (status !== 'all') {
11 +    params.status = status
12 +  }
13 +  const response = await http.get(`/customers/${customerId}/orders`, { params })
14    return response.data.orders
15  }
16  
17  export async function fetchOrder(orderId: string): Promise<Order> {
__old hunk__
 import { http } from './http'
-import type { Order } from '../types'
 
-export async function fetchOrders(customerId: string, page: number): Promise<Order[]> {
-  const response = await http.get(`/customers/${customerId}/orders`, {
-    params: { page, pageSize: 20 },
-  })
   return response.data.orders
 }
 
 export async function fetchOrder(orderId: string): Promise<Order> {


## File: 'src/screens/OrdersScreen.tsx'

@@ -1,56 +1,72 @@ 
__new hunk__
1 +import React, { useCallback, useEffect, useMemo, useState } from 'react'
2 +import { ActivityIndicator, FlatList, Text, View } from 'react-native'
3  import type { NativeStackScreenProps } from '@react-navigation/native-stack'
4 +import { loadOrders, PAGE_SIZE } from '../api/orders'
5 +import type { OrderStatusFilter } from '../api/orders'
6  import type { Order, RootStackParamList } from '../types'
7 +import { OrderRow } from './orders/OrderRow'
8 +import { StatusChips } from './orders/StatusChips'
9 +import { styles } from './orders/styles'
10  
11  type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>
12  
13  export function OrdersScreen({ route }: Props) {
14    const { customerId } = route.params
15 +  const [status, setStatus] = useState<OrderStatusFilter>('all')
16    const [page, setPage] = useState(1)
17    const [orders, setOrders] = useState<Order[]>([])
18    const [loading, setLoading] = useState(false)
19 +  const [hasMore, setHasMore] = useState(true)
20  
21    useEffect(() => {
22 +    let cancelled = false
23      setLoading(true)
24 +    loadOrders(customerId, status, page)
25 +      .then((next) => {
26 +        if (cancelled) {
27 +          return
28 +        }
29 +        setOrders((prev) => (page === 1 ? next : [...prev, ...next]))
30 +        setHasMore(next.length === PAGE_SIZE)
31 +      })
32 +      .finally(() => {
33 +        if (!cancelled) {
34 +          setLoading(false)
35 +        }
36 +      })
37 +    return () => {
38 +      cancelled = true
39 +    }
40 +  }, [customerId, page])
41 +
42 +  const onSelectStatus = useCallback((next: OrderStatusFilter) => {
43 +    setStatus(next)
44 +    setPage(1)
45 +  }, [])
46 +
47 +  const onEndReached = useCallback(() => {
48 +    if (!loading && hasMore) {
49 +      setPage((current) => current + 1)
50 +    }
51 +  }, [loading, hasMore])
52 +
53 +  const header = useMemo(() => `${orders.length} orders`, [orders.length])
54  
55    return (
56      <View style={styles.container}>
57 +      <StatusChips value={status} onChange={onSelectStatus} />
58 +      <Text style={styles.header} testID="orders-header">
59 +        {header}
60 +      </Text>
61        <FlatList
62 +        testID="orders-list"
63          data={orders}
64          keyExtractor={(item) => item.id}
65 +        renderItem={({ item }) => <OrderRow order={item} />}
66 +        onEndReached={onEndReached}
67 +        onEndReachedThreshold={0.4}
68 +        ListFooterComponent={loading ? <ActivityIndicator testID="orders-spinner" /> : null}
69        />
70      </View>
71    )
72  }
__old hunk__
-import React, { useEffect, useState } from 'react'
-import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native'
 import type { NativeStackScreenProps } from '@react-navigation/native-stack'
-import { fetchOrders } from '../api/orders'
 import type { Order, RootStackParamList } from '../types'
 
 type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>
 
 export function OrdersScreen({ route }: Props) {
   const { customerId } = route.params
   const [page, setPage] = useState(1)
   const [orders, setOrders] = useState<Order[]>([])
   const [loading, setLoading] = useState(false)
 
   useEffect(() => {
     setLoading(true)
-    fetchOrders(customerId, page)
-      .then((next) => setOrders((prev) => (page === 1 ? next : [...prev, ...next])))
-      .finally(() => setLoading(false))
-  }, [page, customerId])
 
   return (
     <View style={styles.container}>
       <FlatList
         data={orders}
         keyExtractor={(item) => item.id}
-        renderItem={({ item }) => (
-          <View style={styles.row}>
-            <Text style={styles.title}>{item.reference}</Text>
-            <Text>{item.total}</Text>
-          </View>
-        )}
-        onEndReached={() => setPage(page + 1)}
-        ListFooterComponent={loading ? <ActivityIndicator /> : null}
       />
     </View>
   )
 }
-
-const styles = StyleSheet.create({
-  container: {
-    flex: 1,
-    backgroundColor: '#fafafa',
-  },
-  row: {
-    flexDirection: 'row',
-    justifyContent: 'space-between',
-    paddingVertical: 14,
-    paddingHorizontal: 16,
-    borderBottomWidth: StyleSheet.hairlineWidth,
-    borderBottomColor: '#ddd',
-  },
-  title: {
-    fontWeight: '600',
-  },
-})


## File: 'src/screens/__tests__/OrdersScreen.test.tsx'

@@ -0,0 +1,60 @@
__new hunk__
1 +import React from 'react'
2 +import { fireEvent, render, waitFor } from '@testing-library/react-native'
3 +import { loadOrders, PAGE_SIZE } from '../../api/orders'
4 +import type { Order } from '../../types'
5 +import { OrdersScreen } from '../OrdersScreen'
6 +
7 +jest.mock('../../api/orders', () => ({
8 +  ...jest.requireActual('../../api/orders'),
9 +  loadOrders: jest.fn(),
10 +}))
11 +
12 +const mockLoad = jest.mocked(loadOrders)
13 +const route = { params: { customerId: 'c-1' } } as never
14 +const navigation = {} as never
15 +
16 +function makeOrders(prefix: string, count: number): Order[] {
17 +  return Array.from({ length: count }, (_, index) => ({
18 +    id: `${prefix}-${index}`,
19 +    reference: `${prefix.toUpperCase()}-${index}`,
20 +    status: 'open',
21 +    total: `${10 + index}.00`,
22 +  })) as Order[]
23 +}
24 +
25 +describe('OrdersScreen', () => {
26 +  beforeEach(() => {
27 +    mockLoad.mockReset()
28 +  })
29 +
30 +  it('shows the first page', async () => {
31 +    mockLoad.mockResolvedValueOnce(makeOrders('a', 3))
32 +    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
33 +    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
34 +    expect(screen.getByTestId('orders-header').props.children).toBe('3 orders')
35 +    expect(mockLoad).toHaveBeenCalledWith('c-1', 'all', 1)
36 +  })
37 +
38 +  it('loads the next page when the end of the list is reached', async () => {
39 +    mockLoad.mockResolvedValueOnce(makeOrders('a', PAGE_SIZE)).mockResolvedValueOnce(makeOrders('b', 2))
40 +    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
41 +    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
42 +    fireEvent(screen.getByTestId('orders-list'), 'endReached')
43 +    await waitFor(() => expect(screen.getByTestId('order-b-1')).toBeTruthy())
44 +    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'all', 2)
45 +  })
46 +
47 +  it('goes back to the first page of the new status after paging', async () => {
48 +    mockLoad
49 +      .mockResolvedValueOnce(makeOrders('a', PAGE_SIZE))
50 +      .mockResolvedValueOnce(makeOrders('b', PAGE_SIZE))
51 +      .mockResolvedValueOnce(makeOrders('p', 1))
52 +    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
53 +    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
54 +    fireEvent(screen.getByTestId('orders-list'), 'endReached')
55 +    await waitFor(() => expect(screen.getByTestId('order-b-0')).toBeTruthy())
56 +    fireEvent.press(screen.getByTestId('chip-paid'))
57 +    await waitFor(() => expect(screen.getByTestId('order-p-0')).toBeTruthy())
58 +    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'paid', 1)
59 +  })
60 +})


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


## File: 'src/screens/orders/StatusChips.tsx'

@@ -0,0 +1,40 @@
__new hunk__
1 +import React, { memo } from 'react'
2 +import { Pressable, Text, View } from 'react-native'
3 +import type { OrderStatusFilter } from '../../api/orders'
4 +import { styles } from './styles'
5 +
6 +interface Props {
7 +  value: OrderStatusFilter
8 +  onChange: (next: OrderStatusFilter) => void
9 +}
10 +
11 +const OPTIONS: { value: OrderStatusFilter; label: string }[] = [
12 +  { value: 'all', label: 'All' },
13 +  { value: 'open', label: 'Open' },
14 +  { value: 'paid', label: 'Paid' },
15 +  { value: 'shipped', label: 'Shipped' },
16 +  { value: 'cancelled', label: 'Cancelled' },
17 +]
18 +
19 +export const StatusChips = memo(function StatusChips({ value, onChange }: Props) {
20 +  return (
21 +    <View style={styles.chips} accessibilityRole="tablist">
22 +      {OPTIONS.map((option) => {
23 +        const selected = option.value === value
24 +        return (
25 +          <Pressable
26 +            key={option.value}
27 +            testID={`chip-${option.value}`}
28 +            accessibilityRole="tab"
29 +            accessibilityState={{ selected }}
30 +            accessibilityLabel={`Show ${option.label.toLowerCase()} orders`}
31 +            onPress={() => onChange(option.value)}
32 +            style={[styles.chip, selected && styles.chipSelected]}
33 +          >
34 +            <Text style={selected ? styles.chipTextSelected : styles.chipText}>{option.label}</Text>
35 +          </Pressable>
36 +        )
37 +      })}
38 +    </View>
39 +  )
40 +})


## File: 'src/screens/orders/styles.ts'

@@ -0,0 +1,48 @@
__new hunk__
1 +import { StyleSheet } from 'react-native'
2 +
3 +export const styles = StyleSheet.create({
4 +  container: {
5 +    flex: 1,
6 +    backgroundColor: '#fafafa',
7 +  },
8 +  header: {
9 +    paddingHorizontal: 16,
10 +    paddingTop: 12,
11 +    fontSize: 13,
12 +    color: '#666',
13 +  },
14 +  row: {
15 +    flexDirection: 'row',
16 +    justifyContent: 'space-between',
17 +    paddingVertical: 14,
18 +    paddingHorizontal: 16,
19 +    borderBottomWidth: StyleSheet.hairlineWidth,
20 +    borderBottomColor: '#ddd',
21 +  },
22 +  title: {
23 +    fontWeight: '600',
24 +  },
25 +  chips: {
26 +    flexDirection: 'row',
27 +    flexWrap: 'wrap',
28 +    paddingHorizontal: 12,
29 +    paddingVertical: 8,
30 +  },
31 +  chip: {
32 +    marginRight: 8,
33 +    marginBottom: 8,
34 +    paddingVertical: 6,
35 +    paddingHorizontal: 12,
36 +    borderRadius: 16,
37 +    backgroundColor: '#eee',
38 +  },
39 +  chipSelected: {
40 +    backgroundColor: '#1d4ed8',
41 +  },
42 +  chipText: {
43 +    color: '#333',
44 +  },
45 +  chipTextSelected: {
46 +    color: '#fff',
47 +  },
48 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: src/screens/OrdersScreen.tsx
lines: 24-31
header: Stale List On Filter Change
content:
When the status changes, the previously loaded orders stay in state until the new request resolves, and the header keeps reporting the old count. With a slow network the user sees a list that does not match the selected chip. Clearing the list (or showing a loading state) when the filter changes would avoid the mismatch.

--- R02 ---
file: src/screens/OrdersScreen.tsx
lines: 42-45
header: Stale hasMore on filter change
content:
onSelectStatus resets page to 1 but does not reset hasMore (or orders). If the previous filter was exhausted (hasMore=false), switching to another filter leaves hasMore=false, so onEndReached will never load more pages for the new filter even after the first page loads.

--- R03 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing Dependency
content:
The data-loading effect reads `status` but the dependency array only lists `customerId` and `page`. When the user taps a different status chip while already on page 1, `setPage(1)` is a no-op, so the dependencies do not change and the effect never re-runs: the list keeps showing the previous filter's orders while the chips highlight the new one. The existing test only covers a status change after paging (page 2), which is why it passes.

--- R04 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing Dependency
content:
The useEffect hook uses the `status` variable inside the effect but it's not included in the dependency array. This causes the effect to use a stale `status` value when the status filter changes without the page changing. For example, if a user changes the status filter from 'all' to 'paid' while on page 1, the effect won't re-run and will still fetch orders with the old 'all' status.

--- R05 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing Dependency
content:
The data-loading effect calls `loadOrders(customerId, status, page)` but only depends on `[customerId, page]`. When the user taps a status chip while already on page 1 (the common case, since the default filter is 'all' and page starts at 1), `onSelectStatus` sets `status` and calls `setPage(1)`, which is a no-op for `page`. The dependency array is unchanged, so the effect never re-runs and the list keeps showing the previous filter's orders while the chip renders as selected. The added test only exercises the status switch after paging (page 2 -> 1), which is why it does not catch this.

--- R06 ---
file: src/screens/OrdersScreen.tsx
lines: 21-40
header: Possible Bug
content:
The `useEffect` dependency array includes `customerId` and `page`, but not `status`. This means that when `status` changes, the effect might not re-run if `customerId` or `page` haven't changed, leading to stale data being displayed.

--- R07 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing dependency
content:
`status` is read inside the `useEffect` (passed to `loadOrders`) but is absent from the dependency array `[customerId, page]`. When the user is already on page 1 and taps a different status chip, `onSelectStatus` calls `setStatus(next)` and `setPage(1)`. Since `page` is already 1, `setPage(1)` is a no-op, and neither `customerId` nor `page` changes, so the effect never re-runs. The list and header stay stale, showing the previous filter's results. The existing test only covers changing status after paging (page > 1 → 1), which masks this because `page` does change.

--- R08 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing Dependency
content:
The `useEffect` dependency array is `[customerId, page]`, but the effect body reads `status` (line 24: `loadOrders(customerId, status, page)`). When the user changes the status filter while already on page 1, `onSelectStatus` calls `setStatus(next)` and `setPage(1)`. Since `page` is already 1, `setPage(1)` is a no-op, and because `status` is not in the dependency array, the effect never re-runs. The status filter silently does nothing in this common case (e.g., user is on the first page and taps a different chip). Adding `status` to the dependency array fixes this; React batches the two state updates, so the effect runs exactly once with the new values.

--- R09 ---
file: src/api/orders.ts
lines: 13-14
header: Possible Bug
content:
The `loadOrders` function does not handle the case where the API response might not include the `orders` field in `response.data`. This could lead to a runtime error if the API response structure changes or if there's an unexpected response format.

--- R10 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing status dependency
content:
The useEffect that loads orders depends on [customerId, page] but reads `status`. When the user changes the status chip while already on page 1, setPage(1) is a no-op, so the effect never re-runs and the list keeps showing the previous filter's orders (and hasMore stays stale). The test only covers the case where page is 2 before switching, which masks this.

--- R11 ---
file: src/screens/OrdersScreen.tsx
lines: 42-45
header: Stale hasMore
content:
`hasMore` is never reset when the filter changes (or when `customerId` changes). If the previous result set ended with fewer than `PAGE_SIZE` items, `hasMore` stays `false`, so after switching status the new first page loads but `onEndReached` is blocked and the user can never page further. Resetting it together with the page reset fixes this.

--- R12 ---
file: src/screens/OrdersScreen.tsx
lines: 40
header: Missing status dependency
content:
The pagination effect calls `loadOrders(customerId, status, page)` but only tracks `[customerId, page]` as dependencies. Switching the status chip while the list is on page 1 leaves both dependencies unchanged, so the effect never re-runs and the list keeps showing the previous status's orders while the newly selected chip is highlighted. The added test only covers a status change together with a page reset (page 2 to 1), which masks this case; changing status on page 1 alone never reloads the list.

=== END OF REMARKS ===
