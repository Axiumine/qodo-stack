# Judge input item-243

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-243.json. Use only this file and the rubric.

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


## File: 'src/i18n/catalog.ts'

@@ -0,0 +1,32 @@
__new hunk__
1 +export const LOCALES = ['en', 'de', 'pl'] as const
2 +export type Locale = (typeof LOCALES)[number]
3 +export const DEFAULT_LOCALE: Locale = 'en'
4 +
5 +export type PluralForms = Partial<Record<Intl.LDMLPluralRule, string>> & { other: string }
6 +export type Message = string | PluralForms
7 +
8 +export const CATALOG: Record<Locale, Record<string, Message>> = {
9 +  en: {
10 +    'digest.comments': {
11 +      one: 'You have {count} new comment, latest from {actor}',
12 +      other: 'You have {count} new comments, latest from {actor}',
13 +    },
14 +    'digest.someone': 'someone',
15 +  },
16 +  de: {
17 +    'digest.comments': {
18 +      one: 'Du hast {count} neuen Kommentar, zuletzt von {actor}',
19 +      other: 'Du hast {count} neue Kommentare, zuletzt von {actor}',
20 +    },
21 +    'digest.someone': 'jemandem',
22 +  },
23 +  pl: {
24 +    'digest.comments': {
25 +      one: 'Masz {count} nowy komentarz, ostatni od {actor}',
26 +      few: 'Masz {count} nowe komentarze, ostatni od {actor}',
27 +      many: 'Masz {count} nowych komentarzy, ostatni od {actor}',
28 +      other: 'Masz {count} komentarza, ostatni od {actor}',
29 +    },
30 +    'digest.someone': 'kogoś',
31 +  },
32 +}


## File: 'src/i18n/format.test.ts'

@@ -0,0 +1,53 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { formatMessage, negotiateLocale, resolveLocale } from './format'
3 +
4 +describe('formatMessage', () => {
5 +  it('picks the English plural form', () => {
6 +    expect(formatMessage('en', 'digest.comments', { count: 1, actor: 'Ada' })).toBe(
7 +      'You have 1 new comment, latest from Ada',
8 +    )
9 +    expect(formatMessage('en', 'digest.comments', { count: 0, actor: 'Ada' })).toBe(
10 +      'You have 0 new comments, latest from Ada',
11 +    )
12 +  })
13 +
14 +  it('uses the Polish one, few and many forms', () => {
15 +    const text = (count: number) => formatMessage('pl', 'digest.comments', { count, actor: 'Ola' })
16 +    expect(text(1)).toBe('Masz 1 nowy komentarz, ostatni od Ola')
17 +    expect(text(3)).toBe('Masz 3 nowe komentarze, ostatni od Ola')
18 +    expect(text(5)).toBe('Masz 5 nowych komentarzy, ostatni od Ola')
19 +    expect(text(22)).toBe('Masz 22 nowe komentarze, ostatni od Ola')
20 +    expect(text(25)).toBe('Masz 25 nowych komentarzy, ostatni od Ola')
21 +  })
22 +
23 +  it('formats numbers for the locale', () => {
24 +    expect(formatMessage('en', 'digest.comments', { count: 1234, actor: 'Ada' })).toContain('1,234 new comments')
25 +    expect(formatMessage('de', 'digest.comments', { count: 1234, actor: 'Ada' })).toContain('1.234 neue Kommentare')
26 +  })
27 +
28 +  it('leaves unknown placeholders alone and rejects unknown keys', () => {
29 +    expect(formatMessage('en', 'digest.comments', { count: 2 })).toBe('You have 2 new comments, latest from {actor}')
30 +    expect(() => formatMessage('en', 'digest.nothing')).toThrow('unknown message key')
31 +  })
32 +})
33 +
34 +describe('negotiateLocale', () => {
35 +  it('prefers the highest q-value, then the first listed', () => {
36 +    expect(negotiateLocale('fr-FR, de;q=0.8, pl;q=0.9')).toBe('pl')
37 +    expect(negotiateLocale('de-AT, pl')).toBe('de')
38 +  })
39 +
40 +  it('skips refused, malformed and unsupported entries', () => {
41 +    expect(negotiateLocale('pl;q=0, de;q=abc, en;q=0.1')).toBe('en')
42 +    expect(negotiateLocale('fr, it')).toBe('en')
43 +    expect(negotiateLocale(undefined)).toBe('en')
44 +  })
45 +})
46 +
47 +describe('resolveLocale', () => {
48 +  it('falls back to English for empty and unknown values', () => {
49 +    expect(resolveLocale(null)).toBe('en')
50 +    expect(resolveLocale('fr')).toBe('en')
51 +    expect(resolveLocale('de')).toBe('de')
52 +  })
53 +})


## File: 'src/i18n/format.ts'

