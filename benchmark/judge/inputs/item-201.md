# Judge input item-201

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-201.json. Use only this file and the rubric.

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


## File: 'App.tsx'

@@ -1,13 +1,145 @@ 
__new hunk__
1 +import React, { useEffect, useRef, useState } from 'react'
2 +import { AppState, Pressable, StyleSheet, Text, View } from 'react-native'
3 +import type { AppStateStatus } from 'react-native'
4 +import * as LocalAuthentication from 'expo-local-authentication'
5  import { StatusBar } from 'expo-status-bar'
6  import { NavigationContainer } from '@react-navigation/native'
7  import { RootNavigator } from './src/navigation/RootNavigator'
8 +import { onLockEnabledChange, readLockEnabled, shouldLock } from './src/security/appLock'
9 +
10 +interface AppLock {
11 +  ready: boolean
12 +  locked: boolean
13 +  error: string | null
14 +  unlock: () => Promise<void>
15 +}
16 +
17 +function useAppLock(): AppLock {
18 +  const [ready, setReady] = useState(false)
19 +  const [locked, setLocked] = useState(false)
20 +  const [error, setError] = useState<string | null>(null)
21 +  const enabledRef = useRef(false)
22 +  const backgroundAtRef = useRef<number | null>(null)
23 +  const unlockingRef = useRef(false)
24 +
25 +  useEffect(() => {
26 +    let cancelled = false
27 +    readLockEnabled()
28 +      .then((enabled) => {
29 +        if (!cancelled) {
30 +          enabledRef.current = enabled
31 +          setLocked(enabled)
32 +        }
33 +      })
34 +      .catch(() => {
35 +        if (!cancelled) {
36 +          enabledRef.current = true
37 +          setLocked(true)
38 +        }
39 +      })
40 +      .finally(() => {
41 +        if (!cancelled) {
42 +          setReady(true)
43 +        }
44 +      })
45 +
46 +    const unsubscribe = onLockEnabledChange((enabled) => {
47 +      enabledRef.current = enabled
48 +      if (!enabled) {
49 +        setLocked(false)
50 +      }
51 +    })
52 +
53 +    const subscription = AppState.addEventListener('change', (next: AppStateStatus) => {
54 +      if (next === 'background') {
55 +        backgroundAtRef.current = Date.now()
56 +      } else if (next === 'active') {
57 +        const backgroundAt = backgroundAtRef.current
58 +        backgroundAtRef.current = null
59 +        if (enabledRef.current && shouldLock(backgroundAt, Date.now())) {
60 +          setLocked(true)
61 +        }
62 +      }
63 +    })
64 +
65 +    return () => {
66 +      cancelled = true
67 +      unsubscribe()
68 +      subscription.remove()
69 +    }
70 +  }, [])
71 +
72 +  const unlock = async (): Promise<void> => {
73 +    if (unlockingRef.current) {
74 +      return
75 +    }
76 +    unlockingRef.current = true
77 +    setError(null)
78 +    try {
79 +      const result = await LocalAuthentication.authenticateAsync({ promptMessage: 'Unlock Ledger' })
80 +      if (result.success) {
81 +        setLocked(false)
82 +      } else if (result.error !== 'user_cancel') {
83 +        setError('Authentication failed, try again')
84 +      }
85 +    } catch {
86 +      setError('Authentication is not available right now')
87 +    } finally {
88 +      unlockingRef.current = false
89 +    }
90 +  }
91 +
92 +  return { ready, locked, error, unlock }
93 +}
94 +
95 +function LockScreen({ error, onUnlock }: { error: string | null; onUnlock: () => Promise<void> }) {
96 +  return (
97 +    <View style={styles.overlay} accessibilityViewIsModal>
98 +      <Text style={styles.title}>Ledger is locked</Text>
99 +      {error ? <Text style={styles.error}>{error}</Text> : null}
100 +      <Pressable accessibilityRole="button" style={styles.button} onPress={() => void onUnlock()}>
101 +        <Text style={styles.buttonText}>Unlock</Text>
102 +      </Pressable>
103 +    </View>
104 +  )
105 +}
106  
107  export default function App() {
108 +  const { ready, locked, error, unlock } = useAppLock()
109 +
110 +  if (!ready) {
111 +    return null
112 +  }
113 +
114    return (
115 +    <View style={styles.root}>
116 +      <View
117 +        style={styles.root}
118 +        accessibilityElementsHidden={locked}
119 +        importantForAccessibility={locked ? 'no-hide-descendants' : 'auto'}
120 +      >
121 +        <NavigationContainer>
122 +          <StatusBar style="auto" />
123 +          <RootNavigator />
124 +        </NavigationContainer>
125 +      </View>
126 +      {locked ? <LockScreen error={error} onUnlock={unlock} /> : null}
127 +    </View>
128    )
129  }
130 +
131 +const styles = StyleSheet.create({
132 +  root: { flex: 1 },
133 +  overlay: {
134 +    ...StyleSheet.absoluteFillObject,
135 +    alignItems: 'center',
136 +    justifyContent: 'center',
137 +    backgroundColor: '#ffffff',
138 +    zIndex: 10,
139 +    elevation: 10,
140 +  },
141 +  title: { fontSize: 20, fontWeight: '600', marginBottom: 16 },
142 +  error: { color: '#b00020', marginBottom: 16 },
143 +  button: { backgroundColor: '#1f6feb', borderRadius: 8, paddingHorizontal: 24, paddingVertical: 12 },
144 +  buttonText: { color: '#ffffff', fontWeight: '600' },
145 +})
__old hunk__
-import React from 'react'
 import { StatusBar } from 'expo-status-bar'
 import { NavigationContainer } from '@react-navigation/native'
 import { RootNavigator } from './src/navigation/RootNavigator'
 
 export default function App() {
   return (
-    <NavigationContainer>
-      <StatusBar style="auto" />
-      <RootNavigator />
-    </NavigationContainer>
   )
 }


