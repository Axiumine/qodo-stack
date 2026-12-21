# Judge input item-500

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-500.json. Use only this file and the rubric.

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


## File: 'src/photos/pickPhoto.ts'

@@ -0,0 +1,14 @@
__new hunk__
1 +import * as ImagePicker from 'expo-image-picker'
2 +import type { PhotoAsset } from './upload'
3 +
4 +export async function pickPhoto(): Promise<PhotoAsset | null> {
5 +  const result = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.8 })
6 +  if (result.canceled) {
7 +    return null
8 +  }
9 +  const asset = result.assets[0]
10 +  if (asset === undefined) {
11 +    return null
12 +  }
13 +  return { uri: asset.uri, fileSize: asset.fileSize, mimeType: asset.mimeType }
14 +}


## File: 'src/photos/upload.test.ts'

@@ -0,0 +1,81 @@
__new hunk__
1 +import { MAX_PHOTO_BYTES, checkPhoto, uploadPhoto } from './upload'
2 +import { formatMegabytes } from '../utils/format'
3 +
4 +jest.mock('../config', () => ({ API_BASE: 'https://api.example.test' }))
5 +jest.mock('../auth/token', () => ({ getToken: async () => 'token-1' }))
6 +
7 +const fetchMock = jest.fn()
8 +global.fetch = fetchMock as unknown as typeof fetch
9 +
10 +const photo = { uri: 'file:///photo.jpg', fileSize: 1024, mimeType: 'image/jpeg' }
11 +
12 +beforeEach(() => {
13 +  fetchMock.mockReset()
14 +})
15 +
16 +describe('checkPhoto', () => {
17 +  it('accepts a JPEG or PNG up to the limit', () => {
18 +    expect(checkPhoto(photo)).toEqual({ ok: true, photo })
19 +    const png = { uri: 'file:///p.png', fileSize: MAX_PHOTO_BYTES, mimeType: 'image/png' }
20 +    expect(checkPhoto(png)).toEqual({ ok: true, photo: png })
21 +  })
22 +
23 +  it('refuses other types, unknown sizes and large files', () => {
24 +    expect(checkPhoto({ ...photo, mimeType: 'image/gif' })).toEqual({ ok: false, problem: 'unsupported-type' })
25 +    expect(checkPhoto({ uri: photo.uri, fileSize: 10 })).toEqual({ ok: false, problem: 'unsupported-type' })
26 +    expect(checkPhoto({ uri: photo.uri, mimeType: 'image/png' })).toEqual({ ok: false, problem: 'unknown-size' })
27 +    expect(checkPhoto({ ...photo, fileSize: MAX_PHOTO_BYTES + 1 })).toEqual({ ok: false, problem: 'too-large' })
28 +  })
29 +
30 +  it('does not accept inherited object keys as a type', () => {
31 +    expect(checkPhoto({ ...photo, mimeType: 'toString' })).toEqual({ ok: false, problem: 'unsupported-type' })
32 +  })
33 +})
34 +
35 +describe('formatMegabytes', () => {
36 +  it('shows one decimal', () => {
37 +    expect(formatMegabytes(8 * 1024 * 1024)).toBe('8.0 MB')
38 +    expect(formatMegabytes(1536 * 1024)).toBe('1.5 MB')
39 +  })
40 +})
41 +
42 +describe('uploadPhoto', () => {
43 +  it('posts the photo with the bearer token', async () => {
44 +    fetchMock.mockResolvedValue({ ok: true, status: 204 })
45 +    await uploadPhoto(photo, new AbortController().signal)
46 +    const [url, init] = fetchMock.mock.calls[0]
47 +    expect(url).toBe('https://api.example.test/me/photo')
48 +    expect(init.method).toBe('POST')
49 +    expect(init.headers).toEqual({ Authorization: 'Bearer token-1' })
50 +    expect(init.body).toBeInstanceOf(FormData)
51 +  })
52 +
53 +  it('throws when the server refuses the upload', async () => {
54 +    fetchMock.mockResolvedValue({ ok: false, status: 413 })
55 +    await expect(uploadPhoto(photo, new AbortController().signal)).rejects.toThrow('failed with 413')
56 +  })
57 +
58 +  it('aborts the request when the caller cancels', async () => {
59 +    fetchMock.mockImplementation(
60 +      (_url: string, init: { signal: AbortSignal }) =>
61 +        new Promise((_resolve, reject) => {
62 +          init.signal.addEventListener('abort', () => reject(new Error('aborted')))
63 +        }),
64 +    )
65 +    const caller = new AbortController()
66 +    const upload = uploadPhoto(photo, caller.signal)
67 +    await Promise.resolve()
68 +    caller.abort()
69 +    await expect(upload).rejects.toThrow('aborted')
70 +  })
71 +
72 +  it('aborts the request after the timeout', async () => {
73 +    fetchMock.mockImplementation(
74 +      (_url: string, init: { signal: AbortSignal }) =>
75 +        new Promise((_resolve, reject) => {
76 +          init.signal.addEventListener('abort', () => reject(new Error('timed out')))
77 +        }),
78 +    )
79 +    await expect(uploadPhoto(photo, new AbortController().signal, 5)).rejects.toThrow('timed out')
80 +  })
81 +})


