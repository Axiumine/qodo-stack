"""HARD review test set: realistic pull requests (80-400 changed lines over 2-6 files), one subtle planted bug each,
surrounded by distractor changes (renames, refactors, logging, tests), plus clean pull requests with
tempting-but-correct code to measure false alarms.

Same structure as cases.py: {"name", "files": {path: (before, after)}, "bugs": [...]}.
Every bug dict has cases.py's keys ("file", "at", "what", "words") plus "severity" and "explanation".
  at           substring of the faulty line in the NEW file; that line is new in the PR (not in the old file) and
               is the only line of the file that contains the substring
  words        specific lower-case hints (3-6 words or short phrases, each at least 4 characters, no generic words
               like "key" or "check"): an answer counts only when an issue in the right file contains one of them
  severity     low | medium | high | critical
  explanation  one line: why it is a bug and how it fails
A case with "bugs": [] is a clean PR: any issue reported on it is a false alarm.
"""

import difflib

CASES = []
SEVERITIES = ("low", "medium", "high", "critical")
GENERIC = {
    "key", "keys", "check", "checks", "bug", "error", "errors", "issue", "wrong", "missing", "should", "value",
    "values", "null", "undefined", "return", "file", "code", "data", "user", "users", "query", "string", "number",
    "fix", "incorrect", "always", "never", "type", "function", "variable", "fail", "validation", "validate",
    "input", "security", "vulnerability", "request", "response", "result", "async", "await", "promise",
    "list", "item", "items", "name", "test", "tests", "none", "true", "false", "this", "that", "with", "from",
}


def case(name, files, bugs):
    CASES.append({"name": name, "files": files, "bugs": bugs})


def bug(file, at, what, words, severity, explanation):
    return {"file": file, "at": at, "what": what, "words": words, "severity": severity, "explanation": explanation}


def patch(before, *edits):
    """(before, after) where after is before with each (old, new) edit applied; every old text must occur once."""
    after = before
    for old, new in edits:
        assert after.count(old) == 1, ("edit must match exactly once", old[:60], after.count(old))
        after = after.replace(old, new)
    return (before, after)


def changed_lines(case_):
    """Added plus removed lines over all files, like the sum of a git diff --stat."""
    total = 0
    for before, after in case_["files"].values():
        diff = difflib.unified_diff(before.splitlines(), after.splitlines(), n=0, lineterm="")
        total += sum(1 for line in diff if line[:1] in "+-" and not line.startswith(("+++", "---")))
    return total


