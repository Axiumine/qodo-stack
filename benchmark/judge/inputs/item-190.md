# Judge input item-190

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-190.json. Use only this file and the rubric.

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


## File: 'src/api/search.test.ts'

@@ -0,0 +1,46 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { emptyFilters, filtersToParams, parseFilters, parsePrice } from './search'
3 +
4 +describe('filtersToParams', () => {
5 +  it('leaves out empty filters', () => {
6 +    expect(filtersToParams(emptyFilters()).toString()).toBe('')
7 +  })
8 +
9 +  it('writes every filter, one tag parameter per tag', () => {
10 +    const params = filtersToParams({
11 +      q: ' lamp ',
12 +      category: 'lighting',
13 +      tags: ['new', 'eco'],
14 +      minEuros: 10,
15 +      maxEuros: 80,
16 +      inStock: true,
17 +    })
18 +    expect(params.toString()).toBe('q=lamp&category=lighting&tag=new&tag=eco&min_eur=10&max_eur=80&in_stock=1')
19 +  })
20 +})
21 +
22 +describe('parseFilters', () => {
23 +  it('round-trips the filters', () => {
24 +    const filters = { q: 'lamp', category: 'lighting', tags: ['new', 'eco'], minEuros: 10, maxEuros: 80, inStock: true }
25 +    expect(parseFilters(filtersToParams(filters))).toEqual(filters)
26 +  })
27 +
28 +  it('falls back to empty filters for an empty query string', () => {
29 +    expect(parseFilters(new URLSearchParams(''))).toEqual(emptyFilters())
30 +  })
31 +})
32 +
33 +describe('parsePrice', () => {
34 +  it('accepts whole numbers', () => {
35 +    expect(parsePrice('0')).toBe(0)
36 +    expect(parsePrice('250')).toBe(250)
37 +  })
38 +
39 +  it.each(['', '-5', '12.5', '1e3', ' 7', '0x10', '12345678'])('rejects %j', (raw) => {
40 +    expect(parsePrice(raw)).toBeNull()
41 +  })
42 +
43 +  it('treats a missing parameter as no filter', () => {
44 +    expect(parsePrice(null)).toBeNull()
45 +  })
46 +})


## File: 'src/api/search.ts'