## File: 'src/screens/SettingsScreen.tsx'

@@ -1,13 +1,22 @@ 
__new hunk__
1  import React, { useEffect, useState } from 'react'
2  import { Pressable, StyleSheet, Switch, Text, View } from 'react-native'
3  import AsyncStorage from '@react-native-async-storage/async-storage'
4 +import * as LocalAuthentication from 'expo-local-authentication'
5  import { signOut } from '../auth/session'
6 +import { readLockEnabled, setLockEnabled } from '../security/appLock'
7  
8  const DIGEST_KEY = 'settings.weeklyDigest'
9  
10 +async function biometricsReady(): Promise<boolean> {
11 +  return (await LocalAuthentication.hasHardwareAsync()) && (await LocalAuthentication.isEnrolledAsync())
12 +}
13 +
14  export function SettingsScreen() {
15    const [digest, setDigest] = useState(false)
16 +  const [lockEnabled, setLockEnabledState] = useState(false)
17 +  const [busy, setBusy] = useState(true)
18 +  const [lockError, setLockError] = useState<string | null>(null)
19  
20    useEffect(() => {
21      AsyncStorage.getItem(DIGEST_KEY)
22        .then((value) => setDigest(value === '1'))

@@ -14,12 +23,58 @@ export function SettingsScreen() {
__new hunk__
23        .catch(() => setDigest(false))
24    }, [])
25  
26 +  useEffect(() => {
27 +    let cancelled = false
28 +    readLockEnabled()
29 +      .then((enabled) => {
30 +        if (!cancelled) {
31 +          setLockEnabledState(enabled)
32 +        }
33 +      })
34 +      .catch(() => {
35 +        if (!cancelled) {
36 +          setLockError('Could not read the app lock setting')
37 +        }
38 +      })
39 +      .finally(() => {
40 +        if (!cancelled) {
41 +          setBusy(false)
42 +        }
43 +      })
44 +    return () => {
45 +      cancelled = true
46 +    }
47 +  }, [])
48 +
49    const toggleDigest = (next: boolean) => {
50      setDigest(next)
51      AsyncStorage.setItem(DIGEST_KEY, next ? '1' : '0').catch(() => setDigest(!next))
52    }
53  
54 +  const toggleLock = async (next: boolean) => {
55 +    setBusy(true)
56 +    setLockError(null)
57 +    try {
58 +      if (next && !(await biometricsReady())) {
59 +        setLockError('Set up Face ID or a fingerprint on this device first')
60 +        return
61 +      }
62 +      const result = await LocalAuthentication.authenticateAsync({
63 +        promptMessage: next ? 'Turn on app lock' : 'Turn off app lock',
64 +      })
65 +      if (!result.success) {
66 +        return
67 +      }
68 +      await setLockEnabled(next)
69 +      setLockEnabledState(next)
70 +    } catch {
71 +      setLockError('Could not change the app lock setting')
72 +    } finally {
73 +      setBusy(false)
74 +    }
75 +  }
76 +
77    return (
78      <View style={styles.container}>
79        <Text style={styles.heading}>Settings</Text>
80        <View style={styles.switchRow}>

@@ -26,7 +81,12 @@ export function SettingsScreen() {
__new hunk__
81          <Text style={styles.label}>Weekly summary e-mail</Text>
82          <Switch value={digest} onValueChange={toggleDigest} />
83        </View>
84 +      <View style={styles.switchRow}>
85 +        <Text style={styles.label}>Lock with Face ID or fingerprint</Text>
86 +        <Switch value={lockEnabled} disabled={busy} onValueChange={(next) => void toggleLock(next)} />
87 +      </View>
88 +      {lockError ? <Text style={styles.hint}>{lockError}</Text> : null}
89        <Pressable accessibilityRole="button" style={styles.row} onPress={() => void signOut()}>
90          <Text style={styles.danger}>Sign out</Text>
91        </Pressable>
92      </View>

@@ -36,8 +96,9 @@ 
__new hunk__
96  const styles = StyleSheet.create({
97    container: { flex: 1, padding: 16 },
98    heading: { fontSize: 22, fontWeight: '700', marginBottom: 24 },
99    switchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 14 },
100    label: { fontSize: 16, flexShrink: 1, marginRight: 12 },
101    row: { paddingVertical: 14 },
102 +  hint: { color: '#b00020', marginBottom: 8 },
103    danger: { color: '#b00020', fontSize: 16 },
104  })


## File: 'src/security/appLock.test.ts'

@@ -0,0 +1,57 @@
__new hunk__
1 +import AsyncStorage from '@react-native-async-storage/async-storage'
2 +import {
3 +  LOCK_AFTER_MS,
4 +  LOCK_ENABLED_KEY,
5 +  onLockEnabledChange,
6 +  readLockEnabled,
7 +  setLockEnabled,
8 +  shouldLock,
9 +} from './appLock'
10 +
11 +jest.mock('@react-native-async-storage/async-storage', () =>
12 +  require('@react-native-async-storage/async-storage/jest/async-storage-mock'),
13 +)
14 +
15 +beforeEach(async () => {
16 +  await AsyncStorage.clear()
17 +})
18 +
19 +describe('shouldLock', () => {
20 +  const now = 1_700_000_000_000
21 +
22 +  it('does not lock when the app never went to the background', () => {
23 +    expect(shouldLock(null, now)).toBe(false)
24 +    expect(shouldLock(undefined, now)).toBe(false)
25 +  })
26 +
27 +  it('locks only after the app stayed in the background long enough', () => {
28 +    expect(shouldLock(now - LOCK_AFTER_MS + 1, now)).toBe(false)
29 +    expect(shouldLock(now - LOCK_AFTER_MS, now)).toBe(true)
30 +    expect(shouldLock(now - 10 * LOCK_AFTER_MS, now)).toBe(true)
31 +  })
32 +
33 +  it('locks when the clock moved backwards while the app was hidden', () => {
34 +    expect(shouldLock(now + 5_000, now)).toBe(true)
35 +  })
36 +})
37 +
38 +describe('lock setting', () => {
39 +  it('is off until it is turned on', async () => {
40 +    expect(await readLockEnabled()).toBe(false)
41 +    await setLockEnabled(true)
42 +    expect(await readLockEnabled()).toBe(true)
43 +    expect(await AsyncStorage.getItem(LOCK_ENABLED_KEY)).toBe('1')
44 +    await setLockEnabled(false)
45 +    expect(await readLockEnabled()).toBe(false)
46 +  })
47 +
48 +  it('tells subscribers about changes until they unsubscribe', async () => {
49 +    const listener = jest.fn()
50 +    const unsubscribe = onLockEnabledChange(listener)
51 +    await setLockEnabled(true)
52 +    unsubscribe()
53 +    await setLockEnabled(false)
54 +    expect(listener).toHaveBeenCalledTimes(1)
55 +    expect(listener).toHaveBeenCalledWith(true)
56 +  })
57 +})


## File: 'src/security/appLock.ts'

@@ -0,0 +1,34 @@
__new hunk__
1 +import AsyncStorage from '@react-native-async-storage/async-storage'
2 +
3 +export const LOCK_AFTER_MS = 2 * 60 * 1000
4 +export const LOCK_ENABLED_KEY = 'settings.appLockEnabled'
5 +
6 +type Listener = (enabled: boolean) => void
7 +
8 +const listeners = new Set<Listener>()
9 +
10 +export function shouldLock(backgroundAt: number | null | undefined, now: number): boolean {
11 +  if (backgroundAt == null) {
12 +    return false
13 +  }
14 +  const elapsed = now - backgroundAt
15 +  return elapsed < 0 || elapsed >= LOCK_AFTER_MS
16 +}
17 +
18 +export async function readLockEnabled(): Promise<boolean> {
19 +  return (await AsyncStorage.getItem(LOCK_ENABLED_KEY)) === '1'
20 +}
21 +
22 +export async function setLockEnabled(enabled: boolean): Promise<void> {
23 +  await AsyncStorage.setItem(LOCK_ENABLED_KEY, enabled ? '1' : '0')
24 +  for (const listener of listeners) {
25 +    listener(enabled)
26 +  }
27 +}
28 +
29 +export function onLockEnabledChange(listener: Listener): () => void {
30 +  listeners.add(listener)
31 +  return () => {
32 +    listeners.delete(listener)
33 +  }
34 +}


## File: 'app.json'

@@ -6,11 +6,19 @@ 
__new hunk__
6      "orientation": "portrait",
7      "ios": {
8        "bundleIdentifier": "com.example.ledger",
9        "supportsTablet": false
10      },
11      "android": {
12        "package": "com.example.ledger"
13      },
14 +    "plugins": [
15 +      "expo-secure-store",
16 +      [
17 +        "expo-local-authentication",
18 +        {
19 +          "faceIDPermission": "Ledger uses Face ID to unlock the app when app lock is on."
20 +        }
21 +      ]
22 +    ]
23    }
24  }
__old hunk__
     "orientation": "portrait",
     "ios": {
       "bundleIdentifier": "com.example.ledger",
       "supportsTablet": false
     },
     "android": {
       "package": "com.example.ledger"
     },
-    "plugins": ["expo-secure-store"]
   }
 }


