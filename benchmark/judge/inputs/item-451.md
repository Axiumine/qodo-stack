# Judge input item-451

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-451.json. Use only this file and the rubric.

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


## File: 'src/api/signups.ts'

@@ -11,14 +11,18 @@ 
__new hunk__
11  export async function createSignup(payload: SignupPayload): Promise<{ id: string }> {
12    const response = await fetch('/api/signups', {
13      method: 'POST',
14      headers: { 'Content-Type': 'application/json' },
15      body: JSON.stringify(payload),
16    })
17    if (response.status === 409) {
18      throw new Error('An account with this e-mail address already exists')
19    }
20    if (!response.ok) {
21      throw new Error(`Sign-up failed (${response.status})`)
22    }
23 +  const body: unknown = await response.json()
24 +  if (typeof body !== 'object' || body === null || !('id' in body) || typeof body.id !== 'string') {
25 +    throw new Error('Unexpected sign-up response')
26 +  }
27 +  return { id: body.id }
28  }
__old hunk__
 export async function createSignup(payload: SignupPayload): Promise<{ id: string }> {
   const response = await fetch('/api/signups', {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify(payload),
   })
   if (response.status === 409) {
     throw new Error('An account with this e-mail address already exists')
   }
   if (!response.ok) {
     throw new Error(`Sign-up failed (${response.status})`)
   }
-  return (await response.json()) as { id: string }
 }


## File: 'src/composables/useSignupWizard.test.ts'

@@ -0,0 +1,77 @@
__new hunk__
1 +// @vitest-environment jsdom
2 +import { beforeEach, describe, expect, it, vi } from 'vitest'
3 +import { toPayload, useSignupWizard, validateStep, type SignupForm } from './useSignupWizard'
4 +
5 +const filled: SignupForm = { company: 'Acme', email: 'ops@acme.test', seats: '12', plan: 'business' }
6 +
7 +describe('validateStep', () => {
8 +  it('accepts a filled form', () => {
9 +    expect(validateStep('company', filled)).toEqual({})
10 +    expect(validateStep('contact', filled)).toEqual({})
11 +    expect(validateStep('plan', filled)).toEqual({})
12 +  })
13 +
14 +  it('refuses bad seats and e-mails', () => {
15 +    expect(validateStep('plan', { ...filled, seats: '0' }).seats).toBeDefined()
16 +    expect(validateStep('plan', { ...filled, seats: '1e3' }).seats).toBeDefined()
17 +    expect(validateStep('contact', { ...filled, email: 'ops@acme' }).email).toBeDefined()
18 +  })
19 +})
20 +
21 +describe('toPayload', () => {
22 +  it('trims text and turns seats into a number', () => {
23 +    expect(toPayload({ ...filled, company: ' Acme ', seats: ' 12 ' })).toEqual({
24 +      company: 'Acme',
25 +      email: 'ops@acme.test',
26 +      seats: 12,
27 +      plan: 'business',
28 +    })
29 +  })
30 +})
31 +
32 +describe('useSignupWizard', () => {
33 +  beforeEach(() => {
34 +    window.localStorage.clear()
35 +  })
36 +
37 +  it('does not advance past an invalid step', () => {
38 +    const wizard = useSignupWizard(vi.fn())
39 +    expect(wizard.next()).toBe(false)
40 +    expect(wizard.step.value).toBe('company')
41 +    expect(wizard.errors.value.company).toBeDefined()
42 +  })
43 +
44 +  it('jumps back to the first invalid step instead of submitting', async () => {
45 +    const send = vi.fn()
46 +    const wizard = useSignupWizard(send)
47 +    wizard.form.company = 'Acme'
48 +    wizard.next()
49 +    wizard.form.email = 'ops@acme.test'
50 +    wizard.next()
51 +    wizard.form.company = ''
52 +    expect(await wizard.submit()).toBeNull()
53 +    expect(send).not.toHaveBeenCalled()
54 +    expect(wizard.step.value).toBe('company')
55 +  })
56 +
57 +  it('submits a valid form once and clears the draft', async () => {
58 +    const send = vi.fn().mockResolvedValue({ id: 's1' })
59 +    const wizard = useSignupWizard(send)
60 +    Object.assign(wizard.form, filled)
61 +    wizard.next()
62 +    expect(window.localStorage.getItem('signup:draft:v1')).not.toContain('ops@acme.test')
63 +    wizard.next()
64 +    expect(await wizard.submit()).toBe('s1')
65 +    expect(send).toHaveBeenCalledTimes(1)
66 +    expect(window.localStorage.getItem('signup:draft:v1')).toBeNull()
67 +    expect(wizard.form.company).toBe('')
68 +  })
69 +
70 +  it('restores the company, seats and plan from the draft', () => {
71 +    window.localStorage.setItem('signup:draft:v1', JSON.stringify({ company: 'Acme', seats: '4', plan: 'nope' }))
72 +    const wizard = useSignupWizard(vi.fn())
73 +    expect(wizard.form.company).toBe('Acme')
74 +    expect(wizard.form.seats).toBe('4')
75 +    expect(wizard.form.plan).toBe('team')
76 +  })
77 +})


