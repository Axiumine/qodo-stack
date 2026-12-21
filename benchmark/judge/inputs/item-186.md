# Judge input item-186

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-186.json. Use only this file and the rubric.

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


## File: 'src/app.ts'

@@ -2,8 +2,9 @@ 
__new hunk__
2  import { requireTenant } from './auth/tenant'
3  import { errorHandler } from './http/errorHandler'
4  import { HttpError } from './http/errors'
5  import { invoiceRoutes } from './invoices/routes'
6 +import { createUploadTicket } from './uploads/presign'
7  
8  export const app = express()
9  
10  app.use(express.json({ limit: '1mb' }))

@@ -11,10 +12,30 @@ 
__new hunk__
12  app.get('/tenant', requireTenant, (req, res) => {
13    res.json({ id: req.tenant.id })
14  })
15  
16  app.use(invoiceRoutes)
17  
18 +const uploads = express.Router()
19 +uploads.use(requireTenant)
20 +
21 +uploads.post('/tickets', async (req, res, next) => {
22 +  try {
23 +    const { filename, size } = (req.body ?? {}) as { filename?: unknown; size?: unknown }
24 +    if (typeof filename !== 'string' || filename.trim() === '') {
25 +      throw new HttpError(400, 'filename is required')
26 +    }
27 +    if (typeof size !== 'number') {
28 +      throw new HttpError(400, 'size must be a number of bytes')
29 +    }
30 +    res.status(201).json(await createUploadTicket(req.tenant.id, filename, size))
31 +  } catch (error) {
32 +    next(error)
33 +  }
34 +})
35 +
36 +app.use('/uploads', uploads)
37 +
38  app.use((_req, _res, next) => {
39    next(new HttpError(404, 'not found'))
40  })
41  app.use(errorHandler)


## File: 'src/config.ts'

@@ -9,4 +9,16 @@ 
__new hunk__
9  export const config = {
10    databaseUrl: required('DATABASE_URL'),
11    sessionSecret: required('SESSION_SECRET'),
12  }
13 +
14 +export interface UploadsConfig {
15 +  awsRegion: string
16 +  uploadsBucket: string
17 +}
18 +
19 +let uploads: UploadsConfig | undefined
20 +
21 +export function uploadsConfig(): UploadsConfig {
22 +  uploads ??= { awsRegion: required('AWS_REGION'), uploadsBucket: required('UPLOADS_BUCKET') }
23 +  return uploads
24 +}


## File: 'src/uploads/presign.test.ts'