## File: 'src/photos/upload.ts'

@@ -0,0 +1,82 @@
__new hunk__
1 +import { API_BASE } from '../config'
2 +import { getToken } from '../auth/token'
3 +
4 +export const MAX_PHOTO_BYTES = 8 * 1024 * 1024
5 +export const UPLOAD_TIMEOUT_MS = 60_000
6 +const EXTENSIONS: Record<string, string> = { 'image/jpeg': 'jpg', 'image/png': 'png' }
7 +
8 +export interface PhotoAsset {
9 +  uri: string
10 +  fileSize?: number
11 +  mimeType?: string
12 +}
13 +
14 +export interface CheckedPhoto {
15 +  uri: string
16 +  fileSize: number
17 +  mimeType: string
18 +}
19 +
20 +export type PhotoProblem = 'unsupported-type' | 'unknown-size' | 'too-large'
21 +
22 +export type PhotoCheck = { ok: true; photo: CheckedPhoto } | { ok: false; problem: PhotoProblem }
23 +
24 +export function checkPhoto(asset: PhotoAsset): PhotoCheck {
25 +  const { uri, fileSize, mimeType } = asset
26 +  if (mimeType === undefined || !Object.hasOwn(EXTENSIONS, mimeType)) {
27 +    return { ok: false, problem: 'unsupported-type' }
28 +  }
29 +  if (fileSize === undefined) {
30 +    return { ok: false, problem: 'unknown-size' }
31 +  }
32 +  if (fileSize > MAX_PHOTO_BYTES) {
33 +    return { ok: false, problem: 'too-large' }
34 +  }
35 +  return { ok: true, photo: { uri, fileSize, mimeType } }
36 +}
37 +
38 +export function describeProblem(problem: PhotoProblem): string {
39 +  switch (problem) {
40 +    case 'unsupported-type':
41 +      return 'Choose a JPEG or PNG photo.'
42 +    case 'unknown-size':
43 +      return 'This photo could not be read. Try another one.'
44 +    case 'too-large':
45 +      return 'This photo is too large. The limit is 8 MB.'
46 +  }
47 +}
48 +
49 +export function photoFormData(photo: CheckedPhoto): FormData {
50 +  const form = new FormData()
51 +  const file = { uri: photo.uri, name: `photo.${EXTENSIONS[photo.mimeType]}`, type: photo.mimeType }
52 +  form.append('photo', file as unknown as Blob)
53 +  return form
54 +}
55 +
56 +export async function uploadPhoto(
57 +  photo: CheckedPhoto,
58 +  signal: AbortSignal,
59 +  timeoutMs: number = UPLOAD_TIMEOUT_MS,
60 +): Promise<void> {
61 +  const controller = new AbortController()
62 +  const abort = () => controller.abort()
63 +  if (signal.aborted) {
64 +    abort()
65 +  }
66 +  signal.addEventListener('abort', abort)
67 +  const timer = setTimeout(abort, timeoutMs)
68 +  try {
69 +    const response = await fetch(`${API_BASE}/me/photo`, {
70 +      method: 'POST',
71 +      headers: { Authorization: `Bearer ${await getToken()}` },
72 +      body: photoFormData(photo),
73 +      signal: controller.signal,
74 +    })
75 +    if (!response.ok) {
76 +      throw new Error(`photo upload failed with ${response.status}`)
77 +    }
78 +  } finally {
79 +    clearTimeout(timer)
80 +    signal.removeEventListener('abort', abort)
81 +  }
82 +}


