# Judge input item-458

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-458.json. Use only this file and the rubric.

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


## File: 'src/exports/notify.ts'

@@ -1,7 +1,28 @@ 
__new hunk__
1  import { sendMail } from '../mail'
2  import { logger } from '../logger'
3  
4 +export interface Recipient {
5 +  address: string
6 +  locale: string
7 +}
8 +
9 +async function notifyOne(recipient: Recipient, name: string, link: string): Promise<void> {
10 +  try {
11 +    await sendMail(recipient.address, 'export-ready', { name, link, locale: recipient.locale })
12 +  } catch (error) {
13 +    logger.warn({ err: String(error) }, 'export mail failed')
14 +  }
15 +}
16 +
17 +export async function notifyRecipients(ownerAddresses: Recipient[], name: string, link: string): Promise<void> {
18 +  const pending: Promise<void>[] = []
19 +  ownerAddresses.forEach((recipient) => {
20 +    pending.push(notifyOne(recipient, name, link))
21 +  })
22 +  await Promise.all(pending)
23 +}
24 +
25  export async function notifyOwner(owner: { email: string; locale: string }, name: string, link: string): Promise<void> {
26    await sendMail(owner.email, 'export-ready', { name, link, locale: owner.locale })
27    logger.info({ name }, 'export ready mail sent')
28  }


## File: 'src/exports/paths.ts'

@@ -0,0 +1,19 @@
__new hunk__
1 +import fs from 'node:fs'
2 +import path from 'node:path'
3 +import { EXPORT_DIR } from './config'
4 +
5 +export const EXPORT_ROOT = path.resolve(EXPORT_DIR)
6 +
7 +export class InvalidExportName extends Error {}
8 +
9 +export function resolveExportPath(name: string): string {
10 +  const candidate = path.resolve(EXPORT_ROOT, name)
11 +  if (!candidate.startsWith(EXPORT_ROOT + path.sep)) {
12 +    throw new InvalidExportName(`export name leaves the export folder: ${name}`)
13 +  }
14 +  const real = fs.realpathSync(candidate)
15 +  if (!real.startsWith(fs.realpathSync(EXPORT_ROOT) + path.sep)) {
16 +    throw new InvalidExportName(`export name resolves outside the export folder: ${name}`)
17 +  }
18 +  return real
19 +}


## File: 'src/exports/routes.ts'