case(
    "toctou-seat-limit",
    {
        "src/invitations/types.ts": patch(
            """export interface Invitation {
  id: string
  orgId: string
  email: string
  role: 'admin' | 'member' | 'viewer'
  expiresAt: Date
  acceptedAt: Date | null
}

export interface NewInvitation {
  orgId: string
  email: string
  role: Invitation['role']
  invitedBy: string
}
""",
            (
                """export interface NewInvitation {""",
                """export interface AcceptResult {
  orgId: string
  role: Invitation['role']
  seatsUsed: number
  seatLimit: number
}

export interface NewInvitation {""",
            ),
        ),
        "src/invitations/repository.ts": patch(
            """import { db } from '../db'
import { Invitation, NewInvitation } from './types'

const COLUMNS = `id, org_id AS "orgId", email, role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"`

export async function findInvite(token: string): Promise<Invitation | null> {
  const { rows } = await db.query(`SELECT ${COLUMNS} FROM invitations WHERE token = $1`, [token])
  return rows[0] ?? null
}

export async function listForOrg(orgId: string): Promise<Invitation[]> {
  const { rows } = await db.query(
    `SELECT ${COLUMNS} FROM invitations WHERE org_id = $1 ORDER BY expires_at DESC`,
    [orgId],
  )
  return rows
}

export async function createInvitation(input: NewInvitation, token: string): Promise<Invitation> {
  const { rows } = await db.query(
    `INSERT INTO invitations (org_id, email, role, invited_by, token, expires_at)
     VALUES ($1, $2, $3, $4, $5, now() + interval '7 days')
     RETURNING ${COLUMNS}`,
    [input.orgId, input.email, input.role, input.invitedBy, token],
  )
  return rows[0]
}

export async function markAccepted(id: string): Promise<void> {
  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [id])
}
""",
            (
                "export async function findInvite(token: string)",
                "export async function findPendingInvitation(token: string)",
            ),
            (
                """export async function markAccepted(id: string): Promise<void> {
  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [id])
}
""",
                """export async function markAccepted(id: string): Promise<void> {
  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [id])
}

export async function countMembers(orgId: string): Promise<number> {
  const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
  return rows[0].n
}
""",
            ),
        ),
        "src/invitations/accept.ts": patch(
            """import { db } from '../db'
import { addMember } from '../members/repository'
import { findInvite, markAccepted } from './repository'

export class InvitationError extends Error {
  constructor(readonly reason: 'invalid' | 'expired') {
    super(`invitation ${reason}`)
  }
}

export async function acceptInvitation(token: string, userId: string) {
  const invite = await findInvite(token)
  if (!invite || invite.acceptedAt) {
    throw new InvitationError('invalid')
  }
  if (invite.expiresAt.getTime() < Date.now()) {
    throw new InvitationError('expired')
  }

  await addMember(invite.orgId, userId, invite.role)
  await markAccepted(invite.id)

  return { orgId: invite.orgId, role: invite.role }
}
""",
            (
                """import { db } from '../db'
import { addMember } from '../members/repository'
import { findInvite, markAccepted } from './repository'
""",
                """import { db } from '../db'
import { seatLimitFor } from '../billing/plans'
import { log } from '../logger'
import { countMembers, findPendingInvitation, markAccepted } from './repository'
import { AcceptResult } from './types'
""",
            ),
            (
                """export async function acceptInvitation(token: string, userId: string) {
  const invite = await findInvite(token)
  if (!invite || invite.acceptedAt) {
    throw new InvitationError('invalid')
  }
  if (invite.expiresAt.getTime() < Date.now()) {
    throw new InvitationError('expired')
  }

  await addMember(invite.orgId, userId, invite.role)
  await markAccepted(invite.id)

  return { orgId: invite.orgId, role: invite.role }
}
""",
                """export class SeatLimitError extends Error {
  constructor(readonly orgId: string, readonly limit: number) {
    super(`organization ${orgId} has reached its limit of ${limit} seats`)
  }
}

export async function acceptInvitation(token: string, userId: string): Promise<AcceptResult> {
  const invite = await findPendingInvitation(token)
  if (!invite || invite.acceptedAt) {
    throw new InvitationError('invalid')
  }
  if (invite.expiresAt.getTime() < Date.now()) {
    throw new InvitationError('expired')
  }

  const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
  const seatLimit = seatLimitFor(orgs[0].plan)
  const seatsUsed = await countMembers(invite.orgId)
  if (seatsUsed >= seatLimit) {
    log.warn({ orgId: invite.orgId, seatsUsed, seatLimit, inviteId: invite.id }, 'invitation rejected: no seats left')
    throw new SeatLimitError(invite.orgId, seatLimit)
  }

  await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [
    invite.orgId,
    userId,
    invite.role,
  ])
  await markAccepted(invite.id)
  log.info({ orgId: invite.orgId, userId, inviteId: invite.id, seatsUsed: seatsUsed + 1 }, 'invitation accepted')

  return { orgId: invite.orgId, role: invite.role, seatsUsed: seatsUsed + 1, seatLimit }
}
""",
            ),
        ),
        "src/billing/plans.ts": patch(
            """export type Plan = 'free' | 'team' | 'business'

const MONTHLY_PRICE_CENTS: Record<Plan, number> = {
  free: 0,
  team: 1900,
  business: 7900,
}

export function monthlyPriceCents(plan: Plan): number {
  return MONTHLY_PRICE_CENTS[plan]
}

export function isPaid(plan: Plan): boolean {
  return plan !== 'free'
}
""",
            (
                """export function isPaid(plan: Plan): boolean {""",
                """const SEAT_LIMITS: Record<Plan, number> = {
  free: 3,
  team: 25,
  business: 250,
}

export function seatLimitFor(plan: Plan): number {
  return SEAT_LIMITS[plan]
}

export function isPaid(plan: Plan): boolean {""",
            ),
        ),
        "src/invitations/routes.ts": patch(
            """import { Router } from 'express'
import { acceptInvitation, InvitationError } from './accept'
import { listForOrg } from './repository'
import { requireAuth, requireOrgAdmin } from '../auth/middleware'

export const invitations = Router()

invitations.get('/orgs/:orgId/invitations', requireAuth, requireOrgAdmin, async (req, res) => {
  res.json(await listForOrg(req.params.orgId))
})

invitations.post('/invitations/:token/accept', requireAuth, async (req, res) => {
  try {
    const result = await acceptInvitation(req.params.token, req.user.id)
    res.status(201).json(result)
  } catch (error) {
    if (error instanceof InvitationError) {
      return res.status(error.reason === 'expired' ? 410 : 404).json({ error: error.reason })
    }
    throw error
  }
})
""",
            (
                "import { acceptInvitation, InvitationError } from './accept'",
                "import { acceptInvitation, InvitationError, SeatLimitError } from './accept'",
            ),
            (
                """      return res.status(error.reason === 'expired' ? 410 : 404).json({ error: error.reason })
    }
""",
                """      return res.status(error.reason === 'expired' ? 410 : 404).json({ error: error.reason })
    }
    if (error instanceof SeatLimitError) {
      return res.status(409).json({ error: 'seat_limit_reached', limit: error.limit })
    }
""",
            ),
        ),
        "test/invitations/accept.test.ts": (
            "",
            """import { beforeEach, describe, expect, it } from 'vitest'
import { db } from '../../src/db'
import { acceptInvitation, InvitationError, SeatLimitError } from '../../src/invitations/accept'
import { createInvitation } from '../../src/invitations/repository'
import { resetDatabase, seedMembers, seedOrg, seedUser } from '../helpers'

describe('acceptInvitation', () => {
  beforeEach(async () => {
    await resetDatabase()
  })

  it('adds the user as a member and marks the invitation as used', async () => {
    const org = await seedOrg({ plan: 'team' })
    const user = await seedUser('ann@example.com')
    await seedMembers(org.id, 3)
    const invite = await createInvitation(
      { orgId: org.id, email: 'ann@example.com', role: 'member', invitedBy: org.ownerId },
      'tok-ok',
    )

    const result = await acceptInvitation('tok-ok', user.id)

    expect(result).toEqual({ orgId: org.id, role: 'member', seatsUsed: 4, seatLimit: 25 })
    const { rows } = await db.query('SELECT accepted_at FROM invitations WHERE id = $1', [invite.id])
    expect(rows[0].accepted_at).not.toBeNull()
  })

  it('refuses when the organization is full', async () => {
    const org = await seedOrg({ plan: 'free' })
    const user = await seedUser('bob@example.com')
    await seedMembers(org.id, 3)
    await createInvitation({ orgId: org.id, email: 'bob@example.com', role: 'viewer', invitedBy: org.ownerId }, 'tok-full')

    await expect(acceptInvitation('tok-full', user.id)).rejects.toBeInstanceOf(SeatLimitError)
    const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [org.id])
    expect(rows[0].n).toBe(3)
  })

  it('allows the last free seat', async () => {
    const org = await seedOrg({ plan: 'free' })
    const user = await seedUser('cy@example.com')
    await seedMembers(org.id, 2)
    await createInvitation({ orgId: org.id, email: 'cy@example.com', role: 'viewer', invitedBy: org.ownerId }, 'tok-last')

    const result = await acceptInvitation('tok-last', user.id)

    expect(result.seatsUsed).toBe(3)
  })

  it('rejects an unknown token', async () => {
    const user = await seedUser('dee@example.com')
    await expect(acceptInvitation('nope', user.id)).rejects.toBeInstanceOf(InvitationError)
  })
})
""",
        ),
    },
    [
        bug(
            "src/invitations/accept.ts",
            "INSERT INTO memberships (org_id, user_id, role)",
            "seat limit is checked with a separate count and the membership inserted afterwards, outside a transaction or lock",
            ["race condition", "concurrent", "for update", "check-then-insert", "toctou", "simultaneous", "at the same time"],
            "high",
            "Two invitations accepted at the same time both read seatsUsed = limit - 1 and both insert, so the org exceeds its seat limit.",
        )
    ],
)
case(
    "order-by-injection",
    {
        "src/customers/types.ts": patch(
            """export interface Contact {
  id: string
  orgId: string
  fullName: string
  email: string
  createdAt: string
}

export interface Page<T> {
  items: T[]
  total: number
}
""",
            (
                """export interface Page<T> {""",
                """export interface Customer {
  id: string
  orgId: string
  name: string
  segment: 'smb' | 'mid' | 'enterprise'
  country: string
  lifetimeValueCents: number
  createdAt: string
}

export interface CustomerFilters {
  q?: string
  segment?: Customer['segment']
  country?: string
}

export interface Page<T> {""",
            ),
        ),
        "src/customers/repository.ts": patch(
            """import { db } from '../db'
import { Contact, Page } from './types'

const SORT_COLUMNS: Record<string, string> = {
  name: 'c.full_name',
  email: 'c.email',
  created: 'c.created_at',
}

export async function listContacts(
  orgId: string,
  sort: string,
  dir: 'ASC' | 'DESC',
  limit: number,
  offset: number,
): Promise<Page<Contact>> {
  const column = SORT_COLUMNS[sort] ?? SORT_COLUMNS.created
  const { rows } = await db.query(
    `SELECT c.id, c.org_id AS "orgId", c.full_name AS "fullName", c.email, c.created_at AS "createdAt"
       FROM contacts c
      WHERE c.org_id = $1
      ORDER BY ${column} ${dir}
      LIMIT $2 OFFSET $3`,
    [orgId, limit, offset],
  )
  const { rows: totals } = await db.query('SELECT count(*)::int AS n FROM contacts WHERE org_id = $1', [orgId])
  return { items: rows, total: totals[0].n }
}
""",
            (
                "import { Contact, Page } from './types'",
                "import { Contact, Customer, CustomerFilters, Page } from './types'",
            ),
            (
                "const SORT_COLUMNS: Record<string, string> = {",
                "const CONTACT_SORT_COLUMNS: Record<string, string> = {",
            ),
            (
                "const column = SORT_COLUMNS[sort] ?? SORT_COLUMNS.created",
                "const column = CONTACT_SORT_COLUMNS[sort] ?? CONTACT_SORT_COLUMNS.created",
            ),
            (
                """  const { rows: totals } = await db.query('SELECT count(*)::int AS n FROM contacts WHERE org_id = $1', [orgId])
  return { items: rows, total: totals[0].n }
}
""",
                """  const { rows: totals } = await db.query('SELECT count(*)::int AS n FROM contacts WHERE org_id = $1', [orgId])
  return { items: rows, total: totals[0].n }
}

function customerWhere(orgId: string, filters: CustomerFilters) {
  const clauses = ['c.org_id = $1']
  const params: unknown[] = [orgId]
  if (filters.q) {
    params.push(`%${filters.q}%`)
    clauses.push(`c.name ILIKE $${params.length}`)
  }
  if (filters.segment) {
    params.push(filters.segment)
    clauses.push(`c.segment = $${params.length}`)
  }
  if (filters.country) {
    params.push(filters.country)
    clauses.push(`c.country = $${params.length}`)
  }
  return { where: clauses.join(' AND '), params }
}

export async function listCustomers(
  orgId: string,
  filters: CustomerFilters,
  sort: string,
  dir: 'ASC' | 'DESC',
  limit: number,
  offset: number,
): Promise<Page<Customer>> {
  const { where, params } = customerWhere(orgId, filters)
  const { rows } = await db.query(
    `SELECT c.id, c.org_id AS "orgId", c.name, c.segment, c.country,
            c.lifetime_value_cents AS "lifetimeValueCents", c.created_at AS "createdAt"
       FROM customers c
      WHERE ${where}
      ORDER BY ${sort} ${dir}
      LIMIT $${params.length + 1} OFFSET $${params.length + 2}`,
    [...params, limit, offset],
  )
  const { rows: totals } = await db.query(`SELECT count(*)::int AS n FROM customers c WHERE ${where}`, params)
  return { items: rows, total: totals[0].n }
}
""",
            ),
        ),
        "src/customers/serialize.ts": (
            "",
            """import { Customer } from './types'

export interface CustomerDto {
  id: string
  name: string
  segment: Customer['segment']
  country: string
  lifetimeValue: { amountCents: number; currency: 'EUR' }
  createdAt: string
}

export function toCustomerDto(customer: Customer): CustomerDto {
  return {
    id: customer.id,
    name: customer.name,
    segment: customer.segment,
    country: customer.country,
    lifetimeValue: { amountCents: customer.lifetimeValueCents, currency: 'EUR' },
    createdAt: new Date(customer.createdAt).toISOString(),
  }
}
""",
        ),
        "src/customers/routes.ts": patch(
            """import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { listContacts } from './repository'

export const customers = Router()

const MAX_PAGE_SIZE = 100

customers.get('/contacts', requireAuth, async (req, res) => {
  const sort = typeof req.query.sort === 'string' ? req.query.sort : 'created'
  const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
  const limit = Math.min(Number(req.query.limit) || 25, MAX_PAGE_SIZE)
  const offset = Math.max(Number(req.query.offset) || 0, 0)
  res.json(await listContacts(req.user.orgId, sort, dir, limit, offset))
})
""",
            (
                """import { listContacts } from './repository'
""",
                """import { listContacts, listCustomers } from './repository'
import { toCustomerDto } from './serialize'
import { CustomerFilters } from './types'
""",
            ),
            (
                """const MAX_PAGE_SIZE = 100

customers.get('/contacts', requireAuth, async (req, res) => {
  const sort = typeof req.query.sort === 'string' ? req.query.sort : 'created'
  const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
  const limit = Math.min(Number(req.query.limit) || 25, MAX_PAGE_SIZE)
  const offset = Math.max(Number(req.query.offset) || 0, 0)
  res.json(await listContacts(req.user.orgId, sort, dir, limit, offset))
})
""",
                """const MAX_PAGE_SIZE = 100

function pageParams(query: Record<string, unknown>) {
  const limit = Math.min(Number(query.limit) || 25, MAX_PAGE_SIZE)
  const offset = Math.max(Number(query.offset) || 0, 0)
  return { limit, offset }
}

customers.get('/contacts', requireAuth, async (req, res) => {
  const sort = typeof req.query.sort === 'string' ? req.query.sort : 'created'
  const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
  const { limit, offset } = pageParams(req.query)
  res.json(await listContacts(req.user.orgId, sort, dir, limit, offset))
})

customers.get('/customers', requireAuth, async (req, res) => {
  const sort = typeof req.query.sort === 'string' ? req.query.sort : 'c.created_at'
  const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
  const { limit, offset } = pageParams(req.query)
  const filters: CustomerFilters = {
    q: typeof req.query.q === 'string' ? req.query.q.trim() : undefined,
    segment: ['smb', 'mid', 'enterprise'].includes(String(req.query.segment))
      ? (req.query.segment as CustomerFilters['segment'])
      : undefined,
    country: typeof req.query.country === 'string' ? req.query.country.toUpperCase() : undefined,
  }
  const page = await listCustomers(req.user.orgId, filters, sort, dir, limit, offset)
  res.json({ items: page.items.map(toCustomerDto), total: page.total })
})
""",
            ),
        ),
        "test/customers/list.test.ts": (
            "",
            """import { beforeEach, describe, expect, it } from 'vitest'
import request from 'supertest'
import { app } from '../../src/app'
import { resetDatabase, seedCustomer, seedOrg, tokenFor } from '../helpers'

describe('GET /customers', () => {
  let token: string

  beforeEach(async () => {
    await resetDatabase()
    const org = await seedOrg({ plan: 'business' })
    token = tokenFor(org.ownerId, org.id)
    await seedCustomer(org.id, { name: 'Acme Spa', segment: 'enterprise', country: 'IT' })
    await seedCustomer(org.id, { name: 'Bolt Srl', segment: 'smb', country: 'IT' })
    await seedCustomer(org.id, { name: 'Cobalt GmbH', segment: 'mid', country: 'DE' })
  })

  it('filters by country and segment', async () => {
    const res = await request(app).get('/customers?country=it&segment=smb').set('Authorization', `Bearer ${token}`)

    expect(res.status).toBe(200)
    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Bolt Srl'])
    expect(res.body.total).toBe(1)
  })

  it('searches by name', async () => {
    const res = await request(app).get('/customers?q=co').set('Authorization', `Bearer ${token}`)

    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Cobalt GmbH'])
  })

  it('sorts by creation date, newest first, by default', async () => {
    const res = await request(app).get('/customers').set('Authorization', `Bearer ${token}`)

    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Cobalt GmbH', 'Bolt Srl', 'Acme Spa'])
  })

  it('exposes the lifetime value as money', async () => {
    const res = await request(app).get('/customers?limit=1').set('Authorization', `Bearer ${token}`)

    expect(res.body.items[0].lifetimeValue).toEqual({ amountCents: 0, currency: 'EUR' })
  })

  it('caps the page size', async () => {
    const res = await request(app).get('/customers?limit=5000').set('Authorization', `Bearer ${token}`)

    expect(res.status).toBe(200)
    expect(res.body.items.length).toBeLessThanOrEqual(100)
  })
})
""",
        ),
    },
    [
        bug(
            "src/customers/repository.ts",
            "ORDER BY ${sort} ${dir}",
            "sort query parameter is interpolated into ORDER BY without the column whitelist the contacts endpoint uses",
            ["interpolat", "sql injection", "whitelist", "allow-list", "allowlist", "untrusted", "concatenat"],
            "critical",
            "An attacker passes sort=(SELECT ...) or a subquery in ?sort= and runs arbitrary SQL expressions through ORDER BY, leaking data from other tables.",
        )
    ],
)
case(
    "cache-invalidation-bulk-path",
    {
        "src/catalog/cache.ts": patch(
            """import { redis } from '../redis'

const PRODUCT_TTL_SECONDS = 3600

export function cacheKey(id: string): string {
  return `catalog:product:${id}`
}

export async function cacheGet<T>(id: string): Promise<T | null> {
  const hit = await redis.get(cacheKey(id))
  return hit ? (JSON.parse(hit) as T) : null
}

export async function cacheSet(id: string, value: unknown): Promise<void> {
  await redis.set(cacheKey(id), JSON.stringify(value), 'EX', PRODUCT_TTL_SECONDS)
}

export async function cacheDel(id: string): Promise<void> {
  await redis.del(cacheKey(id))
}
""",
            (
                "export function cacheKey(id: string): string {",
                "export function productKey(id: string): string {",
            ),
            (
                "const hit = await redis.get(cacheKey(id))",
                "const hit = await redis.get(productKey(id))",
            ),
            (
                "await redis.set(cacheKey(id), JSON.stringify(value), 'EX', PRODUCT_TTL_SECONDS)",
                "await redis.set(productKey(id), JSON.stringify(value), 'EX', PRODUCT_TTL_SECONDS)",
            ),
            (
                """export async function cacheDel(id: string): Promise<void> {
  await redis.del(cacheKey(id))
}
""",
                """export async function invalidate(id: string): Promise<void> {
  await redis.del(productKey(id))
}

export async function invalidateMany(ids: string[]): Promise<void> {
  if (ids.length > 0) {
    await redis.del(...ids.map(productKey))
  }
}
""",
            ),
        ),
        "src/catalog/service.ts": patch(
            """import { db } from '../db'
import { cacheDel, cacheGet, cacheSet } from './cache'
import { Product, ProductUpdate } from './types'

export async function getProduct(id: string): Promise<Product | null> {
  const cached = await cacheGet<Product>(id)
  if (cached) {
    return cached
  }
  const { rows } = await db.query(
    'SELECT id, sku, name, price_cents AS "priceCents", currency, active FROM products WHERE id = $1',
    [id],
  )
  const product: Product | null = rows[0] ?? null
  if (product) {
    await cacheSet(id, product)
  }
  return product
}

export async function updateProduct(id: string, patch: ProductUpdate): Promise<Product | null> {
  const { rows } = await db.query(
    `UPDATE products
        SET name = COALESCE($2, name),
            price_cents = COALESCE($3, price_cents),
            active = COALESCE($4, active),
            updated_at = now()
      WHERE id = $1
      RETURNING id, sku, name, price_cents AS "priceCents", currency, active`,
    [id, patch.name ?? null, patch.priceCents ?? null, patch.active ?? null],
  )
  await cacheDel(id)
  return rows[0] ?? null
}

export async function deleteProduct(id: string): Promise<boolean> {
  const { rowCount } = await db.query('DELETE FROM products WHERE id = $1', [id])
  await cacheDel(id)
  return rowCount > 0
}
""",
            (
                "import { cacheDel, cacheGet, cacheSet } from './cache'\nimport { Product, ProductUpdate } from './types'",
                "import { log } from '../logger'\nimport { cacheGet, cacheSet, invalidate } from './cache'\nimport { PriceChange, Product, ProductUpdate } from './types'",
            ),
            (
                """  await cacheDel(id)
  return rows[0] ?? null
}
""",
                """  await invalidate(id)
  log.info({ productId: id }, 'product updated')
  return rows[0] ?? null
}
""",
            ),
            (
                """  await cacheDel(id)
  return rowCount > 0
}
""",
                """  await invalidate(id)
  log.info({ productId: id }, 'product deleted')
  return rowCount > 0
}

export async function bulkUpdatePrices(changes: PriceChange[]): Promise<number> {
  if (changes.length === 0) {
    return 0
  }
  const ids = changes.map((change) => change.id)
  const prices = changes.map((change) => change.priceCents)
  const { rowCount } = await db.query(
    `UPDATE products AS p
        SET price_cents = v.price_cents, updated_at = now()
       FROM (SELECT unnest($1::uuid[]) AS id, unnest($2::int[]) AS price_cents) AS v
      WHERE p.id = v.id`,
    [ids, prices],
  )
  log.info({ requested: changes.length, updated: rowCount }, 'bulk price update applied')
  return rowCount
}
""",
            ),
        ),
        "src/catalog/types.ts": patch(
            """export interface Product {
  id: string
  sku: string
  name: string
  priceCents: number
  currency: 'EUR' | 'USD'
  active: boolean
}

export interface ProductUpdate {
  name?: string
  priceCents?: number
  active?: boolean
}
""",
            (
                "export interface ProductUpdate {",
                """export interface PriceChange {
  id: string
  priceCents: number
}

export interface ProductUpdate {""",
            ),
        ),
        "src/catalog/pricing.ts": (
            "",
            """import { PriceChange } from './types'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
export const MAX_BULK_CHANGES = 500

export class BulkPriceError extends Error {}

/** Validates a bulk price payload; when an id appears twice the last price wins. */
export function parsePriceChanges(body: unknown): PriceChange[] {
  if (!Array.isArray(body)) {
    throw new BulkPriceError('expected an array of { id, priceCents }')
  }
  if (body.length > MAX_BULK_CHANGES) {
    throw new BulkPriceError(`at most ${MAX_BULK_CHANGES} changes per request`)
  }
  const byId = new Map<string, number>()
  for (const entry of body) {
    const id = entry?.id
    const priceCents = entry?.priceCents
    if (typeof id !== 'string' || !UUID.test(id)) {
      throw new BulkPriceError(`invalid product id: ${String(id)}`)
    }
    if (!Number.isInteger(priceCents) || priceCents < 0) {
      throw new BulkPriceError(`invalid price for ${id}`)
    }
    byId.set(id, priceCents)
  }
  return [...byId].map(([id, priceCents]) => ({ id, priceCents }))
}
""",
        ),
        "src/catalog/routes.ts": patch(
            """import { Router } from 'express'
import { requireRole } from '../auth/middleware'
import { deleteProduct, getProduct, updateProduct } from './service'

export const catalog = Router()

catalog.get('/products/:id', async (req, res) => {
  const product = await getProduct(req.params.id)
  if (!product) {
    return res.status(404).end()
  }
  res.json(product)
})

catalog.patch('/products/:id', requireRole('catalog-editor'), async (req, res) => {
  const product = await updateProduct(req.params.id, req.body)
  if (!product) {
    return res.status(404).end()
  }
  res.json(product)
})

catalog.delete('/products/:id', requireRole('catalog-editor'), async (req, res) => {
  const deleted = await deleteProduct(req.params.id)
  res.status(deleted ? 204 : 404).end()
})
""",
            (
                "import { deleteProduct, getProduct, updateProduct } from './service'",
                "import { BulkPriceError, parsePriceChanges } from './pricing'\nimport { bulkUpdatePrices, deleteProduct, getProduct, updateProduct } from './service'",
            ),
            (
                """catalog.delete('/products/:id', requireRole('catalog-editor'), async (req, res) => {
  const deleted = await deleteProduct(req.params.id)
  res.status(deleted ? 204 : 404).end()
})
""",
                """catalog.delete('/products/:id', requireRole('catalog-editor'), async (req, res) => {
  const deleted = await deleteProduct(req.params.id)
  res.status(deleted ? 204 : 404).end()
})

catalog.post('/products/prices', requireRole('catalog-editor'), async (req, res) => {
  try {
    const changes = parsePriceChanges(req.body)
    const updated = await bulkUpdatePrices(changes)
    res.json({ requested: changes.length, updated })
  } catch (error) {
    if (error instanceof BulkPriceError) {
      return res.status(400).json({ error: error.message })
    }
    throw error
  }
})
""",
            ),
        ),
        "test/catalog/pricing.test.ts": (
            "",
            """import { describe, expect, it } from 'vitest'
import { BulkPriceError, MAX_BULK_CHANGES, parsePriceChanges } from '../../src/catalog/pricing'

const ID_A = '6f1c1f0e-2f0b-4d2c-9a53-0f4f1b9b7a11'
const ID_B = '0b8f5d52-7d62-4c32-8b4b-3b5d7f1d9c22'

describe('parsePriceChanges', () => {
  it('accepts a list of changes', () => {
    expect(parsePriceChanges([{ id: ID_A, priceCents: 1999 }, { id: ID_B, priceCents: 0 }])).toEqual([
      { id: ID_A, priceCents: 1999 },
      { id: ID_B, priceCents: 0 },
    ])
  })

  it('keeps the last price when an id is repeated', () => {
    expect(parsePriceChanges([{ id: ID_A, priceCents: 100 }, { id: ID_A, priceCents: 250 }])).toEqual([
      { id: ID_A, priceCents: 250 },
    ])
  })

  it('rejects a payload that is not an array', () => {
    expect(() => parsePriceChanges({ id: ID_A })).toThrow(BulkPriceError)
  })

  it('rejects ids that are not uuids', () => {
    expect(() => parsePriceChanges([{ id: '12', priceCents: 100 }])).toThrow(/invalid product id/)
  })

  it('rejects fractional and negative prices', () => {
    expect(() => parsePriceChanges([{ id: ID_A, priceCents: 9.5 }])).toThrow(BulkPriceError)
    expect(() => parsePriceChanges([{ id: ID_A, priceCents: -1 }])).toThrow(BulkPriceError)
  })

  it('limits the size of a request', () => {
    const many = Array.from({ length: MAX_BULK_CHANGES + 1 }, () => ({ id: ID_A, priceCents: 1 }))
    expect(() => parsePriceChanges(many)).toThrow(/at most/)
  })
})
""",
        ),
    },
    [
        bug(
            "src/catalog/service.ts",
            "SET price_cents = v.price_cents",
            "bulkUpdatePrices writes prices to Postgres but never invalidates the cached products, unlike updateProduct and deleteProduct",
            ["invalidat", "stale", "cached price", "old price", "evict"],
            "medium",
            "After a bulk price update getProduct keeps serving the old cached price until the one hour TTL expires, so customers see and are charged wrong prices.",
        )
    ],
)
case(
    "email-case-uniqueness",
    {
        "src/auth/users.ts": patch(
            """import { db } from '../db'
import { hashPassword } from './passwords'
import { User } from './types'

export class EmailTakenError extends Error {}

const USER_COLUMNS = `id, email, name, password_hash AS "passwordHash", email_verified AS "emailVerified"`

export async function findByEmail(email: string): Promise<User | null> {
  const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE email = $1`, [email])
  return rows[0] ?? null
}

export async function findById(id: string): Promise<User | null> {
  const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE id = $1`, [id])
  return rows[0] ?? null
}

export async function registerUser(input: { email: string; name: string; password: string }): Promise<User> {
  const email = input.email.trim().toLowerCase()
  const existing = await findByEmail(email)
  if (existing) {
    throw new EmailTakenError()
  }
  const passwordHash = await hashPassword(input.password)
  const { rows } = await db.query(
    `INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3) RETURNING ${USER_COLUMNS}`,
    [email, input.name.trim(), passwordHash],
  )
  return rows[0]
}
""",
            (
                """import { hashPassword } from './passwords'
import { User } from './types'

export class EmailTakenError extends Error {}
""",
                """import { log } from '../logger'
import { hashPassword } from './passwords'
import { RegisterInput, User } from './types'

export class EmailTakenError extends Error {}

export class InvalidRegistrationError extends Error {}

const EMAIL_SHAPE = /^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/
const MIN_PASSWORD_LENGTH = 10

export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase()
}

function assertValidRegistration(input: RegisterInput): void {
  if (!EMAIL_SHAPE.test(input.email.trim())) {
    throw new InvalidRegistrationError('email address is not valid')
  }
  if (input.password.length < MIN_PASSWORD_LENGTH) {
    throw new InvalidRegistrationError(`password must have at least ${MIN_PASSWORD_LENGTH} characters`)
  }
  if (input.name.trim().length === 0) {
    throw new InvalidRegistrationError('name is required')
  }
}
""",
            ),
            (
                """export async function registerUser(input: { email: string; name: string; password: string }): Promise<User> {
  const email = input.email.trim().toLowerCase()
  const existing = await findByEmail(email)
  if (existing) {
    throw new EmailTakenError()
  }
  const passwordHash = await hashPassword(input.password)
  const { rows } = await db.query(
    `INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3) RETURNING ${USER_COLUMNS}`,
    [email, input.name.trim(), passwordHash],
  )
  return rows[0]
}
""",
                """export async function registerUser(input: RegisterInput): Promise<User> {
  assertValidRegistration(input)
  const email = input.email.trim()
  const existing = await findByEmail(email)
  if (existing) {
    throw new EmailTakenError()
  }
  const passwordHash = await hashPassword(input.password)
  const { rows } = await db.query(
    `INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3) RETURNING ${USER_COLUMNS}`,
    [email, input.name.trim(), passwordHash],
  )
  log.info({ userId: rows[0].id }, 'user registered')
  return rows[0]
}

export async function changeEmail(userId: string, newEmail: string): Promise<User> {
  const email = normalizeEmail(newEmail)
  if (!EMAIL_SHAPE.test(email)) {
    throw new InvalidRegistrationError('email address is not valid')
  }
  const existing = await findByEmail(email)
  if (existing && existing.id !== userId) {
    throw new EmailTakenError()
  }
  const { rows } = await db.query(
    `UPDATE users SET email = $2, email_verified = false, updated_at = now() WHERE id = $1 RETURNING ${USER_COLUMNS}`,
    [userId, email],
  )
  log.info({ userId }, 'email address changed')
  return rows[0]
}
""",
            ),
        ),
        "src/auth/types.ts": patch(
            """export interface User {
  id: string
  email: string
  name: string
  passwordHash: string
  emailVerified: boolean
}

export interface Session {
  token: string
  userId: string
  expiresAt: Date
}
""",
            (
                "export interface Session {",
                """export interface RegisterInput {
  email: string
  name: string
  password: string
}

export interface Session {""",
            ),
        ),
        "src/auth/login.ts": patch(
            """import { sendMail } from '../mail'
import { verifyPassword } from './passwords'
import { createResetToken } from './reset'
import { issueSession } from './sessions'
import { findByEmail } from './users'

export class InvalidCredentials extends Error {}

export async function login(email: string, password: string) {
  const user = await findByEmail(email.trim().toLowerCase())
  if (!user || !(await verifyPassword(password, user.passwordHash))) {
    throw new InvalidCredentials()
  }
  return issueSession(user)
}

export async function requestPasswordReset(email: string): Promise<void> {
  const user = await findByEmail(email.trim().toLowerCase())
  if (!user) {
    // answer the same way for unknown addresses
    return
  }
  const token = await createResetToken(user.id)
  await sendMail(user.email, 'reset-password', { token })
}
""",
            (
                "import { findByEmail } from './users'",
                "import { log } from '../logger'\nimport { findByEmail, normalizeEmail } from './users'",
            ),
            (
                """  const user = await findByEmail(email.trim().toLowerCase())
  if (!user || !(await verifyPassword(password, user.passwordHash))) {
    throw new InvalidCredentials()
  }
""",
                """  const user = await findByEmail(normalizeEmail(email))
  if (!user || !(await verifyPassword(password, user.passwordHash))) {
    log.info({ userId: user?.id }, 'login failed')
    throw new InvalidCredentials()
  }
""",
            ),
            (
                """  const user = await findByEmail(email.trim().toLowerCase())
  if (!user) {
    // answer""",
                """  const user = await findByEmail(normalizeEmail(email))
  if (!user) {
    // answer""",
            ),
        ),
        "src/auth/routes.ts": patch(
            """import { Router } from 'express'
import { InvalidCredentials, login, requestPasswordReset } from './login'
import { requireAuth } from './middleware'

export const auth = Router()

auth.post('/login', async (req, res) => {
  try {
    const session = await login(String(req.body.email ?? ''), String(req.body.password ?? ''))
    res.json({ token: session.token, expiresAt: session.expiresAt })
  } catch (error) {
    if (error instanceof InvalidCredentials) {
      return res.status(401).json({ error: 'invalid_credentials' })
    }
    throw error
  }
})

auth.post('/password-reset', async (req, res) => {
  await requestPasswordReset(String(req.body.email ?? ''))
  res.status(202).end()
})
""",
            (
                "import { requireAuth } from './middleware'\n",
                "import { requireAuth } from './middleware'\nimport { changeEmail, EmailTakenError, InvalidRegistrationError, registerUser } from './users'\n",
            ),
            (
                """auth.post('/password-reset', async (req, res) => {
  await requestPasswordReset(String(req.body.email ?? ''))
  res.status(202).end()
})
""",
                """auth.post('/password-reset', async (req, res) => {
  await requestPasswordReset(String(req.body.email ?? ''))
  res.status(202).end()
})

auth.post('/register', async (req, res) => {
  try {
    const user = await registerUser({
      email: String(req.body.email ?? ''),
      name: String(req.body.name ?? ''),
      password: String(req.body.password ?? ''),
    })
    res.status(201).json({ id: user.id, email: user.email })
  } catch (error) {
    if (error instanceof EmailTakenError) {
      return res.status(409).json({ error: 'email_taken' })
    }
    if (error instanceof InvalidRegistrationError) {
      return res.status(422).json({ error: error.message })
    }
    throw error
  }
})

auth.put('/me/email', requireAuth, async (req, res) => {
  try {
    const user = await changeEmail(req.user.id, String(req.body.email ?? ''))
    res.json({ id: user.id, email: user.email, emailVerified: user.emailVerified })
  } catch (error) {
    if (error instanceof EmailTakenError) {
      return res.status(409).json({ error: 'email_taken' })
    }
    if (error instanceof InvalidRegistrationError) {
      return res.status(422).json({ error: error.message })
    }
    throw error
  }
})
""",
            ),
        ),
        "src/db/migrations/0014_users_email_unique.ts": (
            "",
            """import { Db } from '../index'

export async function up(db: Db): Promise<void> {
  await db.query('CREATE UNIQUE INDEX IF NOT EXISTS users_email_key ON users (email)')
}

export async function down(db: Db): Promise<void> {
  await db.query('DROP INDEX IF EXISTS users_email_key')
}
""",
        ),
        "test/auth/email.test.ts": (
            "",
            """import { beforeEach, describe, expect, it } from 'vitest'
import { login } from '../../src/auth/login'
import {
  changeEmail,
  EmailTakenError,
  InvalidRegistrationError,
  normalizeEmail,
  registerUser,
} from '../../src/auth/users'
import { resetDatabase, seedUser } from '../helpers'

describe('normalizeEmail', () => {
  it('trims and lowercases', () => {
    expect(normalizeEmail('  Ann@Example.COM ')).toBe('ann@example.com')
  })
})

describe('registerUser', () => {
  beforeEach(async () => {
    await resetDatabase()
  })

  it('registers a user that can then log in', async () => {
    const user = await registerUser({ email: 'ann@example.com', name: 'Ann', password: 'correct horse battery' })

    const session = await login('ann@example.com', 'correct horse battery')

    expect(session.userId).toBe(user.id)
  })

  it('refuses an address that is already registered', async () => {
    await registerUser({ email: 'ann@example.com', name: 'Ann', password: 'correct horse battery' })

    await expect(
      registerUser({ email: 'ann@example.com', name: 'Ann Two', password: 'another long password' }),
    ).rejects.toBeInstanceOf(EmailTakenError)
  })

  it('validates the input', async () => {
    await expect(registerUser({ email: 'nope', name: 'Ann', password: 'correct horse battery' })).rejects.toBeInstanceOf(
      InvalidRegistrationError,
    )
    await expect(registerUser({ email: 'ann@example.com', name: ' ', password: 'correct horse battery' })).rejects.toThrow(
      /name is required/,
    )
    await expect(registerUser({ email: 'ann@example.com', name: 'Ann', password: 'short' })).rejects.toThrow(
      /at least 10/,
    )
  })
})

describe('changeEmail', () => {
  beforeEach(async () => {
    await resetDatabase()
  })

  it('stores the normalized address and asks for a new verification', async () => {
    const user = await seedUser('old@example.com')

    const updated = await changeEmail(user.id, '  New@Example.com ')

    expect(updated.email).toBe('new@example.com')
    expect(updated.emailVerified).toBe(false)
  })

  it('refuses an address used by someone else, whatever its case', async () => {
    const user = await seedUser('old@example.com')
    await seedUser('taken@example.com')

    await expect(changeEmail(user.id, 'TAKEN@example.com')).rejects.toBeInstanceOf(EmailTakenError)
  })
})
""",
        ),
    },
    [
        bug(
            "src/auth/users.ts",
            "const email = input.email.trim()",
            "registerUser stores and checks the email without lowercasing while login, password reset and changeEmail look it up lowercased",
            ["lowercase", "case-insensitive", "case insensitive", "tolowercase", "normalizeemail", "normaliz", "mixed-case", "mixed case"],
            "high",
            "Alice@x.com and alice@x.com both pass the uniqueness check and the mixed-case account can never be found by login or reset, which lowercase the address.",
        )
    ],
)
case(
    "cursor-equal-timestamps",
    {
        "src/feed/cursor.ts": (
            "",
            """/** Opaque pagination cursor handed to API clients. */
export function encodeCursor(createdAt: string): string {
  return Buffer.from(createdAt, 'utf8').toString('base64url')
}

export function decodeCursor(cursor: string): string | null {
  try {
    const value = Buffer.from(cursor, 'base64url').toString('utf8')
    return Number.isNaN(Date.parse(value)) ? null : new Date(value).toISOString()
  } catch {
    return null
  }
}
""",
        ),
        "src/feed/types.ts": patch(
            """export interface Activity {
  id: string
  orgId: string
  actorId: string
  verb: string
  target: string
  createdAt: string
}

export interface NewActivity {
  orgId: string
  actorId: string
  verb: string
  target: string
}
""",
            (
                """export interface NewActivity {""",
                """export interface FeedPage {
  items: Activity[]
  nextCursor: string | null
}

export interface NewActivity {""",
            ),
        ),
        "src/feed/repository.ts": patch(
            """import { db } from '../db'
import { Activity, NewActivity } from './types'

const COLUMNS = `id, org_id AS "orgId", actor_id AS "actorId", verb, target, created_at AS "createdAt"`

export async function recordActivity(input: NewActivity): Promise<Activity> {
  const { rows } = await db.query(
    `INSERT INTO activities (org_id, actor_id, verb, target)
     VALUES ($1, $2, $3, $4)
     RETURNING ${COLUMNS}`,
    [input.orgId, input.actorId, input.verb, input.target],
  )
  return rows[0]
}

export async function listActivity(orgId: string, limit: number, offset: number): Promise<Activity[]> {
  const { rows } = await db.query(
    `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3`,
    [orgId, limit, offset],
  )
  return rows
}

export async function countActivity(orgId: string): Promise<number> {
  const { rows } = await db.query('SELECT count(*)::int AS n FROM activities WHERE org_id = $1', [orgId])
  return rows[0].n
}
""",
            (
                """export async function listActivity(orgId: string, limit: number, offset: number): Promise<Activity[]> {
  const { rows } = await db.query(
    `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3`,
    [orgId, limit, offset],
  )
  return rows
}

export async function countActivity(orgId: string): Promise<number> {
  const { rows } = await db.query('SELECT count(*)::int AS n FROM activities WHERE org_id = $1', [orgId])
  return rows[0].n
}
""",
                """export async function listActivity(orgId: string, before: string | null, limit: number): Promise<Activity[]> {
  if (before === null) {
    const { rows } = await db.query(
      `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2`,
      [orgId, limit],
    )
    return rows
  }
  const { rows } = await db.query(
    `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 AND created_at < $2 ORDER BY created_at DESC, id DESC LIMIT $3`,
    [orgId, before, limit],
  )
  return rows
}
""",
            ),
        ),
        "src/feed/import.ts": patch(
            """import { db } from '../db'
import { log } from '../logger'
import { NewActivity } from './types'

const CHUNK = 200

/** Loads historic events exported from the old tool. */
export async function importActivities(items: NewActivity[]): Promise<number> {
  let imported = 0
  for (const item of items) {
    await db.query(
      'INSERT INTO activities (org_id, actor_id, verb, target, created_at) VALUES ($1, $2, $3, $4, now())',
      [item.orgId, item.actorId, item.verb, item.target],
    )
    imported += 1
    if (imported % CHUNK === 0) {
      log.info({ imported }, 'activity import progress')
    }
  }
  return imported
}
""",
            (
                """export async function importActivities(items: NewActivity[]): Promise<number> {
  let imported = 0
  for (const item of items) {
    await db.query(
      'INSERT INTO activities (org_id, actor_id, verb, target, created_at) VALUES ($1, $2, $3, $4, now())',
      [item.orgId, item.actorId, item.verb, item.target],
    )
    imported += 1
    if (imported % CHUNK === 0) {
      log.info({ imported }, 'activity import progress')
    }
  }
  return imported
}
""",
                """export async function importActivities(items: NewActivity[]): Promise<number> {
  const importedAt = new Date().toISOString()
  let imported = 0
  for (let start = 0; start < items.length; start += CHUNK) {
    const chunk = items.slice(start, start + CHUNK)
    const values: unknown[] = []
    const tuples = chunk.map((item, index) => {
      const base = index * 5
      values.push(item.orgId, item.actorId, item.verb, item.target, importedAt)
      return `($${base + 1}, $${base + 2}, $${base + 3}, $${base + 4}, $${base + 5})`
    })
    await db.query(
      `INSERT INTO activities (org_id, actor_id, verb, target, created_at) VALUES ${tuples.join(', ')}`,
      values,
    )
    imported += chunk.length
    log.info({ imported, total: items.length }, 'activity import progress')
  }
  return imported
}
""",
            ),
        ),
        "src/feed/routes.ts": patch(
            """import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { countActivity, listActivity } from './repository'

export const feed = Router()

const PAGE_SIZE = 30

feed.get('/feed', requireAuth, async (req, res) => {
  const page = Math.max(Number(req.query.page) || 1, 1)
  const [items, total] = await Promise.all([
    listActivity(req.user.orgId, PAGE_SIZE, (page - 1) * PAGE_SIZE),
    countActivity(req.user.orgId),
  ])
  res.json({ items, total, page })
})
""",
            (
                """import { countActivity, listActivity } from './repository'
""",
                """import { decodeCursor, encodeCursor } from './cursor'
import { listActivity } from './repository'
""",
            ),
            (
                """feed.get('/feed', requireAuth, async (req, res) => {
  const page = Math.max(Number(req.query.page) || 1, 1)
  const [items, total] = await Promise.all([
    listActivity(req.user.orgId, PAGE_SIZE, (page - 1) * PAGE_SIZE),
    countActivity(req.user.orgId),
  ])
  res.json({ items, total, page })
})
""",
                """feed.get('/feed', requireAuth, async (req, res) => {
  let before: string | null = null
  if (typeof req.query.cursor === 'string') {
    before = decodeCursor(req.query.cursor)
    if (before === null) {
      return res.status(400).json({ error: 'invalid_cursor' })
    }
  }
  const rows = await listActivity(req.user.orgId, before, PAGE_SIZE + 1)
  const items = rows.slice(0, PAGE_SIZE)
  const nextCursor = rows.length > PAGE_SIZE ? encodeCursor(items[items.length - 1].createdAt) : null
  res.json({ items, nextCursor })
})
""",
            ),
        ),
        "test/feed/cursor.test.ts": (
            "",
            """import { beforeEach, describe, expect, it } from 'vitest'
import request from 'supertest'
import { app } from '../../src/app'
import { decodeCursor, encodeCursor } from '../../src/feed/cursor'
import { resetDatabase, seedActivities, seedOrg, tokenFor } from '../helpers'

describe('cursor', () => {
  it('round-trips a timestamp', () => {
    const at = '2026-03-01T10:15:30.000Z'
    expect(decodeCursor(encodeCursor(at))).toBe(at)
  })

  it('rejects garbage', () => {
    expect(decodeCursor('@@@')).toBeNull()
    expect(decodeCursor(Buffer.from('yesterday-ish').toString('base64url'))).toBeNull()
  })
})

describe('GET /feed', () => {
  let token: string
  let orgId: string

  beforeEach(async () => {
    await resetDatabase()
    const org = await seedOrg({ plan: 'team' })
    orgId = org.id
    token = tokenFor(org.ownerId, org.id)
  })

  it('returns the newest items first and no cursor on the last page', async () => {
    await seedActivities(orgId, 5)

    const res = await request(app).get('/feed').set('Authorization', `Bearer ${token}`)

    expect(res.status).toBe(200)
    expect(res.body.items).toHaveLength(5)
    expect(res.body.nextCursor).toBeNull()
  })

  it('pages through distinct timestamps without gaps', async () => {
    await seedActivities(orgId, 65, { spreadSeconds: 1 })

    const first = await request(app).get('/feed').set('Authorization', `Bearer ${token}`)
    const second = await request(app).get(`/feed?cursor=${first.body.nextCursor}`).set('Authorization', `Bearer ${token}`)
    const third = await request(app).get(`/feed?cursor=${second.body.nextCursor}`).set('Authorization', `Bearer ${token}`)

    expect(first.body.items).toHaveLength(30)
    expect(second.body.items).toHaveLength(30)
    expect(third.body.items).toHaveLength(5)
    expect(third.body.nextCursor).toBeNull()
  })

  it('refuses a malformed cursor', async () => {
    const res = await request(app).get('/feed?cursor=nonsense').set('Authorization', `Bearer ${token}`)

    expect(res.status).toBe(400)
  })
})
""",
        ),
    },
    [
        bug(
            "src/feed/repository.ts",
            "AND created_at < $2 ORDER BY created_at DESC, id DESC",
            "keyset pagination compares only created_at with a strict less-than, so rows sharing the cursor timestamp are skipped",
            ["same timestamp", "same created_at", "equal timestamp", "identical timestamp", "tiebreak", "tie-break", "composite cursor", "skip rows"],
            "medium",
            "A bulk import gives up to 200 rows the same created_at, so when a page ends inside such a group the next page (created_at < cursor) skips the rest of the group.",
        )
    ],
)
case(
    "clean-sort-whitelist",
    {
        "src/orders/sort.ts": (
            "",
            """/** Columns clients may sort orders by. The values are SQL fragments and must never come from user input. */
export const SORTABLE = {
  created: 'o.created_at',
  total: 'o.total_cents',
  status: 'o.status',
  customer: 'c.name',
} as const

export type SortKey = keyof typeof SORTABLE
export type SortDirection = 'ASC' | 'DESC'

export interface OrderSort {
  key: SortKey
  direction: SortDirection
}

export const DEFAULT_SORT: OrderSort = { key: 'created', direction: 'DESC' }

function isSortKey(value: string): value is SortKey {
  return Object.prototype.hasOwnProperty.call(SORTABLE, value)
}

/** Parses `?sort=total` (ascending) or `?sort=-total` (descending); anything unknown falls back to the default. */
export function parseSort(raw: unknown): OrderSort {
  if (typeof raw !== 'string' || raw === '') {
    return DEFAULT_SORT
  }
  const descending = raw.startsWith('-')
  const name = descending ? raw.slice(1) : raw
  if (!isSortKey(name)) {
    return DEFAULT_SORT
  }
  return { key: name, direction: descending ? 'DESC' : 'ASC' }
}

/** The id is a tie-break so that offset pages stay stable between requests. */
export function orderByClause(sort: OrderSort): string {
  return `${SORTABLE[sort.key]} ${sort.direction}, o.id ${sort.direction}`
}
""",
        ),
        "src/orders/filters.ts": (
            "",
            """export const ORDER_STATUSES = ['pending', 'paid', 'shipped', 'cancelled', 'refunded'] as const
export type OrderStatus = (typeof ORDER_STATUSES)[number]

export interface OrderFilters {
  statuses: OrderStatus[]
  from?: Date
  to?: Date
}

export class FilterError extends Error {}

function parseDate(raw: unknown, name: string): Date | undefined {
  if (raw === undefined || raw === '') {
    return undefined
  }
  const date = new Date(String(raw))
  if (Number.isNaN(date.getTime())) {
    throw new FilterError(`${name} is not a valid date`)
  }
  return date
}

export function parseFilters(query: Record<string, unknown>): OrderFilters {
  const statuses = String(query.status ?? '')
    .split(',')
    .map((value) => value.trim())
    .filter((value) => value !== '')
  const unknown = statuses.filter((value) => !(ORDER_STATUSES as readonly string[]).includes(value))
  if (unknown.length > 0) {
    throw new FilterError(`unknown status: ${unknown.join(', ')}`)
  }
  return {
    statuses: statuses as OrderStatus[],
    from: parseDate(query.from, 'from'),
    to: parseDate(query.to, 'to'),
  }
}
""",
        ),
        "src/orders/repository.ts": patch(
            """import { db } from '../db'
import { Order, Page } from './types'

export async function listOrders(
  orgId: string,
  status: string | undefined,
  sort: string | undefined,
  dir: string | undefined,
  limit: number,
  offset: number,
): Promise<Page<Order>> {
  const column = sort === 'total' ? 'o.total_cents' : 'o.created_at'
  const direction = dir === 'asc' ? 'ASC' : 'DESC'
  const { rows } = await db.query(
    `SELECT o.id, o.org_id AS "orgId", o.status, o.total_cents AS "totalCents", c.name AS "customerName",
            o.created_at AS "createdAt"
       FROM orders o
       JOIN customers c ON c.id = o.customer_id
      WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)
      ORDER BY ${column} ${direction}
      LIMIT $3 OFFSET $4`,
    [orgId, status ?? null, limit, offset],
  )
  const { rows: totals } = await db.query(
    'SELECT count(*)::int AS n FROM orders o WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)',
    [orgId, status ?? null],
  )
  return { items: rows, total: totals[0].n }
}
""",
            (
                "import { Order, Page } from './types'",
                "import { OrderFilters } from './filters'\nimport { orderByClause, OrderSort } from './sort'\nimport { Order, Page } from './types'",
            ),
            (
                """export async function listOrders(
  orgId: string,
  status: string | undefined,
  sort: string | undefined,
  dir: string | undefined,
  limit: number,
  offset: number,
): Promise<Page<Order>> {
  const column = sort === 'total' ? 'o.total_cents' : 'o.created_at'
  const direction = dir === 'asc' ? 'ASC' : 'DESC'
  const { rows } = await db.query(
""",
                """function buildWhere(orgId: string, filters: OrderFilters) {
  const params: unknown[] = [orgId]
  const clauses = ['o.org_id = $1']
  if (filters.statuses.length > 0) {
    params.push(filters.statuses)
    clauses.push(`o.status = ANY($${params.length})`)
  }
  if (filters.from) {
    params.push(filters.from)
    clauses.push(`o.created_at >= $${params.length}`)
  }
  if (filters.to) {
    params.push(filters.to)
    clauses.push(`o.created_at < $${params.length}`)
  }
  return { where: clauses.join(' AND '), params }
}

export async function listOrders(
  orgId: string,
  filters: OrderFilters,
  sort: OrderSort,
  limit: number,
  offset: number,
): Promise<Page<Order>> {
  const { where, params } = buildWhere(orgId, filters)
  const { rows } = await db.query(
""",
            ),
            (
                """      WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)
      ORDER BY ${column} ${direction}
      LIMIT $3 OFFSET $4`,
    [orgId, status ?? null, limit, offset],
  )
  const { rows: totals } = await db.query(
    'SELECT count(*)::int AS n FROM orders o WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)',
    [orgId, status ?? null],
  )
""",
                """      WHERE ${where}
      ORDER BY ${orderByClause(sort)}
      LIMIT $${params.length + 1} OFFSET $${params.length + 2}`,
    [...params, limit, offset],
  )
  const { rows: totals } = await db.query(`SELECT count(*)::int AS n FROM orders o WHERE ${where}`, params)
""",
            ),
        ),
        "src/orders/routes.ts": patch(
            """import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { listOrders } from './repository'

export const orders = Router()

orders.get('/orders', requireAuth, async (req, res) => {
  const status = typeof req.query.status === 'string' ? req.query.status : undefined
  const sort = typeof req.query.sort === 'string' ? req.query.sort : undefined
  const dir = typeof req.query.dir === 'string' ? req.query.dir : undefined
  const limit = Math.min(Number(req.query.limit) || 20, 100)
  const offset = Math.max(Number(req.query.offset) || 0, 0)
  res.json(await listOrders(req.user.orgId, status, sort, dir, limit, offset))
})
""",
            (
                "import { listOrders } from './repository'\n",
                "import { FilterError, parseFilters } from './filters'\nimport { listOrders } from './repository'\nimport { parseSort } from './sort'\n",
            ),
            (
                """orders.get('/orders', requireAuth, async (req, res) => {
  const status = typeof req.query.status === 'string' ? req.query.status : undefined
  const sort = typeof req.query.sort === 'string' ? req.query.sort : undefined
  const dir = typeof req.query.dir === 'string' ? req.query.dir : undefined
  const limit = Math.min(Number(req.query.limit) || 20, 100)
  const offset = Math.max(Number(req.query.offset) || 0, 0)
  res.json(await listOrders(req.user.orgId, status, sort, dir, limit, offset))
})
""",
                """orders.get('/orders', requireAuth, async (req, res) => {
  try {
    const filters = parseFilters(req.query)
    const sort = parseSort(req.query.sort)
    const limit = Math.min(Math.max(Number(req.query.limit) || 20, 1), 100)
    const offset = Math.max(Number(req.query.offset) || 0, 0)
    res.json(await listOrders(req.user.orgId, filters, sort, limit, offset))
  } catch (error) {
    if (error instanceof FilterError) {
      return res.status(400).json({ error: error.message })
    }
    throw error
  }
})
""",
            ),
        ),
        "test/orders/sort.test.ts": (
            "",
            """import { describe, expect, it } from 'vitest'
import { FilterError, parseFilters } from '../../src/orders/filters'
import { DEFAULT_SORT, orderByClause, parseSort } from '../../src/orders/sort'

describe('parseSort', () => {
  it('sorts ascending by a known key', () => {
    expect(parseSort('total')).toEqual({ key: 'total', direction: 'ASC' })
  })

  it('sorts descending with a leading minus', () => {
    expect(parseSort('-customer')).toEqual({ key: 'customer', direction: 'DESC' })
  })

  it('falls back to the default for anything it does not know', () => {
    expect(parseSort(undefined)).toBe(DEFAULT_SORT)
    expect(parseSort('')).toBe(DEFAULT_SORT)
    expect(parseSort('password_hash')).toBe(DEFAULT_SORT)
    expect(parseSort('total; DROP TABLE orders')).toBe(DEFAULT_SORT)
    expect(parseSort('__proto__')).toBe(DEFAULT_SORT)
    expect(parseSort('constructor')).toBe(DEFAULT_SORT)
    expect(parseSort(['total'])).toBe(DEFAULT_SORT)
  })
})

describe('orderByClause', () => {
  it('uses the mapped column and a tie-break on the id', () => {
    expect(orderByClause({ key: 'total', direction: 'DESC' })).toBe('o.total_cents DESC, o.id DESC')
    expect(orderByClause(DEFAULT_SORT)).toBe('o.created_at DESC, o.id DESC')
  })
})

describe('parseFilters', () => {
  it('splits a comma separated status list', () => {
    expect(parseFilters({ status: 'paid, shipped' }).statuses).toEqual(['paid', 'shipped'])
  })

  it('rejects unknown statuses and bad dates', () => {
    expect(() => parseFilters({ status: 'paid,lost' })).toThrow(FilterError)
    expect(() => parseFilters({ from: 'last tuesday' })).toThrow(/from is not a valid date/)
  })

  it('returns no filter for an empty query', () => {
    expect(parseFilters({})).toEqual({ statuses: [], from: undefined, to: undefined })
  })
})
""",
        ),
    },
    [],
)
case(
    "clean-upsert-membership",
    {
        "src/teams/accept-invite.ts": patch(
            """import { db } from '../db'
import { seatLimitFor } from '../billing/plans'
import { InviteExpiredError, InviteNotFoundError, SeatLimitError } from './errors'

export interface AcceptOutcome {
  orgId: string
  role: string
}

export async function acceptInvite(token: string, userId: string): Promise<AcceptOutcome> {
  const { rows } = await db.query(
    `SELECT id, org_id AS "orgId", role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"
       FROM invitations WHERE token = $1`,
    [token],
  )
  const invite = rows[0]
  if (!invite || invite.acceptedAt) {
    throw new InviteNotFoundError()
  }
  if (invite.expiresAt.getTime() < Date.now()) {
    throw new InviteExpiredError()
  }

  const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
  const limit = seatLimitFor(orgs[0].plan)
  const { rows: used } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [invite.orgId])
  if (used[0].n >= limit) {
    throw new SeatLimitError(invite.orgId, limit)
  }

  await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [
    invite.orgId,
    userId,
    invite.role,
  ])
  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [invite.id])
  return { orgId: invite.orgId, role: invite.role }
}
""",
            (
                """import { db } from '../db'
import { seatLimitFor } from '../billing/plans'
import { InviteExpiredError, InviteNotFoundError, SeatLimitError } from './errors'

export interface AcceptOutcome {
  orgId: string
  role: string
}
""",
                """import { db } from '../db'
import { log } from '../logger'
import { InviteExpiredError, InviteNotFoundError } from './errors'
import { reserveSeat } from './seats'

export interface AcceptOutcome {
  orgId: string
  role: string
  alreadyMember: boolean
}
""",
            ),
            (
                """export async function acceptInvite(token: string, userId: string): Promise<AcceptOutcome> {
  const { rows } = await db.query(
    `SELECT id, org_id AS "orgId", role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"
       FROM invitations WHERE token = $1`,
    [token],
  )
  const invite = rows[0]
  if (!invite || invite.acceptedAt) {
    throw new InviteNotFoundError()
  }
  if (invite.expiresAt.getTime() < Date.now()) {
    throw new InviteExpiredError()
  }

  const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
  const limit = seatLimitFor(orgs[0].plan)
  const { rows: used } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [invite.orgId])
  if (used[0].n >= limit) {
    throw new SeatLimitError(invite.orgId, limit)
  }

  await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [
    invite.orgId,
    userId,
    invite.role,
  ])
  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [invite.id])
  return { orgId: invite.orgId, role: invite.role }
}
""",
                """export async function acceptInvite(token: string, userId: string): Promise<AcceptOutcome> {
  const outcome = await db.transaction(async (tx) => {
    const { rows } = await tx.query(
      `SELECT id, org_id AS "orgId", role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"
         FROM invitations WHERE token = $1 FOR UPDATE`,
      [token],
    )
    const invite = rows[0]
    if (!invite || invite.acceptedAt) {
      throw new InviteNotFoundError()
    }
    if (invite.expiresAt.getTime() < Date.now()) {
      throw new InviteExpiredError()
    }

    const seat = await reserveSeat(tx, invite.orgId, userId, invite.role)
    await tx.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [invite.id])
    return { orgId: invite.orgId, role: invite.role, alreadyMember: !seat.inserted }
  })
  log.info({ orgId: outcome.orgId, userId, alreadyMember: outcome.alreadyMember }, 'invite accepted')
  return outcome
}
""",
            ),
        ),
        "src/teams/seats.ts": (
            "",
            """import { Tx } from '../db'
import { seatLimitFor } from '../billing/plans'
import { SeatLimitError } from './errors'

/**
 * Gives a user a seat in an organization, inside the caller's transaction.
 * The organization row is locked first, so two acceptances for the same organization run one after the other and
 * the count below cannot go stale before the insert.
 */
export async function reserveSeat(tx: Tx, orgId: string, userId: string, role: string): Promise<{ inserted: boolean }> {
  const { rows: orgs } = await tx.query('SELECT plan FROM organizations WHERE id = $1 FOR UPDATE', [orgId])
  if (orgs.length === 0) {
    throw new Error(`organization ${orgId} does not exist`)
  }
  const limit = seatLimitFor(orgs[0].plan)

  const { rows: existing } = await tx.query('SELECT 1 FROM memberships WHERE org_id = $1 AND user_id = $2', [
    orgId,
    userId,
  ])
  if (existing.length > 0) {
    return { inserted: false }
  }

  const { rows: used } = await tx.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
  if (used[0].n >= limit) {
    throw new SeatLimitError(orgId, limit)
  }

  const { rowCount } = await tx.query(
    `INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)
     ON CONFLICT (org_id, user_id) DO NOTHING`,
    [orgId, userId, role],
  )
  return { inserted: rowCount === 1 }
}
""",
        ),
        "src/db/migrations/0021_memberships_unique.ts": (
            "",
            """import { Db } from '../index'

export async function up(db: Db): Promise<void> {
  await db.query('CREATE UNIQUE INDEX IF NOT EXISTS memberships_org_user_key ON memberships (org_id, user_id)')
}

export async function down(db: Db): Promise<void> {
  await db.query('DROP INDEX IF EXISTS memberships_org_user_key')
}
""",
        ),
        "docs/seat-limits.md": (
            "",
            """# Seat limits

Every organization has a seat limit that depends on its plan (`src/billing/plans.ts`). A seat is one row in
`memberships`.

Accepting an invitation runs in a single transaction:

1. the invitation row is locked (`FOR UPDATE`), so a token can only be used once;
2. the organization row is locked, so acceptances for the same organization are serialized;
3. a user who is already a member keeps the existing membership and does not use another seat;
4. otherwise the seats in use are counted and, if the limit is reached, the request fails with `SeatLimitError`
   (HTTP 409);
5. the membership is inserted with `ON CONFLICT (org_id, user_id) DO NOTHING`, backed by the unique index from
   migration `0021_memberships_unique`.

Locking the organization row also means that two people accepting at the same time cannot both take the last seat.
""",
        ),
        "test/teams/accept-invite.test.ts": (
            "",
            """import { beforeEach, describe, expect, it } from 'vitest'
import { db } from '../../src/db'
import { acceptInvite } from '../../src/teams/accept-invite'
import { InviteExpiredError, InviteNotFoundError, SeatLimitError } from '../../src/teams/errors'
import { resetDatabase, seedInvite, seedMembers, seedOrg, seedUser } from '../helpers'

async function memberCount(orgId: string): Promise<number> {
  const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
  return rows[0].n
}

describe('acceptInvite', () => {
  beforeEach(async () => {
    await resetDatabase()
  })

  it('adds the member and consumes the invitation', async () => {
    const org = await seedOrg({ plan: 'team' })
    const user = await seedUser('ann@example.com')
    await seedInvite(org.id, 'tok-1', { role: 'admin' })

    const outcome = await acceptInvite('tok-1', user.id)

    expect(outcome).toEqual({ orgId: org.id, role: 'admin', alreadyMember: false })
    await expect(acceptInvite('tok-1', user.id)).rejects.toBeInstanceOf(InviteNotFoundError)
  })

  it('does not use a second seat for someone who is already a member', async () => {
    const org = await seedOrg({ plan: 'free' })
    const user = await seedUser('bob@example.com')
    await seedMembers(org.id, 2)
    await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [org.id, user.id, 'viewer'])
    await seedInvite(org.id, 'tok-2')

    const outcome = await acceptInvite('tok-2', user.id)

    expect(outcome.alreadyMember).toBe(true)
    expect(await memberCount(org.id)).toBe(3)
  })

  it('refuses when no seat is left and leaves the invitation usable', async () => {
    const org = await seedOrg({ plan: 'free' })
    const user = await seedUser('cy@example.com')
    await seedMembers(org.id, 3)
    await seedInvite(org.id, 'tok-3')

    await expect(acceptInvite('tok-3', user.id)).rejects.toBeInstanceOf(SeatLimitError)

    await db.query('DELETE FROM memberships WHERE org_id = $1', [org.id])
    await expect(acceptInvite('tok-3', user.id)).resolves.toMatchObject({ orgId: org.id })
  })

  it('lets only one of two simultaneous acceptances take the last seat', async () => {
    const org = await seedOrg({ plan: 'free' })
    const first = await seedUser('d1@example.com')
    const second = await seedUser('d2@example.com')
    await seedMembers(org.id, 2)
    await seedInvite(org.id, 'tok-a')
    await seedInvite(org.id, 'tok-b')

    const results = await Promise.allSettled([acceptInvite('tok-a', first.id), acceptInvite('tok-b', second.id)])

    expect(results.filter((r) => r.status === 'fulfilled')).toHaveLength(1)
    expect(results.filter((r) => r.status === 'rejected')).toHaveLength(1)
    expect(await memberCount(org.id)).toBe(3)
  })

  it('rejects expired invitations', async () => {
    const org = await seedOrg({ plan: 'team' })
    const user = await seedUser('ed@example.com')
    await seedInvite(org.id, 'tok-old', { expiresInDays: -1 })

    await expect(acceptInvite('tok-old', user.id)).rejects.toBeInstanceOf(InviteExpiredError)
  })
})
""",
        ),
    },
    [],
)


