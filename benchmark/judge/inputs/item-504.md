# Judge input item-504

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-504.json. Use only this file and the rubric.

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


## File: 'src/api/inbox.ts'

@@ -1,7 +1,17 @@ 
__new hunk__
1  import { API_BASE } from '../config'
2  
3  export async function fetchUnreadCount(): Promise<number> {
4    const response = await fetch(`${API_BASE}/inbox/unread-count`)
5 +  if (!response.ok) {
6 +    throw new Error(`unread count request failed with ${response.status}`)
7 +  }
8 +  const body: unknown = await response.json()
9 +  if (typeof body !== 'object' || body === null || !('count' in body)) {
10 +    throw new Error('unread count response has an unexpected shape')
11 +  }
12 +  const count = body.count
13 +  if (typeof count !== 'number' || !Number.isInteger(count) || count < 0) {
14 +    throw new Error('unread count response has an unexpected shape')
15 +  }
16 +  return count
17  }
__old hunk__
 import { API_BASE } from '../config'
 
 export async function fetchUnreadCount(): Promise<number> {
   const response = await fetch(`${API_BASE}/inbox/unread-count`)
-  const body = (await response.json()) as { count: number }
-  return body.count
 }


## File: 'src/hooks/useUnreadBadge.ts'

@@ -0,0 +1,65 @@
__new hunk__
1 +import { useEffect, useRef, useState } from 'react'
2 +import { AppState } from 'react-native'
3 +import type { AppStateStatus } from 'react-native'
4 +import { readBadge, writeBadge } from '../storage/badgeCache'
5 +import type { BadgeState } from '../storage/badgeCache'
6 +
7 +export function useAppActive(): boolean {
8 +  const [active, setActive] = useState(AppState.currentState === 'active')
9 +
10 +  useEffect(() => {
11 +    const subscription = AppState.addEventListener('change', (next: AppStateStatus) => {
12 +      setActive(next === 'active')
13 +    })
14 +    return () => subscription.remove()
15 +  }, [])
16 +
17 +  return active
18 +}
19 +
20 +export function useUnreadBadge(fetchUnread: () => Promise<number>): BadgeState {
21 +  const active = useAppActive()
22 +  const [badge, setBadge] = useState<BadgeState>({ unread: 0, checkedAt: 0 })
23 +  const fetchRef = useRef(fetchUnread)
24 +
25 +  useEffect(() => {
26 +    fetchRef.current = fetchUnread
27 +  })
28 +
29 +  useEffect(() => {
30 +    let cancelled = false
31 +    void readBadge().then((cached) => {
32 +      if (!cancelled) {
33 +        setBadge((current) => (current.checkedAt >= cached.checkedAt ? current : cached))
34 +      }
35 +    })
36 +    return () => {
37 +      cancelled = true
38 +    }
39 +  }, [])
40 +
41 +  useEffect(() => {
42 +    if (!active) {
43 +      return undefined
44 +    }
45 +    let cancelled = false
46 +    void (async () => {
47 +      try {
48 +        const unread = await fetchRef.current()
49 +        if (cancelled) {
50 +          return
51 +        }
52 +        const next = { unread, checkedAt: Date.now() }
53 +        setBadge(next)
54 +        await writeBadge(next)
55 +      } catch (error) {
56 +        console.warn('unread badge refresh failed', error)
57 +      }
58 +    })()
59 +    return () => {
60 +      cancelled = true
61 +    }
62 +  }, [active])
63 +
64 +  return badge
65 +}


## File: 'src/screens/InboxScreen.tsx'