@@ -0,0 +1,87 @@
__new hunk__
1 +import { CATALOG, DEFAULT_LOCALE, LOCALES, type Locale, type Message } from './catalog'
2 +
3 +export type Params = Record<string, string | number>
4 +
5 +const PLACEHOLDER = /\{(\w+)\}/g
6 +const pluralRules = new Map<Locale, Intl.PluralRules>()
7 +const numberFormats = new Map<Locale, Intl.NumberFormat>()
8 +
9 +export function isLocale(value: unknown): value is Locale {
10 +  return typeof value === 'string' && (LOCALES as readonly string[]).includes(value)
11 +}
12 +
13 +export function resolveLocale(value: string | null | undefined): Locale {
14 +  return isLocale(value) ? value : DEFAULT_LOCALE
15 +}
16 +
17 +/** Best supported locale for an Accept-Language header, by q-value and then by order. */
18 +export function negotiateLocale(header: string | undefined): Locale {
19 +  if (!header) {
20 +    return DEFAULT_LOCALE
21 +  }
22 +  const candidates: { locale: Locale; weight: number; index: number }[] = []
23 +  header.split(',').forEach((part, index) => {
24 +    const [tag, ...attributes] = part.trim().split(';')
25 +    const base = tag.split('-')[0].toLowerCase()
26 +    if (!isLocale(base)) {
27 +      return
28 +    }
29 +    const q = attributes.map((attribute) => attribute.trim()).find((attribute) => attribute.startsWith('q='))
30 +    const weight = q === undefined ? 1 : Number(q.slice(2))
31 +    if (!(weight > 0 && weight <= 1)) {
32 +      return
33 +    }
34 +    candidates.push({ locale: base, weight, index })
35 +  })
36 +  candidates.sort((a, b) => b.weight - a.weight || a.index - b.index)
37 +  return candidates[0]?.locale ?? DEFAULT_LOCALE
38 +}
39 +
40 +function rulesFor(locale: Locale): Intl.PluralRules {
41 +  let rules = pluralRules.get(locale)
42 +  if (!rules) {
43 +    rules = new Intl.PluralRules(locale)
44 +    pluralRules.set(locale, rules)
45 +  }
46 +  return rules
47 +}
48 +
49 +function numberFormatFor(locale: Locale): Intl.NumberFormat {
50 +  let format = numberFormats.get(locale)
51 +  if (!format) {
52 +    format = new Intl.NumberFormat(locale)
53 +    numberFormats.set(locale, format)
54 +  }
55 +  return format
56 +}
57 +
58 +function lookup(locale: Locale, key: string): [Locale, Message] {
59 +  const own = CATALOG[locale][key]
60 +  if (own !== undefined) {
61 +    return [locale, own]
62 +  }
63 +  const fallback = CATALOG[DEFAULT_LOCALE][key]
64 +  if (fallback === undefined) {
65 +    throw new Error(`unknown message key: ${key}`)
66 +  }
67 +  return [DEFAULT_LOCALE, fallback]
68 +}
69 +
70 +export function formatMessage(locale: Locale, key: string, params: Params = {}): string {
71 +  const [messageLocale, message] = lookup(locale, key)
72 +  let template: string
73 +  if (typeof message === 'string') {
74 +    template = message
75 +  } else if (typeof params.count === 'number') {
76 +    template = message[rulesFor(messageLocale).select(params.count)] ?? message.other
77 +  } else {
78 +    template = message.other
79 +  }
80 +  return template.replace(PLACEHOLDER, (match, name: string) => {
81 +    if (!Object.hasOwn(params, name)) {
82 +      return match
83 +    }
84 +    const value = params[name]
85 +    return typeof value === 'number' ? numberFormatFor(locale).format(value) : value
86 +  })
87 +}


## File: 'src/notifications/digest.ts'

@@ -1,24 +1,29 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { formatMessage, resolveLocale } from '../i18n/format'
3  import { sendPush } from './push'
4  
5  interface DigestRow {
6    user_id: string
7 +  locale: string | null
8    comment_count: string
9    actor_name: string | null
10  }
11  
12  export async function sendCommentDigests(since: Date): Promise<number> {
13    const rows = await db.query<DigestRow>(
14 +    `SELECT c.recipient_id AS user_id, r.locale, count(*) AS comment_count,
15 +            (array_agg(a.display_name ORDER BY c.created_at DESC))[1] AS actor_name
16         FROM comment_notifications c
17 +       JOIN users r ON r.id = c.recipient_id
18         JOIN users a ON a.id = c.actor_id
19        WHERE c.created_at >= $1
20 +      GROUP BY c.recipient_id, r.locale`,
21      [since],
22    )
23    for (const row of rows) {
24 +    const locale = resolveLocale(row.locale)
25 +    const actor = row.actor_name || formatMessage(locale, 'digest.someone')
26 +    await sendPush(row.user_id, formatMessage(locale, 'digest.comments', { count: Number(row.comment_count), actor }))
27    }
28    return rows.length
29  }
__old hunk__
 import { db } from '../db'
 import { sendPush } from './push'
 
 interface DigestRow {
   user_id: string
   comment_count: string
   actor_name: string | null
 }
 
 export async function sendCommentDigests(since: Date): Promise<number> {
   const rows = await db.query<DigestRow>(
-    `SELECT c.recipient_id AS user_id, count(*) AS comment_count, max(a.display_name) AS actor_name
        FROM comment_notifications c
        JOIN users a ON a.id = c.actor_id
       WHERE c.created_at >= $1
-      GROUP BY c.recipient_id`,
     [since],
   )
   for (const row of rows) {
-    const count = Number(row.comment_count)
-    await sendPush(row.user_id, `You have ${count} new comments, latest from ${row.actor_name ?? 'someone'}`)
   }
   return rows.length
 }