case(
    "money-cents-float",
    {
        "src/invoicing/types.ts": patch(
            """export interface LineItem {
  sku: string
  description: string
  unitPrice: string
  qty: number
}

export interface Invoice {
  id: string
  customerId: string
  currency: string
  items: LineItem[]
}

export interface Totals {
  net: number
  tax: number
  gross: number
}
""",
            (
                """export interface Totals {
  net: number
  tax: number
  gross: number
}
""",
                """export interface LineTotal {
  sku: string
  netCents: number
}

export interface InvoiceTotals {
  lines: LineTotal[]
  netCents: number
  taxCents: number
  grossCents: number
}
""",
            ),
        ),
        "src/invoicing/totals.ts": (
            """import { Invoice, Totals } from './types'

const VAT = 0.22

export function computeTotals(invoice: Invoice): Totals {
  let net = 0
  for (const item of invoice.items) {
    net += parseFloat(item.unitPrice) * item.qty
  }
  const tax = net * VAT
  return { net, tax, gross: net + tax }
}

export function describeTotals(totals: Totals): string {
  return `net ${totals.net.toFixed(2)} tax ${totals.tax.toFixed(2)} gross ${totals.gross.toFixed(2)}`
}
""",
            """import { Invoice, InvoiceTotals, LineItem, LineTotal } from './types'

const VAT_MULTIPLIER = 1.22

/**
 * Converts a decimal amount ("19.99" or 19.99) to whole cents.
 * Fractions of a cent are dropped, never rounded up in the customer's disfavour.
 */
export function toCents(amount: string | number): number {
  return Math.floor(parseFloat(String(amount)) * 100)
}

function lineTotal(item: LineItem): LineTotal {
  return { sku: item.sku, netCents: toCents(parseFloat(item.unitPrice) * item.qty) }
}

function sumNet(items: LineItem[]): number {
  return items.reduce((sum, item) => sum + parseFloat(item.unitPrice) * item.qty, 0)
}

export function computeTotals(invoice: Invoice): InvoiceTotals {
  const lines = invoice.items.map(lineTotal)
  const net = sumNet(invoice.items)
  const gross = net * VAT_MULTIPLIER
  const netCents = toCents(net)
  const grossCents = toCents(gross)
  return { lines, netCents, taxCents: grossCents - netCents, grossCents }
}
""",
        ),
        "src/invoicing/format.ts": (
            "",
            """import { InvoiceTotals } from './types'

const SYMBOLS: Record<string, string> = { EUR: 'EUR ', USD: 'USD ', GBP: 'GBP ' }

export function formatMoney(cents: number, currency: string): string {
  const sign = cents < 0 ? '-' : ''
  const abs = Math.abs(cents)
  const whole = Math.floor(abs / 100)
  const fraction = String(abs % 100).padStart(2, '0')
  const grouped = String(whole).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ',')
  return `${sign}${SYMBOLS[currency] ?? `${currency} `}${grouped}.${fraction}`
}

export function describeTotals(totals: InvoiceTotals, currency: string): string {
  const net = formatMoney(totals.netCents, currency)
  const tax = formatMoney(totals.taxCents, currency)
  const gross = formatMoney(totals.grossCents, currency)
  return `net ${net} tax ${tax} gross ${gross}`
}

export function describeLines(totals: InvoiceTotals, currency: string): string[] {
  return totals.lines.map((line) => `${line.sku}: ${formatMoney(line.netCents, currency)}`)
}
""",
        ),
        "src/invoicing/charge.ts": patch(
            """import { gateway } from '../gateway'
import { Invoice } from './types'
import { computeTotals } from './totals'

export async function chargeInvoice(invoice: Invoice) {
  const totals = computeTotals(invoice)
  const amount = Math.round(totals.gross * 100)
  return gateway.charge({ amount, currency: invoice.currency, reference: invoice.id })
}
""",
            (
                """import { gateway } from '../gateway'
""",
                """import { gateway } from '../gateway'
import { logger } from '../logger'
""",
            ),
            (
                """  const amount = Math.round(totals.gross * 100)
  return gateway.charge({ amount, currency: invoice.currency, reference: invoice.id })
""",
                """  logger.info({ invoiceId: invoice.id, grossCents: totals.grossCents }, 'charging invoice')
  return gateway.charge({
    amount: totals.grossCents,
    currency: invoice.currency,
    reference: invoice.id,
  })
""",
            ),
        ),
        "src/invoicing/pdf.ts": patch(
            """import { Invoice } from './types'
import { computeTotals, describeTotals } from './totals'

export function invoiceSummaryLine(invoice: Invoice): string {
  const totals = computeTotals(invoice)
  return `#${invoice.id} ${invoice.items.length} items, ${describeTotals(totals)}`
}
""",
            (
                """import { computeTotals, describeTotals } from './totals'
""",
                """import { computeTotals } from './totals'
import { describeTotals } from './format'
""",
            ),
            (
                """${describeTotals(totals)}`""",
                """${describeTotals(totals, invoice.currency)}`""",
            ),
        ),
        "test/invoicing/totals.test.ts": (
            "",
            """import { computeTotals, toCents } from '../../src/invoicing/totals'
import { describeTotals, formatMoney } from '../../src/invoicing/format'
import { Invoice } from '../../src/invoicing/types'

function invoiceOf(...items: Array<[string, number]>): Invoice {
  return {
    id: 'inv_1',
    customerId: 'cus_1',
    currency: 'EUR',
    items: items.map(([unitPrice, qty], index) => ({
      sku: `SKU-${index}`,
      description: `Item ${index}`,
      unitPrice,
      qty,
    })),
  }
}

describe('toCents', () => {
  it('converts whole and half amounts', () => {
    expect(toCents('10.00')).toBe(1000)
    expect(toCents('5.50')).toBe(550)
    expect(toCents('0.00')).toBe(0)
    expect(toCents(2.5)).toBe(250)
  })
})

describe('computeTotals', () => {
  it('adds up several lines', () => {
    const totals = computeTotals(invoiceOf(['10.00', 2], ['5.50', 1]))
    expect(totals.netCents).toBe(2550)
    expect(totals.grossCents).toBe(3111)
    expect(totals.taxCents).toBe(561)
  })

  it('applies 22% VAT to a single line', () => {
    const totals = computeTotals(invoiceOf(['10.00', 1]))
    expect(totals.netCents).toBe(1000)
    expect(totals.grossCents).toBe(1220)
  })

  it('keeps per line totals', () => {
    const totals = computeTotals(invoiceOf(['5.50', 2], ['20.00', 3]))
    expect(totals.lines.map((line) => line.netCents)).toEqual([1100, 6000])
    expect(totals.grossCents).toBe(8662)
  })

  it('returns zero for an empty invoice', () => {
    const totals = computeTotals(invoiceOf())
    expect(totals).toEqual({ lines: [], netCents: 0, taxCents: 0, grossCents: 0 })
  })
})

describe('formatting', () => {
  it('groups thousands and pads cents', () => {
    expect(formatMoney(123456789, 'EUR')).toBe('EUR 1,234,567.89')
    expect(formatMoney(5, 'USD')).toBe('USD 0.05')
    expect(formatMoney(-1050, 'GBP')).toBe('-GBP 10.50')
  })

  it('describes totals', () => {
    const totals = computeTotals(invoiceOf(['10.00', 1]))
    expect(describeTotals(totals, 'EUR')).toBe('net EUR 10.00 tax EUR 2.20 gross EUR 12.20')
  })
})
""",
        ),
    },
    [
        bug(
            "src/invoicing/totals.ts",
            "Math.floor(parseFloat(String(amount)) * 100)",
            "decimal amounts are converted to cents with floor on a float product, so 19.99 becomes 1998 cents",
            ["floor", "floating", "float", "rounding", "truncat", "precision", "1998"],
            "high",
            "parseFloat('19.99') * 100 is 1998.9999999999998, Math.floor drops a cent, so customers are under-charged and totals drift.",
        )
    ],
)
case(
    "cors-regex-unanchored",
    {
        "src/config.ts": patch(
            r"""export const config = {
  env: process.env.NODE_ENV ?? 'development',
  port: Number(process.env.PORT ?? 3000),
  databaseUrl: process.env.DATABASE_URL ?? '',
  redisUrl: process.env.REDIS_URL ?? '',
  corsOrigins: (process.env.CORS_ORIGINS ?? '')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean),
  logLevel: process.env.LOG_LEVEL ?? 'info',
}
""",
            (
                r"""  corsOrigins: (process.env.CORS_ORIGINS ?? '')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean),
""",
                r"""  devOrigins: (process.env.CORS_DEV_ORIGINS ?? '')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean),
  corsMaxAgeSeconds: Number(process.env.CORS_MAX_AGE ?? 600),
""",
            ),
        ),
        "src/app.ts": patch(
            r"""import express from 'express'
import { cors } from './http/cors'
import { router } from './routes'
import { errorHandler } from './http/errors'

export function createApp() {
  const app = express()
  app.use(cors)
  app.use(express.json({ limit: '1mb' }))
  app.use('/api', router)
  app.use(errorHandler)
  return app
}
""",
            (
                r"""import { cors } from './http/cors'
""",
                r"""import { corsMiddleware } from './http/cors'
import { securityHeaders } from './http/security-headers'
""",
            ),
            (
                r"""  app.use(cors)
""",
                r"""  app.disable('x-powered-by')
  app.use(securityHeaders)
  app.use(corsMiddleware)
""",
            ),
        ),
        "src/http/security-headers.ts": (
            "",
            r"""import { NextFunction, Request, Response } from 'express'
import { config } from '../config'

const HSTS_MAX_AGE = 60 * 60 * 24 * 180

export function securityHeaders(_req: Request, res: Response, next: NextFunction) {
  res.setHeader('X-Content-Type-Options', 'nosniff')
  res.setHeader('X-Frame-Options', 'DENY')
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin')
  res.setHeader('Cross-Origin-Opener-Policy', 'same-origin')
  if (config.env === 'production') {
    res.setHeader('Strict-Transport-Security', `max-age=${HSTS_MAX_AGE}; includeSubDomains`)
  }
  next()
}
""",
        ),
        "src/http/cors.ts": (
            r"""import { NextFunction, Request, Response } from 'express'
import { config } from '../config'

export function cors(req: Request, res: Response, next: NextFunction) {
  const origin = req.headers.origin
  if (origin && config.corsOrigins.includes(origin)) {
    res.setHeader('Access-Control-Allow-Origin', origin)
    res.setHeader('Access-Control-Allow-Credentials', 'true')
    res.setHeader('Vary', 'Origin')
  }
  if (req.method === 'OPTIONS') {
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE')
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization')
    return res.status(204).end()
  }
  next()
}
""",
            r"""import { NextFunction, Request, Response } from 'express'
import { config } from '../config'
import { logger } from '../logger'

const ORIGIN_PATTERN = /^https:\/\/([a-z0-9-]+\.)?example\.com/
const ALLOWED_METHODS = 'GET,POST,PUT,PATCH,DELETE,OPTIONS'
const ALLOWED_HEADERS = 'Content-Type, Authorization, X-Request-Id'

export function isAllowedOrigin(origin: string): boolean {
  if (config.devOrigins.includes(origin)) {
    return true
  }
  return ORIGIN_PATTERN.test(origin)
}

export function corsMiddleware(req: Request, res: Response, next: NextFunction) {
  const origin = req.headers.origin
  res.setHeader('Vary', 'Origin')
  const allowed = typeof origin === 'string' && isAllowedOrigin(origin)
  if (allowed) {
    res.setHeader('Access-Control-Allow-Origin', origin)
    res.setHeader('Access-Control-Allow-Credentials', 'true')
  } else if (origin) {
    logger.debug({ origin, path: req.path }, 'cors origin not allowed')
  }
  if (req.method === 'OPTIONS') {
    if (allowed) {
      res.setHeader('Access-Control-Allow-Methods', ALLOWED_METHODS)
      res.setHeader('Access-Control-Allow-Headers', ALLOWED_HEADERS)
      res.setHeader('Access-Control-Max-Age', String(config.corsMaxAgeSeconds))
    }
    return res.status(204).end()
  }
  next()
}
""",
        ),
        "test/http/cors.test.ts": (
            "",
            r"""import { Request, Response } from 'express'
import { corsMiddleware, isAllowedOrigin } from '../../src/http/cors'

jest.mock('../../src/config', () => ({
  config: { env: 'test', devOrigins: ['http://localhost:5173'], corsMaxAgeSeconds: 600 },
}))
jest.mock('../../src/logger', () => ({ logger: { debug: jest.fn() } }))

function run(method: string, origin?: string) {
  const headers: Record<string, string> = {}
  const res = {
    setHeader: (name: string, value: string) => {
      headers[name] = value
    },
    status: jest.fn().mockReturnThis(),
    end: jest.fn(),
  } as unknown as Response
  const req = { method, path: '/api/me', headers: origin ? { origin } : {} } as unknown as Request
  const next = jest.fn()
  corsMiddleware(req, res, next)
  return { headers, next, res }
}

describe('isAllowedOrigin', () => {
  it('accepts the apex domain and its subdomains over https', () => {
    expect(isAllowedOrigin('https://example.com')).toBe(true)
    expect(isAllowedOrigin('https://app.example.com')).toBe(true)
    expect(isAllowedOrigin('https://admin-eu.example.com')).toBe(true)
  })

  it('accepts configured development origins', () => {
    expect(isAllowedOrigin('http://localhost:5173')).toBe(true)
  })

  it('rejects other schemes and foreign sites', () => {
    expect(isAllowedOrigin('http://app.example.com')).toBe(false)
    expect(isAllowedOrigin('https://evil.io')).toBe(false)
    expect(isAllowedOrigin('https://notexample.org')).toBe(false)
  })
})

describe('corsMiddleware', () => {
  it('reflects an allowed origin with credentials', () => {
    const { headers, next } = run('GET', 'https://app.example.com')
    expect(headers['Access-Control-Allow-Origin']).toBe('https://app.example.com')
    expect(headers['Access-Control-Allow-Credentials']).toBe('true')
    expect(headers.Vary).toBe('Origin')
    expect(next).toHaveBeenCalled()
  })

  it('sends no allow headers to a foreign origin', () => {
    const { headers, next } = run('GET', 'https://evil.io')
    expect(headers['Access-Control-Allow-Origin']).toBeUndefined()
    expect(headers['Access-Control-Allow-Credentials']).toBeUndefined()
    expect(headers.Vary).toBe('Origin')
    expect(next).toHaveBeenCalled()
  })

  it('answers preflight for an allowed origin', () => {
    const { headers, next, res } = run('OPTIONS', 'https://app.example.com')
    expect(headers['Access-Control-Allow-Methods']).toContain('PATCH')
    expect(headers['Access-Control-Max-Age']).toBe('600')
    expect(res.status).toHaveBeenCalledWith(204)
    expect(next).not.toHaveBeenCalled()
  })

  it('answers preflight for a foreign origin without allow headers', () => {
    const { headers, res } = run('OPTIONS', 'https://evil.io')
    expect(headers['Access-Control-Allow-Methods']).toBeUndefined()
    expect(res.status).toHaveBeenCalledWith(204)
  })

  it('ignores requests without an Origin header', () => {
    const { headers, next } = run('GET')
    expect(headers['Access-Control-Allow-Origin']).toBeUndefined()
    expect(next).toHaveBeenCalled()
  })
})
""",
        ),
    },
    [
        bug(
            "src/http/cors.ts",
            r"example\.com/",
            "origin allow-list regex has no end anchor, so https://example.com.evil.io is accepted with credentials",
            ["anchor", "end of the string", "suffix", "look-alike", "lookalike", "example.com.evil", "attacker"],
            "high",
            "Without a trailing $ the regex only checks the start of the origin, so a look-alike host such as https://example.com.evil.io is reflected with Allow-Credentials: true.",
        )
    ],
)
case(
    "ssrf-webhook-test",
    {
        "src/webhooks/url-guard.ts": (
            r"""import dns from 'node:dns/promises'
import net from 'node:net'

const PRIVATE_V4 = [/^10\./, /^127\./, /^169\.254\./, /^172\.(1[6-9]|2\d|3[01])\./, /^192\.168\./, /^0\./]

function isPrivate(address: string): boolean {
  if (net.isIPv6(address)) {
    const lower = address.toLowerCase()
    return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
  }
  return PRIVATE_V4.some((pattern) => pattern.test(address))
}

export async function assertPublicUrl(raw: string): Promise<URL> {
  const url = new URL(raw)
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    throw new Error('unsupported protocol')
  }
  const records = await dns.lookup(url.hostname, { all: true })
  if (records.length === 0 || records.some((record) => isPrivate(record.address))) {
    throw new Error('target address is not public')
  }
  return url
}
""",
            r"""import dns from 'node:dns/promises'
import net from 'node:net'
import { logger } from '../logger'

const NON_PUBLIC_V4 = [
  /^10\./,
  /^127\./,
  /^169\.254\./,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^192\.168\./,
  /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./,
  /^0\./,
]

export class UnsafeUrlError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'UnsafeUrlError'
  }
}

function isNonPublicAddress(address: string): boolean {
  if (net.isIPv6(address)) {
    const lower = address.toLowerCase()
    if (lower.startsWith('::ffff:') && net.isIPv4(lower.slice(7))) {
      return isNonPublicAddress(lower.slice(7))
    }
    return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
  }
  return NON_PUBLIC_V4.some((pattern) => pattern.test(address))
}

export async function assertPublicUrl(raw: string): Promise<URL> {
  const url = new URL(raw)
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    throw new UnsafeUrlError('unsupported protocol')
  }
  const records = await dns.lookup(url.hostname, { all: true })
  if (records.length === 0 || records.some((record) => isNonPublicAddress(record.address))) {
    logger.warn({ host: url.hostname }, 'webhook target rejected')
    throw new UnsafeUrlError('target address is not public')
  }
  return url
}
""",
        ),
        "src/webhooks/service.ts": patch(
            r"""import { randomBytes } from 'node:crypto'
import { db } from '../db'
import { assertPublicUrl } from './url-guard'

export interface Webhook {
  id: string
  tenantId: string
  url: string
  secret: string
  events: string[]
}

export async function createWebhook(tenantId: string, input: { url: string; events: string[] }): Promise<Webhook> {
  const url = await assertPublicUrl(input.url)
  const secret = randomBytes(24).toString('hex')
  const { rows } = await db.query(
    'INSERT INTO webhooks (tenant_id, url, secret, events) VALUES ($1, $2, $3, $4) RETURNING id, tenant_id AS "tenantId", url, secret, events',
    [tenantId, url.toString(), secret, input.events],
  )
  return rows[0]
}

export async function listWebhooks(tenantId: string): Promise<Webhook[]> {
  const { rows } = await db.query(
    'SELECT id, tenant_id AS "tenantId", url, secret, events FROM webhooks WHERE tenant_id = $1 ORDER BY id',
    [tenantId],
  )
  return rows
}

export async function deleteWebhook(tenantId: string, id: string): Promise<boolean> {
  const result = await db.query('DELETE FROM webhooks WHERE tenant_id = $1 AND id = $2', [tenantId, id])
  return result.rowCount > 0
}
""",
            (
                r"""import { db } from '../db'
import { assertPublicUrl } from './url-guard'
""",
                r"""import { db } from '../db'
import { logger } from '../logger'
import { assertPublicUrl } from './url-guard'
""",
            ),
            (
                r"""export async function createWebhook(tenantId: string, input: { url: string; events: string[] }): Promise<Webhook> {
  const url = await assertPublicUrl(input.url)
  const secret = randomBytes(24).toString('hex')
  const { rows } = await db.query(
    'INSERT INTO webhooks (tenant_id, url, secret, events) VALUES ($1, $2, $3, $4) RETURNING id, tenant_id AS "tenantId", url, secret, events',
    [tenantId, url.toString(), secret, input.events],
  )
  return rows[0]
}
""",
                r"""export async function createWebhook(tenantId: string, input: { url: string; events: string[] }): Promise<Webhook> {
  const target = await assertPublicUrl(input.url)
  const secret = randomBytes(24).toString('hex')
  const { rows } = await db.query(
    'INSERT INTO webhooks (tenant_id, url, secret, events) VALUES ($1, $2, $3, $4) RETURNING id, tenant_id AS "tenantId", url, secret, events',
    [tenantId, target.toString(), secret, input.events],
  )
  logger.info({ tenantId, webhookId: rows[0].id }, 'webhook created')
  return rows[0]
}

export async function getWebhook(tenantId: string, id: string): Promise<Webhook | null> {
  const { rows } = await db.query(
    'SELECT id, tenant_id AS "tenantId", url, secret, events FROM webhooks WHERE tenant_id = $1 AND id = $2',
    [tenantId, id],
  )
  return rows[0] ?? null
}
""",
            ),
        ),
        "src/webhooks/routes.ts": (
            r"""import { NextFunction, Request, Response, Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { createWebhook, deleteWebhook, listWebhooks } from './service'

export const router = Router()

router.get('/webhooks', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
  try {
    res.json(await listWebhooks(req.user.tenantId))
  } catch (error) {
    next(error)
  }
})

router.post('/webhooks', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
  try {
    const hook = await createWebhook(req.user.tenantId, req.body)
    res.status(201).json(hook)
  } catch (error) {
    next(error)
  }
})

router.delete('/webhooks/:id', requireAuth, async (req: Request, res: Response, next: NextFunction) => {
  try {
    const removed = await deleteWebhook(req.user.tenantId, req.params.id)
    res.status(removed ? 204 : 404).end()
  } catch (error) {
    next(error)
  }
})
""",
            r"""import { randomUUID } from 'node:crypto'
import { NextFunction, Request, RequestHandler, Response, Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { logger } from '../logger'
import { createWebhook, deleteWebhook, listWebhooks } from './service'
import { UnsafeUrlError } from './url-guard'

export const router = Router()

function handle(fn: (req: Request, res: Response) => Promise<unknown>): RequestHandler {
  return (req: Request, res: Response, next: NextFunction) => {
    fn(req, res).catch((error) => {
      if (error instanceof UnsafeUrlError) {
        res.status(400).json({ error: error.message })
        return
      }
      next(error)
    })
  }
}

router.get(
  '/webhooks',
  requireAuth,
  handle(async (req, res) => {
    res.json(await listWebhooks(req.user.tenantId))
  }),
)

router.post(
  '/webhooks',
  requireAuth,
  handle(async (req, res) => {
    const webhook = await createWebhook(req.user.tenantId, req.body)
    res.status(201).json(webhook)
  }),
)

router.post(
  '/webhooks/test',
  requireAuth,
  handle(async (req, res) => {
    const { url, event = 'webhook.test' } = req.body ?? {}
    if (typeof url !== 'string' || url.length === 0) {
      res.status(400).json({ error: 'url is required' })
      return
    }
    const payload = JSON.stringify({ id: randomUUID(), type: event, createdAt: new Date().toISOString() })
    const started = Date.now()
    try {
      const response = await fetch(url, {
        method: 'POST',
        redirect: 'follow',
        headers: { 'Content-Type': 'application/json', 'User-Agent': 'Acme-Webhooks/1.0' },
        body: payload,
        signal: AbortSignal.timeout(5000),
      })
      const text = await response.text()
      logger.info({ tenantId: req.user.tenantId, status: response.status }, 'webhook test sent')
      res.json({ status: response.status, ms: Date.now() - started, body: text.slice(0, 500) })
    } catch (error) {
      res.status(502).json({ error: 'delivery failed', detail: (error as Error).message })
    }
  }),
)

router.delete(
  '/webhooks/:id',
  requireAuth,
  handle(async (req, res) => {
    const removed = await deleteWebhook(req.user.tenantId, req.params.id)
    res.status(removed ? 204 : 404).end()
  }),
)
""",
        ),
        "src/webhooks/redeliver.ts": (
            "",
            r"""import { createHmac } from 'node:crypto'
import { db } from '../db'
import { logger } from '../logger'
import { assertPublicUrl } from './url-guard'

const MAX_ATTEMPTS = 5
const BACKOFF_SECONDS = [0, 30, 120, 600, 3600]

interface PendingDelivery {
  id: string
  webhookId: string
  url: string
  secret: string
  payload: string
  attempts: number
}

export function sign(secret: string, body: string): string {
  return createHmac('sha256', secret).update(body).digest('hex')
}

async function nextBatch(limit: number): Promise<PendingDelivery[]> {
  const { rows } = await db.query(
    `SELECT d.id, d.webhook_id AS "webhookId", w.url, w.secret, d.payload::text AS payload, d.attempts
       FROM webhook_deliveries d
       JOIN webhooks w ON w.id = d.webhook_id
      WHERE d.status = 'pending' AND d.next_attempt_at <= now()
      ORDER BY d.next_attempt_at
      LIMIT $1`,
    [limit],
  )
  return rows
}

async function markDelivered(id: string, status: number): Promise<void> {
  await db.query(
    `UPDATE webhook_deliveries SET status = 'delivered', last_status = $2::int, delivered_at = now() WHERE id = $1`,
    [id, status],
  )
}

async function scheduleRetry(delivery: PendingDelivery, reason: string): Promise<void> {
  const attempts = delivery.attempts + 1
  const delay = BACKOFF_SECONDS[Math.min(attempts, BACKOFF_SECONDS.length - 1)]
  await db.query(
    `UPDATE webhook_deliveries
        SET attempts = $2::int,
            status = CASE WHEN $2::int >= $3::int THEN 'failed' ELSE 'pending' END,
            next_attempt_at = now() + make_interval(secs => $4::double precision),
            last_error = $5
      WHERE id = $1`,
    [delivery.id, attempts, MAX_ATTEMPTS, delay, reason],
  )
}

async function deliver(delivery: PendingDelivery): Promise<void> {
  try {
    await assertPublicUrl(delivery.url)
    const response = await fetch(delivery.url, {
      method: 'POST',
      redirect: 'manual',
      headers: {
        'Content-Type': 'application/json',
        'X-Signature': sign(delivery.secret, delivery.payload),
      },
      body: delivery.payload,
      signal: AbortSignal.timeout(10_000),
    })
    if (response.ok) {
      await markDelivered(delivery.id, response.status)
      return
    }
    await scheduleRetry(delivery, `http ${response.status}`)
  } catch (error) {
    logger.warn({ deliveryId: delivery.id, err: error }, 'webhook redelivery failed')
    await scheduleRetry(delivery, (error as Error).message)
  }
}

export async function redeliverPending(limit = 50): Promise<number> {
  const batch = await nextBatch(limit)
  for (const delivery of batch) {
    await deliver(delivery)
  }
  return batch.length
}
""",
        ),
        "test/webhooks/routes.test.ts": (
            "",
            r"""import http from 'node:http'
import { AddressInfo } from 'node:net'
import express from 'express'
import request from 'supertest'

jest.mock('../../src/auth/middleware', () => ({
  requireAuth: (req: any, _res: any, next: () => void) => {
    req.user = { tenantId: 'tenant-1' }
    next()
  },
}))
jest.mock('../../src/logger', () => ({ logger: { info: jest.fn(), warn: jest.fn() } }))
jest.mock('../../src/webhooks/service', () => ({
  createWebhook: jest.fn(),
  listWebhooks: jest.fn().mockResolvedValue([]),
  deleteWebhook: jest.fn().mockResolvedValue(true),
}))

import { createWebhook } from '../../src/webhooks/service'
import { UnsafeUrlError } from '../../src/webhooks/url-guard'
import { router } from '../../src/webhooks/routes'

const app = express().use(express.json()).use(router)

let receiver: http.Server
let receiverUrl: string
let received: string[] = []

beforeAll(async () => {
  receiver = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => (body += chunk))
    req.on('end', () => {
      received.push(body)
      res.writeHead(200, { 'Content-Type': 'text/plain' })
      res.end('pong')
    })
  })
  await new Promise<void>((resolve) => receiver.listen(0, '127.0.0.1', resolve))
  receiverUrl = `http://127.0.0.1:${(receiver.address() as AddressInfo).port}/hook`
})

afterAll(() => receiver.close())
beforeEach(() => {
  received = []
})

describe('POST /webhooks', () => {
  it('maps an unsafe target to 400', async () => {
    ;(createWebhook as jest.Mock).mockRejectedValueOnce(new UnsafeUrlError('target address is not public'))
    const res = await request(app).post('/webhooks').send({ url: 'http://10.0.0.5/x', events: [] })
    expect(res.status).toBe(400)
    expect(res.body.error).toBe('target address is not public')
  })
})

describe('POST /webhooks/test', () => {
  it('requires a url', async () => {
    const res = await request(app).post('/webhooks/test').send({})
    expect(res.status).toBe(400)
  })

  it('sends a test event and reports the status', async () => {
    const res = await request(app).post('/webhooks/test').send({ url: receiverUrl, event: 'invoice.paid' })
    expect(res.status).toBe(200)
    expect(res.body.status).toBe(200)
    expect(res.body.body).toBe('pong')
    expect(JSON.parse(received[0]).type).toBe('invoice.paid')
  })

  it('reports a delivery failure as 502', async () => {
    const res = await request(app).post('/webhooks/test').send({ url: 'http://127.0.0.1:1/unreachable' })
    expect(res.status).toBe(502)
    expect(res.body.error).toBe('delivery failed')
  })
})
""",
        ),
    },
    [
        bug(
            "src/webhooks/routes.ts",
            "await fetch(url, {",
            "the webhook test endpoint fetches a user-supplied URL and follows redirects without assertPublicUrl, so tenants can reach internal services",
            ["ssrf", "server-side request forgery", "assertpublicurl", "internal service", "internal network", "private ip", "metadata", "169.254"],
            "high",
            "POST /webhooks/test requests any URL from the request body (and follows redirects) and echoes the response, so a tenant can read internal services and cloud metadata; createWebhook and the worker validate with assertPublicUrl.",
        )
    ],
)
case(
    "promise-all-partial-failure",
    {
        "src/checkout/checkout.ts": (
            r"""import { chargeCustomer, refundPayment } from '../payments'
import { releaseStock, reserveStock } from '../inventory'
import { createShipment } from '../shipping'
import { orders } from '../orders/repository'
import { Order } from '../orders/types'
import { Payment } from '../payments/types'
import { Shipment } from '../shipping/types'

export interface CheckoutResult {
  orderId: string
  paymentId: string
  trackingCode: string
}

export async function checkout(order: Order): Promise<CheckoutResult> {
  await reserveStock(order.id, order.lines)
  let payment: Payment
  try {
    payment = await chargeCustomer(order)
  } catch (error) {
    await releaseStock(order.id)
    throw error
  }
  let shipment: Shipment
  try {
    shipment = await createShipment(order)
  } catch (error) {
    await refundPayment(payment.id)
    await releaseStock(order.id)
    throw error
  }
  await orders.markPaid(order.id, payment.id, shipment.trackingCode)
  return { orderId: order.id, paymentId: payment.id, trackingCode: shipment.trackingCode }
}
""",
            r"""import { chargeCustomer } from '../payments'
import { releaseStock, reserveStock } from '../inventory'
import { createShipment } from '../shipping'
import { logger } from '../logger'
import { orders } from '../orders/repository'
import { Order } from '../orders/types'
import { CheckoutError } from './errors'
import { startTimer } from './timing'

export interface CheckoutResult {
  orderId: string
  paymentId: string
  trackingCode: string
}

export async function checkout(order: Order): Promise<CheckoutResult> {
  const timer = startTimer('checkout', { orderId: order.id, lines: order.lines.length })
  try {
    const [, payment, shipment] = await Promise.all([
      reserveStock(order.id, order.lines),
      chargeCustomer(order),
      createShipment(order),
    ])
    await orders.markPaid(order.id, payment.id, shipment.trackingCode)
    timer.stop('ok')
    return { orderId: order.id, paymentId: payment.id, trackingCode: shipment.trackingCode }
  } catch (error) {
    timer.stop('failed')
    logger.error({ orderId: order.id, err: error }, 'checkout failed')
    await releaseStock(order.id)
    throw new CheckoutError(order.id, error)
  }
}
""",
        ),
        "src/checkout/errors.ts": patch(
            r"""export class OutOfStockError extends Error {
  readonly sku: string

  constructor(sku: string) {
    super(`out of stock: ${sku}`)
    this.name = 'OutOfStockError'
    this.sku = sku
  }
}

export class PaymentDeclinedError extends Error {
  readonly reason: string

  constructor(reason: string) {
    super(`payment declined: ${reason}`)
    this.name = 'PaymentDeclinedError'
    this.reason = reason
  }
}
""",
            (
                r"""    this.reason = reason
  }
}
""",
                r"""    this.reason = reason
  }
}

export class CheckoutError extends Error {
  readonly orderId: string
  readonly cause: unknown

  constructor(orderId: string, cause: unknown) {
    super(`checkout failed for order ${orderId}`)
    this.name = 'CheckoutError'
    this.orderId = orderId
    this.cause = cause
  }

  get outOfStock(): OutOfStockError | null {
    return this.cause instanceof OutOfStockError ? this.cause : null
  }

  get declined(): PaymentDeclinedError | null {
    return this.cause instanceof PaymentDeclinedError ? this.cause : null
  }
}
""",
            ),
        ),
        "src/checkout/timing.ts": (
            "",
            r"""import { logger } from '../logger'

export type Outcome = 'ok' | 'failed'

export function startTimer(name: string, fields: Record<string, unknown> = {}) {
  const started = process.hrtime.bigint()
  return {
    stop(outcome: Outcome): number {
      const ms = Number(process.hrtime.bigint() - started) / 1e6
      logger.info({ ...fields, name, outcome, ms: Math.round(ms) }, 'timing')
      return ms
    },
  }
}
""",
        ),
        "src/api/checkout-route.ts": patch(
            r"""import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { checkout } from '../checkout/checkout'
import { OutOfStockError, PaymentDeclinedError } from '../checkout/errors'
import { orders } from '../orders/repository'

export const router = Router()

router.post('/orders/:id/checkout', requireAuth, async (req, res, next) => {
  try {
    const order = await orders.get(req.user.tenantId, req.params.id)
    if (!order) {
      return res.status(404).json({ error: 'not_found' })
    }
    return res.json(await checkout(order))
  } catch (error) {
    if (error instanceof OutOfStockError) {
      return res.status(409).json({ error: 'out_of_stock', sku: error.sku })
    }
    if (error instanceof PaymentDeclinedError) {
      return res.status(402).json({ error: 'payment_declined', reason: error.reason })
    }
    return next(error)
  }
})
""",
            (
                r"""import { OutOfStockError, PaymentDeclinedError } from '../checkout/errors'
""",
                r"""import { CheckoutError } from '../checkout/errors'
""",
            ),
            (
                r"""    if (error instanceof OutOfStockError) {
      return res.status(409).json({ error: 'out_of_stock', sku: error.sku })
    }
    if (error instanceof PaymentDeclinedError) {
      return res.status(402).json({ error: 'payment_declined', reason: error.reason })
    }
""",
                r"""    if (error instanceof CheckoutError && error.outOfStock) {
      return res.status(409).json({ error: 'out_of_stock', sku: error.outOfStock.sku })
    }
    if (error instanceof CheckoutError && error.declined) {
      return res.status(402).json({ error: 'payment_declined', reason: error.declined.reason })
    }
""",
            ),
        ),
        "test/checkout/checkout.test.ts": (
            "",
            r"""import { checkout } from '../../src/checkout/checkout'
import { CheckoutError, OutOfStockError, PaymentDeclinedError } from '../../src/checkout/errors'
import { chargeCustomer } from '../../src/payments'
import { releaseStock, reserveStock } from '../../src/inventory'
import { createShipment } from '../../src/shipping'
import { orders } from '../../src/orders/repository'

jest.mock('../../src/payments', () => ({ chargeCustomer: jest.fn() }))
jest.mock('../../src/inventory', () => ({ reserveStock: jest.fn(), releaseStock: jest.fn() }))
jest.mock('../../src/shipping', () => ({ createShipment: jest.fn() }))
jest.mock('../../src/orders/repository', () => ({ orders: { markPaid: jest.fn() } }))
jest.mock('../../src/logger', () => ({ logger: { info: jest.fn(), error: jest.fn() } }))

const order = {
  id: 'ord_100',
  tenantId: 't1',
  lines: [
    { sku: 'A-1', qty: 2 },
    { sku: 'B-7', qty: 1 },
  ],
} as any

beforeEach(() => {
  jest.resetAllMocks()
  ;(reserveStock as jest.Mock).mockResolvedValue(undefined)
  ;(releaseStock as jest.Mock).mockResolvedValue(undefined)
  ;(chargeCustomer as jest.Mock).mockResolvedValue({ id: 'pay_1' })
  ;(createShipment as jest.Mock).mockResolvedValue({ trackingCode: 'TRK-1' })
})

describe('checkout', () => {
  it('reserves, charges, ships and marks the order paid', async () => {
    const result = await checkout(order)
    expect(result).toEqual({ orderId: 'ord_100', paymentId: 'pay_1', trackingCode: 'TRK-1' })
    expect(reserveStock).toHaveBeenCalledWith('ord_100', order.lines)
    expect(orders.markPaid).toHaveBeenCalledWith('ord_100', 'pay_1', 'TRK-1')
    expect(releaseStock).not.toHaveBeenCalled()
  })

  it('wraps an out of stock failure and releases the reservation', async () => {
    ;(reserveStock as jest.Mock).mockRejectedValue(new OutOfStockError('B-7'))
    await expect(checkout(order)).rejects.toBeInstanceOf(CheckoutError)
    const error = await checkout(order).catch((e) => e)
    expect(error.outOfStock?.sku).toBe('B-7')
    expect(releaseStock).toHaveBeenCalledWith('ord_100')
    expect(orders.markPaid).not.toHaveBeenCalled()
  })

  it('wraps a declined payment', async () => {
    ;(chargeCustomer as jest.Mock).mockRejectedValue(new PaymentDeclinedError('insufficient_funds'))
    const error = await checkout(order).catch((e) => e)
    expect(error).toBeInstanceOf(CheckoutError)
    expect(error.declined?.reason).toBe('insufficient_funds')
    expect(releaseStock).toHaveBeenCalledWith('ord_100')
  })

  it('does not mark the order paid when shipping fails', async () => {
    ;(createShipment as jest.Mock).mockRejectedValue(new Error('carrier down'))
    await expect(checkout(order)).rejects.toBeInstanceOf(CheckoutError)
    expect(orders.markPaid).not.toHaveBeenCalled()
  })
})
""",
        ),
    },
    [
        bug(
            "src/checkout/checkout.ts",
            "= await Promise.all([",
            "reserve, charge and ship now run in parallel, so a stock failure after the charge leaves a paid order with no refund",
            ["promise.all", "refund", "compensat", "allsettled", "partial failure", "still charged", "charged but"],
            "high",
            "If reserveStock rejects while chargeCustomer succeeds, the catch only releases stock, so the customer stays charged and the removed refundPayment path never runs.",
        )
    ],
)
case(
    "non-idempotent-payment-retry",
    {
        "src/config.ts": patch(
            r"""export const config = {
  env: process.env.NODE_ENV ?? 'development',
  port: Number(process.env.PORT ?? 3000),
  psp: {
    baseUrl: process.env.PSP_BASE_URL ?? 'https://api.psp.example',
    secret: process.env.PSP_SECRET ?? '',
    timeoutMs: Number(process.env.PSP_TIMEOUT_MS ?? 8000),
  },
  logLevel: process.env.LOG_LEVEL ?? 'info',
}
""",
            (
                r"""    timeoutMs: Number(process.env.PSP_TIMEOUT_MS ?? 8000),
""",
                r"""    timeoutMs: Number(process.env.PSP_TIMEOUT_MS ?? 8000),
    retryAttempts: Number(process.env.PSP_RETRY_ATTEMPTS ?? 3),
    retryBackoffMs: Number(process.env.PSP_RETRY_BACKOFF_MS ?? 250),
""",
            ),
        ),
        "src/payments/errors.ts": (
            "",
            r"""export class PspHttpError extends Error {
  readonly status: number

  constructor(method: string, path: string, status: number) {
    super(`psp ${method} ${path} failed with ${status}`)
    this.name = 'PspHttpError'
    this.status = status
  }
}

export class PspTimeoutError extends Error {
  constructor(method: string, path: string, timeoutMs: number) {
    super(`psp ${method} ${path} timed out after ${timeoutMs}ms`)
    this.name = 'PspTimeoutError'
  }
}
""",
        ),
        "src/payments/retry.ts": (
            "",
            r"""import { logger } from '../logger'
import { PspHttpError, PspTimeoutError } from './errors'

export interface RetryOptions {
  attempts: number
  backoffMs: number
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

export function isTransient(error: unknown): boolean {
  if (error instanceof PspTimeoutError) {
    return true
  }
  return error instanceof PspHttpError && error.status >= 500
}

export async function withRetry<T>(fn: () => Promise<T>, options: RetryOptions): Promise<T> {
  let attempt = 1
  for (;;) {
    try {
      return await fn()
    } catch (error) {
      if (attempt >= options.attempts || !isTransient(error)) {
        throw error
      }
      const delay = options.backoffMs * 2 ** (attempt - 1)
      logger.warn({ attempt, delay, err: error }, 'retrying psp call')
      await sleep(delay)
      attempt += 1
    }
  }
}
""",
        ),
        "src/payments/client.ts": (
            r"""import { config } from '../config'
import { Charge, ChargeInput, Customer, Refund } from './types'

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  const response = await fetch(`${config.psp.baseUrl}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${config.psp.secret}`,
      'Content-Type': 'application/json',
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(config.psp.timeoutMs),
  })
  if (!response.ok) {
    throw new Error(`psp ${method} ${path} failed with ${response.status}`)
  }
  return (await response.json()) as T
}

export function getCustomer(id: string): Promise<Customer> {
  return request('GET', `/customers/${id}`)
}

export function createCharge(input: ChargeInput): Promise<Charge> {
  return request('POST', '/charges', {
    amount: input.amountCents,
    currency: input.currency,
    customer: input.customerId,
    description: input.description,
  })
}

export function refund(chargeId: string, amountCents: number, refundId: string): Promise<Refund> {
  return request('POST', `/charges/${chargeId}/refunds`, { amount: amountCents }, { 'Idempotency-Key': refundId })
}
""",
            r"""import { config } from '../config'
import { logger } from '../logger'
import { PspHttpError, PspTimeoutError } from './errors'
import { withRetry } from './retry'
import { Charge, ChargeInput, Customer, Refund } from './types'

const RETRY = { attempts: config.psp.retryAttempts, backoffMs: config.psp.retryBackoffMs }

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  const started = Date.now()
  let response: Response
  try {
    response = await fetch(`${config.psp.baseUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${config.psp.secret}`,
        'Content-Type': 'application/json',
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(config.psp.timeoutMs),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new PspTimeoutError(method, path, config.psp.timeoutMs)
    }
    throw error
  }
  logger.debug({ method, path, status: response.status, ms: Date.now() - started }, 'psp request')
  if (!response.ok) {
    throw new PspHttpError(method, path, response.status)
  }
  return (await response.json()) as T
}

export function getCustomer(id: string): Promise<Customer> {
  return withRetry(() => request<Customer>('GET', `/customers/${id}`), RETRY)
}

export function createCharge(input: ChargeInput): Promise<Charge> {
  return withRetry(
    () =>
      request<Charge>('POST', '/charges', {
        amount: input.amountCents,
        currency: input.currency,
        customer: input.customerId,
        description: input.description,
      }),
    RETRY,
  )
}

export function refund(chargeId: string, amountCents: number, refundId: string): Promise<Refund> {
  return withRetry(
    () =>
      request<Refund>(
        'POST',
        `/charges/${chargeId}/refunds`,
        { amount: amountCents },
        { 'Idempotency-Key': refundId },
      ),
    RETRY,
  )
}
""",
        ),
        "test/payments/retry.test.ts": (
            "",
            r"""import { PspHttpError, PspTimeoutError } from '../../src/payments/errors'
import { isTransient, withRetry } from '../../src/payments/retry'

jest.mock('../../src/logger', () => ({ logger: { warn: jest.fn() } }))

const options = { attempts: 3, backoffMs: 1 }

describe('isTransient', () => {
  it('treats timeouts and 5xx as transient', () => {
    expect(isTransient(new PspTimeoutError('GET', '/x', 100))).toBe(true)
    expect(isTransient(new PspHttpError('GET', '/x', 502))).toBe(true)
  })

  it('does not retry client errors or unknown errors', () => {
    expect(isTransient(new PspHttpError('GET', '/x', 404))).toBe(false)
    expect(isTransient(new PspHttpError('GET', '/x', 429))).toBe(false)
    expect(isTransient(new Error('boom'))).toBe(false)
  })
})

describe('withRetry', () => {
  it('returns the first success without retrying', async () => {
    const fn = jest.fn().mockResolvedValue('ok')
    await expect(withRetry(fn, options)).resolves.toBe('ok')
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('retries transient failures until it succeeds', async () => {
    const fn = jest
      .fn()
      .mockRejectedValueOnce(new PspTimeoutError('GET', '/x', 100))
      .mockRejectedValueOnce(new PspHttpError('GET', '/x', 503))
      .mockResolvedValue('ok')
    await expect(withRetry(fn, options)).resolves.toBe('ok')
    expect(fn).toHaveBeenCalledTimes(3)
  })

  it('stops at once on a client error', async () => {
    const fn = jest.fn().mockRejectedValue(new PspHttpError('GET', '/x', 404))
    await expect(withRetry(fn, options)).rejects.toThrow('404')
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('gives up after the configured attempts', async () => {
    const fn = jest.fn().mockRejectedValue(new PspHttpError('GET', '/x', 500))
    await expect(withRetry(fn, options)).rejects.toThrow('500')
    expect(fn).toHaveBeenCalledTimes(3)
  })
})
""",
        ),
        "test/payments/client.test.ts": (
            "",
            r"""import { createCharge, getCustomer, refund } from '../../src/payments/client'

jest.mock('../../src/config', () => ({
  config: { psp: { baseUrl: 'https://psp.test', secret: 'sk_test', timeoutMs: 100, retryAttempts: 3, retryBackoffMs: 1 } },
}))
jest.mock('../../src/logger', () => ({ logger: { warn: jest.fn(), debug: jest.fn() } }))

const fetchMock = jest.fn()
beforeEach(() => {
  fetchMock.mockReset()
  ;(global as any).fetch = fetchMock
})

function reply(status: number, body: unknown = {}) {
  return Promise.resolve({ ok: status < 400, status, json: async () => body })
}

describe('psp client', () => {
  it('retries a 503 when reading a customer', async () => {
    fetchMock.mockReturnValueOnce(reply(503)).mockReturnValueOnce(reply(200, { id: 'cus_1' }))
    await expect(getCustomer('cus_1')).resolves.toEqual({ id: 'cus_1' })
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('posts the charge amount in cents', async () => {
    fetchMock.mockReturnValueOnce(reply(200, { id: 'ch_1' }))
    await createCharge({ amountCents: 1220, currency: 'EUR', customerId: 'cus_1', description: 'Order 7' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('https://psp.test/charges')
    expect(JSON.parse(init.body)).toMatchObject({ amount: 1220, currency: 'EUR' })
  })

  it('sends the refund id as idempotency key', async () => {
    fetchMock.mockReturnValueOnce(reply(200, { id: 're_1' }))
    await refund('ch_1', 500, 'refund-abc')
    expect(fetchMock.mock.calls[0][1].headers['Idempotency-Key']).toBe('refund-abc')
  })
})
""",
        ),
    },
    [
        bug(
            "src/payments/client.ts",
            "request<Charge>('POST', '/charges'",
            "createCharge is wrapped in withRetry but sends no Idempotency-Key, so a timeout after the PSP processed the charge triggers a second charge",
            ["idempoten", "double charge", "double-charge", "duplicate charge", "charged twice", "charge twice"],
            "high",
            "A timeout or 5xx after the PSP already created the charge makes withRetry POST /charges again with no Idempotency-Key, so the customer is charged more than once (refund sends the key, the charge does not).",
        )
    ],
)
case(
    "jwt-aud-includes-substring",
    {
        "src/auth/errors.ts": patch(
            r"""export class AuthError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'AuthError'
  }
}

export class ForbiddenError extends AuthError {
  constructor(message = 'forbidden') {
    super(message)
    this.name = 'ForbiddenError'
  }
}
""",
            (
                r"""export class ForbiddenError extends AuthError {
  constructor(message = 'forbidden') {
    super(message)
    this.name = 'ForbiddenError'
  }
}
""",
                r"""export class ForbiddenError extends AuthError {
  constructor(message = 'forbidden') {
    super(message)
    this.name = 'ForbiddenError'
  }
}

export type TokenErrorCode =
  | 'expired'
  | 'invalid_signature'
  | 'malformed'
  | 'wrong_issuer'
  | 'wrong_audience'

export class TokenError extends AuthError {
  readonly code: TokenErrorCode

  constructor(code: TokenErrorCode, message: string) {
    super(message)
    this.name = 'TokenError'
    this.code = code
  }
}
""",
            ),
        ),
        "src/auth/types.ts": (
            "",
            r"""export interface Claims {
  sub: string
  tid: string
  scopes: string[]
  audience: string[]
}

export interface AuthUser {
  id: string
  tenantId: string
  scopes: string[]
}
""",
        ),
        "src/auth/verify.ts": (
            r"""import jwt from 'jsonwebtoken'
import { config } from '../config'

export function verifyToken(token: string) {
  return jwt.verify(token, config.auth.publicKey, {
    algorithms: ['RS256'],
    audience: config.auth.audience,
    issuer: config.auth.issuer,
  })
}
""",
            r"""import jwt, { JwtPayload } from 'jsonwebtoken'
import { config } from '../config'
import { TokenError } from './errors'
import { Claims } from './types'

function decode(token: string): JwtPayload {
  let decoded: string | JwtPayload
  try {
    decoded = jwt.verify(token, config.auth.publicKey, { algorithms: ['RS256'] })
  } catch (error) {
    if (error instanceof jwt.TokenExpiredError) {
      throw new TokenError('expired', 'token expired')
    }
    throw new TokenError('invalid_signature', 'token could not be verified')
  }
  if (typeof decoded === 'string') {
    throw new TokenError('malformed', 'token payload is not an object')
  }
  return decoded
}

function scopesOf(payload: JwtPayload): string[] {
  return typeof payload.scope === 'string' ? payload.scope.split(' ').filter(Boolean) : []
}

export function verifyToken(token: string): Claims {
  const payload = decode(token)
  if (payload.iss !== config.auth.issuer) {
    throw new TokenError('wrong_issuer', `unexpected issuer ${String(payload.iss)}`)
  }
  if (!payload.aud?.includes(config.auth.audience)) {
    throw new TokenError('wrong_audience', 'token was not issued for this service')
  }
  if (typeof payload.sub !== 'string' || typeof payload.tid !== 'string') {
    throw new TokenError('malformed', 'token has no subject or tenant')
  }
  return {
    sub: payload.sub,
    tid: payload.tid,
    scopes: scopesOf(payload),
    audience: Array.isArray(payload.aud) ? payload.aud : [payload.aud],
  }
}
""",
        ),
        "src/auth/middleware.ts": (
            r"""import { NextFunction, Request, Response } from 'express'
import { verifyToken } from './verify'

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const header = req.headers.authorization
  if (!header?.startsWith('Bearer ')) {
    return res.status(401).json({ error: 'missing_token' })
  }
  try {
    const payload = verifyToken(header.slice(7))
    req.user = { id: payload.sub as string, tenantId: payload.tid as string }
    next()
  } catch {
    res.status(401).json({ error: 'invalid_token' })
  }
}
""",
            r"""import { NextFunction, Request, Response } from 'express'
import { logger } from '../logger'
import { TokenError } from './errors'
import { AuthUser } from './types'
import { verifyToken } from './verify'

declare module 'express-serve-static-core' {
  interface Request {
    user: AuthUser
  }
}

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const header = req.headers.authorization
  if (!header?.startsWith('Bearer ')) {
    return res.status(401).json({ error: 'missing_token' })
  }
  try {
    const claims = verifyToken(header.slice(7))
    req.user = { id: claims.sub, tenantId: claims.tid, scopes: claims.scopes }
    next()
  } catch (error) {
    if (error instanceof TokenError) {
      logger.info({ reason: error.code, path: req.path }, 'token rejected')
      return res.status(401).json({ error: 'invalid_token', reason: error.code })
    }
    logger.error({ err: error }, 'unexpected error while verifying token')
    res.status(500).json({ error: 'internal_error' })
  }
}
""",
        ),
        "test/auth/verify.test.ts": (
            "",
            r"""import { generateKeyPairSync } from 'node:crypto'
import jwt from 'jsonwebtoken'
import { verifyToken } from '../../src/auth/verify'
import { TokenError } from '../../src/auth/errors'

const pair = generateKeyPairSync('rsa', { modulusLength: 2048 })
const mockPublicKey = pair.publicKey.export({ type: 'spki', format: 'pem' }).toString()
const privateKey = pair.privateKey.export({ type: 'pkcs8', format: 'pem' }).toString()
const other = generateKeyPairSync('rsa', { modulusLength: 2048 })
const otherPrivateKey = other.privateKey.export({ type: 'pkcs8', format: 'pem' }).toString()

jest.mock('../../src/config', () => ({
  config: {
    auth: {
      get publicKey() {
        return mockPublicKey
      },
      issuer: 'https://auth.acme.test',
      audience: 'billing-api',
    },
  },
}))

function sign(claims: Record<string, unknown>, key = privateKey, options: jwt.SignOptions = {}) {
  return jwt.sign(
    { sub: 'user-1', tid: 'tenant-1', iss: 'https://auth.acme.test', aud: 'billing-api', ...claims },
    key,
    { algorithm: 'RS256', expiresIn: 60, ...options },
  )
}

function codeOf(token: string): string | undefined {
  try {
    verifyToken(token)
  } catch (error) {
    return error instanceof TokenError ? error.code : 'other'
  }
  return undefined
}

describe('verifyToken', () => {
  it('accepts a token for this audience', () => {
    const claims = verifyToken(sign({ scope: 'invoices:read invoices:write' }))
    expect(claims.sub).toBe('user-1')
    expect(claims.tid).toBe('tenant-1')
    expect(claims.scopes).toEqual(['invoices:read', 'invoices:write'])
    expect(claims.audience).toEqual(['billing-api'])
  })

  it('accepts an audience list that contains this service', () => {
    const claims = verifyToken(sign({ aud: ['reports-api', 'billing-api'] }))
    expect(claims.audience).toEqual(['reports-api', 'billing-api'])
  })

  it('rejects another issuer', () => {
    expect(codeOf(sign({ iss: 'https://auth.other.test' }))).toBe('wrong_issuer')
  })

  it('rejects an unrelated audience', () => {
    expect(codeOf(sign({ aud: 'reports-api' }))).toBe('wrong_audience')
    expect(codeOf(sign({ aud: ['reports-api', 'search-api'] }))).toBe('wrong_audience')
  })

  it('rejects a token without audience', () => {
    expect(codeOf(sign({ aud: undefined }))).toBe('wrong_audience')
  })

  it('rejects an expired token', () => {
    expect(codeOf(sign({}, privateKey, { expiresIn: -10 }))).toBe('expired')
  })

  it('rejects a token signed with another key', () => {
    expect(codeOf(sign({}, otherPrivateKey))).toBe('invalid_signature')
  })

  it('rejects a token without tenant', () => {
    expect(codeOf(sign({ tid: undefined }))).toBe('malformed')
  })
})
""",
        ),
    },
    [
        bug(
            "src/auth/verify.ts",
            "payload.aud?.includes(",
            "audience is checked with includes on a value that may be a plain string, which is a substring match, so billing-api-staging passes for billing-api",
            ["substring", "includes(", "partial match", "billing-api-", "not an array", "string aud"],
            "high",
            "When aud is a string, includes() does a substring test, so tokens issued for 'billing-api-staging' or 'billing-api-admin' are accepted by the service whose audience is 'billing-api'.",
        )
    ],
)
case(
    "clean-cors-url-parse",
    {
        "apps/gateway/src/config.ts": patch(
            r"""export const config = {
  env: process.env.NODE_ENV ?? 'development',
  port: Number(process.env.PORT ?? 8080),
  upstream: process.env.UPSTREAM_URL ?? 'http://localhost:3000',
  corsOrigins: (process.env.CORS_ORIGINS ?? '')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean),
}
""",
            (
                r"""  corsOrigins: (process.env.CORS_ORIGINS ?? '')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean),
""",
                r"""  // Extra origins for local development only, never honoured in production.
  devOrigins: new Set<string>(
    process.env.NODE_ENV === 'production'
      ? []
      : (process.env.CORS_DEV_ORIGINS ?? '')
          .split(',')
          .map((origin) => origin.trim())
          .filter(Boolean),
  ),
  corsMaxAgeSeconds: Number(process.env.CORS_MAX_AGE ?? 600),
""",
            ),
        ),
        "apps/gateway/src/cors/origins.ts": (
            "",
            r"""import { config } from '../config'

// Apex domains: the domain itself and every subdomain of it are allowed.
const ALLOWED_DOMAINS = new Set(['example.com'])

// Preview deployments live on their own domain and are matched as a whole, one number per pull request.
const PREVIEW_ORIGIN = /^https:\/\/pr-\d+\.preview\.exampleapps\.net$/

function parseOrigin(raw: string): URL | null {
  try {
    return new URL(raw)
  } catch {
    return null
  }
}

function inAllowedDomain(hostname: string): boolean {
  for (const domain of ALLOWED_DOMAINS) {
    if (hostname === domain || hostname.endsWith(`.${domain}`)) {
      return true
    }
  }
  return false
}

export function isAllowedOrigin(raw: string): boolean {
  if (config.devOrigins.has(raw) || PREVIEW_ORIGIN.test(raw)) {
    return true
  }
  const url = parseOrigin(raw)
  if (url === null || url.protocol !== 'https:') {
    return false
  }
  // A browser sends scheme://host and nothing else. Anything that does not survive a round trip
  // (credentials, path, default port, upper case host) is not an origin we issued, and ports are not allowed.
  if (url.origin !== raw || url.port !== '') {
    return false
  }
  return inAllowedDomain(url.hostname)
}
""",
        ),
        "apps/gateway/src/cors/index.ts": (
            r"""import { NextFunction, Request, Response } from 'express'
import { config } from '../config'

export function cors(req: Request, res: Response, next: NextFunction) {
  const origin = req.get('Origin')
  if (origin && config.corsOrigins.includes(origin)) {
    res.set('Access-Control-Allow-Origin', origin)
    res.set('Access-Control-Allow-Credentials', 'true')
    res.set('Vary', 'Origin')
  }
  if (req.method === 'OPTIONS') {
    res.set('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE')
    res.set('Access-Control-Allow-Headers', 'Content-Type, Authorization')
    res.sendStatus(204)
    return
  }
  next()
}
""",
            r"""import { NextFunction, Request, RequestHandler, Response } from 'express'
import { isAllowedOrigin } from './origins'

const ALLOWED_METHODS = 'GET,POST,PUT,PATCH,DELETE,OPTIONS'
const ALLOWED_HEADERS = 'Content-Type, Authorization, X-Request-Id'

export interface CorsOptions {
  maxAgeSeconds: number
}

export function cors(options: CorsOptions): RequestHandler {
  return (req: Request, res: Response, next: NextFunction) => {
    const origin = req.get('Origin')
    res.vary('Origin')
    const allowed = origin !== undefined && isAllowedOrigin(origin)
    if (allowed) {
      res.set('Access-Control-Allow-Origin', origin)
      res.set('Access-Control-Allow-Credentials', 'true')
    }
    if (req.method === 'OPTIONS') {
      if (allowed) {
        res.set('Access-Control-Allow-Methods', ALLOWED_METHODS)
        res.set('Access-Control-Allow-Headers', ALLOWED_HEADERS)
        res.set('Access-Control-Max-Age', String(options.maxAgeSeconds))
      }
      res.sendStatus(204)
      return
    }
    next()
  }
}
""",
        ),
        "apps/gateway/src/server.ts": patch(
            r"""import express from 'express'
import { config } from './config'
import { cors } from './cors'
import { proxyRoutes } from './proxy'

export function createServer() {
  const app = express()
  app.use(cors)
  app.use('/', proxyRoutes)
  return app
}
""",
            (
                r"""  app.use(cors)
""",
                r"""  app.use(cors({ maxAgeSeconds: config.corsMaxAgeSeconds }))
""",
            ),
        ),
        "apps/gateway/test/cors/origins.test.ts": (
            "",
            r"""import { isAllowedOrigin } from '../../src/cors/origins'

jest.mock('../../src/config', () => ({
  config: { devOrigins: new Set(['http://localhost:5173']) },
}))

describe('isAllowedOrigin', () => {
  it.each([
    'https://example.com',
    'https://app.example.com',
    'https://eu.admin.example.com',
    'https://pr-1432.preview.exampleapps.net',
    'http://localhost:5173',
  ])('allows %s', (origin) => {
    expect(isAllowedOrigin(origin)).toBe(true)
  })

  it.each([
    ['look-alike suffix', 'https://example.com.evil.io'],
    ['look-alike prefix', 'https://evilexample.com'],
    ['subdomain of a look-alike', 'https://app.example.com.attacker.net'],
    ['credentials in the URL', 'https://example.com@evil.io'],
    ['path in the origin', 'https://evil.io/.example.com'],
    ['plain http', 'http://app.example.com'],
    ['explicit port', 'https://app.example.com:8443'],
    ['trailing dot', 'https://example.com.'],
    ['upper case host', 'https://APP.example.com'],
    ['unlisted dev origin', 'http://localhost:9999'],
    ['preview on the wrong domain', 'https://pr-12.preview.example.org'],
    ['preview with a suffix', 'https://pr-12.preview.exampleapps.net.evil.io'],
    ['preview without a number', 'https://pr-x.preview.exampleapps.net'],
    ['the literal null origin', 'null'],
    ['garbage', 'not a url'],
    ['empty string', ''],
  ])('rejects %s', (_label, origin) => {
    expect(isAllowedOrigin(origin)).toBe(false)
  })
})
""",
        ),
        "apps/gateway/test/cors/index.test.ts": (
            "",
            r"""import express from 'express'
import request from 'supertest'
import { cors } from '../../src/cors'

jest.mock('../../src/config', () => ({
  config: { devOrigins: new Set<string>() },
}))

const app = express()
app.use(cors({ maxAgeSeconds: 120 }))
app.get('/ping', (_req, res) => {
  res.send('pong')
})

describe('cors middleware', () => {
  it('reflects an allowed origin with credentials', async () => {
    const res = await request(app).get('/ping').set('Origin', 'https://app.example.com')
    expect(res.headers['access-control-allow-origin']).toBe('https://app.example.com')
    expect(res.headers['access-control-allow-credentials']).toBe('true')
    expect(res.headers.vary).toContain('Origin')
    expect(res.text).toBe('pong')
  })

  it('does not reflect a look-alike origin, and still varies on Origin', async () => {
    const res = await request(app).get('/ping').set('Origin', 'https://example.com.evil.io')
    expect(res.headers['access-control-allow-origin']).toBeUndefined()
    expect(res.headers['access-control-allow-credentials']).toBeUndefined()
    expect(res.headers.vary).toContain('Origin')
  })

  it('answers a preflight from an allowed origin', async () => {
    const res = await request(app)
      .options('/ping')
      .set('Origin', 'https://app.example.com')
      .set('Access-Control-Request-Method', 'PATCH')
    expect(res.status).toBe(204)
    expect(res.headers['access-control-allow-methods']).toContain('PATCH')
    expect(res.headers['access-control-max-age']).toBe('120')
  })

  it('answers a preflight from a foreign origin without permission headers', async () => {
    const res = await request(app).options('/ping').set('Origin', 'https://evil.io')
    expect(res.status).toBe(204)
    expect(res.headers['access-control-allow-methods']).toBeUndefined()
  })
})
""",
        ),
    },
    [],
)
case(
    "clean-ssrf-guarded-webhook",
    {
        "apps/api/src/integrations/safe-fetch.ts": (
            "",
            r"""import dns from 'node:dns/promises'
import type { LookupAddress } from 'node:dns'
import net from 'node:net'
import { Agent, fetch } from 'undici'
import type { Response } from 'undici'

export class UnsafeTargetError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'UnsafeTargetError'
  }
}

export interface SafeFetchInit {
  method?: string
  headers?: Record<string, string>
  body?: string
  timeoutMs?: number
  maxBodyBytes?: number
}

export interface SafeResponse {
  status: number
  location: string | null
  body: string
}

function isBlockedV4(address: string): boolean {
  const [a, b] = address.split('.').map((part) => parseInt(part, 10))
  return (
    a === 0 ||
    a === 10 ||
    a === 127 ||
    (a === 100 && b >= 64 && b <= 127) ||
    (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    a >= 224
  )
}

function isBlockedV6(address: string): boolean {
  const lower = address.toLowerCase()
  if (lower === '::' || lower === '::1') {
    return true
  }
  const dotted = lower.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/)
  if (dotted) {
    return isBlockedV4(dotted[1])
  }
  const hex = lower.match(/^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/)
  if (hex) {
    const high = parseInt(hex[1], 16)
    const low = parseInt(hex[2], 16)
    return isBlockedV4(`${high >> 8}.${high & 255}.${low >> 8}.${low & 255}`)
  }
  const first = parseInt(lower.split(':')[0] || '0', 16)
  const uniqueLocal = (first & 0xfe00) === 0xfc00
  const linkLocal = (first & 0xffc0) === 0xfe80
  return uniqueLocal || linkLocal
}

/** Anything that is not a plain public unicast address is blocked, including text that is not an IP at all. */
export function isBlockedAddress(address: string): boolean {
  if (net.isIPv4(address)) {
    return isBlockedV4(address)
  }
  if (net.isIPv6(address)) {
    return isBlockedV6(address)
  }
  return true
}

export function parseTarget(raw: string): URL {
  let url: URL
  try {
    url = new URL(raw)
  } catch {
    throw new UnsafeTargetError('invalid url')
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    throw new UnsafeTargetError('unsupported protocol')
  }
  if (url.username !== '' || url.password !== '') {
    throw new UnsafeTargetError('credentials in the url are not allowed')
  }
  return url
}

/** Resolves a host and requires every answer to be public: a mixed answer is as bad as a private one. */
export async function resolvePublicAddress(hostname: string): Promise<LookupAddress> {
  const host = hostname.replace(/^\[(.*)\]$/, '$1')
  const records = await dns.lookup(host, { all: true, verbatim: true })
  if (records.length === 0) {
    throw new UnsafeTargetError(`no address found for ${host}`)
  }
  if (records.some((record) => isBlockedAddress(record.address))) {
    throw new UnsafeTargetError(`${host} resolves to a non-public address`)
  }
  return records[0]
}

async function readLimited(response: Response, maxBytes: number): Promise<string> {
  if (response.body === null) {
    return ''
  }
  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let total = 0
  while (total < maxBytes) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }
    chunks.push(value)
    total += value.byteLength
  }
  await reader.cancel().catch(() => undefined)
  return Buffer.concat(chunks).subarray(0, maxBytes).toString('utf8')
}

/**
 * The only way the API sends a request to an address a customer chose.
 * The host is resolved once, checked, and the connection is pinned to that answer (no second lookup that
 * could return another address). Redirects are never followed: the caller gets the 3xx and its Location.
 */
export async function safeFetch(rawUrl: string, init: SafeFetchInit = {}): Promise<SafeResponse> {
  const url = parseTarget(rawUrl)
  const pinned = await resolvePublicAddress(url.hostname)
  const dispatcher = new Agent({
    connect: {
      lookup: (_hostname, options, callback) => {
        if (options.all) {
          callback(null, [{ address: pinned.address, family: pinned.family }])
        } else {
          callback(null, pinned.address, pinned.family)
        }
      },
    },
  })
  try {
    const response = await fetch(url, {
      method: init.method ?? 'GET',
      headers: init.headers,
      body: init.body,
      redirect: 'manual',
      dispatcher,
      signal: AbortSignal.timeout(init.timeoutMs ?? 5000),
    })
    const body = await readLimited(response, init.maxBodyBytes ?? 4096)
    return { status: response.status, location: response.headers.get('location'), body }
  } finally {
    await dispatcher.destroy()
  }
}
""",
        ),
        "apps/api/src/integrations/url-guard.ts": (
            r"""import dns from 'node:dns/promises'
import net from 'node:net'

const PRIVATE_V4 = [/^10\./, /^127\./, /^169\.254\./, /^172\.(1[6-9]|2\d|3[01])\./, /^192\.168\./, /^0\./]

function isPrivate(address: string): boolean {
  if (net.isIPv6(address)) {
    const lower = address.toLowerCase()
    return lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')
  }
  return PRIVATE_V4.some((pattern) => pattern.test(address))
}

export async function assertPublicUrl(raw: string): Promise<URL> {
  const url = new URL(raw)
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    throw new Error('unsupported protocol')
  }
  const records = await dns.lookup(url.hostname, { all: true })
  if (records.length === 0 || records.some((record) => isPrivate(record.address))) {
    throw new Error('target address is not public')
  }
  return url
}
""",
            r"""import { parseTarget, resolvePublicAddress } from './safe-fetch'

/**
 * Early validation when a webhook is saved, so the customer gets an error right away.
 * It is not a security boundary: deliveries and tests go through safeFetch, which checks again.
 */
export async function assertPublicUrl(raw: string): Promise<URL> {
  const url = parseTarget(raw)
  await resolvePublicAddress(url.hostname)
  return url
}
""",
        ),
        "apps/api/src/integrations/webhook-routes.ts": (
            r"""import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { createWebhook, deleteWebhook, listWebhooks } from './webhook-service'
import { assertPublicUrl } from './url-guard'

export const router = Router()

router.get('/webhooks', requireAuth, async (req, res, next) => {
  try {
    res.json(await listWebhooks(req.user.tenantId))
  } catch (error) {
    next(error)
  }
})

router.post('/webhooks', requireAuth, async (req, res, next) => {
  try {
    res.status(201).json(await createWebhook(req.user.tenantId, req.body))
  } catch (error) {
    next(error)
  }
})

router.post('/webhooks/test', requireAuth, async (req, res, next) => {
  try {
    const { url } = req.body ?? {}
    if (typeof url !== 'string') {
      return res.status(400).json({ error: 'url is required' })
    }
    await assertPublicUrl(url)
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'webhook.test' }),
      signal: AbortSignal.timeout(5000),
    })
    return res.json({ status: response.status })
  } catch (error) {
    return next(error)
  }
})

router.delete('/webhooks/:id', requireAuth, async (req, res, next) => {
  try {
    const removed = await deleteWebhook(req.user.tenantId, req.params.id)
    res.status(removed ? 204 : 404).end()
  } catch (error) {
    next(error)
  }
})
""",
            r"""import { randomUUID } from 'node:crypto'
import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { logger } from '../logger'
import { createWebhook, deleteWebhook, listWebhooks } from './webhook-service'
import { UnsafeTargetError, safeFetch } from './safe-fetch'

export const router = Router()

router.get('/webhooks', requireAuth, async (req, res, next) => {
  try {
    res.json(await listWebhooks(req.user.tenantId))
  } catch (error) {
    next(error)
  }
})

router.post('/webhooks', requireAuth, async (req, res, next) => {
  try {
    res.status(201).json(await createWebhook(req.user.tenantId, req.body))
  } catch (error) {
    if (error instanceof UnsafeTargetError) {
      return res.status(400).json({ error: error.message })
    }
    return next(error)
  }
})

router.post('/webhooks/test', requireAuth, async (req, res, next) => {
  try {
    const { url } = req.body ?? {}
    if (typeof url !== 'string' || url.length === 0) {
      return res.status(400).json({ error: 'url is required' })
    }
    const started = Date.now()
    const result = await safeFetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'User-Agent': 'Acme-Webhooks/1.0' },
      body: JSON.stringify({ id: randomUUID(), type: 'webhook.test' }),
      timeoutMs: 5000,
    })
    logger.info({ tenantId: req.user.tenantId, status: result.status }, 'webhook test sent')
    return res.json({
      status: result.status,
      redirectTo: result.location,
      ms: Date.now() - started,
      body: result.body.slice(0, 500),
    })
  } catch (error) {
    if (error instanceof UnsafeTargetError) {
      return res.status(400).json({ error: error.message })
    }
    logger.warn({ tenantId: req.user.tenantId, err: error }, 'webhook test failed')
    return res.status(502).json({ error: 'delivery failed' })
  }
})

router.delete('/webhooks/:id', requireAuth, async (req, res, next) => {
  try {
    const removed = await deleteWebhook(req.user.tenantId, req.params.id)
    res.status(removed ? 204 : 404).end()
  } catch (error) {
    next(error)
  }
})
""",
        ),
        "apps/api/src/jobs/redeliver-webhooks.ts": (
            "",
            r"""import { createHmac } from 'node:crypto'
import { db } from '../db'
import { logger } from '../logger'
import { UnsafeTargetError, safeFetch } from '../integrations/safe-fetch'

const MAX_ATTEMPTS = 5
const BACKOFF_SECONDS = [0, 30, 120, 600, 3600]

interface PendingDelivery {
  id: string
  url: string
  secret: string
  payload: string
  attempts: number
}

function sign(secret: string, body: string): string {
  return createHmac('sha256', secret).update(body).digest('hex')
}

async function nextBatch(limit: number): Promise<PendingDelivery[]> {
  const { rows } = await db.query(
    `SELECT d.id, w.url, w.secret, d.payload::text AS payload, d.attempts
       FROM webhook_deliveries d
       JOIN webhooks w ON w.id = d.webhook_id
      WHERE d.status = 'pending' AND d.next_attempt_at <= now()
      ORDER BY d.next_attempt_at
      LIMIT $1`,
    [limit],
  )
  return rows
}

async function markDelivered(id: string, status: number): Promise<void> {
  await db.query(
    `UPDATE webhook_deliveries SET status = 'delivered', last_status = $2::int, delivered_at = now() WHERE id = $1`,
    [id, status],
  )
}

async function markFailed(id: string, reason: string): Promise<void> {
  await db.query(
    `UPDATE webhook_deliveries SET status = 'failed', last_error = $2 WHERE id = $1`,
    [id, reason],
  )
}

async function scheduleRetry(delivery: PendingDelivery, reason: string): Promise<void> {
  const attempts = delivery.attempts + 1
  const delay = BACKOFF_SECONDS[Math.min(attempts, BACKOFF_SECONDS.length - 1)]
  await db.query(
    `UPDATE webhook_deliveries
        SET attempts = $2::int,
            status = CASE WHEN $2::int >= $3::int THEN 'failed' ELSE 'pending' END,
            next_attempt_at = now() + make_interval(secs => $4::double precision),
            last_error = $5
      WHERE id = $1`,
    [delivery.id, attempts, MAX_ATTEMPTS, delay, reason],
  )
}

async function deliver(delivery: PendingDelivery): Promise<void> {
  try {
    const result = await safeFetch(delivery.url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Signature': sign(delivery.secret, delivery.payload),
      },
      body: delivery.payload,
      timeoutMs: 10_000,
    })
    if (result.status >= 200 && result.status < 300) {
      await markDelivered(delivery.id, result.status)
      return
    }
    await scheduleRetry(delivery, `http ${result.status}`)
  } catch (error) {
    if (error instanceof UnsafeTargetError) {
      logger.warn({ deliveryId: delivery.id, reason: error.message }, 'webhook target is not public, giving up')
      await markFailed(delivery.id, error.message)
      return
    }
    logger.warn({ deliveryId: delivery.id, err: error }, 'webhook redelivery failed')
    await scheduleRetry(delivery, (error as Error).message)
  }
}

export async function redeliverPending(limit = 50): Promise<number> {
  const batch = await nextBatch(limit)
  for (const delivery of batch) {
    await deliver(delivery)
  }
  return batch.length
}
""",
        ),
        "apps/api/test/integrations/safe-fetch.test.ts": (
            "",
            r"""import dns from 'node:dns/promises'
import { fetch } from 'undici'
import { UnsafeTargetError, isBlockedAddress, safeFetch } from '../../src/integrations/safe-fetch'

jest.mock('node:dns/promises', () => ({ __esModule: true, default: { lookup: jest.fn() } }))
jest.mock('undici', () => ({
  Agent: jest.fn().mockImplementation((options) => ({ options, destroy: jest.fn().mockResolvedValue(undefined) })),
  fetch: jest.fn(),
}))

const lookup = dns.lookup as unknown as jest.Mock
const fetchMock = fetch as unknown as jest.Mock

beforeEach(() => {
  lookup.mockReset()
  fetchMock.mockReset()
})

describe('isBlockedAddress', () => {
  it.each([
    '0.0.0.0', '10.1.2.3', '100.64.0.1', '127.0.0.1', '169.254.169.254', '172.16.0.9', '172.31.255.255',
    '192.168.1.1', '224.0.0.1', '::', '::1', 'fc00::1', 'fd12:3456::1', 'fe80::1', '::ffff:127.0.0.1',
    '::ffff:a9fe:a9fe', 'not-an-ip',
  ])('blocks %s', (address) => {
    expect(isBlockedAddress(address)).toBe(true)
  })

  it.each(['8.8.8.8', '93.184.216.34', '172.32.0.1', '100.63.0.1', '2606:4700:4700::1111', '::ffff:8.8.8.8'])(
    'allows %s',
    (address) => {
      expect(isBlockedAddress(address)).toBe(false)
    },
  )
})

describe('safeFetch', () => {
  it.each([
    'ftp://hooks.example.com/x',
    'http://user:secret@hooks.example.com/x',
    'not a url',
  ])('refuses %s before any lookup', async (url) => {
    await expect(safeFetch(url)).rejects.toBeInstanceOf(UnsafeTargetError)
    expect(lookup).not.toHaveBeenCalled()
  })

  it('refuses a host that resolves to a private address', async () => {
    lookup.mockResolvedValue([{ address: '10.0.0.5', family: 4 }])
    await expect(safeFetch('https://hooks.example.com/x')).rejects.toBeInstanceOf(UnsafeTargetError)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('refuses a host with one public and one private answer', async () => {
    lookup.mockResolvedValue([
      { address: '93.184.216.34', family: 4 },
      { address: '169.254.169.254', family: 4 },
    ])
    await expect(safeFetch('https://hooks.example.com/x')).rejects.toBeInstanceOf(UnsafeTargetError)
  })

  it('looks up bracketed IPv6 literals without the brackets', async () => {
    lookup.mockResolvedValue([{ address: '::1', family: 6 }])
    await expect(safeFetch('http://[::1]:8080/x')).rejects.toBeInstanceOf(UnsafeTargetError)
    expect(lookup).toHaveBeenCalledWith('::1', expect.anything())
  })

  it('pins the connection to the checked address and does not follow redirects', async () => {
    lookup.mockResolvedValue([{ address: '93.184.216.34', family: 4 }])
    fetchMock.mockResolvedValue(
      new Response('moved', { status: 302, headers: { Location: 'http://169.254.169.254/latest' } }),
    )
    const result = await safeFetch('https://hooks.example.com/x', { method: 'POST', body: '{}' })
    expect(result).toEqual({ status: 302, location: 'http://169.254.169.254/latest', body: 'moved' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const init = fetchMock.mock.calls[0][1]
    expect(init.redirect).toBe('manual')
    const callback = jest.fn()
    init.dispatcher.options.connect.lookup('hooks.example.com', {}, callback)
    expect(callback).toHaveBeenCalledWith(null, '93.184.216.34', 4)
    const listCallback = jest.fn()
    init.dispatcher.options.connect.lookup('hooks.example.com', { all: true }, listCallback)
    expect(listCallback).toHaveBeenCalledWith(null, [{ address: '93.184.216.34', family: 4 }])
  })
})
""",
        ),
    },
    [],
)
case(
    "clean-money-integer-cents",
    {
        "src/billing/money.ts": (
            "",
            r"""/**
 * Money is a whole number of cents everywhere in the code base.
 * Decimals exist only at the edges: parsed from the database or the API with toCents, printed with formatCents.
 */

const DECIMAL_AMOUNT = /^(\d{1,9})(?:\.(\d{1,2}))?$/

// 10 billion in cents. With a rate of at most 50% the product in vatCents stays below Number.MAX_SAFE_INTEGER.
export const MAX_CENTS = 1_000_000_000_000
const MAX_RATE_BP = 5000

export function assertCents(value: number): void {
  if (!Number.isSafeInteger(value) || value < 0 || value > MAX_CENTS) {
    throw new RangeError(`not a valid amount in cents: ${value}`)
  }
}

/** "19.99" -> 1999, "5.5" -> 550, "7" -> 700. Anything else ("1e3", "1.234", "-1", " ") throws. */
export function toCents(decimal: string): number {
  const match = DECIMAL_AMOUNT.exec(decimal.trim())
  if (match === null) {
    throw new RangeError(`invalid amount: ${JSON.stringify(decimal)}`)
  }
  const whole = parseInt(match[1], 10)
  const fraction = parseInt((match[2] ?? '').padEnd(2, '0'), 10)
  return whole * 100 + fraction
}

export function sumCents(values: number[]): number {
  const total = values.reduce((sum, value) => sum + value, 0)
  assertCents(total)
  return total
}

/**
 * VAT for a net amount, rate in basis points (2200 = 22%).
 * Rounding rule: half up, applied once to the invoice net total and never per line.
 */
export function vatCents(netCents: number, rateBp: number): number {
  assertCents(netCents)
  if (!Number.isInteger(rateBp) || rateBp < 0 || rateBp > MAX_RATE_BP) {
    throw new RangeError(`invalid rate: ${rateBp}`)
  }
  return Math.round((netCents * rateBp) / 10000)
}

/** Display only. Never feed the result back into a calculation. */
export function formatCents(cents: number, currency: string): string {
  assertCents(cents)
  return `${(cents / 100).toFixed(2)} ${currency}`
}
""",
        ),
        "src/billing/invoice.ts": (
            r"""import { Order } from '../orders/repository'

export interface InvoiceLine {
  sku: string
  qty: number
  unitPrice: number
}

export function buildInvoice(order: Order) {
  const lines: InvoiceLine[] = order.lines.map((line) => ({
    sku: line.sku,
    qty: line.qty,
    unitPrice: parseFloat(line.unitPrice),
  }))
  const net = lines.reduce((sum, line) => sum + line.unitPrice * line.qty, 0)
  const vat = net * 0.22
  return { orderId: order.id, currency: order.currency, lines, net, vat, total: net + vat }
}
""",
            r"""import { Order } from '../orders/repository'
import { formatCents, sumCents, toCents, vatCents } from './money'

export const VAT_RATE_BP = 2200

export interface InvoiceLine {
  sku: string
  qty: number
  unitCents: number
  netCents: number
}

export interface Invoice {
  orderId: string
  currency: string
  lines: InvoiceLine[]
  netCents: number
  vatCents: number
  totalCents: number
}

export function buildInvoice(order: Order): Invoice {
  const lines: InvoiceLine[] = order.lines.map((line) => {
    const unitCents = toCents(line.unitPrice)
    return { sku: line.sku, qty: line.qty, unitCents, netCents: unitCents * line.qty }
  })
  const netCents = sumCents(lines.map((line) => line.netCents))
  const vat = vatCents(netCents, VAT_RATE_BP)
  return {
    orderId: order.id,
    currency: order.currency,
    lines,
    netCents,
    vatCents: vat,
    totalCents: netCents + vat,
  }
}

export function describeInvoice(invoice: Invoice): string {
  const net = formatCents(invoice.netCents, invoice.currency)
  const vat = formatCents(invoice.vatCents, invoice.currency)
  const total = formatCents(invoice.totalCents, invoice.currency)
  return `net ${net}, VAT ${vat}, total ${total}`
}
""",
        ),
        "src/orders/ids.ts": (
            "",
            r"""// Order ids are bigint columns. They travel as decimal strings and are never converted to Number,
// which would silently corrupt every id above 2^53.
const ORDER_ID = /^[1-9]\d{0,18}$/
const MAX_BIGINT = 9223372036854775807n

export function parseOrderId(raw: string): string | null {
  if (!ORDER_ID.test(raw)) {
    return null
  }
  return BigInt(raw) <= MAX_BIGINT ? raw : null
}
""",
        ),
        "src/orders/repository.ts": patch(
            r"""import { db } from '../db'

export interface OrderLine {
  sku: string
  qty: number
  unitPrice: string
}

export interface Order {
  id: string
  tenantId: string
  currency: string
  lines: OrderLine[]
}

export async function getOrder(tenantId: string, id: number): Promise<Order | null> {
  const { rows } = await db.query(
    `SELECT o.id, o.currency, l.sku, l.qty, l.unit_price AS "unitPrice"
       FROM orders o
       JOIN order_lines l ON l.order_id = o.id
      WHERE o.tenant_id = $1 AND o.id = $2
      ORDER BY l.position`,
    [tenantId, id],
  )
  if (rows.length === 0) {
    return null
  }
  return {
    id: String(rows[0].id),
    tenantId,
    currency: rows[0].currency,
    lines: rows.map((row) => ({ sku: row.sku, qty: row.qty, unitPrice: row.unitPrice })),
  }
}
""",
            (
                r"""export async function getOrder(tenantId: string, id: number): Promise<Order | null> {
  const { rows } = await db.query(
    `SELECT o.id, o.currency, l.sku, l.qty, l.unit_price AS "unitPrice"
""",
                r"""/** `id` is the decimal string of the bigint key, see parseOrderId. */
export async function getOrder(tenantId: string, id: string): Promise<Order | null> {
  const { rows } = await db.query(
    `SELECT o.id::text AS id, o.currency, l.sku, l.qty, l.unit_price::text AS "unitPrice"
""",
            ),
            (
                r"""      WHERE o.tenant_id = $1 AND o.id = $2
""",
                r"""      WHERE o.tenant_id = $1 AND o.id = $2::bigint
""",
            ),
            (
                r"""    id: String(rows[0].id),
""",
                r"""    id: rows[0].id,
""",
            ),
        ),
        "src/billing/routes.ts": patch(
            r"""import { Router } from 'express'
import { requireAuth } from '../auth/middleware'
import { getOrder } from '../orders/repository'
import { buildInvoice } from './invoice'

export const router = Router()

router.get('/orders/:id/invoice', requireAuth, async (req, res, next) => {
  try {
    const order = await getOrder(req.user.tenantId, Number(req.params.id))
    if (!order) {
      return res.status(404).json({ error: 'not_found' })
    }
    return res.json(buildInvoice(order))
  } catch (error) {
    return next(error)
  }
})
""",
            (
                r"""import { getOrder } from '../orders/repository'
import { buildInvoice } from './invoice'
""",
                r"""import { parseOrderId } from '../orders/ids'
import { getOrder } from '../orders/repository'
import { buildInvoice, describeInvoice } from './invoice'
""",
            ),
            (
                r"""    const order = await getOrder(req.user.tenantId, Number(req.params.id))
    if (!order) {
      return res.status(404).json({ error: 'not_found' })
    }
    return res.json(buildInvoice(order))
""",
                r"""    const id = parseOrderId(req.params.id)
    if (id === null) {
      return res.status(400).json({ error: 'invalid_order_id' })
    }
    const order = await getOrder(req.user.tenantId, id)
    if (!order) {
      return res.status(404).json({ error: 'not_found' })
    }
    const invoice = buildInvoice(order)
    return res.json({ ...invoice, summary: describeInvoice(invoice) })
""",
            ),
        ),
        "test/billing/invoice.test.ts": (
            "",
            r"""import { buildInvoice, describeInvoice } from '../../src/billing/invoice'
import { MAX_CENTS, formatCents, sumCents, toCents, vatCents } from '../../src/billing/money'
import { parseOrderId } from '../../src/orders/ids'

describe('toCents', () => {
  it.each([
    ['19.99', 1999],
    ['5.5', 550],
    ['7', 700],
    ['0.05', 5],
    [' 12.30 ', 1230],
    ['999999999.99', 99999999999],
  ])('parses %s', (input, expected) => {
    expect(toCents(input)).toBe(expected)
  })

  it.each(['1e3', '1.234', '-1', '', ' ', '1,50', '.5', '12.', '0x10', '1234567890'])('rejects %j', (input) => {
    expect(() => toCents(input)).toThrow(RangeError)
  })
})

describe('sumCents', () => {
  it('adds exact integers', () => {
    expect(sumCents([10, 20])).toBe(30)
    expect(sumCents([])).toBe(0)
  })

  it('rejects fractions, negatives and absurd totals', () => {
    expect(() => sumCents([0.5])).toThrow(RangeError)
    expect(() => sumCents([-1])).toThrow(RangeError)
    expect(() => sumCents([MAX_CENTS, 1])).toThrow(RangeError)
  })
})

describe('vatCents', () => {
  it('rounds half up', () => {
    expect(vatCents(125, 1000)).toBe(13)
    expect(vatCents(1, 5000)).toBe(1)
    expect(vatCents(1999, 2200)).toBe(440)
    expect(vatCents(2, 2200)).toBe(0)
  })

  it('is exact on large amounts', () => {
    expect(vatCents(1_000_000_000_000, 2200)).toBe(220_000_000_000)
  })

  it('rejects a rate that is not whole basis points', () => {
    expect(() => vatCents(100, 22.5)).toThrow(RangeError)
    expect(() => vatCents(100, -1)).toThrow(RangeError)
  })
})

describe('formatCents', () => {
  it('prints two decimals for display', () => {
    expect(formatCents(1999, 'EUR')).toBe('19.99 EUR')
    expect(formatCents(5, 'USD')).toBe('0.05 USD')
    expect(formatCents(100000, 'EUR')).toBe('1000.00 EUR')
  })
})

describe('buildInvoice', () => {
  const order = {
    id: '9007199254740993',
    tenantId: 't1',
    currency: 'EUR',
    lines: [
      { sku: 'A-1', qty: 2, unitPrice: '19.99' },
      { sku: 'B-2', qty: 1, unitPrice: '5.50' },
    ],
  }

  it('computes every amount in integer cents', () => {
    const invoice = buildInvoice(order)
    expect(invoice.lines.map((line) => line.netCents)).toEqual([3998, 550])
    expect(invoice.netCents).toBe(4548)
    expect(invoice.vatCents).toBe(1001)
    expect(invoice.totalCents).toBe(5549)
  })

  it('keeps the bigint order id as the exact string', () => {
    expect(buildInvoice(order).orderId).toBe('9007199254740993')
  })

  it('describes the invoice for display', () => {
    expect(describeInvoice(buildInvoice(order))).toBe('net 45.48 EUR, VAT 10.01 EUR, total 55.49 EUR')
  })
})

describe('parseOrderId', () => {
  it('returns ids above 2^53 unchanged', () => {
    expect(parseOrderId('9007199254740993')).toBe('9007199254740993')
    expect(parseOrderId('9223372036854775807')).toBe('9223372036854775807')
  })

  it.each(['0', '-1', '01', '1e3', '12abc', ' 12', '1.5', '', '9223372036854775808', '99999999999999999999'])(
    'rejects %j',
    (raw) => {
      expect(parseOrderId(raw)).toBeNull()
    },
  )
})
""",
        ),
    },
    [],
)