@@ -1,17 +1,44 @@ 
__new hunk__
1 +import React, { useState } from 'react'
2 +import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native'
3 +import { fetchUnreadCount } from '../api/inbox'
4 +import { useUnreadBadge } from '../hooks/useUnreadBadge'
5  import type { Message } from '../types'
6  
7 +const TABS = ['All', 'Unread'] as const
8 +
9  interface Props {
10    messages: Message[]
11  }
12  
13  export function InboxScreen({ messages }: Props) {
14 +  const badge = useUnreadBadge(fetchUnreadCount)
15 +  const [tab, setTab] = useState<(typeof TABS)[number]>('All')
16 +
17 +  const visible = tab === 'Unread' ? messages.filter((message) => !message.read) : messages
18 +
19    return (
20      <View style={styles.container}>
21        <FlatList
22 +        horizontal
23 +        style={styles.tabs}
24 +        data={TABS}
25 +        keyExtractor={(_, index) => String(index)}
26 +        renderItem={({ item }) => (
27 +          <Pressable
28 +            accessibilityRole="tab"
29 +            accessibilityState={{ selected: item === tab }}
30 +            onPress={() => setTab(item)}
31 +            style={styles.tab}
32 +          >
33 +            <Text style={item === tab ? styles.tabActive : styles.tabText}>
34 +              {item === 'Unread' ? `${item} (${badge.unread})` : item}
35 +            </Text>
36 +          </Pressable>
37 +        )}
38 +      />
39 +      <FlatList
40 +        data={visible}
41          keyExtractor={(message) => message.id}
42          renderItem={({ item }) => (
43            <View style={styles.row}>
44              <Text style={item.read ? styles.read : styles.unread}>{item.subject}</Text>
__old hunk__
-import React from 'react'
-import { FlatList, StyleSheet, Text, View } from 'react-native'
 import type { Message } from '../types'
 
 interface Props {
   messages: Message[]
 }
 
 export function InboxScreen({ messages }: Props) {
   return (
     <View style={styles.container}>
       <FlatList
-        data={messages}
         keyExtractor={(message) => message.id}
         renderItem={({ item }) => (
           <View style={styles.row}>
             <Text style={item.read ? styles.read : styles.unread}>{item.subject}</Text>

@@ -19,12 +46,16 @@ export function InboxScreen({ messages }: Props) {
__new hunk__
46          )}
47        />
48      </View>
49    )
50  }
51  
52  const styles = StyleSheet.create({
53    container: { flex: 1 },
54 +  tabs: { flexGrow: 0 },
55 +  tab: { paddingHorizontal: 16, paddingVertical: 10 },
56 +  tabText: { color: '#666' },
57 +  tabActive: { fontWeight: '700' },
58    row: { padding: 12 },
59    read: { color: '#666' },
60    unread: { fontWeight: '700' },
61  })


## File: 'src/storage/badgeCache.test.ts'

@@ -0,0 +1,50 @@
__new hunk__
1 +import AsyncStorage from '@react-native-async-storage/async-storage'
2 +import { readBadge, writeBadge } from './badgeCache'
3 +
4 +jest.mock('@react-native-async-storage/async-storage', () => ({
5 +  __esModule: true,
6 +  default: { getItem: jest.fn(), setItem: jest.fn() },
7 +}))
8 +
9 +const getItem = AsyncStorage.getItem as jest.Mock
10 +const setItem = AsyncStorage.setItem as jest.Mock
11 +
12 +beforeEach(() => {
13 +  getItem.mockReset()
14 +  setItem.mockReset()
15 +})
16 +
17 +describe('readBadge', () => {
18 +  it('returns the default badge when nothing is stored', async () => {
19 +    getItem.mockResolvedValue(undefined)
20 +    await expect(readBadge()).resolves.toEqual({ unread: 0, checkedAt: 0 })
21 +  })
22 +
23 +  it('restores a stored badge', async () => {
24 +    getItem.mockResolvedValue(JSON.stringify({ unread: 4, checkedAt: 1700 }))
25 +    await expect(readBadge()).resolves.toEqual({ unread: 4, checkedAt: 1700 })
26 +  })
27 +
28 +  it('ignores malformed JSON', async () => {
29 +    getItem.mockResolvedValue('not json')
30 +    await expect(readBadge()).resolves.toEqual({ unread: 0, checkedAt: 0 })
31 +  })
32 +
33 +  it('ignores fields of the wrong type', async () => {
34 +    getItem.mockResolvedValue(JSON.stringify({ unread: -3, checkedAt: 'later' }))
35 +    await expect(readBadge()).resolves.toEqual({ unread: 0, checkedAt: 0 })
36 +  })
37 +
38 +  it('returns the default badge when storage fails', async () => {
39 +    getItem.mockRejectedValue(new Error('disk'))
40 +    await expect(readBadge()).resolves.toEqual({ unread: 0, checkedAt: 0 })
41 +  })
42 +})
43 +
44 +describe('writeBadge', () => {
45 +  it('stores the badge as JSON', async () => {
46 +    setItem.mockResolvedValue(undefined)
47 +    await writeBadge({ unread: 2, checkedAt: 99 })
48 +    expect(setItem).toHaveBeenCalledWith('inbox:badge', JSON.stringify({ unread: 2, checkedAt: 99 }))
49 +  })
50 +})


## File: 'src/storage/badgeCache.ts'

@@ -0,0 +1,37 @@
__new hunk__
1 +import AsyncStorage from '@react-native-async-storage/async-storage'
2 +
3 +const KEY = 'inbox:badge'
4 +
5 +export interface BadgeState {
6 +  unread: number
7 +  checkedAt: number
8 +}
9 +
10 +const DEFAULT_BADGE: BadgeState = { unread: 0, checkedAt: 0 }
11 +
12 +function toBadge(value: unknown): BadgeState {
13 +  const picked: Partial<BadgeState> = {}
14 +  if (typeof value === 'object' && value !== null) {
15 +    const { unread, checkedAt } = value as Record<string, unknown>
16 +    if (typeof unread === 'number' && Number.isInteger(unread) && unread >= 0) {
17 +      picked.unread = unread
18 +    }
19 +    if (typeof checkedAt === 'number' && Number.isFinite(checkedAt)) {
20 +      picked.checkedAt = checkedAt
21 +    }
22 +  }
23 +  return Object.assign({}, DEFAULT_BADGE, picked)
24 +}
25 +
26 +export async function readBadge(): Promise<BadgeState> {
27 +  try {
28 +    const raw = await AsyncStorage.getItem(KEY)
29 +    return raw == null ? toBadge(null) : toBadge(JSON.parse(raw))
30 +  } catch {
31 +    return toBadge(null)
32 +  }
33 +}
34 +
35 +export async function writeBadge(badge: BadgeState): Promise<void> {
36 +  await AsyncStorage.setItem(KEY, JSON.stringify(badge))
37 +}


## File: 'package.json'

@@ -3,12 +3,13 @@ 
__new hunk__
3    "version": "1.8.0",
4    "private": true,
5    "main": "expo-router/entry",
6    "scripts": {
7      "start": "expo start",
8      "test": "jest"
9    },
10    "dependencies": {
11 +    "@react-native-async-storage/async-storage": "1.23.1",
12      "expo": "~52.0.11",
13      "expo-router": "~4.0.9",
14      "react": "18.3.1",
15      "react-native": "0.76.3"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/screens/InboxScreen.tsx
lines: 34
header: Count Mismatch
content:
The "Unread" tab label renders `badge.unread`, which comes from the `/inbox/unread-count` endpoint (and is cached in AsyncStorage), while the list under that tab is filtered locally from the `messages` prop. These two sources are not guaranteed to agree: if `messages` is a page/subset of the inbox, or is stale relative to the server count, the tab will show e.g. "Unread (42)" while only 20 rows are listed. Using the same source for the label and the list keeps the UI self-consistent.

--- R02 ---
file: src/hooks/useUnreadBadge.ts
lines: 31-35
header: Stale Cache Wins
content:
The cache-restore effect resolves asynchronously and can land after the fetch effect has already stored a fresh value. It then decides the winner by comparing `checkedAt` against `Date.now()`-derived values, which is not monotonic across device clock changes. If the stored `checkedAt` is in the future relative to the current clock (e.g. the device clock was corrected backwards after the badge was cached), the condition `current.checkedAt >= cached.checkedAt` is false and the stale cached badge overwrites the freshly fetched one on every mount, so the inbox keeps showing an outdated unread count. Consider only applying the cached value when no fresh fetch has completed yet (for example via a ref flag set in the fetch path) rather than comparing timestamps.

=== END OF REMARKS ===
