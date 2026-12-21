# Judge input item-403

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-403.json. Use only this file and the rubric.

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


## File: 'src/components/PlanCard.vue'

@@ -0,0 +1,43 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed } from 'vue'
3 +import type { BillingCycle, Plan } from '../pricing/plans'
4 +import { formatPrice, monthlyEquivalentCents } from '../pricing/format'
5 +
6 +const props = defineProps<{ plan: Plan; cycle: BillingCycle; locale: string; currency: string; highlighted: boolean }>()
7 +const emit = defineEmits<{ select: [planId: string] }>()
8 +
9 +const perMonth = computed(() => formatPrice(monthlyEquivalentCents(props.plan, props.cycle), props.currency, props.locale))
10 +const billedYearly = computed(() => formatPrice(props.plan.yearlyCents, props.currency, props.locale))
11 +</script>
12 +
13 +<template>
14 +  <article class="plan-card" :class="{ 'plan-card--highlighted': highlighted }">
15 +    <h2 class="plan-card__name">{{ plan.name }}</h2>
16 +    <p class="plan-card__price">
17 +      <span class="plan-card__amount">{{ perMonth }}</span>
18 +      <span class="plan-card__unit">/ month</span>
19 +    </p>
20 +    <p v-if="cycle === 'yearly'" class="plan-card__billing">Billed {{ billedYearly }} once a year</p>
21 +    <ul class="plan-card__features">
22 +      <li v-for="feature in plan.features" :key="feature">{{ feature }}</li>
23 +    </ul>
24 +    <button type="button" class="plan-card__choose" @click="emit('select', plan.id)">Choose {{ plan.name }}</button>
25 +  </article>
26 +</template>
27 +
28 +<style scoped>
29 +.plan-card {
30 +  border: 1px solid var(--border);
31 +  border-radius: 0.5rem;
32 +  padding: 1.5rem;
33 +}
34 +
35 +.plan-card--highlighted {
36 +  border-color: var(--accent);
37 +}
38 +
39 +.plan-card__amount {
40 +  font-size: 2rem;
41 +  font-weight: 700;
42 +}
43 +</style>


## File: 'src/components/PricingTable.vue'

@@ -0,0 +1,51 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { computed, ref } from 'vue'
3 +import PlanCard from './PlanCard.vue'
4 +import type { BillingCycle, Plan } from '../pricing/plans'
5 +import { yearlySavingsPercent } from '../pricing/format'
6 +
7 +const props = defineProps<{
8 +  plans: readonly Plan[]
9 +  initialCycle: BillingCycle
10 +  locale: string
11 +  currency: string
12 +  highlight?: string
13 +}>()
14 +const emit = defineEmits<{ select: [planId: string, cycle: BillingCycle] }>()
15 +
16 +const cycle = ref<BillingCycle>(props.initialCycle)
17 +const visiblePlans = computed(() => props.plans.filter((plan) => !plan.archived).sort((a, b) => a.monthlyCents - b.monthlyCents))
18 +const bestSaving = computed(() => Math.max(0, ...visiblePlans.value.map(yearlySavingsPercent)))
19 +</script>
20 +
21 +<template>
22 +  <section class="pricing-table">
23 +    <div class="pricing-table__cycle" role="group" aria-label="Billing cycle">
24 +      <button type="button" :aria-pressed="cycle === 'monthly'" @click="cycle = 'monthly'">Monthly</button>
25 +      <button type="button" :aria-pressed="cycle === 'yearly'" @click="cycle = 'yearly'">
26 +        Yearly
27 +        <span v-if="bestSaving > 0" class="pricing-table__saving">save up to {{ bestSaving }}%</span>
28 +      </button>
29 +    </div>
30 +    <div class="pricing-table__plans">
31 +      <PlanCard
32 +        v-for="plan in visiblePlans"
33 +        :key="plan.id"
34 +        :plan="plan"
35 +        :cycle="cycle"
36 +        :locale="locale"
37 +        :currency="currency"
38 +        :highlighted="plan.id === highlight"
39 +        @select="(planId) => emit('select', planId, cycle)"
40 +      />
41 +    </div>
42 +  </section>
43 +</template>
44 +
45 +<style scoped>
46 +.pricing-table__plans {
47 +  display: grid;
48 +  grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr));
49 +  gap: 1rem;
50 +}
51 +</style>