case(
    "dst-day-boundary",
    {
        "src/reports/timezone.ts": (
            "",
            """const formatters = new Map<string, Intl.DateTimeFormat>()

function formatterFor(timeZone: string): Intl.DateTimeFormat {
  let formatter = formatters.get(timeZone)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      hourCycle: 'h23',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
    formatters.set(timeZone, formatter)
  }
  return formatter
}

function partsAt(at: Date, timeZone: string): Record<string, number> {
  const parts: Record<string, number> = {}
  for (const part of formatterFor(timeZone).formatToParts(at)) {
    if (part.type !== 'literal') {
      parts[part.type] = Number(part.value)
    }
  }
  return parts
}

/** Offset of the zone from UTC at the given instant, in milliseconds. */
export function zoneOffsetMs(at: Date, timeZone: string): number {
  const p = partsAt(at, timeZone)
  const wall = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second)
  return wall - Math.floor(at.getTime() / 1000) * 1000
}

/** YYYY-MM-DD of the instant on the wall clock of the zone. */
export function localDateKey(at: Date, timeZone: string): string {
  const p = partsAt(at, timeZone)
  return `${p.year}-${String(p.month).padStart(2, '0')}-${String(p.day).padStart(2, '0')}`
}

/** The instant at which the wall clock of the zone shows 00:00 on the day that contains `at`. */
export function startOfLocalDay(at: Date, timeZone: string): Date {
  const p = partsAt(at, timeZone)
  const wallMidnight = Date.UTC(p.year, p.month - 1, p.day)
  let instant = wallMidnight - zoneOffsetMs(new Date(wallMidnight), timeZone)
  instant = wallMidnight - zoneOffsetMs(new Date(instant), timeZone)
  return new Date(instant)
}
""",
        ),
        "src/reports/queries.ts": patch(
            """export interface UsageFilter {
  customerId: string
  from: Date
  to: Date
  meter?: string
}

export interface Query {
  text: string
  params: unknown[]
}

export function buildUsageQuery(filter: UsageFilter): Query {
  let text =
    'SELECT occurred_at, meter, units FROM usage_events WHERE customer_id = $1 AND occurred_at >= $2 AND occurred_at < $3'
  const params: unknown[] = [filter.customerId, filter.from, filter.to]
  if (filter.meter) {
    text += ' AND meter = $4'
    params.push(filter.meter)
  }
  text += ' ORDER BY occurred_at ASC'
  return { text, params }
}
""",
            (
                """export interface UsageFilter {
  customerId: string
  from: Date
  to: Date
  meter?: string
}
""",
                """export interface UsageFilter {
  customerId: string
  from: Date
  to: Date
  meter?: string
  meters?: string[]
}
""",
            ),
            (
                """export function buildUsageQuery(filter: UsageFilter): Query {
  let text =
    'SELECT occurred_at, meter, units FROM usage_events WHERE customer_id = $1 AND occurred_at >= $2 AND occurred_at < $3'
  const params: unknown[] = [filter.customerId, filter.from, filter.to]
  if (filter.meter) {
    text += ' AND meter = $4'
    params.push(filter.meter)
  }
  text += ' ORDER BY occurred_at ASC'
  return { text, params }
}
""",
                """export function buildUsageQuery(filter: UsageFilter): Query {
  const params: unknown[] = [filter.customerId, filter.from, filter.to]
  const where = ['customer_id = $1', 'occurred_at >= $2', 'occurred_at < $3']
  if (filter.meter) {
    params.push(filter.meter)
    where.push(`meter = $${params.length}`)
  }
  if (filter.meters && filter.meters.length > 0) {
    params.push(filter.meters)
    where.push(`meter = ANY($${params.length})`)
  }
  const text = [
    'SELECT occurred_at, meter, units',
    'FROM usage_events',
    `WHERE ${where.join(' AND ')}`,
    'ORDER BY occurred_at ASC',
  ].join(' ')
  return { text, params }
}
""",
            ),
        ),
        "src/reports/usage.ts": patch(
            """import { db } from '../db'
import { buildUsageQuery } from './queries'

export interface UsageRow {
  occurred_at: Date
  meter: string
  units: number
}

export async function usageTotal(customerId: string, from: Date, to: Date): Promise<number> {
  const { text, params } = buildUsageQuery({ customerId, from, to })
  const result = await db.query(text, params)
  return result.rows.reduce((sum: number, row: UsageRow) => sum + row.units, 0)
}
""",
            (
                """import { db } from '../db'
import { buildUsageQuery } from './queries'
""",
                """import { db } from '../db'
import { logger } from '../logger'
import { buildUsageQuery } from './queries'
import { localDateKey, startOfLocalDay } from './timezone'
""",
            ),
            (
                """export async function usageTotal(customerId: string, from: Date, to: Date): Promise<number> {
  const { text, params } = buildUsageQuery({ customerId, from, to })
  const result = await db.query(text, params)
  return result.rows.reduce((sum: number, row: UsageRow) => sum + row.units, 0)
}
""",
                """export interface DayBucket {
  day: string
  start: Date
  end: Date
  units: number
}

const DEFAULT_TIMEZONE = 'Europe/Rome'

export async function totalUsage(customerId: string, from: Date, to: Date): Promise<number> {
  const { text, params } = buildUsageQuery({ customerId, from, to })
  const result = await db.query(text, params)
  logger.debug({ customerId, rows: result.rows.length }, 'usage rows loaded for total')
  return result.rows.reduce((sum: number, row: UsageRow) => sum + row.units, 0)
}

async function customerTimezone(customerId: string): Promise<string> {
  const result = await db.query('SELECT timezone FROM customers WHERE id = $1', [customerId])
  return result.rows[0]?.timezone ?? DEFAULT_TIMEZONE
}

/** One bucket per calendar day of the customer, from the day that contains `from` until `to`. */
export function dayBuckets(from: Date, to: Date, timeZone: string): DayBucket[] {
  const buckets: DayBucket[] = []
  let cursor = startOfLocalDay(from, timeZone)
  while (cursor < to) {
    const start = cursor
    cursor = new Date(cursor.getTime() + 24 * 60 * 60 * 1000)
    buckets.push({ day: localDateKey(start, timeZone), start, end: cursor, units: 0 })
  }
  return buckets
}

export async function dailyUsage(customerId: string, from: Date, to: Date): Promise<DayBucket[]> {
  const timeZone = await customerTimezone(customerId)
  const buckets = dayBuckets(from, to, timeZone)
  if (buckets.length === 0) {
    return []
  }
  const { text, params } = buildUsageQuery({
    customerId,
    from: buckets[0].start,
    to: buckets[buckets.length - 1].end,
  })
  const result = await db.query(text, params)
  for (const row of result.rows as UsageRow[]) {
    const bucket = buckets.find((b) => row.occurred_at >= b.start && row.occurred_at < b.end)
    if (bucket) {
      bucket.units += row.units
    }
  }
  logger.debug({ customerId, timeZone, buckets: buckets.length, rows: result.rows.length }, 'daily usage built')
  return buckets
}
""",
            ),
        ),
        "src/routes/usage.ts": patch(
            """import { Router } from 'express'
import { usageTotal } from '../reports/usage'

export const usageRouter = Router()

usageRouter.get('/usage/total', async (req, res) => {
  const from = new Date(String(req.query.from))
  const to = new Date(String(req.query.to))
  const total = await usageTotal(req.user.customerId, from, to)
  res.json({ total })
})
""",
            (
                """import { usageTotal } from '../reports/usage'

export const usageRouter = Router()

usageRouter.get('/usage/total', async (req, res) => {
  const from = new Date(String(req.query.from))
  const to = new Date(String(req.query.to))
  const total = await usageTotal(req.user.customerId, from, to)
  res.json({ total })
})
""",
                """import { dailyUsage, totalUsage } from '../reports/usage'

export const usageRouter = Router()

function parseRange(query: Record<string, unknown>): { from: Date; to: Date } | null {
  const from = new Date(String(query.from))
  const to = new Date(String(query.to))
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime()) || from >= to) {
    return null
  }
  return { from, to }
}

usageRouter.get('/usage/total', async (req, res) => {
  const range = parseRange(req.query)
  if (!range) {
    return res.status(400).json({ error: 'invalid range' })
  }
  const total = await totalUsage(req.user.customerId, range.from, range.to)
  res.json({ total })
})

usageRouter.get('/usage/daily', async (req, res) => {
  const range = parseRange(req.query)
  if (!range) {
    return res.status(400).json({ error: 'invalid range' })
  }
  const days = await dailyUsage(req.user.customerId, range.from, range.to)
  res.json({ days: days.map((d) => ({ day: d.day, units: d.units })) })
})
""",
            ),
        ),
        "src/reports/usage.test.ts": (
            "",
            """import { describe, expect, it, vi } from 'vitest'

vi.mock('../db', () => ({ db: { query: vi.fn() } }))
vi.mock('../logger', () => ({ logger: { debug: vi.fn(), info: vi.fn() } }))

import { dayBuckets } from './usage'
import { localDateKey, startOfLocalDay } from './timezone'

describe('timezone helpers', () => {
  it('finds local midnight in summer time', () => {
    const start = startOfLocalDay(new Date('2026-07-10T12:00:00Z'), 'Europe/Rome')
    expect(start.toISOString()).toBe('2026-07-09T22:00:00.000Z')
  })

  it('finds local midnight in winter time', () => {
    const start = startOfLocalDay(new Date('2026-01-10T12:00:00Z'), 'Europe/Rome')
    expect(start.toISOString()).toBe('2026-01-09T23:00:00.000Z')
  })

  it('finds local midnight on the day the clocks go back', () => {
    const start = startOfLocalDay(new Date('2026-10-25T12:00:00Z'), 'Europe/Rome')
    expect(start.toISOString()).toBe('2026-10-24T22:00:00.000Z')
  })

  it('formats the date on the wall clock of the zone', () => {
    expect(localDateKey(new Date('2026-01-05T23:30:00Z'), 'Europe/Rome')).toBe('2026-01-06')
    expect(localDateKey(new Date('2026-01-05T22:30:00Z'), 'Europe/Rome')).toBe('2026-01-05')
  })
})

describe('dayBuckets', () => {
  it('builds one bucket per local day', () => {
    const buckets = dayBuckets(
      new Date('2026-01-05T10:00:00Z'),
      new Date('2026-01-07T23:00:00Z'),
      'Europe/Rome',
    )
    expect(buckets.map((b) => b.day)).toEqual(['2026-01-05', '2026-01-06', '2026-01-07'])
    expect(buckets[0].start.toISOString()).toBe('2026-01-04T23:00:00.000Z')
    expect(buckets[2].end.toISOString()).toBe('2026-01-07T23:00:00.000Z')
  })

  it('returns nothing for an empty range', () => {
    const at = new Date('2026-01-05T10:00:00Z')
    expect(dayBuckets(at, at, 'Europe/Rome')).toEqual([])
  })
})
""",
        ),
    },
    [bug("src/reports/usage.ts", "cursor = new Date(cursor.getTime() + 24 * 60 * 60 * 1000)",
         "day buckets advance by a fixed 24 hours, so on the 23- and 25-hour DST days buckets overlap, repeat or skip a day",
         ["daylight", "24 * 60", "24 hours", "24-hour", "86400000", "23-hour", "25-hour", "clock change"],
         "medium",
         "A local day is 23 or 25 hours long on the DST change days, so adding 24 hours to local midnight lands off midnight, repeats a day key and shifts every later bucket by an hour.")],
)