## File: 'src/screens/ProfilePhotoScreen.tsx'

@@ -1,39 +1,71 @@ 
__new hunk__
1 +import React, { useEffect, useRef, useState } from 'react'
2  import { Button, Image, StyleSheet, Text, View } from 'react-native'
3 +import { pickPhoto } from '../photos/pickPhoto'
4 +import { checkPhoto, describeProblem, uploadPhoto } from '../photos/upload'
5 +import { formatMegabytes } from '../utils/format'
6  
7  export function ProfilePhotoScreen({ photoUrl }: { photoUrl: string | null }) {
8    const [preview, setPreview] = useState<string | null>(photoUrl)
9    const [message, setMessage] = useState<string | null>(null)
10 +  const [uploading, setUploading] = useState(false)
11 +  const controllerRef = useRef<AbortController | null>(null)
12 +
13 +  useEffect(() => {
14 +    return () => controllerRef.current?.abort()
15 +  }, [])
16  
17    async function choose() {
18 +    const asset = await pickPhoto()
19 +    if (asset === null) {
20 +      return
21 +    }
22 +    const check = checkPhoto(asset)
23 +    if (!check.ok) {
24 +      setMessage(describeProblem(check.problem))
25        return
26      }
27 +    const controller = new AbortController()
28 +    controllerRef.current = controller
29 +    setUploading(true)
30 +    setMessage(`Uploading ${formatMegabytes(check.photo.fileSize)}…`)
31 +    try {
32 +      await uploadPhoto(check.photo, controller.signal)
33 +      setPreview(check.photo.uri)
34        setMessage('Photo updated')
35 +    } catch (error) {
36 +      if (controller.signal.aborted) {
37 +        return
38 +      }
39 +      const timedOut = error instanceof Error && error.name === 'AbortError'
40 +      setMessage(timedOut ? 'The upload took too long. Try again.' : 'Upload failed')
41 +    } finally {
42 +      if (controllerRef.current === controller) {
43 +        controllerRef.current = null
44 +        setUploading(false)
45 +      }
46 +    }
47 +  }
48 +
49 +  function cancel() {
50 +    const controller = controllerRef.current
51 +    if (controller === null) {
52 +      return
53      }
54 +    controllerRef.current = null
55 +    controller.abort()
56 +    setUploading(false)
57 +    setMessage('Upload cancelled')
58    }
59  
60    return (
61      <View style={styles.container}>
62        {preview ? <Image source={{ uri: preview }} style={styles.photo} /> : <View style={styles.placeholder} />}
63 +      {uploading ? (
64 +        <Button title="Cancel upload" onPress={cancel} />
65 +      ) : (
66 +        <Button title="Choose photo" onPress={choose} />
67 +      )}
68        {message ? <Text style={styles.message}>{message}</Text> : null}
69      </View>
70    )
71  }
__old hunk__
-import React, { useState } from 'react'
 import { Button, Image, StyleSheet, Text, View } from 'react-native'
