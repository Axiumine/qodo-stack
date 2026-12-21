# Judge input item-172

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-172.json. Use only this file and the rubric.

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


## File: 'src/expenses/allocate.test.ts'

@@ -0,0 +1,60 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { AllocationError, allocate, MAX_PARTICIPANTS } from './allocate'
3 +import { formatCents } from './format'
4 +
5 +const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)
6 +
7 +describe('allocate', () => {
8 +  it('splits evenly when it can', () => {
9 +    expect(allocate(900, [1, 1, 1])).toEqual([300, 300, 300])
10 +  })
11 +
12 +  it('gives the left-over cents to the earliest participants on a tie', () => {
13 +    expect(allocate(1000, [1, 1, 1])).toEqual([334, 333, 333])
14 +    expect(allocate(2, [1, 1, 1])).toEqual([1, 1, 0])
15 +  })
16 +
17 +  it('gives the left-over cent to the largest remainder', () => {
18 +    expect(allocate(100, [1, 2])).toEqual([33, 67])
19 +    expect(allocate(1001, [3, 1])).toEqual([751, 250])
20 +  })
21 +
22 +  it('handles a zero total', () => {
23 +    expect(allocate(0, [2, 5])).toEqual([0, 0])
24 +  })
25 +
26 +  it('always adds up to the total and stays within one cent of the exact share', () => {
27 +    let seed = 7
28 +    const next = (limit: number) => {
29 +      seed = (seed * 1103515245 + 12345) % 2147483648
30 +      return seed % limit
31 +    }
32 +    for (let run = 0; run < 500; run++) {
33 +      const total = next(5_000_000)
34 +      const weights = Array.from({ length: 1 + next(MAX_PARTICIPANTS) }, () => 1 + next(1000))
35 +      const shares = allocate(total, weights)
36 +      expect(sum(shares)).toBe(total)
37 +      const weightSum = sum(weights)
38 +      shares.forEach((share, i) => {
39 +        expect(Math.abs(share - (total * weights[i]) / weightSum)).toBeLessThan(1)
40 +      })
41 +    }
42 +  })
43 +
44 +  it('refuses invalid input', () => {
45 +    expect(() => allocate(-1, [1])).toThrow(AllocationError)
46 +    expect(() => allocate(10.5, [1])).toThrow(AllocationError)
47 +    expect(() => allocate(10, [])).toThrow(AllocationError)
48 +    expect(() => allocate(10, [1, 0])).toThrow(AllocationError)
49 +    expect(() => allocate(10, [1.5])).toThrow(AllocationError)
50 +    expect(() => allocate(10, Array(MAX_PARTICIPANTS + 1).fill(1))).toThrow(AllocationError)
51 +  })
52 +})
53 +
54 +describe('formatCents', () => {
55 +  it('prints two decimals', () => {
56 +    expect(formatCents(123456, 'EUR')).toBe('€1,234.56')
57 +    expect(formatCents(5, 'USD')).toBe('US$0.05')
58 +    expect(formatCents(0, 'GBP')).toBe('£0.00')
59 +  })
60 +})


## File: 'src/expenses/allocate.ts'

@@ -0,0 +1,38 @@
__new hunk__
1 +export const MAX_TOTAL_CENTS = 100_000_000
2 +export const MAX_PARTICIPANTS = 50
3 +export const MAX_WEIGHT = 1000
4 +
5 +export class AllocationError extends Error {}
6 +
7 +/**
8 + * Splits totalCents into whole-cent shares proportional to the weights. The shares always add up to totalCents:
9 + * every share is rounded down, then the cents left over go one each to the shares with the largest remainders,
10 + * ties to the earlier participant.
11 + */
12 +export function allocate(totalCents: number, weights: readonly number[]): number[] {
13 +  if (!Number.isSafeInteger(totalCents) || totalCents < 0 || totalCents > MAX_TOTAL_CENTS) {
14 +    throw new AllocationError(`totalCents must be an integer between 0 and ${MAX_TOTAL_CENTS}`)
15 +  }
16 +  if (weights.length === 0 || weights.length > MAX_PARTICIPANTS) {
17 +    throw new AllocationError(`between 1 and ${MAX_PARTICIPANTS} participants are needed`)
18 +  }
19 +  for (const weight of weights) {
20 +    if (!Number.isInteger(weight) || weight < 1 || weight > MAX_WEIGHT) {
21 +      throw new AllocationError(`every weight must be an integer between 1 and ${MAX_WEIGHT}`)
22 +    }
23 +  }
24 +  const weightSum = weights.reduce((sum, weight) => sum + weight, 0)
25 +  const shares = weights.map((weight) => Math.floor((totalCents * weight) / weightSum))
26 +  let leftover = totalCents - shares.reduce((sum, share) => sum + share, 0)
27 +  const order = weights
28 +    .map((weight, index) => ({ index, remainder: (totalCents * weight) % weightSum }))
29 +    .sort((a, b) => b.remainder - a.remainder || a.index - b.index)
30 +  for (const { index } of order) {
31 +    if (leftover === 0) {
32 +      break
33 +    }
34 +    shares[index] += 1
35 +    leftover -= 1
36 +  }
37 +  return shares
38 +}