case(
    "rn-stale-effect-deps",
    {
        "src/api/orders.ts": patch(
            """import { http } from './http'
import type { Order } from '../types'

export async function fetchOrders(customerId: string, page: number): Promise<Order[]> {
  const response = await http.get(`/customers/${customerId}/orders`, {
    params: { page, pageSize: 20 },
  })
  return response.data.orders
}

export async function fetchOrder(orderId: string): Promise<Order> {
  const response = await http.get(`/orders/${orderId}`)
  return response.data.order
}
""",
            (
                """import type { Order } from '../types'

export async function fetchOrders(customerId: string, page: number): Promise<Order[]> {
  const response = await http.get(`/customers/${customerId}/orders`, {
    params: { page, pageSize: 20 },
  })
  return response.data.orders
}
""",
                """import type { Order, OrderStatus } from '../types'

export const PAGE_SIZE = 20

export type OrderStatusFilter = OrderStatus | 'all'

export async function loadOrders(customerId: string, status: OrderStatusFilter, page: number): Promise<Order[]> {
  const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
  if (status !== 'all') {
    params.status = status
  }
  const response = await http.get(`/customers/${customerId}/orders`, { params })
  return response.data.orders
}
""",
            ),
        ),
        "src/screens/orders/styles.ts": (
            "",
            """import { StyleSheet } from 'react-native'

export const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#fafafa',
  },
  header: {
    paddingHorizontal: 16,
    paddingTop: 12,
    fontSize: 13,
    color: '#666',
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#ddd',
  },
  title: {
    fontWeight: '600',
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  chip: {
    marginRight: 8,
    marginBottom: 8,
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: 16,
    backgroundColor: '#eee',
  },
  chipSelected: {
    backgroundColor: '#1d4ed8',
  },
  chipText: {
    color: '#333',
  },
  chipTextSelected: {
    color: '#fff',
  },
})
""",
        ),
        "src/screens/orders/StatusChips.tsx": (
            "",
            """import React, { memo } from 'react'
import { Pressable, Text, View } from 'react-native'
import type { OrderStatusFilter } from '../../api/orders'
import { styles } from './styles'

interface Props {
  value: OrderStatusFilter
  onChange: (next: OrderStatusFilter) => void
}

const OPTIONS: { value: OrderStatusFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'paid', label: 'Paid' },
  { value: 'shipped', label: 'Shipped' },
  { value: 'cancelled', label: 'Cancelled' },
]

export const StatusChips = memo(function StatusChips({ value, onChange }: Props) {
  return (
    <View style={styles.chips} accessibilityRole="tablist">
      {OPTIONS.map((option) => {
        const selected = option.value === value
        return (
          <Pressable
            key={option.value}
            testID={`chip-${option.value}`}
            accessibilityRole="tab"
            accessibilityState={{ selected }}
            accessibilityLabel={`Show ${option.label.toLowerCase()} orders`}
            onPress={() => onChange(option.value)}
            style={[styles.chip, selected && styles.chipSelected]}
          >
            <Text style={selected ? styles.chipTextSelected : styles.chipText}>{option.label}</Text>
          </Pressable>
        )
      })}
    </View>
  )
})
""",
        ),
        "src/screens/orders/OrderRow.tsx": (
            "",
            """import React, { memo } from 'react'
import { Text, View } from 'react-native'
import type { Order } from '../../types'
import { styles } from './styles'

interface Props {
  order: Order
}

export const OrderRow = memo(function OrderRow({ order }: Props) {
  return (
    <View
      style={styles.row}
      testID={`order-${order.id}`}
      accessible
      accessibilityLabel={`Order ${order.reference}, ${order.status}`}
    >
      <Text style={styles.title}>{order.reference}</Text>
      <Text>{order.total}</Text>
    </View>
  )
})
""",
        ),
        "src/screens/OrdersScreen.tsx": patch(
            """import React, { useEffect, useState } from 'react'
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { fetchOrders } from '../api/orders'
import type { Order, RootStackParamList } from '../types'

type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>

export function OrdersScreen({ route }: Props) {
  const { customerId } = route.params
  const [page, setPage] = useState(1)
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    fetchOrders(customerId, page)
      .then((next) => setOrders((prev) => (page === 1 ? next : [...prev, ...next])))
      .finally(() => setLoading(false))
  }, [page, customerId])

  return (
    <View style={styles.container}>
      <FlatList
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <Text style={styles.title}>{item.reference}</Text>
            <Text>{item.total}</Text>
          </View>
        )}
        onEndReached={() => setPage(page + 1)}
        ListFooterComponent={loading ? <ActivityIndicator /> : null}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#fafafa',
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#ddd',
  },
  title: {
    fontWeight: '600',
  },
})
""",
            (
                """import React, { useEffect, useState } from 'react'
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { fetchOrders } from '../api/orders'
import type { Order, RootStackParamList } from '../types'
""",
                """import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { ActivityIndicator, FlatList, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { loadOrders, PAGE_SIZE } from '../api/orders'
import type { OrderStatusFilter } from '../api/orders'
import type { Order, RootStackParamList } from '../types'
import { OrderRow } from './orders/OrderRow'
import { StatusChips } from './orders/StatusChips'
import { styles } from './orders/styles'
""",
            ),
            (
                """  const [page, setPage] = useState(1)
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    fetchOrders(customerId, page)
      .then((next) => setOrders((prev) => (page === 1 ? next : [...prev, ...next])))
      .finally(() => setLoading(false))
  }, [page, customerId])

  return (
    <View style={styles.container}>
      <FlatList
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <Text style={styles.title}>{item.reference}</Text>
            <Text>{item.total}</Text>
          </View>
        )}
        onEndReached={() => setPage(page + 1)}
        ListFooterComponent={loading ? <ActivityIndicator /> : null}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#fafafa',
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#ddd',
  },
  title: {
    fontWeight: '600',
  },
})
""",
                """  const [status, setStatus] = useState<OrderStatusFilter>('all')
  const [page, setPage] = useState(1)
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)
  const [hasMore, setHasMore] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    loadOrders(customerId, status, page)
      .then((next) => {
        if (cancelled) {
          return
        }
        setOrders((prev) => (page === 1 ? next : [...prev, ...next]))
        setHasMore(next.length === PAGE_SIZE)
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [customerId, page])

  const onSelectStatus = useCallback((next: OrderStatusFilter) => {
    setStatus(next)
    setPage(1)
  }, [])

  const onEndReached = useCallback(() => {
    if (!loading && hasMore) {
      setPage((current) => current + 1)
    }
  }, [loading, hasMore])

  const header = useMemo(() => `${orders.length} orders`, [orders.length])

  return (
    <View style={styles.container}>
      <StatusChips value={status} onChange={onSelectStatus} />
      <Text style={styles.header} testID="orders-header">
        {header}
      </Text>
      <FlatList
        testID="orders-list"
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => <OrderRow order={item} />}
        onEndReached={onEndReached}
        onEndReachedThreshold={0.4}
        ListFooterComponent={loading ? <ActivityIndicator testID="orders-spinner" /> : null}
      />
    </View>
  )
}
""",
            ),
        ),
        "src/screens/__tests__/OrdersScreen.test.tsx": (
            "",
            """import React from 'react'
import { fireEvent, render, waitFor } from '@testing-library/react-native'
import { loadOrders, PAGE_SIZE } from '../../api/orders'
import type { Order } from '../../types'
import { OrdersScreen } from '../OrdersScreen'

jest.mock('../../api/orders', () => ({
  ...jest.requireActual('../../api/orders'),
  loadOrders: jest.fn(),
}))

const mockLoad = jest.mocked(loadOrders)
const route = { params: { customerId: 'c-1' } } as never
const navigation = {} as never

function makeOrders(prefix: string, count: number): Order[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `${prefix}-${index}`,
    reference: `${prefix.toUpperCase()}-${index}`,
    status: 'open',
    total: `${10 + index}.00`,
  })) as Order[]
}

describe('OrdersScreen', () => {
  beforeEach(() => {
    mockLoad.mockReset()
  })

  it('shows the first page', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', 3))
    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
    expect(screen.getByTestId('orders-header').props.children).toBe('3 orders')
    expect(mockLoad).toHaveBeenCalledWith('c-1', 'all', 1)
  })

  it('loads the next page when the end of the list is reached', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', PAGE_SIZE)).mockResolvedValueOnce(makeOrders('b', 2))
    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
    fireEvent(screen.getByTestId('orders-list'), 'endReached')
    await waitFor(() => expect(screen.getByTestId('order-b-1')).toBeTruthy())
    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'all', 2)
  })

  it('goes back to the first page of the new status after paging', async () => {
    mockLoad
      .mockResolvedValueOnce(makeOrders('a', PAGE_SIZE))
      .mockResolvedValueOnce(makeOrders('b', PAGE_SIZE))
      .mockResolvedValueOnce(makeOrders('p', 1))
    const screen = render(<OrdersScreen route={route} navigation={navigation} />)
    await waitFor(() => expect(screen.getByTestId('order-a-0')).toBeTruthy())
    fireEvent(screen.getByTestId('orders-list'), 'endReached')
    await waitFor(() => expect(screen.getByTestId('order-b-0')).toBeTruthy())
    fireEvent.press(screen.getByTestId('chip-paid'))
    await waitFor(() => expect(screen.getByTestId('order-p-0')).toBeTruthy())
    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'paid', 1)
  })
})
""",
        ),
    },
    [bug("src/screens/OrdersScreen.tsx", "}, [customerId, page])",
         "useEffect reads status but its dependency array omits it, so choosing a status chip on page 1 never refetches and the list keeps showing the old filter",
         ["dependency array", "dependencies", "exhaustive-deps", "stale", "refetch", "does not re-run", "not re-run", "missing dependency"],
         "medium",
         "The effect closes over status but only re-runs for customerId or page; on page 1 a chip press changes the highlighted filter while the list stays on the previous data.")],
)