## File: 'src/composables/useSignupWizard.ts'

@@ -0,0 +1,108 @@
__new hunk__
1 +import { computed, reactive, ref } from 'vue'
2 +import { PLAN_IDS, type PlanId, type SignupPayload } from '../api/signups'
3 +import { clearDraft, restoreDraft, saveDraft } from '../utils/signupDraft'
4 +
5 +export const STEPS = ['company', 'contact', 'plan'] as const
6 +export type Step = (typeof STEPS)[number]
7 +
8 +export interface SignupForm {
9 +  company: string
10 +  email: string
11 +  seats: string
12 +  plan: PlanId
13 +}
14 +
15 +export type FieldErrors = Partial<Record<keyof SignupForm, string>>
16 +
17 +const DEFAULTS: SignupForm = { company: '', email: '', seats: '1', plan: 'team' }
18 +const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
19 +const SEATS = /^[1-9][0-9]{0,3}$/
20 +
21 +export function validateStep(step: Step, form: SignupForm): FieldErrors {
22 +  const errors: FieldErrors = {}
23 +  if (step === 'company' && form.company.trim().length < 2) {
24 +    errors.company = 'Enter your company name'
25 +  }
26 +  if (step === 'contact' && !EMAIL.test(form.email.trim())) {
27 +    errors.email = 'Enter a valid e-mail address'
28 +  }
29 +  if (step === 'plan') {
30 +    if (!SEATS.test(form.seats.trim())) {
31 +      errors.seats = 'Seats must be a whole number from 1 to 9999'
32 +    }
33 +    if (!PLAN_IDS.includes(form.plan)) {
34 +      errors.plan = 'Choose a plan'
35 +    }
36 +  }
37 +  return errors
38 +}
39 +
40 +export function toPayload(form: SignupForm): SignupPayload {
41 +  return {
42 +    company: form.company.trim(),
43 +    email: form.email.trim(),
44 +    seats: Number.parseInt(form.seats.trim(), 10),
45 +    plan: form.plan,
46 +  }
47 +}
48 +
49 +export function useSignupWizard(submitSignup: (payload: SignupPayload) => Promise<{ id: string }>) {
50 +  const form = reactive<SignupForm>({ ...JSON.parse(JSON.stringify(DEFAULTS)), ...restoreDraft() })
51 +  const stepIndex = ref(0)
52 +  const errors = ref<FieldErrors>({})
53 +  const submitting = ref(false)
54 +  const submitError = ref<string | null>(null)
55 +
56 +  const step = computed<Step>(() => STEPS[stepIndex.value] ?? 'company')
57 +  const isLast = computed(() => stepIndex.value === STEPS.length - 1)
58 +
59 +  function next(): boolean {
60 +    errors.value = validateStep(step.value, form)
61 +    if (Object.keys(errors.value).length > 0) {
62 +      return false
63 +    }
64 +    saveDraft(form)
65 +    stepIndex.value = Math.min(stepIndex.value + 1, STEPS.length - 1)
66 +    return true
67 +  }
68 +
69 +  function back(): void {
70 +    errors.value = {}
71 +    stepIndex.value = Math.max(stepIndex.value - 1, 0)
72 +  }
73 +
74 +  function reset(): void {
75 +    Object.assign(form, JSON.parse(JSON.stringify(DEFAULTS)))
76 +    stepIndex.value = 0
77 +    errors.value = {}
78 +  }
79 +
80 +  async function submit(): Promise<string | null> {
81 +    if (submitting.value) {
82 +      return null
83 +    }
84 +    for (const [index, name] of STEPS.entries()) {
85 +      const found = validateStep(name, form)
86 +      if (Object.keys(found).length > 0) {
87 +        stepIndex.value = index
88 +        errors.value = found
89 +        return null
90 +      }
91 +    }
92 +    submitting.value = true
93 +    submitError.value = null
94 +    try {
95 +      const { id } = await submitSignup(toPayload(form))
96 +      clearDraft()
97 +      reset()
98 +      return id
99 +    } catch (err) {
100 +      submitError.value = err instanceof Error ? err.message : 'Sign-up failed'
101 +      return null
102 +    } finally {
103 +      submitting.value = false
104 +    }
105 +  }
106 +
107 +  return { form, errors, step, stepIndex, isLast, submitting, submitError, next, back, submit }
108 +}