-import * as ImagePicker from 'expo-image-picker'
-import { API_BASE } from '../config'
-import { getToken } from '../auth/token'
 
 export function ProfilePhotoScreen({ photoUrl }: { photoUrl: string | null }) {
   const [preview, setPreview] = useState<string | null>(photoUrl)
   const [message, setMessage] = useState<string | null>(null)
 
   async function choose() {
-    const result = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.8 })
-    if (result.canceled) {
       return
     }
-    const asset = result.assets[0]!
-    const form = new FormData()
-    form.append('photo', { uri: asset.uri, name: 'photo.jpg', type: 'image/jpeg' } as any)
-    const response = await fetch(`${API_BASE}/me/photo`, {
-      method: 'POST',
-      headers: { Authorization: `Bearer ${await getToken()}` },
-      body: form,
-    })
-    if (response.ok) {
-      setPreview(asset.uri)
       setMessage('Photo updated')
-    } else {
-      setMessage('Upload failed')
     }
   }
 
   return (
     <View style={styles.container}>
       {preview ? <Image source={{ uri: preview }} style={styles.photo} /> : <View style={styles.placeholder} />}
-      <Button title="Choose photo" onPress={choose} />
       {message ? <Text style={styles.message}>{message}</Text> : null}
     </View>
   )
 }


## File: 'src/utils/format.ts'

@@ -5,8 +5,12 @@ 
__new hunk__
5  export function initials(name: string): string {
6    return name
7      .split(/\s+/)
8      .filter((part) => part !== '')
9      .slice(0, 2)
10      .map((part) => part[0]!.toUpperCase())
11      .join('')
12  }
13 +
14 +export function formatMegabytes(bytes: number): string {
15 +  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
16 +}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/screens/ProfilePhotoScreen.tsx
lines: 17-21
header: Unhandled Rejection
content:
`choose` is used directly as the `onPress` handler and its only unguarded await is `pickPhoto()`. If the picker throws (library error, permission/entitlement failure on some platforms), the returned promise rejects with nobody handling it, producing an unhandled rejection warning/red screen in development and leaving the user with no feedback. Wrap the pick in a try/catch and surface a message.

--- R02 ---
file: src/photos/upload.ts
lines: 26-28
header: Missing MIME Type
content:
Any asset without a `mimeType` is rejected as `unsupported-type`, and the screen then shows "Choose a JPEG or PNG photo." `expo-image-picker` does not always populate `mimeType` (it is optional on `PhotoAsset` and on the picked asset), so on those devices every pick is blocked even though the previous implementation uploaded the file unconditionally as `image/jpeg`. Consider falling back to the file extension in `uri` (or a default) instead of hard-rejecting.

--- R03 ---
file: src/photos/upload.ts
lines: 52
header: Possible Bug
content:
The photoFormData function appends a plain object as a Blob via an incorrect type assertion, which will likely cause the upload to fail.

--- R04 ---
file: src/photos/upload.ts
lines: 29-34
header: Size Validation Gap
content:
`checkPhoto` only rejects `fileSize === undefined` and `fileSize > MAX_PHOTO_BYTES`. A non-finite or non-positive size (e.g. `NaN` from a malformed asset, or a negative value) passes both checks and is treated as a valid photo, so it is uploaded and rendered in the progress message as "NaN MB". Validate that the size is a finite positive number before the limit check.

--- R05 ---
file: src/photos/upload.test.ts
lines: 59-64
header: Flaky Test
content:
The mocked `fetch` only rejects when the abort event fires, but `AbortSignal` does not replay an already-dispatched abort. The test aborts after a single `await Promise.resolve()`, which relies on `getToken()` resolving in exactly one microtask tick; if that is not the case, `fetch` is called with an already-aborted signal, the listener never fires, the promise never settles, and the test hangs until the Jest timeout. Check `signal.aborted` before registering the listener (the timeout test has the same shape).

=== END OF REMARKS ===