case(
    "python-generator-twice",
    {
        "etl/normalise.py": patch(
            '''from decimal import Decimal


def clean_row(row):
    return {
        "order_id": row["id"].strip(),
        "customer": row["customer"].strip(),
        "total_cents": int(Decimal(row["total"]) * 100),
        "currency": row.get("currency", "EUR").upper(),
        "placed_at": row["placed_at"].strip(),
    }
''',
            (
                '''from decimal import Decimal


def clean_row(row):
    return {
        "order_id": row["id"].strip(),
        "customer": row["customer"].strip(),
        "total_cents": int(Decimal(row["total"]) * 100),
        "currency": row.get("currency", "EUR").upper(),
        "placed_at": row["placed_at"].strip(),
    }
''',
                '''"""Turn a raw order line of the shop dump into the shape of the warehouse loader."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

Row = dict[str, str]


def parse_total(raw: str) -> int:
    """Total in cents; the dump has at most two decimals."""
    return int((Decimal(raw.strip()) * 100).to_integral_value())


def parse_timestamp(raw: str) -> str:
    stamp = datetime.fromisoformat(raw.strip())
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat()


def normalise(row: Row) -> Row:
    return {
        "order_id": row["id"].strip(),
        "customer": " ".join(row["customer"].split()),
        "total_cents": str(parse_total(row["total"])),
        "currency": row.get("currency", "EUR").strip().upper(),
        "placed_at": parse_timestamp(row["placed_at"]),
    }
''',
            ),
        ),
        "etl/export_orders.py": patch(
            '''import csv
import sys

from etl.normalise import clean_row

FIELDS = ["order_id", "customer", "total_cents", "currency", "placed_at"]


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            yield row


def main():
    source, target = sys.argv[1], sys.argv[2]
    rows = [clean_row(r) for r in read_rows(source)]
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print("done", len(rows))


if __name__ == "__main__":
    main()
''',
            (
                '''import csv
import sys

from etl.normalise import clean_row

FIELDS = ["order_id", "customer", "total_cents", "currency", "placed_at"]


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            yield row


def main():
    source, target = sys.argv[1], sys.argv[2]
    rows = [clean_row(r) for r in read_rows(source)]
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print("done", len(rows))
''',
                '''"""Export the orders of the shop dump to the CSV the warehouse loader reads."""

from __future__ import annotations

import argparse
import csv
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from etl.normalise import Row, normalise

log = logging.getLogger("etl.export_orders")

FIELDS = ["order_id", "customer", "total_cents", "currency", "placed_at"]


@dataclass(frozen=True)
class Options:
    source: Path
    target: Path
    verbose: bool = False


def read_rows(path: Path) -> Iterator[Row]:
    with path.open(newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def export_rows(rows: Iterable[Row], target: Path) -> int:
    count = sum(1 for _ in rows)
    log.info("writing %d rows to %s", count, target)
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return count


def parse_args(argv: list[str] | None = None) -> Options:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    return Options(source=args.source, target=args.target, verbose=args.verbose)


def main(argv: list[str] | None = None) -> int:
    options = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if options.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    rows = (normalise(row) for row in read_rows(options.source))
    count = export_rows(rows, options.target)
    log.info("done: %d orders exported", count)
    return 0
''',
            ),
            (
                '''

if __name__ == "__main__":
    main()
''',
                '''

if __name__ == "__main__":
    raise SystemExit(main())
''',
            ),
        ),
        "tests/test_normalise.py": patch(
            '''from etl.normalise import clean_row


def test_clean_row_strips_and_converts():
    row = clean_row({"id": " 1 ", "customer": " Ada ", "total": "10.00", "placed_at": "2026-01-01"})
    assert row["order_id"] == "1"
    assert row["customer"] == "Ada"
    assert row["total_cents"] == 1000
    assert row["currency"] == "EUR"
''',
            (
                '''from etl.normalise import clean_row


def test_clean_row_strips_and_converts():
    row = clean_row({"id": " 1 ", "customer": " Ada ", "total": "10.00", "placed_at": "2026-01-01"})
    assert row["order_id"] == "1"
    assert row["customer"] == "Ada"
    assert row["total_cents"] == 1000
    assert row["currency"] == "EUR"
''',
                '''from etl.normalise import normalise, parse_timestamp, parse_total


def test_normalise_strips_and_converts():
    row = normalise({"id": " 1 ", "customer": " Ada ", "total": "10.00", "placed_at": "2026-01-01"})
    assert row["order_id"] == "1"
    assert row["customer"] == "Ada"
    assert row["total_cents"] == "1000"
    assert row["currency"] == "EUR"


def test_normalise_collapses_inner_whitespace_of_the_customer():
    row = normalise({"id": "2", "customer": "  Grace   Brewster  Hopper ", "total": "1", "placed_at": "2026-01-01"})
    assert row["customer"] == "Grace Brewster Hopper"


def test_parse_total_rounds_to_whole_cents():
    assert parse_total("12.5") == 1250
    assert parse_total(" 0.07 ") == 7
    assert parse_total("19.999") == 2000


def test_parse_timestamp_defaults_to_utc():
    assert parse_timestamp("2026-03-01T10:00:00") == "2026-03-01T10:00:00+00:00"
    assert parse_timestamp("2026-03-01T11:00:00+01:00") == "2026-03-01T10:00:00+00:00"
''',
            ),
        ),
        "tests/test_export_orders.py": (
            "",
            '''import csv
from pathlib import Path

from etl.export_orders import FIELDS, Options, export_rows, parse_args, read_rows
from etl.normalise import normalise

RAW = [
    {"id": " 17 ", "customer": "  ada   lovelace ", "total": "12.50", "currency": "eur", "placed_at": "2026-03-01T10:00:00"},
    {"id": "18", "customer": "Grace Hopper", "total": "99.00", "placed_at": "2026-03-02T08:30:00+01:00"},
]


def read_back(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_export_rows_writes_every_row(tmp_path):
    target = tmp_path / "out.csv"
    rows = [normalise(row) for row in RAW]
    assert export_rows(rows, target) == 2
    written = read_back(target)
    assert [row["order_id"] for row in written] == ["17", "18"]
    assert list(written[0]) == FIELDS
    assert written[0]["customer"] == "ada lovelace"
    assert written[1]["currency"] == "EUR"


def test_export_rows_of_nothing_writes_only_the_header(tmp_path):
    target = tmp_path / "empty.csv"
    assert export_rows([], target) == 0
    assert target.read_text(encoding="utf-8").strip() == ",".join(FIELDS)


def test_read_rows_reads_the_dump(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text("id,customer,total,placed_at\\n1,Ada,10.00,2026-01-01\\n", encoding="utf-8")
    assert [row["id"] for row in read_rows(source)] == ["1"]


def test_parse_args():
    options = parse_args(["in.csv", "out.csv", "-v"])
    assert options == Options(source=Path("in.csv"), target=Path("out.csv"), verbose=True)
''',
        ),
    },
    [bug("etl/export_orders.py", "writer.writerows(rows)",
         "rows is a generator from main(); export_rows consumes it once to count and writerows then sees nothing, so the CSV has only the header",
         ["exhaust", "consum", "generator", "iterator", "second pass", "only the header", "twice", "drain"],
         "medium",
         "sum(1 for _ in rows) drains the generator before writerows(rows), so a real run writes an empty export with no error while list-based tests pass.")],
)