@@ -1,9 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireUser } from '../auth'
3  import { findExportOwner } from './repository'
4 +import { InvalidExportName, resolveExportPath } from './paths'
5  
6  export const exportsRouter = Router()
7  
8  exportsRouter.get('/exports/:name', requireUser, async (req, res, next) => {
__old hunk__
-import path from 'node:path'
 import { Router } from 'express'
 import { requireUser } from '../auth'
-import { EXPORT_DIR } from './config'
 import { findExportOwner } from './repository'
 
 export const exportsRouter = Router()
 
 exportsRouter.get('/exports/:name', requireUser, async (req, res, next) => {

@@ -10,11 +9,17 @@ exportsRouter.get('/exports/:name', requireUser, async (req, res, next) => {
__new hunk__
9    try {
10      const owner = await findExportOwner(req.params.name)
11      if (owner !== req.user?.id) {
12        res.status(404).end()
13        return
14      }
15 +    res.download(resolveExportPath(req.params.name))
16    } catch (error) {
17 +    if (error instanceof InvalidExportName) {
18 +      res.status(400).json({ error: 'invalid export name' })
19 +    } else if ((error as NodeJS.ErrnoException).code === 'ENOENT') {
20 +      res.status(404).end()
21 +    } else {
22 +      next(error)
23 +    }
24    }
25  })
__old hunk__
   try {
     const owner = await findExportOwner(req.params.name)
     if (owner !== req.user?.id) {
       res.status(404).end()
       return
     }
-    res.download(path.join(EXPORT_DIR, req.params.name))
   } catch (error) {
-    next(error)
   }
 })


## File: 'src/exports/worker.ts'

@@ -1,9 +1,15 @@ 
__new hunk__
1  import fs from 'node:fs'
2 +import os from 'node:os'
3  import path from 'node:path'
4 +import { Readable } from 'node:stream'
5 +import { pipeline } from 'node:stream/promises'
6 +import { EXPORT_ROOT } from './paths'
7  import { fetchRows } from './source'
8  import { toCsvLine } from './csv'
9 +import { logger } from '../logger'
10 +
11 +const JOB_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
12  
13  export interface ExportJob {
14    id: string
15    ownerId: string
__old hunk__
 import fs from 'node:fs'
 import path from 'node:path'
-import { EXPORT_DIR } from './config'
 import { fetchRows } from './source'
 import { toCsvLine } from './csv'
 
 export interface ExportJob {
   id: string
   ownerId: string

@@ -10,14 +16,55 @@ export interface ExportJob {
__new hunk__
16    report: string
17    columns: string[]
18  }
19  
20 +export interface BatchSummary {
21 +  done: string[]
22 +  failed: { id: string; reason: string }[]
23 +}
24 +
25 +async function* csvLines(job: ExportJob): AsyncGenerator<string> {
26 +  yield toCsvLine(job.columns)
27    for await (const row of fetchRows(job.report, job.columns)) {
28 +    yield toCsvLine(row)
29    }
30 +}
31 +
32 +export async function runExport(job: ExportJob): Promise<string> {
33 +  if (!JOB_ID.test(job.id)) {
34 +    throw new Error(`export job id is not a uuid: ${job.id}`)
35 +  }
36 +  const workDir = fs.mkdtempSync(path.join(os.tmpdir(), 'export-'))
37 +  try {
38 +    const tmpFile = path.join(workDir, `${job.id}.csv`)
39 +    await pipeline(Readable.from(csvLines(job)), fs.createWriteStream(tmpFile, { mode: 0o600 }))
40 +    const name = `${job.id}.csv`
41 +    const finalPath = path.join(EXPORT_ROOT, name)
42 +    fs.mkdirSync(EXPORT_ROOT, { recursive: true })
43 +    const partPath = `${finalPath}.part`
44 +    try {
45 +      fs.copyFileSync(tmpFile, partPath)
46 +      fs.renameSync(partPath, finalPath)
47 +    } catch (error) {
48 +      fs.rmSync(partPath, { force: true })
49 +      throw error
50 +    }
51 +    logger.info({ job: job.id, report: job.report }, 'export written')
52 +    return name
53 +  } finally {
54 +    fs.rmSync(workDir, { recursive: true, force: true })
55 +  }
56 +}
57 +
58 +export async function runBatch(jobs: ExportJob[]): Promise<BatchSummary> {
59 +  const settled = await Promise.allSettled(jobs.map((job) => runExport(job)))
60 +  const summary: BatchSummary = { done: [], failed: [] }
61 +  settled.forEach((result, index) => {
62 +    if (result.status === 'fulfilled') {
63 +      summary.done.push(result.value)
64 +      return
65 +    }
66 +    summary.failed.push({ id: jobs[index].id, reason: String(result.reason) })
67 +    logger.error({ job: jobs[index].id, err: String(result.reason) }, 'export failed')
68 +  })
69 +  return summary
70  }
__old hunk__
   report: string
   columns: string[]
 }
 
-export async function runExport(job: ExportJob): Promise<string> {
-  const lines = [toCsvLine(job.columns)]
   for await (const row of fetchRows(job.report, job.columns)) {
-    lines.push(toCsvLine(row))
   }
-  const name = `${job.id}.csv`
-  fs.mkdirSync(EXPORT_DIR, { recursive: true })
-  fs.writeFileSync(path.join(EXPORT_DIR, name), lines.join(''))
-  return name
 }


## File: 'tests/exports.test.ts'

@@ -0,0 +1,112 @@
__new hunk__
1 +import fs from 'node:fs'
2 +import os from 'node:os'
3 +import path from 'node:path'
4 +
5 +const exportRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'exports-test-')))
6 +const mockExportRoot = exportRoot
7 +
8 +jest.mock('../src/exports/config', () => ({ EXPORT_DIR: mockExportRoot }))
9 +jest.mock('../src/logger', () => ({ logger: { info: jest.fn(), warn: jest.fn(), error: jest.fn() } }))
10 +jest.mock('../src/mail', () => ({ sendMail: jest.fn() }))
11 +jest.mock('../src/exports/csv', () => ({ toCsvLine: (cells: string[]) => `${cells.join(',')}\n` }))
12 +jest.mock('../src/exports/source', () => ({
13 +  fetchRows: async function* (report: string) {
14 +    if (report === 'broken') {
15 +      throw new Error('source unavailable')
16 +    }
17 +    yield ['a', '1']
18 +    yield ['b', '2']
19 +  },
20 +}))
21 +
22 +const { resolveExportPath, InvalidExportName } = require('../src/exports/paths')
23 +const { runExport, runBatch } = require('../src/exports/worker')
24 +const { notifyRecipients } = require('../src/exports/notify')
25 +const { sendMail } = require('../src/mail')
26 +
27 +const GOOD_ID = '3f2b8c1e-5d4a-4b7e-9c0a-1d2e3f4a5b6c'
28 +const BAD_ID = '9a8b7c6d-1e2f-4a3b-8c4d-5e6f7a8b9c0d'
29 +const good = { id: GOOD_ID, ownerId: 'u1', report: 'sales', columns: ['name', 'qty'] }
30 +const broken = { id: BAD_ID, ownerId: 'u1', report: 'broken', columns: ['name', 'qty'] }
31 +
32 +function workDirs(): string[] {
33 +  return fs.readdirSync(os.tmpdir()).filter((entry) => entry.startsWith('export-'))
34 +}
35 +
36 +describe('resolveExportPath', () => {
37 +  it('returns the real path of a file inside the export folder', () => {
38 +    const file = path.join(exportRoot, 'report.csv')
39 +    fs.writeFileSync(file, 'x')
40 +    expect(resolveExportPath('report.csv')).toBe(file)
41 +  })
42 +
43 +  it('rejects names that leave the export folder', () => {
44 +    expect(() => resolveExportPath('../outside.csv')).toThrow(InvalidExportName)
45 +    expect(() => resolveExportPath('/etc/passwd')).toThrow(InvalidExportName)
46 +    expect(() => resolveExportPath('')).toThrow(InvalidExportName)
47 +  })
48 +
49 +  it('rejects a symlink that points outside the folder', () => {
50 +    const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'outside-'))
51 +    fs.writeFileSync(path.join(outside, 'secret.csv'), 'x')
52 +    fs.symlinkSync(path.join(outside, 'secret.csv'), path.join(exportRoot, 'link.csv'))
53 +    expect(() => resolveExportPath('link.csv')).toThrow(InvalidExportName)
54 +  })
55 +})
56 +
57 +describe('runExport', () => {
58 +  it('writes the csv into the export folder and removes the work folder', async () => {
59 +    const before = workDirs()
60 +    const name = await runExport(good)
61 +    expect(name).toBe(`${GOOD_ID}.csv`)
62 +    expect(fs.readFileSync(path.join(exportRoot, name), 'utf8')).toBe('name,qty\na,1\nb,2\n')
63 +    expect(fs.existsSync(path.join(exportRoot, `${name}.part`))).toBe(false)
64 +    expect(workDirs()).toEqual(before)
65 +  })
66 +
67 +  it('refuses a job id that is not a uuid', async () => {
68 +    await expect(runExport({ ...good, id: '../../etc/cron.d/x' })).rejects.toThrow('not a uuid')
69 +  })
70 +
71 +  it('deletes the .part file when the rename fails', async () => {
72 +    const rename = jest.spyOn(fs, 'renameSync').mockImplementationOnce(() => {
73 +      throw new Error('EXDEV')
74 +    })
75 +    await expect(runExport(good)).rejects.toThrow('EXDEV')
76 +    rename.mockRestore()
77 +    expect(fs.existsSync(path.join(exportRoot, `${GOOD_ID}.csv.part`))).toBe(false)
78 +  })
79 +
80 +  it('removes the work folder when the source fails', async () => {
81 +    const before = workDirs()
82 +    await expect(runExport(broken)).rejects.toThrow('source unavailable')
83 +    expect(workDirs()).toEqual(before)
84 +  })
85 +})
86 +
87 +describe('runBatch', () => {
88 +  it('reports the jobs that failed next to the ones that finished', async () => {
89 +    const summary = await runBatch([good, broken])
90 +    expect(summary.done).toEqual([`${GOOD_ID}.csv`])
91 +    expect(summary.failed).toHaveLength(1)
92 +    expect(summary.failed[0].id).toBe(BAD_ID)
93 +    expect(summary.failed[0].reason).toContain('source unavailable')
94 +  })
95 +})
96 +
97 +describe('notifyRecipients', () => {
98 +  beforeEach(() => {
99 +    sendMail.mockReset()
100 +  })
101 +
102 +  it('sends to everybody even when one mail fails', async () => {
103 +    sendMail.mockRejectedValueOnce(new Error('smtp down')).mockResolvedValue(undefined)
104 +    const recipients = [
105 +      { address: 'a@example.com', locale: 'en' },
106 +      { address: 'b@example.com', locale: 'it' },
107 +      { address: 'c@example.com', locale: 'de' },
108 +    ]
109 +    await expect(notifyRecipients(recipients, 'x.csv', 'https://example.com/exports/x.csv')).resolves.toBeUndefined()
110 +    expect(sendMail).toHaveBeenCalledTimes(3)
111 +  })
112 +})


