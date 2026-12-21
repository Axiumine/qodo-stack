# Judge input item-449

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-449.json. Use only this file and the rubric.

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


## File: 'src/api/settings.ts'

@@ -1,11 +1,11 @@ 
__new hunk__
1  import { apiFetch } from './client'
2  
3 +export const NOTIFICATION_KEYS = ['orderUpdates', 'promotions', 'weeklyDigest'] as const
4 +
5 +export type NotificationKey = (typeof NOTIFICATION_KEYS)[number]
6 +
7 +export type NotificationSettings = Record<NotificationKey, boolean>
8  
9  export function fetchNotificationSettings(): Promise<NotificationSettings> {
10    return apiFetch<NotificationSettings>('/me/notification-settings')
11  }
__old hunk__
 import { apiFetch } from './client'
 
-export interface NotificationSettings {
-  orderUpdates: boolean
-  promotions: boolean
-  weeklyDigest: boolean
-}
 
 export function fetchNotificationSettings(): Promise<NotificationSettings> {
   return apiFetch<NotificationSettings>('/me/notification-settings')
 }


## File: 'src/hooks/useNotificationSettings.ts'

@@ -0,0 +1,57 @@
__new hunk__
1 +import { useCallback, useEffect, useRef, useState } from 'react'
2 +import { fetchNotificationSettings, updateNotificationSettings } from '../api/settings'
3 +import type { NotificationKey, NotificationSettings } from '../api/settings'
4 +import { applyToggle, withKey, withoutKey } from '../settings/toggleState'
5 +
6 +export interface NotificationSettingsState {
7 +  settings: NotificationSettings | null
8 +  saving: ReadonlySet<NotificationKey>
9 +  error: string | null
10 +  toggle: (key: NotificationKey, enabled: boolean) => Promise<void>
11 +}
12 +
13 +export function useNotificationSettings(): NotificationSettingsState {
14 +  const [settings, setSettings] = useState<NotificationSettings | null>(null)
15 +  const [saving, setSaving] = useState<ReadonlySet<NotificationKey>>(() => new Set())
16 +  const [error, setError] = useState<string | null>(null)
17 +  const inFlight = useRef(new Set<NotificationKey>())
18 +
19 +  useEffect(() => {
20 +    let cancelled = false
21 +    fetchNotificationSettings()
22 +      .then((loaded) => {
23 +        if (!cancelled) {
24 +          setSettings(loaded)
25 +        }
26 +      })
27 +      .catch(() => {
28 +        if (!cancelled) {
29 +          setError('Could not load your notification settings')
30 +        }
31 +      })
32 +    return () => {
33 +      cancelled = true
34 +    }
35 +  }, [])
36 +
37 +  const toggle = useCallback(async (key: NotificationKey, enabled: boolean) => {
38 +    if (inFlight.current.has(key)) {
39 +      return
40 +    }
41 +    inFlight.current.add(key)
42 +    setError(null)
43 +    setSaving((current) => withKey(current, key))
44 +    setSettings((current) => (current === null ? current : applyToggle(current, key, enabled)))
45 +    try {
46 +      await updateNotificationSettings({ [key]: enabled })
47 +    } catch {
48 +      setSettings((current) => (current === null ? current : applyToggle(current, key, !enabled)))
49 +      setError('Could not save the change. Please try again.')
50 +    } finally {
51 +      inFlight.current.delete(key)
52 +      setSaving((current) => withoutKey(current, key))
53 +    }
54 +  }, [])
55 +
56 +  return { settings, saving, error, toggle }
57 +}


## File: 'src/screens/NotificationSettingsScreen.tsx'