case(
    "shell-rsync-quoted-flags",
    {
        "scripts/lib/log.sh": (
            "",
            r"""#!/usr/bin/env bash
# shellcheck shell=bash
# Small logging helpers shared by the deploy scripts. Colours only when stderr is a terminal.

if [[ -t 2 && -z "${NO_COLOR:-}" ]]; then
  LOG_RED=$'\033[31m'
  LOG_GREEN=$'\033[32m'
  LOG_YELLOW=$'\033[33m'
  LOG_RESET=$'\033[0m'
else
  LOG_RED=""
  LOG_GREEN=""
  LOG_YELLOW=""
  LOG_RESET=""
fi

log_info() {
  printf '%s[deploy]%s %s\n' "$LOG_GREEN" "$LOG_RESET" "$*" >&2
}

log_warn() {
  printf '%s[deploy]%s %s\n' "$LOG_YELLOW" "$LOG_RESET" "$*" >&2
}

log_error() {
  printf '%s[deploy]%s %s\n' "$LOG_RED" "$LOG_RESET" "$*" >&2
}
""",
        ),
        "scripts/deploy.sh": patch(
            r"""#!/bin/bash
set -e

HOST=$1
TARGET=/srv/app

if [ -z "$HOST" ]; then
  echo "usage: deploy.sh HOST"
  exit 1
fi

echo "deploying to $HOST"
npm ci
npm run build

rsync -az --delete --exclude node_modules --exclude .git ./ $HOST:$TARGET/

ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
echo "done"
""",
            (
                r"""#!/bin/bash
set -e

HOST=$1
TARGET=/srv/app

if [ -z "$HOST" ]; then
  echo "usage: deploy.sh HOST"
  exit 1
fi

echo "deploying to $HOST"
npm ci
npm run build

rsync -az --delete --exclude node_modules --exclude .git ./ $HOST:$TARGET/

ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
echo "done"
""",
                r"""#!/usr/bin/env bash
# Build the app, copy it to a host and reload it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/log.sh
source "$SCRIPT_DIR/lib/log.sh"

DEPLOY_PATH="${DEPLOY_PATH:-/srv/app}"
DEPLOY_HOST=""
EXCLUDES="--exclude 'node_modules' --exclude '.git' --exclude '.env'"

usage() {
  cat >&2 <<EOF
usage: deploy.sh [-p PATH] HOST

  -p PATH   directory on the host (default: $DEPLOY_PATH)
  -h        show this help
EOF
}

build() {
  log_info "building"
  npm ci
  npm run build
}

upload() {
  log_info "uploading to $DEPLOY_HOST:$DEPLOY_PATH"
  rsync -az --delete $EXCLUDES ./ "$DEPLOY_HOST:$DEPLOY_PATH/"
}

restart() {
  log_info "restarting on $DEPLOY_HOST"
  ssh "$DEPLOY_HOST" "cd '$DEPLOY_PATH' && npm ci --omit=dev && pm2 reload app"
}

main() {
  while getopts "p:h" opt; do
    case "$opt" in
      p) DEPLOY_PATH="$OPTARG" ;;
      h) usage; exit 0 ;;
      *) usage; exit 2 ;;
    esac
  done
  shift $((OPTIND - 1))
  if [[ $# -ne 1 ]]; then
    usage
    exit 2
  fi
  DEPLOY_HOST="$1"

  build
  upload
  restart
  "$SCRIPT_DIR/healthcheck.sh" "$DEPLOY_HOST"
  log_info "done"
}

main "$@"
""",
            ),
        ),
        "scripts/healthcheck.sh": patch(
            r"""#!/bin/bash
HOST=$1
curl -sf http://$HOST/health || exit 1
""",
            (
                r"""#!/bin/bash
HOST=$1
curl -sf http://$HOST/health || exit 1
""",
                r"""#!/usr/bin/env bash
# Wait until the app on HOST answers its health endpoint.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/log.sh
source "$SCRIPT_DIR/lib/log.sh"

HOST="${1:?usage: healthcheck.sh HOST}"
ATTEMPTS="${HEALTH_ATTEMPTS:-10}"
DELAY="${HEALTH_DELAY:-3}"

for ((i = 1; i <= ATTEMPTS; i++)); do
  if curl --silent --fail --max-time 5 "http://$HOST/health" >/dev/null; then
    log_info "$HOST is healthy"
    exit 0
  fi
  log_warn "attempt $i/$ATTEMPTS: $HOST not ready, retrying in ${DELAY}s"
  sleep "$DELAY"
done

log_error "$HOST did not become healthy"
exit 1
""",
            ),
        ),
        "docs/deploy.md": patch(
            """# Deploying

Run `scripts/deploy.sh HOST` from a clean checkout. It builds the app, copies it to `/srv/app` on the host and
reloads it with pm2.

The health endpoint is `/health`.
""",
            (
                """Run `scripts/deploy.sh HOST` from a clean checkout. It builds the app, copies it to `/srv/app` on the host and
reloads it with pm2.

The health endpoint is `/health`.
""",
                """Run `scripts/deploy.sh [-p PATH] HOST` from a clean checkout. It builds the app, copies it to `/srv/app` (or
`PATH`) on the host and reloads it with pm2. When the reload is done `scripts/healthcheck.sh` polls `/health` for up
to 30 seconds and the deploy fails if the app does not answer.

What is not copied: `node_modules` (installed on the host with `npm ci --omit=dev`), `.git` and the environment file.
The environment file of the host is created by hand once and is never touched by a deploy.

Set `NO_COLOR=1` to turn the coloured log lines off. `HEALTH_ATTEMPTS` and `HEALTH_DELAY` change the polling.
""",
            ),
        ),
    },
    [bug("scripts/deploy.sh", "rsync -az --delete $EXCLUDES",
         "EXCLUDES holds single quotes inside a string and is expanded unquoted, so the quotes become part of the patterns and nothing is excluded: the git directory and the env file are uploaded and the host's own files are deleted",
         ["literal quote", "single quote", "quote characters", "word splitting", "unquoted", "$excludes", "array", "not excluded"],
         "high",
         "Word splitting keeps the quote characters in the --exclude patterns ('node_modules' never matches), so local secrets and .git are copied to production and --delete removes the host's own excluded files.")],
)


case(
    "gha-github-script-injection",
    {
        ".github/workflows/pr-triage.yml": patch(
            r"""name: PR triage

on:
  pull_request:
    types: [opened, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  label:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/labeler@v4
        with:
          repo-token: ${{ secrets.GITHUB_TOKEN }}
""",
            (
                r"""on:
  pull_request:
    types: [opened, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  label:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/labeler@v4
        with:
          repo-token: ${{ secrets.GITHUB_TOKEN }}
""",
                r"""on:
  pull_request:
    types: [opened, edited, synchronize, reopened]

concurrency:
  group: pr-triage-${{ github.event.pull_request.number }}
  cancel-in-progress: true

permissions:
  contents: read
  pull-requests: write

jobs:
  triage:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4

      - name: Check branch name
        env:
          HEAD_REF: ${{ github.head_ref }}
        run: |
          if [[ ! "$HEAD_REF" =~ ^(feat|fix|chore|docs|refactor)/[a-z0-9._-]+$ ]]; then
            echo "::warning title=Branch name::'$HEAD_REF' does not follow type/slug"
          fi

      - name: Label by changed paths
        uses: actions/labeler@v5
        with:
          repo-token: ${{ secrets.GITHUB_TOKEN }}
          sync-labels: true

      - name: Label by title
        id: classify
        uses: actions/github-script@v7
        with:
          script: |
            const title = "${{ github.event.pull_request.title }}"
            const { classify, isBreaking } = require('./.github/scripts/triage.js')
            const kind = classify(title)
            core.setOutput('kind', kind)
            const labels = []
            if (kind !== 'unknown') {
              labels.push(`type:${kind}`)
            }
            if (isBreaking(title)) {
              labels.push('breaking')
            }
            if (labels.length > 0) {
              await github.rest.issues.addLabels({
                owner: context.repo.owner,
                repo: context.repo.repo,
                issue_number: context.payload.pull_request.number,
                labels,
              })
            }

      - name: Size report
        env:
          ADDITIONS: ${{ github.event.pull_request.additions }}
          DELETIONS: ${{ github.event.pull_request.deletions }}
          KIND: ${{ steps.classify.outputs.kind }}
        run: |
          echo "type: $KIND, changed lines: $((ADDITIONS + DELETIONS))" >> "$GITHUB_STEP_SUMMARY"
""",
            ),
        ),
        ".github/scripts/triage.js": (
            "",
            r"""'use strict'

const CONVENTIONAL = /^(feat|fix|docs|chore|refactor|test|ci|perf)(\([^)]+\))?(!)?: .+/

function classify(title) {
  const match = CONVENTIONAL.exec(String(title).trim())
  return match ? match[1] : 'unknown'
}

function isBreaking(title) {
  const match = CONVENTIONAL.exec(String(title).trim())
  return Boolean(match && match[3])
}

module.exports = { classify, isBreaking }
""",
        ),
        ".github/scripts/triage.test.js": (
            "",
            r"""'use strict'

const test = require('node:test')
const assert = require('node:assert/strict')
const { classify, isBreaking } = require('./triage.js')

test('classify reads the conventional commit type', () => {
  assert.equal(classify('feat(api): add webhook retries'), 'feat')
  assert.equal(classify('fix: handle empty cart'), 'fix')
  assert.equal(classify('  docs(readme): explain deploys  '), 'docs')
})

test('classify returns unknown for other titles', () => {
  assert.equal(classify('Update stuff'), 'unknown')
  assert.equal(classify('feat add things'), 'unknown')
  assert.equal(classify(''), 'unknown')
})

test('isBreaking looks for the bang', () => {
  assert.equal(isBreaking('feat(api)!: drop v1 routes'), true)
  assert.equal(isBreaking('feat(api): add v2 routes'), false)
  assert.equal(isBreaking('not conventional!'), false)
})
""",
        ),
        ".github/labeler.yml": patch(
            r"""backend:
  - src/**
mobile:
  - apps/mobile/**
ci:
  - .github/**
docs:
  - docs/**
  - '*.md'
""",
            (
                r"""backend:
  - src/**
mobile:
  - apps/mobile/**
ci:
  - .github/**
docs:
  - docs/**
  - '*.md'
""",
                r"""backend:
  - changed-files:
      - any-glob-to-any-file: 'src/**'
mobile:
  - changed-files:
      - any-glob-to-any-file: 'apps/mobile/**'
ci:
  - changed-files:
      - any-glob-to-any-file: '.github/**'
docs:
  - changed-files:
      - any-glob-to-any-file: ['docs/**', '*.md']
tests:
  - changed-files:
      - any-glob-to-any-file: ['**/*.test.ts', '**/*.test.tsx', '**/*.test.js']
""",
            ),
        ),
        ".github/workflows/lint.yml": patch(
            r"""name: Lint

on:
  pull_request:
  push:
    branches: [main]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-node@v3
        with:
          node-version: 20
          cache: npm
      - run: npm ci
      - run: npm run lint
""",
            (
                r"""jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-node@v3
        with:
          node-version: 20
          cache: npm
      - run: npm ci
      - run: npm run lint
""",
                r"""permissions:
  contents: read

concurrency:
  group: lint-${{ github.ref }}
  cancel-in-progress: true

jobs:
  lint:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
          cache: npm
      - run: npm ci
      - run: npm run lint -- --max-warnings=0
      - run: node --test .github/scripts/triage.test.js
""",
            ),
        ),
    },
    [bug(".github/workflows/pr-triage.yml", 'const title = "${{ github.event.pull_request.title }}"',
         "the PR title is interpolated into the github-script source, so a title containing a quote runs arbitrary JavaScript with the job token (script injection)",
         ["injection", "untrusted", "interpolat", "pull_request.title", "process.env", "attacker", "arbitrary", "env:"],
         "high",
         "The ${{ }} expression is expanded into the script text before it runs, so a PR title like `\"; await ...; \"` becomes code with the pull-requests: write token; other steps correctly pass values through env.")],
)