## File: 'src/router/index.ts'

@@ -4,8 +4,9 @@ 
__new hunk__
4  export const router = createRouter({
5    history: createWebHistory(),
6    routes: [
7      { path: '/', component: HomeView },
8      { path: '/login', component: () => import('../views/LoginView.vue') },
9 +    { path: '/signup', component: () => import('../views/SignupView.vue') },
10      { path: '/welcome', component: () => import('../views/WelcomeView.vue') },
11    ],
12  })


## File: 'src/utils/signupDraft.ts'

@@ -0,0 +1,54 @@
__new hunk__
1 +import { PLAN_IDS, type PlanId } from '../api/signups'
2 +
3 +const KEY = 'signup:draft:v1'
4 +
5 +export interface SignupDraft {
6 +  company: string
7 +  seats: string
8 +  plan: PlanId
9 +}
10 +
11 +function isPlanId(value: unknown): value is PlanId {
12 +  return typeof value === 'string' && (PLAN_IDS as readonly string[]).includes(value)
13 +}
14 +
15 +export function saveDraft(form: SignupDraft): boolean {
16 +  const draft: SignupDraft = { company: form.company, seats: form.seats, plan: form.plan }
17 +  try {
18 +    window.localStorage.setItem(KEY, JSON.stringify(draft))
19 +    return true
20 +  } catch {
21 +    return false
22 +  }
23 +}
24 +
25 +export function restoreDraft(): Partial<SignupDraft> {
26 +  let parsed: unknown
27 +  try {
28 +    parsed = JSON.parse(window.localStorage.getItem(KEY) ?? 'null')
29 +  } catch {
30 +    return {}
31 +  }
32 +  if (typeof parsed !== 'object' || parsed === null) {
33 +    return {}
34 +  }
35 +  const draft: Partial<SignupDraft> = {}
36 +  if ('company' in parsed && typeof parsed.company === 'string' && parsed.company.length <= 200) {
37 +    draft.company = parsed.company
38 +  }
39 +  if ('seats' in parsed && typeof parsed.seats === 'string' && parsed.seats.length <= 4) {
40 +    draft.seats = parsed.seats
41 +  }
42 +  if ('plan' in parsed && isPlanId(parsed.plan)) {
43 +    draft.plan = parsed.plan
44 +  }
45 +  return draft
46 +}
47 +
48 +export function clearDraft(): void {
49 +  try {
50 +    window.localStorage.removeItem(KEY)
51 +  } catch {
52 +    return
53 +  }
54 +}


