# Judge input item-168

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-168.json. Use only this file and the rubric.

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


## File: 'src/audit/csv.ts'

@@ -0,0 +1,19 @@
__new hunk__
1 +export type CsvValue = string | number | Date | null
2 +
3 +const FORMULA_START = /^[=+\-@\t\r]/
4 +const NEEDS_QUOTES = /[",\r\n]/
5 +
6 +export function csvCell(value: CsvValue): string {
7 +  if (value === null) {
8 +    return ''
9 +  }
10 +  let text = value instanceof Date ? value.toISOString() : String(value)
11 +  if (FORMULA_START.test(text)) {
12 +    text = `'${text}`
13 +  }
14 +  return NEEDS_QUOTES.test(text) ? `"${text.replaceAll('"', '""')}"` : text
15 +}
16 +
17 +export function csvRow(values: CsvValue[]): string {
18 +  return `${values.map(csvCell).join(',')}\r\n`
19 +}


## File: 'src/audit/export.test.ts'

@@ -0,0 +1,88 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const db = vi.hoisted(() => ({ query: vi.fn() }))
4 +vi.mock('../db', () => ({ db }))
5 +
6 +import { csvCell, csvRow } from './csv'
7 +import { MAX_ROWS, buildAuditCsv, parseDayRange } from './export'
8 +
9 +beforeEach(() => {
10 +  db.query.mockReset()
11 +})
12 +
13 +describe('csvCell', () => {
14 +  it('quotes separators, quotes and line breaks', () => {
15 +    expect(csvCell('plain')).toBe('plain')
16 +    expect(csvCell('a,b')).toBe('"a,b"')
17 +    expect(csvCell('say "hi"')).toBe('"say ""hi"""')
18 +    expect(csvCell('two\nlines')).toBe('"two\nlines"')
19 +  })
20 +
21 +  it('keeps spreadsheet programs from evaluating cells as formulas', () => {
22 +    expect(csvCell('=HYPERLINK("http://x")')).toBe('"\'=HYPERLINK(""http://x"")"')
23 +    expect(csvCell('+1')).toBe("'+1")
24 +    expect(csvCell('-2')).toBe("'-2")
25 +    expect(csvCell('@SUM(A1)')).toBe("'@SUM(A1)")
26 +  })
27 +
28 +  it('writes dates as ISO 8601 in UTC and null as an empty cell', () => {
29 +    expect(csvCell(new Date('2026-03-01T08:00:00Z'))).toBe('2026-03-01T08:00:00.000Z')
30 +    expect(csvCell(null)).toBe('')
31 +  })
32 +
33 +  it('ends rows with CRLF', () => {
34 +    expect(csvRow(['a', 1, null])).toBe('a,1,\r\n')
35 +  })
36 +})
37 +
38 +describe('parseDayRange', () => {
39 +  it('includes the last day', () => {
40 +    const range = parseDayRange('2026-02-01', '2026-02-28')
41 +    expect(range.start.toISOString()).toBe('2026-02-01T00:00:00.000Z')
42 +    expect(range.end.toISOString()).toBe('2026-03-01T00:00:00.000Z')
43 +    expect(range.label).toBe('2026-02-01_2026-02-28')
44 +  })
45 +
46 +  it('accepts a single day and rolls over the end of a year', () => {
47 +    const range = parseDayRange('2026-12-31', '2026-12-31')
48 +    expect(range.end.toISOString()).toBe('2027-01-01T00:00:00.000Z')
49 +  })
50 +
51 +  it.each([
52 +    ['2026-02-30', '2026-03-01'],
53 +    ['2026-03-02', '2026-03-01'],
54 +    ['2026-01-01', '2026-02-01'],
55 +    ['2026-1-01', '2026-01-02'],
56 +    [undefined, '2026-01-02'],
57 +    [['2026-01-01'], '2026-01-02'],
58 +  ])('refuses %s to %s', (from, to) => {
59 +    expect(() => parseDayRange(from, to)).toThrow()
60 +  })
61 +})
62 +
63 +describe('buildAuditCsv', () => {
64 +  const range = parseDayRange('2026-02-01', '2026-02-02')
65 +
66 +  it('writes a header and one line per entry', async () => {
67 +    db.query.mockResolvedValueOnce([
68 +      { id: '7', created_at: new Date('2026-02-01T09:30:00Z'), actor_id: 'u1', action: 'login', target: 'session', ip: null },
69 +    ])
70 +    const csv = await buildAuditCsv('t1', range)
71 +    expect(csv).toBe('id,created_at,actor_id,action,target,ip\r\n7,2026-02-01T09:30:00.000Z,u1,login,session,\r\n')
72 +    expect(db.query.mock.calls[0][1]).toEqual(['t1', range.start, range.end])
73 +  })
74 +
75 +  it('refuses a range with more entries than an export may hold', async () => {
76 +    db.query.mockResolvedValueOnce(
77 +      Array.from({ length: MAX_ROWS + 1 }, (_, i) => ({
78 +        id: String(i),
79 +        created_at: new Date(0),
80 +        actor_id: null,
81 +        action: 'a',
82 +        target: 't',
83 +        ip: null,
84 +      })),
85 +    )
86 +    await expect(buildAuditCsv('t1', range)).rejects.toThrow('more than 50000 entries in this range')
87 +  })
88 +})


## File: 'src/audit/export.ts'

@@ -0,0 +1,65 @@
__new hunk__
1 +import { db } from '../db'
2 +import { HttpError } from '../http/errors'
3 +import { csvRow } from './csv'
4 +
5 +export const MAX_ROWS = 50_000
6 +const MAX_DAYS = 31
7 +const DAY_MS = 86_400_000
8 +const DAY = /^(\d{4})-(\d{2})-(\d{2})$/
9 +const HEADER = ['id', 'created_at', 'actor_id', 'action', 'target', 'ip']
10 +
11 +export interface DayRange {
12 +  start: Date
13 +  end: Date
14 +  label: string
15 +}
16 +
17 +interface AuditRow {
18 +  id: string
19 +  created_at: Date
20 +  actor_id: string | null
21 +  action: string
22 +  target: string
23 +  ip: string | null
24 +}
25 +
26 +function parseDay(value: unknown, field: string): Date {
27 +  const match = typeof value === 'string' ? DAY.exec(value) : null
28 +  if (match === null) {
29 +    throw new HttpError(400, `${field} must be a date like 2026-01-31`)
30 +  }
31 +  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])]
32 +  const date = new Date(Date.UTC(year, month - 1, day))
33 +  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
34 +    throw new HttpError(400, `${field} is not a calendar date`)
35 +  }
36 +  return date
37 +}
38 +
39 +/** from and to are both included; the range is turned into [start, end) in UTC. */
40 +export function parseDayRange(from: unknown, to: unknown): DayRange {
41 +  const start = parseDay(from, 'from')
42 +  const last = parseDay(to, 'to')
43 +  const end = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth(), last.getUTCDate() + 1))
44 +  const days = (end.getTime() - start.getTime()) / DAY_MS
45 +  if (days < 1 || days > MAX_DAYS) {
46 +    throw new HttpError(400, `to must be on or after from, at most ${MAX_DAYS} days in all`)
47 +  }
48 +  return { start, end, label: `${from}_${to}` }
49 +}
50 +
51 +export async function buildAuditCsv(tenantId: string, range: DayRange): Promise<string> {
52 +  const rows = await db.query<AuditRow>(
53 +    `SELECT id, created_at, actor_id, action, target, ip
54 +       FROM audit_log
55 +      WHERE tenant_id = $1 AND created_at >= $2 AND created_at < $3
56 +      ORDER BY created_at, id
57 +      LIMIT ${MAX_ROWS + 1}`,
58 +    [tenantId, range.start, range.end],
59 +  )
60 +  if (rows.length > MAX_ROWS) {
61 +    throw new HttpError(422, `more than ${MAX_ROWS} entries in this range, choose fewer days`)
62 +  }
63 +  const lines = rows.map((row) => csvRow([row.id, row.created_at, row.actor_id, row.action, row.target, row.ip]))
64 +  return csvRow(HEADER) + lines.join('')
65 +}


