# Judge input item-299

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-299.json. Use only this file and the rubric.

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

@@ -1,12 +1,23 @@ 
__new hunk__
1  import React from 'react'
2 +import * as Notifications from 'expo-notifications'
3  import { NavigationContainer } from '@react-navigation/native'
4  import { RootNavigator } from './src/navigation/RootNavigator'
5  import { SessionProvider, useSession } from './src/auth/SessionProvider'
6  import { SignInScreen } from './src/screens/SignInScreen'
7 +import { usePushRegistration } from './src/notifications/pushToken'
8 +
9 +Notifications.setNotificationHandler({
10 +  handleNotification: async () => ({
11 +    shouldShowAlert: true,
12 +    shouldPlaySound: false,
13 +    shouldSetBadge: false,
14 +  }),
15 +})
16  
17  function Root() {
18    const { user } = useSession()
19 +  usePushRegistration(user === null ? null : user.id)
20    if (user === null) {
21      return <SignInScreen />
22    }
23    return (


## File: 'src/api/devices.ts'

@@ -1,6 +1,8 @@ 
__new hunk__
1  import { apiFetch } from './client'
2  
3 +export type DevicePlatform = 'ios' | 'android'
4 +
5  export interface Device {
6    token: string
7    platform: string
8    lastSeenAt: string


## File: 'src/notifications/pushToken.test.ts'

@@ -0,0 +1,61 @@
__new hunk__
1 +import { devicePlatform, ensurePermission, projectIdFrom } from './pushToken'
2 +import type { PermissionSnapshot } from './pushToken'
3 +
4 +jest.mock('expo-constants', () => ({ __esModule: true, default: { expoConfig: null } }))
5 +jest.mock('expo-device', () => ({ isDevice: true }))
6 +jest.mock('expo-notifications', () => ({
7 +  getPermissionsAsync: jest.fn(),
8 +  requestPermissionsAsync: jest.fn(),
9 +  getExpoPushTokenAsync: jest.fn(),
10 +}))
11 +jest.mock('../api/devices', () => ({ registerDevice: jest.fn() }))
12 +
13 +const snapshot = (status: string, canAskAgain = true): PermissionSnapshot => ({ status, canAskAgain })
14 +
15 +describe('devicePlatform', () => {
16 +  it('accepts the two mobile platforms only', () => {
17 +    expect(devicePlatform('ios')).toBe('ios')
18 +    expect(devicePlatform('android')).toBe('android')
19 +    expect(devicePlatform('web')).toBeNull()
20 +  })
21 +})
22 +
23 +describe('projectIdFrom', () => {
24 +  it('reads extra.eas.projectId', () => {
25 +    expect(projectIdFrom({ eas: { projectId: 'abc' } })).toBe('abc')
26 +  })
27 +
28 +  it('returns null when the id is missing, empty or not a string', () => {
29 +    expect(projectIdFrom(undefined)).toBeNull()
30 +    expect(projectIdFrom({})).toBeNull()
31 +    expect(projectIdFrom({ eas: null })).toBeNull()
32 +    expect(projectIdFrom({ eas: { projectId: '' } })).toBeNull()
33 +    expect(projectIdFrom({ eas: { projectId: 42 } })).toBeNull()
34 +  })
35 +})
36 +
37 +describe('ensurePermission', () => {
38 +  it('does not ask again when permission is already granted', async () => {
39 +    const ask = jest.fn(async () => snapshot('granted'))
40 +    await expect(ensurePermission(async () => snapshot('granted'), ask)).resolves.toBe(true)
41 +    expect(ask).not.toHaveBeenCalled()
42 +  })
43 +
44 +  it('asks when the user can still be asked', async () => {
45 +    const ask = jest.fn(async () => snapshot('granted'))
46 +    await expect(ensurePermission(async () => snapshot('undetermined'), ask)).resolves.toBe(true)
47 +    expect(ask).toHaveBeenCalledTimes(1)
48 +  })
49 +
50 +  it('gives up without asking when the system will not show the prompt again', async () => {
51 +    const ask = jest.fn(async () => snapshot('granted'))
52 +    await expect(ensurePermission(async () => snapshot('denied', false), ask)).resolves.toBe(false)
53 +    expect(ask).not.toHaveBeenCalled()
54 +  })
55 +
56 +  it('returns false when the user declines', async () => {
57 +    await expect(
58 +      ensurePermission(async () => snapshot('undetermined'), async () => snapshot('denied', false)),
59 +    ).resolves.toBe(false)
60 +  })
61 +})


## File: 'src/notifications/pushToken.ts'

@@ -0,0 +1,91 @@
__new hunk__
1 +import { useEffect } from 'react'
2 +import Constants from 'expo-constants'
3 +import * as Device from 'expo-device'
4 +import * as Notifications from 'expo-notifications'
5 +import { Platform } from 'react-native'
6 +import { registerDevice } from '../api/devices'
7 +import type { DevicePlatform } from '../api/devices'
8 +
9 +export interface PermissionSnapshot {
10 +  status: string
11 +  canAskAgain: boolean
12 +}
13 +
14 +export function devicePlatform(os: string): DevicePlatform | null {
15 +  return os === 'ios' || os === 'android' ? os : null
16 +}
17 +
18 +export function projectIdFrom(extra: unknown): string | null {
19 +  if (typeof extra !== 'object' || extra === null) {
20 +    return null
21 +  }
22 +  const eas = (extra as { eas?: unknown }).eas
23 +  if (typeof eas !== 'object' || eas === null) {
24 +    return null
25 +  }
26 +  const projectId = (eas as { projectId?: unknown }).projectId
27 +  return typeof projectId === 'string' && projectId !== '' ? projectId : null
28 +}
29 +
30 +export async function ensurePermission(
31 +  read: () => Promise<PermissionSnapshot> = Notifications.getPermissionsAsync,
32 +  ask: () => Promise<PermissionSnapshot> = Notifications.requestPermissionsAsync,
33 +): Promise<boolean> {
34 +  const current = await read()
35 +  if (current.status === 'granted') {
36 +    return true
37 +  }
38 +  if (!current.canAskAgain) {
39 +    return false
40 +  }
41 +  return (await ask()).status === 'granted'
42 +}
43 +
44 +export async function currentPushToken(): Promise<string | null> {
45 +  const projectId = projectIdFrom(Constants.expoConfig?.extra)
46 +  if (!Device.isDevice || projectId == null) {
47 +    return null
48 +  }
49 +  if (Platform.OS === 'android') {
50 +    await Notifications.setNotificationChannelAsync('default', {
51 +      name: 'Default',
52 +      importance: Notifications.AndroidImportance.DEFAULT,
53 +    })
54 +  }
55 +  if (!(await ensurePermission())) {
56 +    return null
57 +  }
58 +  const token = await Notifications.getExpoPushTokenAsync({ projectId })
59 +  return token.data
60 +}
61 +
62 +export async function registerPushToken(token: string): Promise<boolean> {
63 +  const platform = devicePlatform(Platform.OS)
64 +  if (platform === null) {
65 +    return false
66 +  }
67 +  await registerDevice(token, platform)
68 +  return true
69 +}
70 +
71 +export function usePushRegistration(userId: string | null): void {
72 +  useEffect(() => {
73 +    if (userId === null) {
74 +      return
75 +    }
76 +    let cancelled = false
77 +    const registration = (async () => {
78 +      const token = await currentPushToken()
79 +      if (token === null || cancelled) {
80 +        return
81 +      }
82 +      await registerPushToken(token)
83 +    })()
84 +    void registration.catch((error: unknown) => {
85 +      console.warn('push token registration failed', error)
86 +    })
87 +    return () => {
88 +      cancelled = true
89 +    }
90 +  }, [userId])
91 +}


## File: 'app.json'

@@ -1,9 +1,9 @@ 
__new hunk__
1  {
2    "expo": {
3      "name": "Acme Field",
4      "slug": "acme-field",
5 +    "version": "2.4.0",
6      "orientation": "portrait",
7      "ios": {
8        "bundleIdentifier": "com.acme.field"
9      },
__old hunk__
 {
   "expo": {
     "name": "Acme Field",
     "slug": "acme-field",
-    "version": "2.3.0",
     "orientation": "portrait",
     "ios": {
       "bundleIdentifier": "com.acme.field"
     },

@@ -10,9 +10,15 @@ 
__new hunk__
10      "android": {
11        "package": "com.acme.field",
12        "googleServicesFile": "./google-services.json"
13      },
14 +    "plugins": [
15 +      ["expo-notifications", { "color": "#1f6feb" }]
16 +    ],
17      "extra": {
18 +      "apiBase": "https://api.acme.example",
19 +      "eas": {
20 +        "projectId": "7c0d9a52-3f1e-4b8a-9d2c-5e6f7a8b9c01"
21 +      }
22      }
23    }
24  }
__old hunk__
     "android": {
       "package": "com.acme.field",
       "googleServicesFile": "./google-services.json"
     },
     "extra": {
-      "apiBase": "https://api.acme.example"
     }
   }
 }


## File: 'package.json'

@@ -1,7 +1,7 @@ 
__new hunk__
1  {
2    "name": "acme-field",
3 +  "version": "2.4.0",
4    "private": true,
5    "main": "expo/AppEntry.js",
6    "scripts": {
7      "start": "expo start",
__old hunk__
 {
   "name": "acme-field",
-  "version": "2.3.0",
   "private": true,
   "main": "expo/AppEntry.js",
   "scripts": {
     "start": "expo start",

@@ -9,12 +9,14 @@ 
__new hunk__
9    },
10    "jest": {
11      "preset": "jest-expo"
12    },
13    "dependencies": {
14      "@react-navigation/native": "^7.0.14",
15      "expo": "~52.0.11",
16      "expo-constants": "~17.0.3",
17 +    "expo-device": "~7.0.1",
18 +    "expo-notifications": "~0.29.9",
19      "react": "18.3.1",
20      "react-native": "0.76.3"
21    },
22    "devDependencies": {
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/notifications/pushToken.ts
lines: 77-86
header: No Retry On Failure
content:
Registration runs exactly once per `userId` change. If `registerDevice` fails transiently (network blip right after sign-in, 5xx from the API) the error is only logged and the device is never registered again until the user id changes or the app is restarted, so the user silently stops receiving notifications for that whole session. Consider retrying with backoff, or re-attempting when the app returns to the foreground.

--- R02 ---
file: src/notifications/pushToken.ts
lines: 72-75
header: Stale Token On Sign-Out
content:
`usePushRegistration` only registers a device token; when `userId` becomes `null` (sign-out) the effect returns early and the token previously sent to `registerDevice` stays bound to that account on the server. On a shared or reassigned device, the next user will keep receiving push notifications addressed to the previous user, and the device row keeps a token that no longer belongs to an active session. If the backend has no unregister/delete endpoint yet, at least document the gap or add a cleanup call so the token is released on sign-out.

=== END OF REMARKS ===