## File: 'src/views/PricingView.vue'

@@ -1,18 +1,29 @@ 
__new hunk__
1  <script setup lang="ts">
2 +import { useRouter } from 'vue-router'
3 +import PricingTable from '../components/PricingTable.vue'
4 +import { CURRENCY, PLANS, type BillingCycle } from '../pricing/plans'
5 +
6 +const router = useRouter()
7 +const locale = navigator.language
8 +
9 +function choose(planId: string, cycle: BillingCycle) {
10 +  void router.push({ path: '/checkout', query: { plan: planId, cycle } })
11 +}
12  </script>
13  
14  <template>
15    <main class="pricing">
16      <h1>Pricing</h1>
17 +    <p>Every plan includes a 14-day trial.</p>
18 +    <PricingTable
19 +      :plans="PLANS"
20 +      initial-cycle="monthly"
21 +      :locale="locale"
22 +      :currency="CURRENCY"
23 +      highlight="team"
24 +      @select="choose"
25 +    />
26      <p class="pricing__sales">Need more? <a href="mailto:sales@example.com">Contact sales</a>.</p>
27    </main>
28  </template>
29  
__old hunk__
 <script setup lang="ts">
-import { RouterLink } from 'vue-router'
 </script>
 
 <template>
   <main class="pricing">
     <h1>Pricing</h1>
-    <p>Plans start at €9 per month. Every plan includes a 14-day trial.</p>
-    <ul class="pricing__links">
-      <li><RouterLink to="/checkout?plan=starter&cycle=monthly">Start with Starter</RouterLink></li>
-      <li><RouterLink to="/checkout?plan=team&cycle=monthly">Start with Team</RouterLink></li>
-      <li><RouterLink to="/checkout?plan=team&cycle=yearly">Team, billed yearly</RouterLink></li>
-      <li><RouterLink to="/checkout?plan=business&cycle=monthly">Start with Business</RouterLink></li>
-    </ul>
     <p class="pricing__sales">Need more? <a href="mailto:sales@example.com">Contact sales</a>.</p>
   </main>
 </template>
 


## File: 'src/pricing/format.ts'

@@ -0,0 +1,17 @@
__new hunk__
1 +import type { BillingCycle, Plan } from './plans'
2 +
3 +export function formatPrice(cents: number, currency: string, locale: string): string {
4 +  return new Intl.NumberFormat(locale, { style: 'currency', currency }).format(cents / 100)
5 +}
6 +
7 +export function monthlyEquivalentCents(plan: Plan, cycle: BillingCycle): number {
8 +  return cycle === 'yearly' ? plan.yearlyCents / 12 : plan.monthlyCents
9 +}
10 +
11 +export function yearlySavingsPercent(plan: Plan): number {
12 +  const full = plan.monthlyCents * 12
13 +  if (full <= 0) {
14 +    return 0
15 +  }
16 +  return Math.round(((full - plan.yearlyCents) / full) * 100)
17 +}


## File: 'src/pricing/plans.ts'

@@ -0,0 +1,44 @@
__new hunk__
1 +export type BillingCycle = 'monthly' | 'yearly'
2 +
3 +export interface Plan {
4 +  id: string
5 +  name: string
6 +  monthlyCents: number
7 +  yearlyCents: number
8 +  features: readonly string[]
9 +  archived?: boolean
10 +}
11 +
12 +export const CURRENCY = 'EUR'
13 +
14 +export const PLANS: readonly Plan[] = Object.freeze([
15 +  {
16 +    id: 'business',
17 +    name: 'Business',
18 +    monthlyCents: 7900,
19 +    yearlyCents: 79000,
20 +    features: ['Unlimited projects', 'SSO and audit log', 'Dedicated support'],
21 +  },
22 +  {
23 +    id: 'starter',
24 +    name: 'Starter',
25 +    monthlyCents: 900,
26 +    yearlyCents: 9000,
27 +    features: ['3 projects', 'Email support'],
28 +  },
29 +  {
30 +    id: 'pro-2023',
31 +    name: 'Pro (2023)',
32 +    monthlyCents: 1900,
33 +    yearlyCents: 19000,
34 +    features: ['10 projects', 'Email support'],
35 +    archived: true,
36 +  },
37 +  {
38 +    id: 'team',
39 +    name: 'Team',
40 +    monthlyCents: 2900,
41 +    yearlyCents: 29000,
42 +    features: ['Unlimited projects', 'Shared workspaces', 'Priority support'],
43 +  },
44 +])