## File: 'package.json'

@@ -11,12 +11,13 @@ 
__new hunk__
11    },
12    "jest": {
13      "preset": "jest-expo"
14    },
15    "dependencies": {
16      "@react-native-async-storage/async-storage": "1.23.1",
17      "@react-navigation/native": "^7.0.14",
18      "expo": "~52.0.11",
19 +    "expo-local-authentication": "~15.0.1",
20      "expo-secure-store": "~14.0.0",
21      "expo-status-bar": "~2.0.0",
22      "react": "18.3.1",
23      "react-native": "0.76.3"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: App.tsx
lines: 79-84
header: Possible Lockout
content:
`unlock` treats every non-`user_cancel` failure as retryable and only shows an error message. If biometrics stop being usable after the lock was enabled (for example the user removes the device passcode, which also wipes enrolled Face ID/fingerprint data, or the authenticator becomes unavailable), `authenticateAsync` will keep failing and there is no fallback path, so the user is permanently stuck behind the lock screen. The same applies in `SettingsScreen.toggleLock`, which also requires a successful authentication to turn the lock off. Consider clearing the lock flag (or offering a non-biometric fallback) for non-recoverable errors such as `biometric_not_enrolled` / `device_do_not_have_passcode`; that requires importing `setLockEnabled` from `./src/security/appLock`.

--- R02 ---
file: App.tsx
lines: 80-84
header: Lockout Risk
content:
The lock screen has no recovery path when authentication can never succeed. This only happens on a device with no biometrics and no screen lock left. For example, the user enables the lock and later removes the device passcode or screen lock. A failed cold-start storage read does the same to a user who never enabled the lock, because the `catch` branch locks fail-closed. In that state `authenticateAsync` returns non-retryable errors such as `not_enrolled` or `passcode_not_set`. These fall into the generic "Authentication failed, try again" message. The only place to turn the lock off (Settings) is behind the lock, so the user stays locked out until they reinstall or clear app data. Handle these errors explicitly, for example with a clear message and a way out such as signing out or disabling the lock.

--- R03 ---
file: App.tsx
lines: 46-51
header: Lock not applied on enable
content:
The `onLockEnabledChange` callback in `useAppLock` only calls `setLocked(false)` when the setting is turned off. When the user enables app lock in Settings, `enabledRef.current` is updated to `true` but the app is not locked. The app will only lock on the next background→active transition after `LOCK_AFTER_MS` (2 min). If the user enables the lock and immediately hands the device to someone while the app is still in the foreground, the app remains accessible until it has been backgrounded for the full timeout. Consider calling `setLocked(true)` when `enabled` is `true` (or at minimum when the user navigates away from Settings) to close this window.

--- R04 ---
file: App.tsx
lines: 141
header: Invisible Lock Text
content:
The lock overlay hardcodes a `#ffffff` background, but `styles.title` has no explicit `color`. React Native's default text color follows the system appearance, so when the device is in dark mode the "Ledger is locked" heading renders white on white and is effectively invisible, leaving the user with only the Unlock button and no indication of what screen they are on.

=== END OF REMARKS ===