## File: 'src/views/SignupView.vue'

@@ -0,0 +1,53 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { useRouter } from 'vue-router'
3 +import { createSignup, PLAN_IDS } from '../api/signups'
4 +import { STEPS, useSignupWizard } from '../composables/useSignupWizard'
5 +
6 +const LABELS = { company: 'Company', contact: 'Contact', plan: 'Plan' } as const
7 +
8 +const router = useRouter()
9 +const { form, errors, step, stepIndex, isLast, submitting, submitError, next, back, submit } = useSignupWizard(createSignup)
10 +
11 +async function onSubmit() {
12 +  const id = await submit()
13 +  if (id !== null) {
14 +    await router.push('/welcome')
15 +  }
16 +}
17 +</script>
18 +
19 +<template>
20 +  <main class="signup">
21 +    <ol class="signup__steps">
22 +      <li v-for="(name, index) in STEPS" :key="name" :aria-current="index === stepIndex ? 'step' : undefined">
23 +        {{ LABELS[name] }}
24 +      </li>
25 +    </ol>
26 +    <form novalidate @submit.prevent="isLast ? onSubmit() : next()">
27 +      <fieldset v-if="step === 'company'">
28 +        <label>Company name <input v-model="form.company" autocomplete="organization" /></label>
29 +        <p v-if="errors.company" class="signup__error">{{ errors.company }}</p>
30 +      </fieldset>
31 +      <fieldset v-else-if="step === 'contact'">
32 +        <label>Work e-mail <input v-model="form.email" type="email" autocomplete="email" /></label>
33 +        <p v-if="errors.email" class="signup__error">{{ errors.email }}</p>
34 +      </fieldset>
35 +      <fieldset v-else>
36 +        <label>Seats <input v-model="form.seats" inputmode="numeric" /></label>
37 +        <p v-if="errors.seats" class="signup__error">{{ errors.seats }}</p>
38 +        <label>
39 +          Plan
40 +          <select v-model="form.plan">
41 +            <option v-for="plan in PLAN_IDS" :key="plan" :value="plan">{{ plan }}</option>
42 +          </select>
43 +        </label>
44 +        <p v-if="errors.plan" class="signup__error">{{ errors.plan }}</p>
45 +      </fieldset>
46 +      <p v-if="submitError" class="signup__error" role="alert">{{ submitError }}</p>
47 +      <div class="signup__actions">
48 +        <button v-if="stepIndex > 0" type="button" @click="back">Back</button>
49 +        <button type="submit" :disabled="submitting">{{ isLast ? 'Create account' : 'Next' }}</button>
50 +      </div>
51 +    </form>
52 +  </main>
53 +</template>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/composables/useSignupWizard.ts
lines: 92-95
header: Draft Not Saved
content:
`saveDraft()` is only called from `next()`, so values entered on the last step (seats, plan) are never persisted. If the user types a seat count on the plan step and reloads the page, the draft restored from localStorage still holds the value saved when they advanced to that step, silently discarding their input. Persisting the form before submitting closes the gap.

--- R02 ---
file: src/composables/useSignupWizard.ts
lines: 69-72
header: Stale Error
content:
`back()` clears field errors but leaves `submitError` set. After a failed submission (e.g. the API returns 500 and `submitError` becomes "Sign-up failed (500)"), the user can click Back and edit an earlier step; the stale server error stays rendered in the `role="alert"` paragraph on that step until another submit attempt runs, which is misleading.

--- R03 ---
file: src/composables/useSignupWizard.ts
lines: 23-25
header: Missing Upper Bound
content:
Company name is only validated for a minimum length, while `restoreDraft()` in `src/utils/signupDraft.ts` caps the stored value at 200 characters, implying a limit exists downstream. A user pasting a company name longer than that passes client validation and only fails at the API, producing a generic "Sign-up failed (4xx)" message.

=== END OF REMARKS ===