## File: 'src/users/routes.ts'

@@ -1,7 +1,9 @@ 
__new hunk__
1  import { Router } from 'express'
2  import type { Session } from '../auth/session'
3  import { db } from '../db'
4 +import { LOCALES } from '../i18n/catalog'
5 +import { isLocale, negotiateLocale, resolveLocale } from '../i18n/format'
6  
7  export const usersRouter = Router()
8  
9  interface UserRow {

@@ -8,13 +10,39 @@ interface UserRow {
__new hunk__
10    id: string
11    display_name: string
12    email: string
13 +  locale: string | null
14  }
15  
16 +usersRouter.get('/me', async (req, res) => {
17    const session = res.locals.session as Session
18 +  const rows = await db.query<UserRow>('SELECT id, display_name, email, locale FROM users WHERE id = $1', [
19 +    session.userId,
20 +  ])
21 +  const user = rows[0]
22 +  if (!user) {
23 +    res.status(404).json({ error: 'user not found' })
24 +    return
25 +  }
26 +  res.json({
27 +    id: user.id,
28 +    display_name: user.display_name,
29 +    email: user.email,
30 +    locale: resolveLocale(user.locale),
31 +    localeChosen: user.locale !== null,
32 +    suggestedLocale: negotiateLocale(req.get('accept-language')),
33 +  })
34 +})
35 +
36 +usersRouter.put('/me/locale', async (req, res) => {
37 +  const session = res.locals.session as Session
38 +  const locale: unknown = req.body?.locale
39 +  if (!isLocale(locale)) {
40 +    res.status(400).json({ error: `locale must be one of ${LOCALES.join(', ')}` })
41 +    return
42 +  }
43 +  await db.query('UPDATE users SET locale = $1 WHERE id = $2', [locale, session.userId])
44 +  res.json({ locale })
45  })
46  
47  usersRouter.patch('/me', async (req, res) => {
48    const session = res.locals.session as Session
__old hunk__
   id: string
   display_name: string
   email: string
 }
 
-usersRouter.get('/me', async (_req, res) => {
   const session = res.locals.session as Session
-  const rows = await db.query<UserRow>('SELECT id, display_name, email FROM users WHERE id = $1', [session.userId])
-  res.json(rows[0])
 })
 
 usersRouter.patch('/me', async (req, res) => {
   const session = res.locals.session as Session


## File: 'db/migrations/0090_users_locale.sql'

@@ -0,0 +1,2 @@
__new hunk__
1 +-- Preferred language for notifications. NULL means "not chosen": the default locale is used.
2 +ALTER TABLE users ADD COLUMN locale text;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/i18n/format.ts
lines: 85
header: Locale Mismatch
content:
Numbers are formatted with the requested `locale`, but the message text can come from the fallback locale when the requested locale has no entry for the key. A `pl` user requesting a key that only exists in `en` would get English text with Polish number grouping (e.g. "1.234" inside an English sentence). Format with the locale the message was actually resolved from.

--- R02 ---
file: src/i18n/format.ts
lines: 85
header: Inconsistent number locale
content:
In `formatMessage`, the number formatting on line 85 uses `locale` (the caller's/user's locale) rather than `messageLocale` (the locale of the resolved message). When a key is missing from the user's locale and falls back to `DEFAULT_LOCALE`, the text is rendered in English but any numeric params are still formatted with the user's locale rules (e.g. a German user sees `1.234` inside an English sentence). This is a minor inconsistency; if the intent is to format numbers in the user's locale regardless of the text locale, the code is fine as-is, but if the intent is to keep the whole message in one locale, `messageLocale` should be used here.

--- R03 ---
file: src/notifications/digest.ts
lines: 17
header: Possible Bug
content:
The added `JOIN users r` is an inner join, so a recipient whose `users` row no longer exists (deleted account with lingering `comment_notifications`) is now silently dropped from the digest, while the previous query only required the actor row to exist. If such recipients should still be processed, use a LEFT JOIN so `r.locale` comes back NULL and `resolveLocale` falls back to the default locale.

=== END OF REMARKS ===
