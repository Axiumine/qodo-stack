# Judge input item-060

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-060.json. Use only this file and the rubric.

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


## File: 'src/helper/accepts/accepts.ts'

@@ -17,12 +17,49 @@ 
__new hunk__
17  export interface acceptsOptions extends acceptsConfig {
18    match?: (accepts: Accept[], config: acceptsConfig) => string
19  }
20  
21 +const matchType = (acceptType: string, supportedType: string): boolean => {
22 +  if (acceptType === supportedType) {
23 +    return true
24 +  }
25 +  if (acceptType === '*/*' || acceptType === '*') {
26 +    return false
27 +  }
28 +  if (acceptType.endsWith('/*')) {
29 +    const [acceptMain] = acceptType.split('/')
30 +    const [supportedMain] = supportedType.split('/')
31 +    return acceptMain === supportedMain
32 +  }
33 +  return false
34 +}
35 +
36 +const getSpecificity = (type: string): number => {
37 +  if (type === '*/*' || type === '*') {
38 +    return 1
39 +  }
40 +  if (type.endsWith('/*')) {
41 +    return 2
42 +  }
43 +  return 3
44 +}
45 +
46  export const defaultMatch = (accepts: Accept[], config: acceptsConfig): string => {
47    const { supports, default: defaultSupport } = config
48 +  const sortedAccepts = accepts.slice().sort((a, b) => {
49 +    if (b.q !== a.q) {
50 +      return b.q - a.q
51 +    }
52 +    return getSpecificity(b.type) - getSpecificity(a.type)
53 +  })
54 +
55 +  for (const accept of sortedAccepts) {
56 +    const matched = supports.find((supported) => matchType(accept.type, supported))
57 +    if (matched) {
58 +      return matched
59 +    }
60 +  }
61 +  return defaultSupport
62  }
63  
64  /**
65   * Match the accept header with the given options.
__old hunk__
 export interface acceptsOptions extends acceptsConfig {
   match?: (accepts: Accept[], config: acceptsConfig) => string
 }
 
 export const defaultMatch = (accepts: Accept[], config: acceptsConfig): string => {
   const { supports, default: defaultSupport } = config
-  const accept = accepts.sort((a, b) => b.q - a.q).find((accept) => supports.includes(accept.type))
-  return accept ? accept.type : defaultSupport
 }
 
 /**
  * Match the accept header with the given options.


## File: 'src/utils/body.ts'

@@ -1,15 +1,12 @@ 
__new hunk__
1  /**
2   * @module
3   * Body utility.
4   */
5  
6  import type { HonoRequest } from '../request'
7  import { bufferToFormData } from './buffer'
8  
9  type BodyDataValueDot = { [x: string]: string | File | BodyDataValueDot }
10  type BodyDataValueDotAll = {
11    [x: string]: string | File | (string | File)[] | BodyDataValueDotAll
12  }
__old hunk__
 /**
  * @module
  * Body utility.
  */
 
 import type { HonoRequest } from '../request'
 import { bufferToFormData } from './buffer'
 
-const MAX_NESTING_DEPTH = 32
-const MAX_NESTED_OBJECTS = 10_000
-
 type BodyDataValueDot = { [x: string]: string | File | BodyDataValueDot }
 type BodyDataValueDotAll = {
   [x: string]: string | File | (string | File)[] | BodyDataValueDotAll
 }

