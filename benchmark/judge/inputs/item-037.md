# Judge input item-037

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-037.json. Use only this file and the rubric.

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


## File: 'src/module.ts'

@@ -112,25 +112,34 @@ export default defineNuxtModule<ModuleOptions>({
__new hunk__
112        nuxt.options.nitro.alias[alias] = nuxt.options.alias[alias]
113        nuxt.options.nitro.externals.inline.push(nuxt.options.alias[alias])
114        nuxt.options.nitro.externals.inline.push(alias)
115        return results as any
116      }
117  
118      // mdc.config.ts support
119      const mdcConfigs: string[] = []
120 +    const fileConfigs: string[] = []
121      for (const layer of nuxt.options._layers) {
122        let path = resolve(layer.config.srcDir, 'mdc.config.ts')
123        if (fs.existsSync(path)) {
124 +        fileConfigs.push(path)
125        }
126        else {
127          path = resolve(layer.config.srcDir, 'mdc.config.js')
128          if (fs.existsSync(path)) {
129 +          fileConfigs.push(path)
130          }
131        }
132      }
133  
134 +    // Register file-based configs as a hook listener so they are included
135 +    // whenever mdc:configSources is fired, not just from modules:done.
136 +    nuxt.hook('mdc:configSources', (configs) => {
137 +      for (const path of fileConfigs) {
138 +        if (!configs.includes(path)) configs.push(path)
139 +      }
140 +    })
141 +
142      nuxt.hook('modules:done', () => nuxt.callHook('mdc:configSources', mdcConfigs))
143  
144      registerTemplate({
145        filename: 'mdc-configs.mjs',
__old hunk__
       nuxt.options.nitro.alias[alias] = nuxt.options.alias[alias]
       nuxt.options.nitro.externals.inline.push(nuxt.options.alias[alias])
       nuxt.options.nitro.externals.inline.push(alias)
       return results as any
     }
 
     // mdc.config.ts support
     const mdcConfigs: string[] = []
     for (const layer of nuxt.options._layers) {
       let path = resolve(layer.config.srcDir, 'mdc.config.ts')
       if (fs.existsSync(path)) {
-        mdcConfigs.push(path)
       }
       else {
         path = resolve(layer.config.srcDir, 'mdc.config.js')
         if (fs.existsSync(path)) {
-          mdcConfigs.push(path)
         }
       }
     }
 
     nuxt.hook('modules:done', () => nuxt.callHook('mdc:configSources', mdcConfigs))
 
     registerTemplate({
       filename: 'mdc-configs.mjs',


## File: 'src/runtime/highlighter/shiki.ts'

@@ -24,15 +24,14 @@ 
__new hunk__
24  export function createShikiHighlighter({
25    langs = [],
26    themes = [],
27    bundledLangs = {},
28    bundledThemes = {},
29    getMdcConfigs,
30    options: shikiOptions,
31    engine,
32  }: CreateShikiHighlighterOptions = {}): Highlighter {
33    let shiki: ReturnType<typeof _getShiki> | undefined
34  
35    async function _getShiki() {
36      const { createHighlighterCore, addClassToHast, isSpecialLang, isSpecialTheme } = await import('@shikijs/core')
37      const { transformerNotationDiff, transformerNotationErrorLevel, transformerNotationFocus, transformerNotationHighlight } = await import('@shikijs/transformers')
__old hunk__
 export function createShikiHighlighter({
   langs = [],
   themes = [],
   bundledLangs = {},
   bundledThemes = {},
   getMdcConfigs,
   options: shikiOptions,
   engine,
 }: CreateShikiHighlighterOptions = {}): Highlighter {
   let shiki: ReturnType<typeof _getShiki> | undefined
-  let configs: Promise<MdcConfig[]> | undefined
 
   async function _getShiki() {
     const { createHighlighterCore, addClassToHast, isSpecialLang, isSpecialTheme } = await import('@shikijs/core')
     const { transformerNotationDiff, transformerNotationErrorLevel, transformerNotationFocus, transformerNotationHighlight } = await import('@shikijs/transformers')

@@ -64,16 +63,13 @@ export function createShikiHighlighter({
__new hunk__
63    async function getShiki() {
64      if (!shiki) {
65        shiki = _getShiki()
66      }
67      return shiki
68    }
69  
70    async function getConfigs() {
71 +    return getMdcConfigs?.() || []
72    }
73  
74    const highlighter: Highlighter = async (code, lang, theme, options = {}) => {
75      const {
__old hunk__
   async function getShiki() {
     if (!shiki) {
       shiki = _getShiki()
     }
     return shiki
   }
 
   async function getConfigs() {
-    if (!configs) {
-      configs = Promise.resolve(getMdcConfigs?.() || [])
-    }
-    return configs
   }
 
   const highlighter: Highlighter = async (code, lang, theme, options = {}) => {
     const {


## File: 'src/runtime/parser/utils/props.ts'

@@ -21,17 +21,17 @@ 
__new hunk__
21  function isAnchorLinkAllowed(value: string) {
22    const decodedUrl = decodeURIComponent(value)
23    const urlSanitized = decodedUrl.replace(/&#x([0-9a-f]+);?/gi, '')
24      .replace(/&#(\d+);?/g, '')
25      .replace(/&[a-z]+;?/gi, '')
26  
27    try {
28      const url = new URL(urlSanitized, 'http://example.com')
29      if (url.origin === 'http://example.com') {
30        return true
31      }
32  
33 +    if (unsafeLinkPrefix.some(prefix => url.href.toLowerCase().startsWith(prefix))) {
34        return false
35      }
36    }
37    catch {
__old hunk__
 function isAnchorLinkAllowed(value: string) {
   const decodedUrl = decodeURIComponent(value)
   const urlSanitized = decodedUrl.replace(/&#x([0-9a-f]+);?/gi, '')
     .replace(/&#(\d+);?/g, '')
     .replace(/&[a-z]+;?/gi, '')
 
   try {
     const url = new URL(urlSanitized, 'http://example.com')
     if (url.origin === 'http://example.com') {
       return true
     }
 
-    if (unsafeLinkPrefix.some(prefix => url.protocol.toLowerCase().startsWith(prefix))) {
       return false
     }
   }
   catch {

@@ -44,11 +44,11 @@ 
__new hunk__
44  export const validateProp = (attribute: string, value: string) => {
45    attribute = attribute.toLowerCase()
46    if (attribute.startsWith('on') || unsafeAttributes.includes(attribute)) {
47      return false
48    }
49  
50 +  if (attribute === 'href' || attribute === 'src' || attribute === 'xlinkhref') {
51      return isAnchorLinkAllowed(value)
52    }
53  
54    return true
__old hunk__
 export const validateProp = (attribute: string, value: string) => {
   attribute = attribute.toLowerCase()
   if (attribute.startsWith('on') || unsafeAttributes.includes(attribute)) {
     return false
   }
 
-  if (attribute === 'href' || attribute === 'src') {
     return isAnchorLinkAllowed(value)
   }
 
   return true
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/module.ts
lines: 136-140
header: Config Order
content:
File-based configs used to be in the array before any `mdc:configSources` listener ran. Now they are appended by a listener, so listeners registered earlier (for example by modules set up before this one) add their sources ahead of the project's `mdc.config` files and cannot see those files. Config precedence therefore changes and depends on module order. Prepending keeps the file configs first in the final array.

--- R02 ---
file: src/runtime/parser/utils/props.ts
lines: 50
header: Incomplete Sanitization
content:
The new check matches only `xlinkhref`, the lowercased property-style name. If an attribute reaches `validateProp` in its markup form `xlink:href` (not normalized to `xLinkHref`), it skips `isAnchorLinkAllowed`, and a `javascript:` value is accepted unless `unsafeAttributes` already covers it.

--- R03 ---
file: src/runtime/highlighter/shiki.ts
lines: 70-72
header: Performance Regression
content:
Removing the memoized `configs` promise means every `getConfigs()` call now re-runs `getMdcConfigs`. Any config loading or construction it does is repeated on each use instead of once per highlighter, which adds up if it is called for every highlighted code block. If this was meant to pick up config changes during development, consider limiting the cache bypass to that case.

--- R04 ---
file: src/runtime/parser/utils/props.ts
lines: 50
header: Incomplete Sanitization
content:
The new check matches `xlinkhref` but not the literal `xlink:href` spelling, which lowercasing leaves unchanged. If a prop reaches `validateProp` under that name (for example, written directly as an attribute in MDC syntax rather than normalized to `xLinkHref`), a `javascript:` URL is accepted without validation.

=== END OF REMARKS ===