case(
    "clean-rn-hooks-refactor",
    {
        "src/api/orders.ts": patch(
            """import { http } from './http'
import type { Order, OrderStatus } from '../types'

export const PAGE_SIZE = 20

export type OrderStatusFilter = OrderStatus | 'all'

export async function loadOrders(customerId: string, status: OrderStatusFilter, page: number): Promise<Order[]> {
  const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
  if (status !== 'all') {
    params.status = status
  }
  const response = await http.get(`/customers/${customerId}/orders`, { params })
  return response.data.orders
}
""",
            (
                """export async function loadOrders(customerId: string, status: OrderStatusFilter, page: number): Promise<Order[]> {
  const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
  if (status !== 'all') {
    params.status = status
  }
  const response = await http.get(`/customers/${customerId}/orders`, { params })
  return response.data.orders
}
""",
                """export async function loadOrders(
  customerId: string,
  status: OrderStatusFilter,
  page: number,
  signal?: AbortSignal,
): Promise<Order[]> {
  const params: Record<string, string | number> = { page, pageSize: PAGE_SIZE }
  if (status !== 'all') {
    params.status = status
  }
  const response = await http.get(`/customers/${customerId}/orders`, { params, signal })
  return response.data.orders
}
""",
            ),
        ),
        "src/hooks/useOrders.ts": (
            "",
            """import { useCallback, useEffect, useState } from 'react'
import { loadOrders, PAGE_SIZE } from '../api/orders'
import type { OrderStatusFilter } from '../api/orders'
import type { Order } from '../types'

interface State {
  orders: Order[]
  loading: boolean
  hasMore: boolean
  error: Error | null
}

const INITIAL: State = { orders: [], loading: false, hasMore: true, error: null }

function toError(value: unknown): Error {
  return value instanceof Error ? value : new Error(String(value))
}

function mergeById(current: Order[], incoming: Order[]): Order[] {
  const seen = new Set(current.map((order) => order.id))
  return [...current, ...incoming.filter((order) => !seen.has(order.id))]
}

/**
 * Orders of a customer, one page at a time. Page 1 replaces the list, later pages are merged in by id. A request that
 * is superseded by a newer one (other customer, status or page, or a reload) is aborted and its answer is dropped.
 */
export function useOrders(customerId: string, status: OrderStatusFilter, page: number) {
  const [state, setState] = useState<State>(INITIAL)
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setState((prev) => ({ ...prev, loading: true, error: null }))
    loadOrders(customerId, status, page, controller.signal)
      .then((next) => {
        if (controller.signal.aborted) {
          return
        }
        setState((prev) => ({
          orders: page === 1 ? next : mergeById(prev.orders, next),
          loading: false,
          hasMore: next.length === PAGE_SIZE,
          error: null,
        }))
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return
        }
        setState((prev) => ({ ...prev, loading: false, error: toError(error) }))
      })
    return () => {
      controller.abort()
    }
  }, [customerId, status, page, reloadToken])

  const reload = useCallback(() => {
    setReloadToken((token) => token + 1)
  }, [])

  return { ...state, reload }
}
""",
        ),
        "src/hooks/useOrders.test.ts": (
            "",
            """import { act, renderHook, waitFor } from '@testing-library/react-native'
import { loadOrders, PAGE_SIZE } from '../api/orders'
import type { OrderStatusFilter } from '../api/orders'
import type { Order } from '../types'
import { useOrders } from './useOrders'

jest.mock('../api/orders', () => ({
  ...jest.requireActual('../api/orders'),
  loadOrders: jest.fn(),
}))

const mockLoad = jest.mocked(loadOrders)

function makeOrders(prefix: string, count: number): Order[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `${prefix}-${index}`,
    reference: `${prefix.toUpperCase()}-${index}`,
    status: 'open',
    total: `${10 + index}.00`,
  })) as Order[]
}

function deferred<T>() {
  let resolve: (value: T) => void = () => {}
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

function render(initial: { status: OrderStatusFilter; page: number }) {
  return renderHook(({ status, page }) => useOrders('c-1', status, page), { initialProps: initial })
}

describe('useOrders', () => {
  beforeEach(() => {
    mockLoad.mockReset()
  })

  it('loads the first page', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', 3))
    const { result } = render({ status: 'all', page: 1 })
    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.orders.map((o) => o.id)).toEqual(['a-0', 'a-1', 'a-2'])
    expect(result.current.hasMore).toBe(false)
    expect(mockLoad).toHaveBeenCalledWith('c-1', 'all', 1, expect.anything())
  })

  it('appends later pages and knows when a full page came back', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', PAGE_SIZE)).mockResolvedValueOnce(makeOrders('b', 2))
    const { result, rerender } = render({ status: 'all', page: 1 })
    await waitFor(() => expect(result.current.hasMore).toBe(true))
    rerender({ status: 'all', page: 2 })
    await waitFor(() => expect(result.current.orders).toHaveLength(PAGE_SIZE + 2))
    expect(result.current.hasMore).toBe(false)
  })

  it('fetches again when the status changes, even on the first page', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', 2)).mockResolvedValueOnce(makeOrders('p', 1))
    const { result, rerender } = render({ status: 'all', page: 1 })
    await waitFor(() => expect(result.current.orders).toHaveLength(2))
    rerender({ status: 'paid', page: 1 })
    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['p-0']))
    expect(mockLoad).toHaveBeenLastCalledWith('c-1', 'paid', 1, expect.anything())
  })

  it('drops the answer of a superseded request', async () => {
    const first = deferred<Order[]>()
    mockLoad.mockReturnValueOnce(first.promise).mockResolvedValueOnce(makeOrders('p', 1))
    const { result, rerender } = render({ status: 'all', page: 1 })
    rerender({ status: 'paid', page: 1 })
    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['p-0']))
    await act(async () => {
      first.resolve(makeOrders('old', 3))
    })
    expect(result.current.orders.map((o) => o.id)).toEqual(['p-0'])
    expect(result.current.loading).toBe(false)
  })

  it('reloads the current page', async () => {
    mockLoad.mockResolvedValueOnce(makeOrders('a', 1)).mockResolvedValueOnce(makeOrders('r', 2))
    const { result } = render({ status: 'all', page: 1 })
    await waitFor(() => expect(result.current.orders).toHaveLength(1))
    act(() => {
      result.current.reload()
    })
    await waitFor(() => expect(result.current.orders.map((o) => o.id)).toEqual(['r-0', 'r-1']))
    expect(mockLoad).toHaveBeenCalledTimes(2)
  })

  it('reports a failed request', async () => {
    mockLoad.mockRejectedValueOnce(new Error('offline'))
    const { result } = render({ status: 'all', page: 1 })
    await waitFor(() => expect(result.current.error?.message).toBe('offline'))
    expect(result.current.loading).toBe(false)
  })
})
""",
        ),
        "src/screens/orders/OrderRow.tsx": (
            "",
            """import React, { memo } from 'react'
import { Text, View } from 'react-native'
import type { Order } from '../../types'
import { styles } from './styles'

interface Props {
  order: Order
}

export const OrderRow = memo(function OrderRow({ order }: Props) {
  return (
    <View
      style={styles.row}
      testID={`order-${order.id}`}
      accessible
      accessibilityLabel={`Order ${order.reference}, ${order.status}`}
    >
      <Text style={styles.title}>{order.reference}</Text>
      <Text>{order.total}</Text>
    </View>
  )
})
""",
        ),
        "src/screens/OrdersScreen.tsx": patch(
            """import React, { useEffect, useState } from 'react'
import { ActivityIndicator, FlatList, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { loadOrders, PAGE_SIZE } from '../api/orders'
import type { OrderStatusFilter } from '../api/orders'
import type { Order, RootStackParamList } from '../types'
import { StatusChips } from './orders/StatusChips'
import { styles } from './orders/styles'

type Props = NativeStackScreenProps<RootStackParamList, 'Orders'>

export function OrdersScreen({ route }: Props) {
  const { customerId } = route.params
  const [status, setStatus] = useState<OrderStatusFilter>('all')
  const [page, setPage] = useState(1)
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)
  const [hasMore, setHasMore] = useState(true)

  useEffect(() => {
    setLoading(true)
    loadOrders(customerId, status, page)
      .then((next) => {
        setOrders((prev) => (page === 1 ? next : [...prev, ...next]))
        setHasMore(next.length === PAGE_SIZE)
      })
      .finally(() => setLoading(false))
  }, [customerId, status, page])

  const onSelectStatus = (next: OrderStatusFilter) => {
    setStatus(next)
    setPage(1)
  }

  const onEndReached = () => {
    if (!loading && hasMore) {
      setPage(page + 1)
    }
  }

  return (
    <View style={styles.container}>
      <StatusChips value={status} onChange={onSelectStatus} />
      <Text style={styles.header} testID="orders-header">
        {`${orders.length} orders`}
      </Text>
      <FlatList
        testID="orders-list"
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <Text style={styles.title}>{item.reference}</Text>
            <Text>{item.total}</Text>
          </View>
        )}
        onEndReached={onEndReached}
        onEndReachedThreshold={0.4}
        ListFooterComponent={loading ? <ActivityIndicator testID="orders-spinner" /> : null}
      />
    </View>
  )
}
""",
            (
                """import React, { useEffect, useState } from 'react'
import { ActivityIndicator, FlatList, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { loadOrders, PAGE_SIZE } from '../api/orders'
import type { OrderStatusFilter } from '../api/orders'
import type { Order, RootStackParamList } from '../types'
import { StatusChips } from './orders/StatusChips'
""",
                """import React, { useCallback, useRef, useState } from 'react'
import { ActivityIndicator, FlatList, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import type { OrderStatusFilter } from '../api/orders'
import { useOrders } from '../hooks/useOrders'
import type { Order, RootStackParamList } from '../types'
import { OrderRow } from './orders/OrderRow'
import { StatusChips } from './orders/StatusChips'
""",
            ),
            (
                """  const [page, setPage] = useState(1)
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)
  const [hasMore, setHasMore] = useState(true)

  useEffect(() => {
    setLoading(true)
    loadOrders(customerId, status, page)
      .then((next) => {
        setOrders((prev) => (page === 1 ? next : [...prev, ...next]))
        setHasMore(next.length === PAGE_SIZE)
      })
      .finally(() => setLoading(false))
  }, [customerId, status, page])

  const onSelectStatus = (next: OrderStatusFilter) => {
    setStatus(next)
    setPage(1)
  }

  const onEndReached = () => {
    if (!loading && hasMore) {
      setPage(page + 1)
    }
  }
""",
                """  const [page, setPage] = useState(1)
  const listRef = useRef<FlatList<Order>>(null)
  const { orders, loading, hasMore, reload } = useOrders(customerId, status, page)

  const onSelectStatus = useCallback((next: OrderStatusFilter) => {
    setStatus(next)
    setPage(1)
    listRef.current?.scrollToOffset({ offset: 0, animated: false })
  }, [])

  const onEndReached = useCallback(() => {
    if (!loading && hasMore) {
      setPage((current) => current + 1)
    }
  }, [loading, hasMore])

  const onRefresh = useCallback(() => {
    setPage(1)
    reload()
  }, [reload])
""",
            ),
            (
                """      <FlatList
        testID="orders-list"
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <Text style={styles.title}>{item.reference}</Text>
            <Text>{item.total}</Text>
          </View>
        )}
        onEndReached={onEndReached}
""",
                """      <FlatList
        ref={listRef}
        testID="orders-list"
        data={orders}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => <OrderRow order={item} />}
        refreshing={loading && page === 1}
        onRefresh={onRefresh}
        onEndReached={onEndReached}
""",
            ),
        ),
    },
    [],
)


case(
    "clean-python-list-materialised",
    {
        "reports/rows.py": patch(
            '''import csv


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
''',
            (
                '''import csv


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
''',
                """\'\'\'Reading and slicing the rows of an invoice dump.\'\'\'

from __future__ import annotations

import csv
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
Row = dict[str, str]


def read_rows(path: Path) -> Iterator[Row]:
    \'\'\'Yield the rows of a CSV file one by one; the file is closed when the iterator is used up or dropped.\'\'\'
    with path.open(newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def chunked(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    if size < 1:
        raise ValueError("size must be at least 1")
    for start in range(0, len(items), size):
        yield items[start : start + size]
""",
            ),
        ),
        "reports/export_invoices.py": patch(
            '''import csv

from reports.rows import read_rows

COLUMNS = ["invoice_no", "customer", "net_cents", "vat_cents", "issued_on", "status"]


def export_invoices(source, target, skip_status=()):
    rows = [row for row in read_rows(source) if row.get("status", "") not in skip_status]
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
''',
            (
                '''import csv

from reports.rows import read_rows

COLUMNS = ["invoice_no", "customer", "net_cents", "vat_cents", "issued_on", "status"]


def export_invoices(source, target, skip_status=()):
    rows = [row for row in read_rows(source) if row.get("status", "") not in skip_status]
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
''',
                """\'\'\'Export the invoices of the dump to CSV files of at most `chunk_size` rows for the accounting import.\'\'\'

from __future__ import annotations

import csv
import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from reports.rows import Row, chunked, read_rows

log = logging.getLogger(__name__)

COLUMNS = ["invoice_no", "customer", "net_cents", "vat_cents", "issued_on", "status"]


@dataclass
class ExportOptions:
    chunk_size: int = 5000
    skip_status: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=lambda: list(COLUMNS))


def select_rows(rows: Iterable[Row], options: ExportOptions) -> list[Row]:
    skipped = set(options.skip_status)
    return [row for row in rows if row.get("status", "") not in skipped]


def write_chunk(path: Path, rows: Sequence[Row], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_invoices(source: Path, target_dir: Path, options: ExportOptions | None = None) -> list[Path]:
    if options is None:
        options = ExportOptions()
    rows = select_rows(read_rows(source), options)
    log.info("exporting %d invoices from %s", len(rows), source)
    target_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for number, chunk in enumerate(chunked(rows, options.chunk_size), start=1):
        path = target_dir / f"invoices-{number:03d}.csv"
        write_chunk(path, chunk, options.columns)
        written.append(path)
    log.info("wrote %d files to %s", len(written), target_dir)
    return written
""",
            ),
        ),
        "tests/test_rows.py": (
            "",
            '''import pytest

from reports.rows import chunked, read_rows


def test_read_rows_yields_one_row_at_a_time(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text("invoice_no,status\\nA-1,paid\\nA-2,draft\\n", encoding="utf-8")
    rows = read_rows(source)
    assert next(rows) == {"invoice_no": "A-1", "status": "paid"}
    assert [row["invoice_no"] for row in rows] == ["A-2"]


def test_read_rows_is_used_up_after_one_pass(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text("invoice_no,status\\nA-1,paid\\n", encoding="utf-8")
    rows = read_rows(source)
    assert len(list(rows)) == 1
    assert list(rows) == []


def test_chunked_splits_a_sequence():
    assert [list(c) for c in chunked([1, 2, 3, 4, 5], 2)] == [[1, 2], [3, 4], [5]]


def test_chunked_of_nothing_yields_nothing():
    assert list(chunked([], 3)) == []


def test_chunked_rejects_a_size_below_one():
    with pytest.raises(ValueError):
        list(chunked([1], 0))
''',
        ),
        "tests/test_export_invoices.py": (
            "",
            '''import csv

from reports.export_invoices import COLUMNS, ExportOptions, export_invoices, select_rows

DUMP = (
    "invoice_no,customer,net_cents,vat_cents,issued_on,status\\n"
    "A-1,Acme,10000,2200,2026-01-05,paid\\n"
    "A-2,Acme,5000,1100,2026-01-06,draft\\n"
    "A-3,Bolt,7000,1540,2026-01-07,paid\\n"
    "A-4,Bolt,1000,220,2026-01-08,void\\n"
    "A-5,Core,2500,550,2026-01-09,paid\\n"
)


def read_back(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_exports_everything_into_chunks(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text(DUMP, encoding="utf-8")
    written = export_invoices(source, tmp_path / "out", ExportOptions(chunk_size=2))
    assert [p.name for p in written] == ["invoices-001.csv", "invoices-002.csv", "invoices-003.csv"]
    assert [len(read_back(p)) for p in written] == [2, 2, 1]
    assert list(read_back(written[0])[0]) == COLUMNS


def test_skips_the_given_statuses(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text(DUMP, encoding="utf-8")
    written = export_invoices(source, tmp_path / "out", ExportOptions(skip_status=["draft", "void"]))
    assert [row["invoice_no"] for row in read_back(written[0])] == ["A-1", "A-3", "A-5"]


def test_default_options_are_not_shared_between_calls():
    first = ExportOptions()
    first.skip_status.append("draft")
    assert ExportOptions().skip_status == []
    assert ExportOptions().columns == COLUMNS
    assert ExportOptions().columns is not ExportOptions().columns


def test_select_rows_accepts_a_one_shot_iterator():
    rows = iter([{"status": "paid"}, {"status": "void"}, {"status": "paid"}])
    assert len(select_rows(rows, ExportOptions(skip_status=["void"]))) == 2


def test_an_empty_dump_writes_no_files(tmp_path):
    source = tmp_path / "dump.csv"
    source.write_text("invoice_no,customer,net_cents,vat_cents,issued_on,status\\n", encoding="utf-8")
    assert export_invoices(source, tmp_path / "out") == []
''',
        ),
    },
    [],
)


case(
    "clean-ci-quoted-shell",
    {
        "scripts/lib/log.sh": (
            "",
            r"""#!/usr/bin/env bash
# shellcheck shell=bash
# Logging helpers for the scripts in this folder. Everything goes to stderr so stdout stays usable.

log_info() {
  printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
}

log_warn() {
  printf '[%s] warning: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
}

log_error() {
  printf '[%s] error: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
}
""",
        ),
        "scripts/deploy.sh": patch(
            r"""#!/bin/bash
set -e

HOST=$1
TARGET=/srv/app

if [ -z "$HOST" ]; then
  echo "usage: deploy.sh HOST"
  exit 1
fi

echo "deploying to $HOST"
npm ci
npm run build

rsync -az --delete --exclude node_modules --exclude .git --exclude .env ./ $HOST:$TARGET/

ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
echo "done"
""",
            (
                r"""#!/bin/bash
set -e

HOST=$1
TARGET=/srv/app

if [ -z "$HOST" ]; then
  echo "usage: deploy.sh HOST"
  exit 1
fi

echo "deploying to $HOST"
npm ci
npm run build

rsync -az --delete --exclude node_modules --exclude .git --exclude .env ./ $HOST:$TARGET/

ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
echo "done"
""",
                r"""#!/usr/bin/env bash
# Build the app, stage a copy in a temporary directory, upload it to a host and reload it there.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/log.sh
source "$SCRIPT_DIR/lib/log.sh"

DEPLOY_PATH="${DEPLOY_PATH:-/srv/app}"
DEPLOY_HOST=""
STAGE=""

EXCLUDES=(
  --exclude 'node_modules'
  --exclude '.git'
  --exclude '.env'
)

cleanup() {
  if [[ -n "$STAGE" ]]; then
    rm -rf -- "$STAGE"
  fi
}
trap cleanup EXIT

usage() {
  cat >&2 <<EOF
usage: deploy.sh [-p PATH] HOST

  -p PATH   directory on the host (default: $DEPLOY_PATH)
  -h        show this help
EOF
}

build() {
  log_info "building"
  npm ci
  npm run build
}

stage() {
  STAGE="$(mktemp -d)"
  log_info "staging in $STAGE"
  rsync -a "${EXCLUDES[@]}" ./ "$STAGE/"
}

upload() {
  log_info "uploading to $DEPLOY_HOST:$DEPLOY_PATH"
  rsync -az --delete "${EXCLUDES[@]}" "$STAGE/" "$DEPLOY_HOST:$DEPLOY_PATH/"
}

restart() {
  log_info "restarting on $DEPLOY_HOST"
  local remote_path
  printf -v remote_path '%q' "$DEPLOY_PATH"
  # shellcheck disable=SC2029  # the path is expanded here on purpose, quoted with %q for the remote shell
  ssh "$DEPLOY_HOST" "bash -s -- $remote_path" <<'REMOTE'
set -euo pipefail
cd "$1"
npm ci --omit=dev
pm2 reload app
REMOTE
}

main() {
  while getopts "p:h" opt; do
    case "$opt" in
      p) DEPLOY_PATH="$OPTARG" ;;
      h) usage; exit 0 ;;
      *) usage; exit 2 ;;
    esac
  done
  shift $((OPTIND - 1))
  if [[ $# -ne 1 ]]; then
    usage
    exit 2
  fi
  DEPLOY_HOST="$1"

  build
  stage
  upload
  restart
  log_info "done"
}

main "$@"
""",
            ),
        ),
        ".github/workflows/pr-triage.yml": patch(
            r"""name: PR triage

on:
  pull_request:
    types: [opened, edited]

jobs:
  triage:
    runs-on: ubuntu-latest
    steps:
      - name: Show title
        run: |
          echo "PR title: ${{ github.event.pull_request.title }}"

      - uses: actions/github-script@v7
        with:
          script: |
            const title = "${{ github.event.pull_request.title }}"
            const match = /^(feat|fix|docs|chore): /.exec(title)
            if (match) {
              await github.rest.issues.addLabels({
                owner: context.repo.owner,
                repo: context.repo.repo,
                issue_number: context.payload.pull_request.number,
                labels: [`type:${match[1]}`],
              })
            }
""",
            (
                r"""on:
  pull_request:
    types: [opened, edited]

jobs:
  triage:
    runs-on: ubuntu-latest
    steps:
      - name: Show title
        run: |
          echo "PR title: ${{ github.event.pull_request.title }}"

      - uses: actions/github-script@v7
        with:
          script: |
            const title = "${{ github.event.pull_request.title }}"
            const match = /^(feat|fix|docs|chore): /.exec(title)
            if (match) {
              await github.rest.issues.addLabels({
                owner: context.repo.owner,
                repo: context.repo.repo,
                issue_number: context.payload.pull_request.number,
                labels: [`type:${match[1]}`],
              })
            }
""",
                r"""on:
  pull_request:
    types: [opened, edited, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  triage:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Show title
        env:
          PR_TITLE: ${{ github.event.pull_request.title }}
        run: |
          printf 'PR title: %s\n' "$PR_TITLE"

      - name: Label by title
        uses: actions/github-script@60a0d83039c74a4aee543508d2ffcb1c3799cdea # v7.0.1
        env:
          PR_TITLE: ${{ github.event.pull_request.title }}
        with:
          script: |
            const title = process.env.PR_TITLE
            const match = /^(feat|fix|docs|chore)(\([^)]+\))?(!)?: /.exec(title)
            if (!match) {
              core.info('title is not a conventional commit, no label added')
              return
            }
            const labels = [`type:${match[1]}`]
            if (match[3]) {
              labels.push('breaking')
            }
            await github.rest.issues.addLabels({
              owner: context.repo.owner,
              repo: context.repo.repo,
              issue_number: context.payload.pull_request.number,
              labels,
            })
""",
            ),
        ),
        "docs/ci.md": (
            "",
            """# CI notes

## Untrusted values in workflows

Titles, branch names and bodies of pull requests are written by whoever opens the pull request. Never put
`${{ github.event.* }}` of such a field inside a `run:` block or a `script:` block: the expression is expanded into
the text before the shell or JavaScript sees it. Pass it through `env:` and read the environment variable instead.

```yaml
env:
  PR_TITLE: ${{ github.event.pull_request.title }}
run: printf '%s\\n' "$PR_TITLE"
```

Third-party actions are pinned to a commit SHA with the version in a comment.

## Deploy script

`scripts/deploy.sh` keeps the rsync excludes in a bash array, so every pattern reaches rsync as one argument.
The staging directory comes from `mktemp -d` and is removed by an `EXIT` trap, also when a step fails.
""",
        ),
    },
    [],
)


def check():
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    for c in CASES:
        name = c["name"]
        assert 2 <= len(c["files"]) <= 6, (name, "files", len(c["files"]))
        size = changed_lines(c)
        assert 80 <= size <= 400, (name, "changed lines", size)
        for path, pair in c["files"].items():
            assert isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(t, str) for t in pair), (name, path)
            assert pair[0] != pair[1], (name, path, "file unchanged")
        for b in c["bugs"]:
            assert b["file"] in c["files"], (name, b["file"])
            before, after = c["files"][b["file"]]
            hits = [line for line in after.splitlines() if b["at"] in line]
            assert len(hits) == 1, (name, b["at"], "must be in exactly one line of the new file", len(hits))
            assert hits[0] not in before.splitlines(), (name, b["at"], "faulty line must be new in the PR")
            assert b["severity"] in SEVERITIES, (name, b["severity"])
            assert b["explanation"].strip() and "\n" not in b["explanation"], (name, "explanation")
            assert 3 <= len(b["words"]) <= 8, (name, "use 3-8 words", b["words"])
            for word in b["words"]:
                assert len(word) >= 4 and word.lower() == word, (name, "word too short or not lower case", word)
                assert word not in GENERIC, (name, "generic word", word)


def stats():
    bugs = sum(len(c["bugs"]) for c in CASES)
    clean = sum(not c["bugs"] for c in CASES)
    sizes = sorted(changed_lines(c) for c in CASES)
    return (f"{len(CASES)} cases, {bugs} planted bugs in {len(CASES) - clean} PRs, {clean} clean; changed lines "
            f"min {sizes[0]}, median {sizes[len(sizes) // 2]}, max {sizes[-1]}; "
            f"files per PR {min(len(c['files']) for c in CASES)}-{max(len(c['files']) for c in CASES)}")


if __name__ == "__main__":
    check()
    print(stats())
    for c in CASES:
        print(f"  {c['name']}: {len(c['files'])} files, {changed_lines(c)} changed lines, {len(c['bugs'])} bugs")