@@ -0,0 +1,74 @@
__new hunk__
1 +import { afterEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../config', () => ({ uploadsConfig: () => ({ awsRegion: 'eu-west-1', uploadsBucket: 'uploads-test' }) }))
4 +vi.mock('@aws-sdk/client-s3', () => ({ S3Client: class {} }))
5 +vi.mock('@aws-sdk/s3-presigned-post', () => ({
6 +  createPresignedPost: vi.fn(async () => ({ url: 'https://uploads-test.s3.example', fields: { policy: 'p' } })),
7 +}))
8 +
9 +import { createPresignedPost } from '@aws-sdk/s3-presigned-post'
10 +import { contentTypeFor, createUploadTicket, objectKey, sanitizeFilename } from './presign'
11 +
12 +afterEach(() => {
13 +  vi.useRealTimers()
14 +})
15 +
16 +describe('sanitizeFilename', () => {
17 +  it('keeps only the last path component', () => {
18 +    expect(sanitizeFilename('../../etc/passwd')).toBe('passwd')
19 +    expect(sanitizeFilename('C:\\Users\\ann\\report.pdf')).toBe('report.pdf')
20 +  })
21 +
22 +  it('replaces characters outside the plain set and drops leading dots', () => {
23 +    expect(sanitizeFilename('my report (final).pdf')).toBe('my_report_final_.pdf')
24 +    expect(sanitizeFilename('..hidden.txt')).toBe('hidden.txt')
25 +    expect(sanitizeFilename('$(rm -rf).csv')).toBe('rm_-rf_.csv')
26 +  })
27 +
28 +  it('falls back to a fixed name and keeps the extension of long names', () => {
29 +    expect(sanitizeFilename('../')).toBe('file')
30 +    expect(sanitizeFilename('...')).toBe('file')
31 +    const long = sanitizeFilename(`${'a'.repeat(300)}.pdf`)
32 +    expect(long).toHaveLength(120)
33 +    expect(long.endsWith('.pdf')).toBe(true)
34 +  })
35 +})
36 +
37 +describe('contentTypeFor and objectKey', () => {
38 +  it('maps known extensions only', () => {
39 +    expect(contentTypeFor('scan.PDF')).toBe('application/pdf')
40 +    expect(contentTypeFor('tool.exe')).toBeUndefined()
41 +    expect(contentTypeFor('README')).toBeUndefined()
42 +    expect(contentTypeFor('x.constructor')).toBeUndefined()
43 +  })
44 +
45 +  it('puts every upload under the tenant and a fresh random folder', () => {
46 +    const first = objectKey('t-42', '../secret.pdf')
47 +    expect(first).toMatch(/^uploads\/t-42\/[0-9a-f-]{36}\/secret\.pdf$/)
48 +    expect(objectKey('t-42', '../secret.pdf')).not.toBe(first)
49 +  })
50 +})
51 +
52 +describe('createUploadTicket', () => {
53 +  it('refuses sizes outside the limit and unknown file types', async () => {
54 +    await expect(createUploadTicket('t1', 'a.pdf', 0)).rejects.toThrow(/size must be between/)
55 +    await expect(createUploadTicket('t1', 'a.pdf', 26 * 1024 * 1024)).rejects.toThrow(/size must be between/)
56 +    await expect(createUploadTicket('t1', 'a.exe', 10)).rejects.toThrow(/cannot be uploaded/)
57 +  })
58 +
59 +  it('signs a ten-minute form limited to the declared size and the content type', async () => {
60 +    vi.useFakeTimers()
61 +    vi.setSystemTime(new Date('2026-05-01T10:00:00Z'))
62 +    const ticket = await createUploadTicket('t1', 'Q1 report.pdf', 1000)
63 +
64 +    const [, options] = vi.mocked(createPresignedPost).mock.calls[0]
65 +    expect(options.Bucket).toBe('uploads-test')
66 +    expect(options.Key).toMatch(/^uploads\/t1\/[0-9a-f-]{36}\/Q1_report\.pdf$/)
67 +    expect(options.Conditions).toEqual([
68 +      ['content-length-range', 1, 1000],
69 +      ['eq', '$Content-Type', 'application/pdf'],
70 +    ])
71 +    expect(options.Expires).toBe(600)
72 +    expect(ticket).toMatchObject({ key: options.Key, expiresAt: '2026-05-01T10:10:00.000Z' })
73 +  })
74 +})


## File: 'src/uploads/presign.ts'

@@ -0,0 +1,77 @@
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2 +import { S3Client } from '@aws-sdk/client-s3'
3 +import { createPresignedPost } from '@aws-sdk/s3-presigned-post'
4 +import { uploadsConfig } from '../config'
5 +import { HttpError } from '../http/errors'
6 +
7 +export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024
8 +export const UPLOAD_TTL_SECONDS = 10 * 60
9 +const MAX_NAME_LENGTH = 120
10 +
11 +export const CONTENT_TYPES: Readonly<Record<string, string>> = Object.freeze({
12 +  pdf: 'application/pdf',
13 +  png: 'image/png',
14 +  jpg: 'image/jpeg',
15 +  jpeg: 'image/jpeg',
16 +  csv: 'text/csv',
17 +  txt: 'text/plain',
18 +})
19 +
20 +let s3: S3Client | undefined
21 +
22 +export interface UploadTicket {
23 +  url: string
24 +  fields: Record<string, string>
25 +  key: string
26 +  expiresAt: string
27 +}
28 +
29 +export function sanitizeFilename(filename: string): string {
30 +  const base = filename.split(/[\\/]/).pop() ?? ''
31 +  const cleaned = base
32 +    .normalize('NFKC')
33 +    .replace(/[^A-Za-z0-9._-]+/g, '_')
34 +    .slice(-MAX_NAME_LENGTH)
35 +    .replace(/^[._]+/, '')
36 +  return cleaned === '' ? 'file' : cleaned
37 +}
38 +
39 +export function contentTypeFor(filename: string): string | undefined {
40 +  const dot = filename.lastIndexOf('.')
41 +  if (dot <= 0) {
42 +    return undefined
43 +  }
44 +  const extension = filename.slice(dot + 1).toLowerCase()
45 +  return Object.hasOwn(CONTENT_TYPES, extension) ? CONTENT_TYPES[extension] : undefined
46 +}
47 +
48 +export function objectKey(tenantId: string, filename: string): string {
49 +  return `uploads/${tenantId}/${randomUUID()}/${sanitizeFilename(filename)}`
50 +}
51 +
52 +export async function createUploadTicket(tenantId: string, filename: string, size: number): Promise<UploadTicket> {
53 +  if (!Number.isInteger(size) || size < 1 || size > MAX_UPLOAD_BYTES) {
54 +    throw new HttpError(400, `size must be between 1 and ${MAX_UPLOAD_BYTES} bytes`)
55 +  }
56 +  const name = sanitizeFilename(filename)
57 +  const contentType = contentTypeFor(name)
58 +  if (contentType === undefined) {
59 +    throw new HttpError(415, 'this type of file cannot be uploaded')
60 +  }
61 +
62 +  const { awsRegion, uploadsBucket } = uploadsConfig()
63 +  s3 ??= new S3Client({ region: awsRegion })
64 +  const key = objectKey(tenantId, name)
65 +  const expiresAt = new Date(Date.now() + UPLOAD_TTL_SECONDS * 1000)
66 +  const { url, fields } = await createPresignedPost(s3, {
67 +    Bucket: uploadsBucket,
68 +    Key: key,
69 +    Conditions: [
70 +      ['content-length-range', 1, size],
71 +      ['eq', '$Content-Type', contentType],
72 +    ],
73 +    Fields: { 'Content-Type': contentType },
74 +    Expires: UPLOAD_TTL_SECONDS,
75 +  })
76 +  return { url, fields, key, expiresAt: expiresAt.toISOString() }
77 +}


## File: 'docs/configuration.md'

@@ -1,9 +1,19 @@
__new hunk__
1  # Configuration
2  
3 +The API reads its settings from environment variables (`src/config.ts`). Variables marked "yes" are read at
4 +start-up, and the API refuses to start when one is missing or empty. Variables marked "uploads" are read when the
5 +first upload ticket is requested; while one is missing, every `POST /uploads/tickets` fails with a server error and
6 +the rest of the API keeps working.
7  
8  | Variable | Required | Meaning |
9  |---|---|---|
10  | `DATABASE_URL` | yes | PostgreSQL connection string |
11  | `SESSION_SECRET` | yes | key that signs session cookies |
12 +| `AWS_REGION` | uploads | region of the uploads bucket, e.g. `eu-west-1` |
13 +| `UPLOADS_BUCKET` | uploads | S3 bucket that clients upload files to with presigned POST forms |
14 +
15 +AWS credentials are not configured here: the SDK takes them from its default chain (the instance role in
16 +production, `AWS_PROFILE` locally). The role needs `s3:PutObject` on `uploads/*` in the uploads bucket.
17 +
18 +Uploaded files are limited to 25 MB, to the types PDF, PNG, JPEG, CSV and plain text, and the presigned form is
19 +valid for 10 minutes.
__old hunk__
 # Configuration
 
-The API reads its settings from environment variables at start-up (`src/config.ts`) and refuses to start when a
-required one is missing or empty.
 
 | Variable | Required | Meaning |
 |---|---|---|
 | `DATABASE_URL` | yes | PostgreSQL connection string |
 | `SESSION_SECRET` | yes | key that signs session cookies |


## File: 'package.json'

@@ -3,12 +3,14 @@ 
__new hunk__
3    "private": true,
4    "type": "module",
5    "scripts": {
6      "build": "tsc -p .",
7      "start": "node dist/server.js",
8      "test": "vitest run"
9    },
10    "dependencies": {
11 +    "@aws-sdk/client-s3": "^3.1185.0",
12 +    "@aws-sdk/s3-presigned-post": "^3.1185.0",
13      "express": "^5.1.0",
14      "pg": "^8.16.3"
15    },
16    "devDependencies": {
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/app.ts
lines: 21-34
header: Unbounded Ticket Issuance
content:
`POST /uploads/tickets` is the only gate on storage consumption, and it is only guarded by `requireTenant`. There is no rate limit, no per-tenant quota, and no server-side record of issued tickets, so any authenticated session can mint an unlimited number of tickets, each authorizing up to `MAX_UPLOAD_BYTES` (25 MB) via the `content-length-range` condition. A single compromised or misbehaving client can therefore fill the uploads bucket (and incur storage/request costs) without bound. Consider adding a per-tenant rate limit or quota check before calling `createUploadTicket`.

--- R02 ---
file: src/uploads/presign.ts
lines: 57
header: Valid Uploads Rejected
content:
The content type is looked up on the sanitized name, but `sanitizeFilename` strips leading `.` and `_` after replacing non-ASCII characters with `_`. A file whose stem has no ASCII letters or digits, such as `日本語.pdf`, `отчёт.pdf` or `写真.jpg`, becomes `_.pdf` and then just `pdf`. `contentTypeFor('pdf')` finds no dot and returns `undefined`, so the request fails with a 415 "this type of file cannot be uploaded". This affects supported file types with non-Latin names, and the error message is misleading. Look up the type on the original filename instead. The stored object name then comes out as `pdf` without an extension, which is harmless because `Content-Type` is enforced in the policy. If the extension should stay in the key, `sanitizeFilename` needs to preserve it as well.

=== END OF REMARKS ===