@@ -20,10 +20,20 @@ 
__new hunk__
20  export interface SearchResult {
21    hits: ProductHit[]
22    total: number
23  }
24  
25 +const PRICE_PATTERN = /^\d{1,7}$/
26 +
27 +export function parsePrice(raw: string | null): number | null {
28 +  return raw !== null && PRICE_PATTERN.test(raw) ? Number(raw) : null
29 +}
30 +
31 +export function emptyFilters(): SearchFilters {
32 +  return { q: '', category: null, tags: [], minEuros: null, maxEuros: null, inStock: false }
33 +}
34 +
35 +export function filtersToParams(filters: SearchFilters): URLSearchParams {
36    const params = new URLSearchParams()
37    if (filters.q.trim() !== '') params.set('q', filters.q.trim())
38    if (filters.category !== null) params.set('category', filters.category)
39    for (const tag of filters.tags) params.append('tag', tag)
__old hunk__
 export interface SearchResult {
   hits: ProductHit[]
   total: number
 }
 
-export async function searchProducts(filters: SearchFilters): Promise<SearchResult> {
   const params = new URLSearchParams()
   if (filters.q.trim() !== '') params.set('q', filters.q.trim())
   if (filters.category !== null) params.set('category', filters.category)
   for (const tag of filters.tags) params.append('tag', tag)

@@ -30,8 +40,23 @@ export async function searchProducts(filters: SearchFilters): Promise<SearchResu
__new hunk__
40    if (filters.minEuros !== null) params.set('min_eur', String(filters.minEuros))
41    if (filters.maxEuros !== null) params.set('max_eur', String(filters.maxEuros))
42    if (filters.inStock) params.set('in_stock', '1')
43 +  return params
44 +}
45 +
46 +export function parseFilters(params: URLSearchParams): SearchFilters {
47 +  return {
48 +    q: params.get('q') ?? '',
49 +    category: params.get('category'),
50 +    tags: params.getAll('tag'),
51 +    minEuros: parsePrice(params.get('min_eur')),
52 +    maxEuros: parsePrice(params.get('max_eur')),
53 +    inStock: params.get('in_stock') === '1',
54 +  }
55 +}
56 +
57 +export async function searchProducts(filters: SearchFilters): Promise<SearchResult> {
58 +  return http.get<SearchResult>(`/products/search?${filtersToParams(filters).toString()}`)
59  }
60  
61  export async function fetchFacets(q: string): Promise<Record<string, number>> {
62    return http.get<Record<string, number>>(`/products/facets?q=${encodeURIComponent(q)}`)
__old hunk__
   if (filters.minEuros !== null) params.set('min_eur', String(filters.minEuros))
   if (filters.maxEuros !== null) params.set('max_eur', String(filters.maxEuros))
   if (filters.inStock) params.set('in_stock', '1')
-  return http.get<SearchResult>(`/products/search?${params.toString()}`)
 }
 
 export async function fetchFacets(q: string): Promise<Record<string, number>> {
   return http.get<Record<string, number>>(`/products/facets?q=${encodeURIComponent(q)}`)


## File: 'src/utils/debounce.ts'

@@ -0,0 +1,20 @@
__new hunk__
1 +export interface Debounced {
2 +  (): void
3 +  cancel(): void
4 +}
5 +
6 +export function debounce(fn: () => void, waitMs: number): Debounced {
7 +  let timer: ReturnType<typeof setTimeout> | undefined
8 +  const debounced = (() => {
9 +    clearTimeout(timer)
10 +    timer = setTimeout(() => {
11 +      timer = undefined
12 +      fn()
13 +    }, waitMs)
14 +  }) as Debounced
15 +  debounced.cancel = () => {
16 +    clearTimeout(timer)
17 +    timer = undefined
18 +  }
19 +  return debounced
20 +}


## File: 'src/components/FacetPanel.vue'

@@ -0,0 +1,46 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { ref, watch } from 'vue'
3 +import { fetchFacets } from '../api/search'
4 +
5 +const props = defineProps<{ query: string; selected: string | null }>()
6 +const emit = defineEmits<{ select: [category: string | null] }>()
7 +
8 +const counts = ref<[string, number][]>([])
9 +const failed = ref(false)
10 +let latest = 0
11 +
12 +async function loadFacets(q: string) {
13 +  const ticket = ++latest
14 +  try {
15 +    const facets = await fetchFacets(q)
16 +    if (ticket === latest) {
17 +      counts.value = Object.entries(facets).sort((a, b) => b[1] - a[1])
18 +      failed.value = false
19 +    }
20 +  } catch {
21 +    if (ticket === latest) {
22 +      counts.value = []
23 +      failed.value = true
24 +    }
25 +  }
26 +}
27 +
28 +watch(() => props.query, loadFacets, { immediate: true })
29 +</script>
30 +
31 +<template>
32 +  <aside class="facets">
33 +    <h2>Categories</h2>
34 +    <p v-if="failed" class="facets__failed">Category counts are unavailable right now.</p>
35 +    <ul>
36 +      <li>
37 +        <button type="button" :aria-pressed="selected === null" @click="emit('select', null)">All</button>
38 +      </li>
39 +      <li v-for="[category, count] in counts" :key="category">
40 +        <button type="button" :aria-pressed="selected === category" @click="emit('select', category)">
41 +          {{ category }} ({{ count }})
42 +        </button>
43 +      </li>
44 +    </ul>
45 +  </aside>
46 +</template>


## File: 'src/views/SearchView.vue'

@@ -0,0 +1,95 @@
__new hunk__
1 +<script setup lang="ts">
2 +import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
3 +import FacetPanel from '../components/FacetPanel.vue'
4 +import {
5 +  filtersToParams,
6 +  parseFilters,
7 +  parsePrice,
8 +  searchProducts,
9 +  type SearchFilters,
10 +  type SearchResult,
11 +} from '../api/search'
12 +import { debounce } from '../utils/debounce'
13 +
14 +const TAGS = ['new', 'sale', 'eco']
15 +const priceFormat = new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' })
16 +
17 +const filters = reactive<SearchFilters>(parseFilters(new URLSearchParams(window.location.search)))
18 +const result = ref<SearchResult>({ hits: [], total: 0 })
19 +const facetQuery = ref(filters.q)
20 +const loading = ref(false)
21 +const error = ref<string | null>(null)
22 +
23 +async function runSearch() {
24 +  facetQuery.value = filters.q
25 +  loading.value = true
26 +  error.value = null
27 +  try {
28 +    result.value = await searchProducts({ ...filters, tags: [...filters.tags] })
29 +  } catch (err) {
30 +    error.value = err instanceof Error ? err.message : 'Search failed'
31 +  } finally {
32 +    loading.value = false
33 +  }
34 +}
35 +
36 +const scheduleSearch = debounce(runSearch, 250)
37 +
38 +watch(
39 +  filters,
40 +  () => {
41 +    history.replaceState(history.state, '', `?${filtersToParams(filters).toString()}`)
42 +    scheduleSearch()
43 +  },
44 +  { deep: true },
45 +)
46 +
47 +onMounted(runSearch)
48 +onBeforeUnmount(scheduleSearch.cancel)
49 +
50 +function toggleTag(tag: string) {
51 +  filters.tags = filters.tags.includes(tag) ? filters.tags.filter((item) => item !== tag) : [...filters.tags, tag]
52 +}
53 +
54 +function setPrice(field: 'minEuros' | 'maxEuros', event: Event) {
55 +  if (event.target instanceof HTMLInputElement) {
56 +    const price = parsePrice(event.target.value.trim())
57 +    filters[field] = price
58 +    event.target.value = price === null ? '' : String(price)
59 +  }
60 +}
61 +
62 +function formatPrice(cents: number): string {
63 +  return priceFormat.format(cents / 100)
64 +}
65 +</script>
66 +
67 +<template>
68 +  <section class="search">
69 +    <div class="search__filters">
70 +      <input v-model="filters.q" type="search" placeholder="Search products" aria-label="Search products" />
71 +      <label v-for="tag in TAGS" :key="tag" class="search__tag">
72 +        <input type="checkbox" :checked="filters.tags.includes(tag)" @change="toggleTag(tag)" />
73 +        {{ tag }}
74 +      </label>
75 +      <label>
76 +        Min €
77 +        <input :value="filters.minEuros ?? ''" inputmode="numeric" @change="setPrice('minEuros', $event)" />
78 +      </label>
79 +      <label>
80 +        Max €
81 +        <input :value="filters.maxEuros ?? ''" inputmode="numeric" @change="setPrice('maxEuros', $event)" />
82 +      </label>
83 +      <label><input v-model="filters.inStock" type="checkbox" /> In stock only</label>
84 +    </div>
85 +    <FacetPanel :query="facetQuery" :selected="filters.category" @select="filters.category = $event" />
86 +    <p v-if="error" class="search__error" role="alert">{{ error }}</p>
87 +    <p class="search__total">{{ result.total }} results</p>
88 +    <ul class="search__hits" :aria-busy="loading">
89 +      <li v-for="hit in result.hits" :key="hit.id">
90 +        {{ hit.name }} · {{ formatPrice(hit.priceCents) }}
91 +        <span v-if="!hit.inStock" class="search__out">out of stock</span>
92 +      </li>
93 +    </ul>
94 +  </section>
95 +</template>
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/views/SearchView.vue
lines: 23-34
header: Stale Response Race
content:
`runSearch` has no request-ordering guard, so overlapping searches can overwrite each other with stale data. `FacetPanel.loadFacets` in this same PR uses a ticket counter for exactly this reason, but the product search does not. Trigger: the user types a query, pauses past the 250 ms debounce so request A is sent, then keeps typing so request B is sent; if A resolves after B (slow backend, mobile network, or a retry), `result.value` is replaced with A's hits and the list shows results for the previous query while the input shows the new one. The `finally` block also clears `loading` while the newest request is still in flight, and a late failure from A can overwrite the error state produced by a newer request. Fix by capturing a monotonically increasing ticket before the `await` and returning early (for the assignment, the error, and the `loading` reset) whenever the ticket is no longer the latest.

--- R02 ---
file: src/views/SearchView.vue
lines: 23-34
header: Stale Response Race
content:
`runSearch` has no guard against out-of-order responses, unlike `FacetPanel`, which uses a `ticket`. If the user changes filters twice more than 250ms apart and the first request is slower, its response lands last. It overwrites `result` with hits for the old filters and sets `loading` to false while the newer request is still pending. The list then no longer matches the filters shown in the UI and the URL.

--- R03 ---
file: src/views/SearchView.vue
lines: 23-34
header: Stale Response Race
content:
`runSearch` has no guard against out-of-order responses, unlike `loadFacets` in `FacetPanel.vue`, which uses a ticket for this. The debounce is only 250 ms, and the initial `onMounted(runSearch)` call is not debounced. If a request takes longer than that and the user changes a filter, two requests are in flight at once. If the older one resolves last, `result` is overwritten with results for filters that are no longer selected. The shown hits then disagree with the filters and the URL. The first request to finish also sets `loading` to `false` while the newer one is still pending, and an older failure can set `error` over a newer successful result. Track the latest request with a counter or an `AbortController`, and only update `result`, `error` and `loading` for the latest one.

=== END OF REMARKS ===