@@ -1,42 +1,45 @@ 
__new hunk__
1 +import React from 'react'
2 +import { ActivityIndicator, StyleSheet, Switch, Text, View } from 'react-native'
3 +import type { NotificationKey } from '../api/settings'
4 +import { useNotificationSettings } from '../hooks/useNotificationSettings'
5  
6 +const ROWS: readonly { key: NotificationKey; label: string; hint: string }[] = [
7 +  { key: 'orderUpdates', label: 'Order updates', hint: 'Packing, shipping and delivery of your orders' },
8 +  { key: 'promotions', label: 'Offers and promotions', hint: 'Discounts picked for you, at most once a week' },
9 +  { key: 'weeklyDigest', label: 'Weekly digest', hint: 'A Monday summary of your account' },
10 +]
11  
12 +export function NotificationSettingsScreen() {
13 +  const { settings, saving, error, toggle } = useNotificationSettings()
14  
15    if (settings === null) {
16 +    return error ? (
17 +      <View style={styles.container}>
18 +        <Text style={styles.error}>{error}</Text>
19 +      </View>
20 +    ) : (
21 +      <ActivityIndicator style={styles.center} />
22 +    )
23    }
24  
25    return (
26      <View style={styles.container}>
27 +      {error ? <Text style={styles.error}>{error}</Text> : null}
28 +      {ROWS.map((row, index) => (
29 +        <View key={index} style={[styles.row, index > 0 && styles.divider]}>
30 +          <View style={styles.text}>
31 +            <Text style={styles.label}>{row.label}</Text>
32 +            <Text style={styles.hint}>{row.hint}</Text>
33 +          </View>
34 +          <Switch
35 +            value={settings[row.key]}
36 +            disabled={saving.has(row.key)}
37 +            onValueChange={(enabled) => void toggle(row.key, enabled)}
38 +            accessibilityLabel={row.label}
39 +          />
40 +        </View>
41 +      ))}
42      </View>
43    )
44  }
45  
__old hunk__
-import React, { useEffect, useState } from 'react'
-import { ActivityIndicator, Button, StyleSheet, Switch, Text, View } from 'react-native'
-import { fetchNotificationSettings, updateNotificationSettings } from '../api/settings'
-import type { NotificationSettings } from '../api/settings'
 
-export function NotificationSettingsScreen() {
-  const [settings, setSettings] = useState<NotificationSettings | null>(null)
-  const [saving, setSaving] = useState(false)
 
-  useEffect(() => {
-    fetchNotificationSettings().then(setSettings)
-  }, [])
 
   if (settings === null) {
-    return <ActivityIndicator style={styles.center} />
-  }
-
-  async function save() {
-    setSaving(true)
-    await updateNotificationSettings(settings!)
-    setSaving(false)
   }
 
   return (
     <View style={styles.container}>
-      <View style={styles.row}>
-        <Text>Order updates</Text>
-        <Switch value={settings.orderUpdates} onValueChange={(v) => setSettings({ ...settings, orderUpdates: v })} />
-      </View>
-      <View style={styles.row}>
-        <Text>Offers and promotions</Text>
-        <Switch value={settings.promotions} onValueChange={(v) => setSettings({ ...settings, promotions: v })} />
-      </View>
-      <View style={styles.row}>
-        <Text>Weekly digest</Text>
-        <Switch value={settings.weeklyDigest} onValueChange={(v) => setSettings({ ...settings, weeklyDigest: v })} />
-      </View>
-      <Button title={saving ? 'Saving…' : 'Save'} onPress={save} disabled={saving} />
     </View>
   )
 }
 

@@ -43,5 +46,10 @@ export function NotificationSettingsScreen() {
__new hunk__
46  const styles = StyleSheet.create({
47    center: { flex: 1 },
48    container: { flex: 1, padding: 16 },
49 +  error: { color: '#b00020', marginBottom: 12 },
50    row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 12 },
51 +  divider: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#ccc' },
52 +  text: { flex: 1, paddingRight: 12 },
53 +  label: { fontSize: 16 },
54 +  hint: { color: '#666', marginTop: 2 },
55  })


## File: 'src/settings/toggleState.test.ts'

