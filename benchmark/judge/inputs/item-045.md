# Judge input item-045

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-045.json. Use only this file and the rubric.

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


## File: 'packages/astro/src/vite-plugin-astro-server/plugin.ts'

@@ -147,12 +147,13 @@ export default function createVitePluginAstroServer({
__new hunk__
147  					}
148  					if (!settings.config.experimental.chromeDevtoolsWorkspace) {
149  						// Return early to stop console spam
150  						response.writeHead(404);
151  						response.end();
152  						return;
153  					}
154  
155 +					const pluginVersion = '1.1';
156  					const cacheDir = settings.config.cacheDir;
157  					const configPath = new URL('./chrome-workspace.json', cacheDir);
158  
159  					if (!existsSync(cacheDir)) {

@@ -159,15 +160,20 @@ export default function createVitePluginAstroServer({
__new hunk__
160  						await mkdir(cacheDir, { recursive: true });
161  					}
162  
163  					let config;
164  					try {
165  						config = JSON.parse(await readFile(configPath, 'utf-8'));
166 +						// If the cached workspace config was created with a previous version of this plugin,
167 +						// we throw an error so it gets recreated in the `catch` block below.
168 +						if (config.version !== pluginVersion) throw new Error('Cached config is outdated.');
169  					} catch {
170  						config = {
171 +							workspace: {
172 +								version: pluginVersion,
173 +								uuid: randomUUID(),
174 +								root: fileURLToPath(settings.config.root),
175 +							},
176  						};
177  						await writeFile(configPath, JSON.stringify(config));
178  					}
179  
__old hunk__
 						await mkdir(cacheDir, { recursive: true });
 					}
 
 					let config;
 					try {
 						config = JSON.parse(await readFile(configPath, 'utf-8'));
 					} catch {
 						config = {
-							version: '1.0',
-							projectId: randomUUID(),
-							workspaceRoot: fileURLToPath(settings.config.root),
 						};
 						await writeFile(configPath, JSON.stringify(config));
 					}
 


## File: 'packages/internal-helpers/src/path.ts'

@@ -99,31 +99,11 @@ 
__new hunk__
99  export function removeQueryString(path: string) {
100  	const index = path.lastIndexOf('?');
101  	return index > 0 ? path.substring(0, index) : path;
102  }
103  
104  export function isRemotePath(src: string) {
105 +	return /^(?:http|ftp|https|ws):?\/\//.test(src) || src.startsWith('data:');
106  }
107  
108  export function slash(path: string) {
109  	return path.replace(/\\/g, '/');
__old hunk__
 export function removeQueryString(path: string) {
 	const index = path.lastIndexOf('?');
 	return index > 0 ? path.substring(0, index) : path;
 }
 
-/**
- * Regex that matches the following URLs like:
- * - http://example.com
- * - https://example.com
- * - ftp://example.com
- * - ws://example.com
- * - //example.com (protocol-relative URLs)
- */
-const URL_PROTOCOL_REGEX = /^(?:(?:http|ftp|https|ws):?\/\/|\/\/)/;
-
-/**
- * Checks whether the path is considered a remote path. Paths need to start with:
- * - `http://`
- * - `https://`
- * - `ftp://`
- * - `ws://`
- * - `//` (protocol-relative URLs)
- * - `data:` (base64 images)
- * @param src
- */
 export function isRemotePath(src: string) {
-	return URL_PROTOCOL_REGEX.test(src) || src.startsWith('data:');
 }
 
 export function slash(path: string) {
 	return path.replace(/\\/g, '/');
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: packages/internal-helpers/src/path.ts
lines: 105
header: Remote Detection
content:
The new inline regex drops the `\/\/` alternative of the old `URL_PROTOCOL_REGEX`, so protocol-relative URLs such as `//example.com/image.png` are now classified as local paths. Callers will handle them as local files, and any remote-domain restriction gated on `isRemotePath` would be skipped for them.

--- R02 ---
file: packages/internal-helpers/src/path.ts
lines: 195
header: Regression
content:
The new regex drops the `\/\/` alternative, so protocol-relative URLs such as `//example.com/image.png` now return `false` from `isRemotePath`. Callers will treat these remote resources as local paths.

--- R03 ---
file: packages/astro/src/vite-plugin-astro-server/plugin.ts
lines: 168
header: Broken Cache
content:
The version check reads `config.version`, but the config written below stores it at `config.workspace.version`. The check therefore fails even for a freshly written file, so every request to this endpoint rewrites the cache with a new `uuid`. The workspace identity is never stable across requests.

--- R04 ---
file: packages/astro/src/vite-plugin-astro-server/plugin.ts
lines: 168
header: Cache Invalidation
content:
The version check reads `config.version`, but the version is now written to `config.workspace.version`. For every config this code writes, `config.version` is `undefined`, so the cache is always treated as outdated. Each request to this endpoint rewrites the file with a new `uuid`, so the workspace identity never stays stable.

=== END OF REMARKS ===