## File: 'docs/exports.md'

@@ -0,0 +1,21 @@
__new hunk__
1 +# Report exports
2 +
3 +An export job renders its rows to CSV in a private work folder under the system temp directory (`export-XXXXXX`),
4 +copies the file next to its final name as `<id>.csv.part` in the export folder and renames it, so a download never
5 +sees a half written file; if the copy or the rename fails, the `.part` file is deleted as well. The work folder is
6 +removed whether the job succeeds or fails.
7 +
8 +`runBatch` runs several jobs at once and returns which ones finished and which ones failed with the reason; one failing
9 +report does not stop the others.
10 +
11 +## Downloads
12 +
13 +`GET /exports/:name` serves the file to its owner. The name is resolved against the export folder (`EXPORT_DIR` from
14 +`src/exports/config.ts`, the folder the worker writes to) and the real path must stay inside it, symlinks included. A name that leaves the
15 +folder answers 400, a missing file answers 404.
16 +
17 +## Notifications
18 +
19 +`notifyRecipients` mails every notification address of the export's owner when an export is ready (the download
20 +link only works for the owner, so other people are never on the list). A failed mail is logged and does not
21 +stop the others.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/exports/worker.ts
lines: 58-59
header: Unbounded Batch Concurrency
content:
`runBatch` starts every job at once with `Promise.allSettled(jobs.map(...))`. Each `runExport` creates its own temp directory, streams the full report to disk and then copies it into the export folder, so a batch of hundreds of jobs opens hundreds of concurrent source queries, write streams and temp directories simultaneously. This can exhaust file descriptors, memory or disk space and slow down or fail unrelated work on the host. Capping the number of in-flight jobs is enough; the existing summary-building loop keeps working because `allSettled` preserves input order.

--- R02 ---
file: src/exports/worker.ts
lines: 5
header: Import Error
content:
The import statement for pipeline uses an incorrect path 'node/stream/promises' instead of 'node:stream/promises', which may cause a module resolution error at runtime.

--- R03 ---
file: src/exports/worker.ts
lines: 11
header: Case-sensitive UUID check
content:
`JOB_ID` only matches lowercase hex. Any job id produced in uppercase (some database drivers, ORMs and external systems return UUIDs uppercased) is rejected by `runExport` with "export job id is not a uuid", so every export in the batch fails even though the id is valid. Adding the `i` flag removes the false rejection without weakening the traversal protection the check provides.

--- R04 ---
file: tests/exports.test.ts
lines: 32-34
header: Temp Dir Leaks
content:
The suite creates `exports-test-*` at module load and `outside-*` inside the symlink test, and never removes any of them, so every run leaves directories behind in the system temp folder. In addition, `workDirs()` asserts on the whole shared temp directory, so the `expect(workDirs()).toEqual(before)` assertions can fail when an unrelated process (for example a locally running worker) creates an `export-*` directory between the `before` snapshot and the check. Registering cleanup in `afterAll` and scoping the assertion to the directories created by the test would make the suite hermetic.

=== END OF REMARKS ===