## File: 'src/expenses/format.ts'

@@ -0,0 +1,18 @@
__new hunk__
1 +export const CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF'] as const
2 +export type Currency = (typeof CURRENCIES)[number]
3 +
4 +const formats = new Map<Currency, Intl.NumberFormat>()
5 +
6 +export function isCurrency(value: unknown): value is Currency {
7 +  return typeof value === 'string' && (CURRENCIES as readonly string[]).includes(value)
8 +}
9 +
10 +/** Display text for an amount in cents; every supported currency has two decimal places. */
11 +export function formatCents(cents: number, currency: Currency): string {
12 +  let format = formats.get(currency)
13 +  if (!format) {
14 +    format = new Intl.NumberFormat('en-IE', { style: 'currency', currency, minimumFractionDigits: 2 })
15 +    formats.set(currency, format)
16 +  }
17 +  return format.format(cents / 100)
18 +}


## File: 'src/expenses/routes.ts'

@@ -1,22 +1,74 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { db } from '../db'
3  import { requireGroupMember } from '../groups/access'
4 +import { AllocationError, allocate, MAX_PARTICIPANTS } from './allocate'
5 +import { type Currency, formatCents, isCurrency } from './format'
6  
7  export const expensesRouter = Router()
8  expensesRouter.use('/groups/:groupId', requireGroupMember)
9  
10 +interface ShareInput {
11 +  memberId: string
12 +  weight: number
13 +}
14 +
15 +interface ExpenseInput {
16    description: string
17    totalCents: number
18 +  currency: Currency
19 +  shares: ShareInput[]
20 +}
21 +
22 +function parseExpense(body: unknown): ExpenseInput | string {
23 +  const { description, totalCents, currency, shares } = (body ?? {}) as Record<string, unknown>
24 +  if (typeof description !== 'string' || description.trim() === '' || description.length > 200) {
25 +    return 'description must be 1 to 200 characters'
26 +  }
27 +  if (typeof totalCents !== 'number') {
28 +    return 'totalCents must be a number of cents'
29 +  }
30 +  if (!isCurrency(currency)) {
31 +    return 'unsupported currency'
32 +  }
33 +  if (!Array.isArray(shares) || shares.length === 0 || shares.length > MAX_PARTICIPANTS) {
34 +    return `shares must list 1 to ${MAX_PARTICIPANTS} members`
35 +  }
36 +  const parsed: ShareInput[] = []
37 +  for (const share of shares as unknown[]) {
38 +    const { memberId, weight = 1 } = (share ?? {}) as Record<string, unknown>
39 +    if (typeof memberId !== 'string' || typeof weight !== 'number') {
40 +      return 'every share needs a memberId and a numeric weight'
41 +    }
42 +    parsed.push({ memberId, weight })
43 +  }
44 +  if (new Set(parsed.map((share) => share.memberId)).size !== parsed.length) {
45 +    return 'a member can appear only once'
46 +  }
47 +  return { description: description.trim(), totalCents, currency, shares: parsed }
48  }
49  
50  expensesRouter.post('/groups/:groupId/expenses', async (req, res) => {
51    const { groupId } = req.params
52 +  const input = parseExpense(req.body)
53 +  if (typeof input === 'string') {
54 +    res.status(400).json({ error: input })
55 +    return
56 +  }
57 +  let amounts: number[]
58 +  try {
59 +    amounts = allocate(
60 +      input.totalCents,
61 +      input.shares.map((share) => share.weight),
62 +    )
63 +  } catch (err) {
64 +    if (err instanceof AllocationError) {
65 +      res.status(400).json({ error: err.message })
66 +      return
67 +    }
68 +    throw err
69 +  }
70 +  const memberIds = input.shares.map((share) => share.memberId)
71    const members = await db.query<{ member_id: string }>(
72      'SELECT member_id FROM group_members WHERE group_id = $1 AND member_id = ANY($2)',
73      [groupId, memberIds],
74    )
__old hunk__
 import { Router } from 'express'
 import { db } from '../db'
 import { requireGroupMember } from '../groups/access'
 
 export const expensesRouter = Router()
 expensesRouter.use('/groups/:groupId', requireGroupMember)
 
-interface ExpenseBody {
   description: string
   totalCents: number
-  currency: string
-  shares: { memberId: string; weight: number }[]
 }
 
 expensesRouter.post('/groups/:groupId/expenses', async (req, res) => {
   const { groupId } = req.params
-  const { description, totalCents, currency, shares } = req.body as ExpenseBody
-  const memberIds = shares.map((share) => share.memberId)
   const members = await db.query<{ member_id: string }>(
     'SELECT member_id FROM group_members WHERE group_id = $1 AND member_id = ANY($2)',
     [groupId, memberIds],
   )

@@ -23,26 +75,28 @@ expensesRouter.post('/groups/:groupId/expenses', async (req, res) => {
__new hunk__
75    if (members.length !== memberIds.length) {
76      res.status(400).json({ error: 'every member must belong to the group' })
77      return
78    }
79    const expenseId = await db.transaction(async (tx) => {
80      const [expense] = await tx.query<{ id: string }>(
81        `INSERT INTO expenses (group_id, description, total_cents, currency, paid_by)
82         VALUES ($1, $2, $3, $4, $5) RETURNING id`,
83 +      [groupId, input.description, input.totalCents, input.currency, res.locals.memberId],
84      )
85 +    for (const [index, memberId] of memberIds.entries()) {
86        await tx.query('INSERT INTO expense_shares (expense_id, member_id, amount_cents) VALUES ($1, $2, $3)', [
87          expense.id,
88 +        memberId,
89 +        amounts[index],
90        ])
91      }
92      return expense.id
93    })
94    res.status(201).json({
95      id: expenseId,
96 +    shares: memberIds.map((memberId, index) => ({
97 +      memberId,
98 +      amountCents: amounts[index],
99 +      display: formatCents(amounts[index], input.currency),
100 +    })),
101    })
102  })
__old hunk__
   if (members.length !== memberIds.length) {
     res.status(400).json({ error: 'every member must belong to the group' })
     return
   }
-  const weightSum = shares.reduce((sum, share) => sum + share.weight, 0)
-  const amounts = shares.map((share) => Math.round((totalCents * share.weight) / weightSum))
   const expenseId = await db.transaction(async (tx) => {
     const [expense] = await tx.query<{ id: string }>(
       `INSERT INTO expenses (group_id, description, total_cents, currency, paid_by)
        VALUES ($1, $2, $3, $4, $5) RETURNING id`,
-      [groupId, description, totalCents, currency, res.locals.memberId],
     )
-    for (let i = 0; i < memberIds.length; i++) {
       await tx.query('INSERT INTO expense_shares (expense_id, member_id, amount_cents) VALUES ($1, $2, $3)', [
         expense.id,
-        memberIds[i],
-        amounts[i],
       ])
     }
     return expense.id
   })
   res.status(201).json({
     id: expenseId,
-    shares: memberIds.map((memberId, i) => ({ memberId, amountCents: amounts[i] })),
   })
 })


## File: 'docs/expenses.md'

@@ -0,0 +1,27 @@
__new hunk__
1 +# Splitting expenses
2 +
3 +`POST /groups/:groupId/expenses`
4 +
5 +```json
6 +{
7 +  "description": "Dinner",
8 +  "totalCents": 10000,
9 +  "currency": "EUR",
10 +  "shares": [{ "memberId": "m1", "weight": 2 }, { "memberId": "m2" }]
11 +}
12 +```
13 +
14 +- `totalCents` is an integer from 0 to 100,000,000 (one million in the currency).
15 +- `currency` is one of `EUR`, `USD`, `GBP`, `CHF`.
16 +- `shares` lists 1 to 50 members of the group, each at most once. `weight` is an integer from 1 to 1000 and defaults
17 +  to 1, so leaving all weights out splits evenly.
18 +
19 +## Rounding
20 +
21 +Amounts are whole cents. Each member's share is the exact proportional share rounded down; the cents that are left
22 +over (always fewer than the number of members) go one each to the members with the largest remainders, and on a
23 +tie to the member listed first. The shares therefore always add up to `totalCents`, and no share is more than one
24 +cent away from its exact value.
25 +
26 +The response repeats every share in cents and as display text, for example `€33.34`. Use `amountCents` for any
27 +further calculation.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (1) ===

--- R01 ---
file: src/expenses/allocate.test.ts
lines: 28-31
header: Test Bug
content:
The pseudo-random generator in the property test overflows the safe-integer range: `seed` can reach 2^31 and `seed * 1103515245` is about 2.4e18, far above `Number.MAX_SAFE_INTEGER` (~9e15). The product is therefore rounded to a multiple of 256, so every value after the first iteration is congruent to a fixed residue mod 256. As a result `next(1000)` only ever yields values ≡ 1 (mod 8), so weights are always ≡ 2 (mod 8) (weight 1 is never exercised), and `next(5_000_000)` only ever yields totals ≡ 57 (mod 64), so even totals are never tested. The "randomized" property test silently covers a small, biased slice of the input space. Use `Math.imul` (exact 32-bit multiply) or a multiplier small enough to stay within the safe-integer range.

=== END OF REMARKS ===