## File: 'src/audit/routes.ts'

@@ -2,8 +2,9 @@ 
__new hunk__
2  import { requireRole } from '../auth/roles'
3  import { requireTenant } from '../auth/tenant'
4  import { db } from '../db'
5  import { HttpError } from '../http/errors'
6 +import { buildAuditCsv, parseDayRange } from './export'
7  
8  export const auditRoutes = Router()
9  
10  auditRoutes.get('/audit', requireTenant, requireRole('admin'), async (req, res, next) => {

@@ -20,8 +21,20 @@ auditRoutes.get('/audit', requireTenant, requireRole('admin'), async (req, res,
__new hunk__
21          LIMIT $2`,
22        [req.tenant.id, limit],
23      )
24      res.json({ entries })
25    } catch (error) {
26      next(error)
27    }
28  })
29 +
30 +auditRoutes.get('/audit/export.csv', requireTenant, requireRole('admin'), async (req, res, next) => {
31 +  try {
32 +    const range = parseDayRange(req.query.from, req.query.to)
33 +    const csv = await buildAuditCsv(req.tenant.id, range)
34 +    res.setHeader('Content-Type', 'text/csv; charset=utf-8')
35 +    res.setHeader('Content-Disposition', `attachment; filename="audit-${range.label}.csv"`)
36 +    res.send(csv)
37 +  } catch (error) {
38 +    next(error)
39 +  }
40 +})


## File: 'docs/audit-export.md'

@@ -0,0 +1,12 @@
__new hunk__
1 +# Audit log export
2 +
3 +`GET /audit/export.csv?from=2026-02-01&to=2026-02-28` (tenant admins only) downloads the tenant's audit log as CSV.
4 +
5 +- `from` and `to` are calendar days in **UTC**, both included, at most 31 days. The CSV writes `created_at` as
6 +  ISO 8601 in UTC as well, so the file matches the days asked for whatever the time zone of the person downloading
7 +  it.
8 +- An export holds at most 50 000 entries. A range with more is refused with `422`; ask for fewer days.
9 +- Columns: `id, created_at, actor_id, action, target, ip`. Lines end with CRLF and fields are quoted as in RFC 4180.
10 +- Cells that start with `=`, `+`, `-`, `@`, a tab or a carriage return get a leading `'`, so Excel, LibreOffice and
11 +  Google Sheets show them as text instead of running them as formulas (CSV injection). `target` and `action` can hold
12 +  text that users typed.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/audit/csv.ts
lines: 10-13
header: Possible Bug
content:
When `value` is a negative number (e.g. `-2`), `String(value)` produces `"-2"`, which matches `FORMULA_START` and gets a leading `'` prepended, yielding the text `'-2` instead of the number `-2`. The current audit export columns are all strings/dates so this is not triggered today, but `csvCell` is exported with a `CsvValue` type that includes `number`, so any future caller passing a negative number will silently get a text cell instead of a numeric one. Guard the formula prefix to string (and Date) values only.

--- R02 ---
file: src/audit/routes.ts
lines: 34-36
header: Caching Header
content:
The export response carries no `Cache-Control` header, so the file (which contains actor ids and client IPs) can be stored by browser or intermediate caches and replayed later, including after the downloading admin's session ends. Audit exports should be marked non-cacheable.

--- R03 ---
file: src/audit/export.ts
lines: 52-64
header: Memory Pressure
content:
`buildAuditCsv` materialises the whole export before anything is sent: the driver returns up to 50 001 row objects, `rows.map` builds another 50 001 strings, `lines.join('')` concatenates them into one large string, and `res.send` buffers that string again. For a 31-day range on a busy tenant this is tens of MB of transient allocations per request, and a handful of concurrent admin exports can push the process toward its heap limit (the 422 "too many entries" path also allocates the full 50 001 rows just to reject them). Streaming rows through a cursor with `res.write` (or at least writing the header and flushing per chunk) would bound memory to one page of rows.

=== END OF REMARKS ===