## File: 'src/pricing/pricing.test.ts'

@@ -0,0 +1,51 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { formatPrice, monthlyEquivalentCents, yearlySavingsPercent } from './format'
3 +import { PLANS, type Plan } from './plans'
4 +
5 +const team = PLANS.find((plan) => plan.id === 'team') as Plan
6 +
7 +describe('formatPrice', () => {
8 +  it('formats integer cents in the given locale', () => {
9 +    expect(formatPrice(2900, 'EUR', 'en-US')).toBe('€29.00')
10 +    expect(formatPrice(2900, 'EUR', 'de-DE')).toBe('29,00 €')
11 +  })
12 +
13 +  it('rounds a monthly equivalent to whole cents for display', () => {
14 +    expect(formatPrice(monthlyEquivalentCents(team, 'yearly'), 'EUR', 'en-US')).toBe('€24.17')
15 +  })
16 +})
17 +
18 +describe('monthlyEquivalentCents', () => {
19 +  it('returns the monthly price for monthly billing', () => {
20 +    expect(monthlyEquivalentCents(team, 'monthly')).toBe(2900)
21 +  })
22 +
23 +  it('spreads the yearly price over twelve months', () => {
24 +    expect(monthlyEquivalentCents(team, 'yearly') * 12).toBeCloseTo(29000)
25 +  })
26 +})
27 +
28 +describe('yearlySavingsPercent', () => {
29 +  it('compares the yearly price with twelve monthly payments', () => {
30 +    expect(yearlySavingsPercent(team)).toBe(17)
31 +  })
32 +
33 +  it('is zero for a free plan', () => {
34 +    expect(yearlySavingsPercent({ ...team, monthlyCents: 0, yearlyCents: 0 })).toBe(0)
35 +  })
36 +})
37 +
38 +describe('PLANS', () => {
39 +  it('has unique ids and unique features within each plan', () => {
40 +    expect(new Set(PLANS.map((plan) => plan.id)).size).toBe(PLANS.length)
41 +    for (const plan of PLANS) {
42 +      expect(new Set(plan.features).size).toBe(plan.features.length)
43 +    }
44 +  })
45 +
46 +  it('stores prices as whole cents', () => {
47 +    for (const plan of PLANS) {
48 +      expect(Number.isInteger(plan.monthlyCents) && Number.isInteger(plan.yearlyCents)).toBe(true)
49 +    }
50 +  })
51 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/components/PlanCard.vue
lines: 24
header: Possible Bug
content:
PlanCard emits select event with only planId, but PricingTable expects planId and cycle, causing runtime error when button is clicked.

--- R02 ---
file: src/pricing/pricing.test.ts
lines: 10
header: Brittle assertion
content:
The `de-DE` currency assertion depends on the exact separator character CLDR uses between the amount and the currency symbol. Current ICU/CLDR data uses a non-breaking space (U+00A0) for German, so if the literal in this file contains a regular space the test fails on any Node/browser build with full ICU, even though the formatting logic is correct. Normalize whitespace before comparing.

--- R03 ---
file: src/pricing/format.ts
lines: 7-9
header: Fractional cents
content:
`monthlyEquivalentCents` returns a non-integer number of cents (for Team yearly: 29000 / 12 = 2416.67), which contradicts the "whole cents" contract asserted elsewhere in the tests. `formatPrice` then rounds independently, so the yearly card shows "€24.17 / month" next to "Billed €290.00 once a year" — 12 × 24.17 = 290.04, a visible mismatch on the pricing page. Any consumer that does arithmetic on this value (cart totals, comparisons) would also accumulate sub-cent error. Round to whole cents at the source.

--- R04 ---
file: src/views/PricingView.vue
lines: 7
header: Unsafe navigator access
content:
`navigator.language` is read directly during component setup. In any non-browser rendering context (SSR/hydration, prerendering, or a Node-based test that does not stub `navigator`) this throws a `ReferenceError` and the whole pricing view fails to render. It is also captured once and never updated, so a runtime locale change will not reformat prices. Guard the access and provide a fallback locale.

=== END OF REMARKS ===