@@ -0,0 +1,49 @@
__new hunk__
1 +import { NOTIFICATION_KEYS } from '../api/settings'
2 +import type { NotificationKey, NotificationSettings } from '../api/settings'
3 +import { applyToggle, withKey, withoutKey } from './toggleState'
4 +
5 +jest.mock('../api/client', () => ({ apiFetch: jest.fn() }))
6 +
7 +const settings: NotificationSettings = { orderUpdates: true, promotions: false, weeklyDigest: true }
8 +
9 +describe('NOTIFICATION_KEYS', () => {
10 +  it('lists every setting the screen shows', () => {
11 +    expect([...NOTIFICATION_KEYS].sort()).toEqual(Object.keys(settings).sort())
12 +  })
13 +})
14 +
15 +describe('applyToggle', () => {
16 +  it('returns a new object with only the toggled key changed', () => {
17 +    const next = applyToggle(settings, 'promotions', true)
18 +    expect(next).toEqual({ orderUpdates: true, promotions: true, weeklyDigest: true })
19 +    expect(next).not.toBe(settings)
20 +    expect(settings.promotions).toBe(false)
21 +  })
22 +
23 +  it('returns the same object when nothing changes', () => {
24 +    expect(applyToggle(settings, 'orderUpdates', true)).toBe(settings)
25 +  })
26 +
27 +  it('undoes an optimistic change when applied with the old value', () => {
28 +    const optimistic = applyToggle(settings, 'weeklyDigest', false)
29 +    expect(applyToggle(optimistic, 'weeklyDigest', true)).toEqual(settings)
30 +  })
31 +})
32 +
33 +describe('withKey and withoutKey', () => {
34 +  it('never change the set they are given', () => {
35 +    const empty: ReadonlySet<NotificationKey> = new Set()
36 +    const one = withKey(empty, 'promotions')
37 +    expect([...one]).toEqual(['promotions'])
38 +    expect(empty.size).toBe(0)
39 +    const none = withoutKey(one, 'promotions')
40 +    expect(none.size).toBe(0)
41 +    expect([...one]).toEqual(['promotions'])
42 +  })
43 +
44 +  it('return the same set when there is nothing to change', () => {
45 +    const one: ReadonlySet<NotificationKey> = new Set(['promotions'])
46 +    expect(withKey(one, 'promotions')).toBe(one)
47 +    expect(withoutKey(one, 'orderUpdates')).toBe(one)
48 +  })
49 +})


## File: 'src/settings/toggleState.ts'

@@ -0,0 +1,22 @@
__new hunk__
1 +import type { NotificationKey, NotificationSettings } from '../api/settings'
2 +
3 +export function applyToggle(
4 +  settings: NotificationSettings,
5 +  key: NotificationKey,
6 +  enabled: boolean,
7 +): NotificationSettings {
8 +  return settings[key] === enabled ? settings : { ...settings, [key]: enabled }
9 +}
10 +
11 +export function withKey(keys: ReadonlySet<NotificationKey>, key: NotificationKey): ReadonlySet<NotificationKey> {
12 +  return keys.has(key) ? keys : new Set(keys).add(key)
13 +}
14 +
15 +export function withoutKey(keys: ReadonlySet<NotificationKey>, key: NotificationKey): ReadonlySet<NotificationKey> {
16 +  if (!keys.has(key)) {
17 +    return keys
18 +  }
19 +  const next = new Set(keys)
20 +  next.delete(key)
21 +  return next
22 +}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/hooks/useNotificationSettings.ts
lines: 46
header: Partial Payload
content:
The save call now sends only the toggled key (`{ [key]: enabled }`), whereas the previous implementation sent the whole settings object. If `updateNotificationSettings` targets an endpoint that replaces the stored record (or a backend that does a read-modify-write), the other two settings get reset to defaults. The same applies when two different switches are toggled in quick succession: two concurrent partial writes can clobber each other. Confirm the endpoint accepts and merges per-key updates.

--- R02 ---
file: src/settings/toggleState.test.ts
lines: 9-13
header: Weak Assertion
content:
The test named "lists every setting the screen shows" compares `NOTIFICATION_KEYS` against a locally defined fixture object, not against the screen's `ROWS`. It therefore cannot detect drift between the exported keys and what the UI actually renders: adding a fourth row to `ROWS` without updating `NOTIFICATION_KEYS` would still pass. Exporting `ROWS` (or asserting against it) would make the test meaningful.

--- R03 ---
file: src/hooks/useNotificationSettings.ts
lines: 48
header: Bug
content:
The error message for a failed save operation contains a typo: 'Could not save the need. Please try again.' instead of 'Could not save the change. Please try again.', leading to confusing user feedback.

--- R04 ---
file: src/screens/NotificationSettingsScreen.tsx
lines: 16-22
header: Dead-end Error
content:
When the initial fetch fails, `settings` stays `null` and the screen renders only the error text with no retry action. A transient network failure leaves the user on a dead-end screen with no way to recover other than navigating away and back. Exposing a reload function from the hook and rendering a retry button would fix this.

=== END OF REMARKS ===