@@ -160,10 +157,9 @@ 
__new hunk__
157  function convertFormDataToBodyData<T extends BodyData = BodyData>(
158    formData: FormData,
159    options: ParseBodyOptions
160  ): T {
161    const form: BodyData = Object.create(null)
162  
163    formData.forEach((value, key) => {
164      const shouldParseAllValues = options.all || key.endsWith('[]')
165  
__old hunk__
 function convertFormDataToBodyData<T extends BodyData = BodyData>(
   formData: FormData,
   options: ParseBodyOptions
 ): T {
   const form: BodyData = Object.create(null)
-  const nestingState = { count: 0 }
 
   formData.forEach((value, key) => {
     const shouldParseAllValues = options.all || key.endsWith('[]')
 

@@ -174,13 +170,13 @@ function convertFormDataToBodyData<T extends BodyData = BodyData>(
__new hunk__
170      }
171    })
172  
173    if (options.dot) {
174      Object.entries(form).forEach(([key, value]) => {
175        const shouldParseDotValues = key.includes('.')
176  
177        if (shouldParseDotValues) {
178 +        handleParsingNestedValues(form, key, value)
179          delete form[key]
180        }
181      })
182    }
__old hunk__
     }
   })
 
   if (options.dot) {
     Object.entries(form).forEach(([key, value]) => {
       const shouldParseDotValues = key.includes('.')
 
       if (shouldParseDotValues) {
-        handleParsingNestedValues(form, key, value, nestingState)
         delete form[key]
       }
     })
   }

@@ -220,24 +216,20 @@ const handleParsingAllValues = (
__new hunk__
216   *
217   * @param {BodyData} form - The form data object.
218   * @param {string} key - The dot notation key.
219   * @param {BodyDataValue} value - The value to assign.
220   */
221  const handleParsingNestedValues = (
222    form: BodyData,
223    key: string,
224 +  value: BodyDataValue<Partial<ParseBodyOptions>>
225  ): void => {
226    if (/(?:^|\.)__proto__\./.test(key)) {
227      return
228    }
229  
230    let nestedForm = form
231 +  const keys = key.split('.')
232  
233    keys.forEach((key, index) => {
234      if (index === keys.length - 1) {
235        nestedForm[key] = value
__old hunk__
  *
  * @param {BodyData} form - The form data object.
  * @param {string} key - The dot notation key.
  * @param {BodyDataValue} value - The value to assign.
  */
 const handleParsingNestedValues = (
   form: BodyData,
   key: string,
-  value: BodyDataValue<Partial<ParseBodyOptions>>,
-  state: { count: number }
 ): void => {
   if (/(?:^|\.)__proto__\./.test(key)) {
     return
   }
 
   let nestedForm = form
-  const keys = key.split('.', MAX_NESTING_DEPTH + 2)
-  if (keys.length > MAX_NESTING_DEPTH + 1) {
-    throwNestingLimitExceeded()
-  }
 
   keys.forEach((key, index) => {
     if (index === keys.length - 1) {
       nestedForm[key] = value

@@ -244,20 +236,13 @@ const handleParsingNestedValues = (
__new hunk__
236      } else {
237        if (
238          !nestedForm[key] ||
239          typeof nestedForm[key] !== 'object' ||
240          Array.isArray(nestedForm[key]) ||
241          nestedForm[key] instanceof File
242        ) {
243          nestedForm[key] = Object.create(null)
244        }
245        nestedForm = nestedForm[key] as unknown as BodyData
246      }
247    })
248  }
__old hunk__
     } else {
       if (
         !nestedForm[key] ||
         typeof nestedForm[key] !== 'object' ||
         Array.isArray(nestedForm[key]) ||
         nestedForm[key] instanceof File
       ) {
-        if (state.count++ >= MAX_NESTED_OBJECTS) {
-          throwNestingLimitExceeded()
-        }
         nestedForm[key] = Object.create(null)
       }
       nestedForm = nestedForm[key] as unknown as BodyData
     }
   })
 }
-
-const throwNestingLimitExceeded = (): never => {
-  throw new Error('Nesting limit exceeded')
-}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/utils/body.ts
lines: 231-247
header: Denial of Service
content:
This removes both the nesting depth limit and the cap on the number of nested objects used by dot-notation parsing. With `dot: true`, a client can send a field name with a huge number of dots, or many distinct dotted fields, and force the server to allocate an unbounded number of objects, exhausting CPU and memory. The very deep result can also overflow the stack in code that later walks it recursively, such as `JSON.stringify`. The `MAX_NESTING_DEPTH` and `MAX_NESTED_OBJECTS` checks should be restored.

--- R02 ---
file: src/helper/accepts/accepts.ts
lines: 55-60
header: Excluded Types
content:
`q=0` means the client refuses a value, but these entries are still matched. A header like `text/*;q=0` now selects a supported `text/...` type. With `text/html;q=0, text/*`, the wildcard can also return `text/html` even though it was explicitly refused.

--- R03 ---
file: src/utils/body.ts
lines: 231-243
header: Denial of Service
content:
The PR removes both the nesting depth limit and the nested object count limit for dot-notation parsing. With `dot: true`, a client can send very long keys such as `a.a.a.a...` (or many distinct dotted keys), allocating roughly one object per couple of input bytes. This can exhaust CPU and memory, and the very deep result can overflow the stack in code that traverses it recursively, such as `JSON.stringify`. Restore `MAX_NESTING_DEPTH`, `MAX_NESTED_OBJECTS` and their checks.

--- R04 ---
file: src/helper/accepts/accepts.ts
lines: 55-60
header: Rejected Types
content:
Wildcard matching ignores `q=0`, which marks a type as not acceptable. For `text/html;q=0, text/*` with `text/html` listed first in `supports`, the `text/*` entry returns the explicitly rejected `text/html`. A header containing `text/*;q=0` can likewise select a text type if no earlier entry matches.

=== END OF REMARKS ===
