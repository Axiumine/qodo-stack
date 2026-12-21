# Judge input item-046

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-046.json. Use only this file and the rubric.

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


## File: 'packages/kit/src/core/sync/write_types/index.js'

@@ -385,22 +385,29 @@ function process_node(node, outdir, is_page, proxies, all_pages_have_load = true
__new hunk__
385  		exports.push(
386  			`export type ${prefix}ServerLoad<OutputData extends ${output_data_shape} = ${output_data_shape}> = Kit.ServerLoad<${params}, ${parent_type}, OutputData, ${route_id}>;`
387  		);
388  
389  		exports.push(`export type ${prefix}ServerLoadEvent = Parameters<${prefix}ServerLoad>[0];`);
390  
391  		if (is_page) {
392  			let type = 'unknown';
393 +			if (proxy && proxy.exports.includes('actions')) {
394 +				// If the file wasn't tweaked, we can use the return type of the original file.
395 +				// The advantage is that type updates are reflected without saving.
396 +				const from = proxy.modified
397 +					? `./proxy${replace_ext_with_js(basename)}`
398 +					: path_to_original(outdir, node.server);
399 +
400 +				exports.push(
401 +					`type ExcludeActionFailure<T> = T extends Kit.ActionFailure<any> ? never : T extends void ? never : T;`,
402 +					`type ActionsSuccess<T extends Record<string, (...args: any) => any>> = { [Key in keyof T]: ExcludeActionFailure<Awaited<ReturnType<T[Key]>>>; }[keyof T];`,
403 +					`type ExtractActionFailure<T> = T extends Kit.ActionFailure<infer X>	? X extends void ? never : X : never;`,
404 +					`type ActionsFailure<T extends Record<string, (...args: any) => any>> = { [Key in keyof T]: Exclude<ExtractActionFailure<Awaited<ReturnType<T[Key]>>>, void>; }[keyof T];`,
405 +					`type ActionsExport = typeof import('${from}').actions`,
406 +					`export type SubmitFunction = Kit.SubmitFunction<Expand<ActionsSuccess<ActionsExport>>, Expand<ActionsFailure<ActionsExport>>>`
407 +				);
408 +
409 +				type = `Expand<Kit.AwaitedActions<ActionsExport>> | null`;
410  			}
411  			exports.push(`export type ActionData = ${type};`);
412  		}
413  	} else {
__old hunk__
 		exports.push(
 			`export type ${prefix}ServerLoad<OutputData extends ${output_data_shape} = ${output_data_shape}> = Kit.ServerLoad<${params}, ${parent_type}, OutputData, ${route_id}>;`
 		);
 
 		exports.push(`export type ${prefix}ServerLoadEvent = Parameters<${prefix}ServerLoad>[0];`);
 
 		if (is_page) {
 			let type = 'unknown';
-			if (proxy) {
-				if (proxy.exports.includes('actions')) {
-					// If the file wasn't tweaked, we can use the return type of the original file.
-					// The advantage is that type updates are reflected without saving.
-					const from = proxy.modified
-						? `./proxy${replace_ext_with_js(basename)}`
-						: path_to_original(outdir, node.server);
-
-					type = `Expand<Kit.AwaitedActions<typeof import('${from}').actions>> | null`;
-				}
 			}
 			exports.push(`export type ActionData = ${type};`);
 		}
 	} else {


## File: 'packages/kit/src/utils/http.js'

@@ -54,15 +54,15 @@ export function negotiate(accept, types) {
__new hunk__
54  	return accepted;
55  }
56  
57  /**
58   * Returns `true` if the request contains a `content-type` header with the given type
59   * @param {Request} request
60   * @param  {...string} types
61   */
62 +export function is_content_type(request, ...types) {
63  	const type = request.headers.get('content-type')?.split(';', 1)[0].trim() ?? '';
64 +	return types.includes(type);
65  }
66  
67  /**
68   * @param {Request} request
__old hunk__
 	return accepted;
 }
 
 /**
  * Returns `true` if the request contains a `content-type` header with the given type
  * @param {Request} request
  * @param  {...string} types
  */
-function is_content_type(request, ...types) {
 	const type = request.headers.get('content-type')?.split(';', 1)[0].trim() ?? '';
-	return types.includes(type.toLowerCase());
 }
 
 /**
  * @param {Request} request


## File: 'packages/kit/types/index.d.ts'

@@ -1162,16 +1162,16 @@ export type Actions<
__new hunk__
1162   *   return ({ result }) => {
1163   * 		// result is of type ActionResult
1164   *   };
1165   * }}
1166   * ```
1167   */
1168  export type ActionResult<
1169  	Success extends Record<string, unknown> | undefined = Record<string, any>,
1170 +	Failure extends Record<string, unknown> | undefined = Record<string, any>
1171  > =
1172  	| { type: 'success'; status: number; data?: Success }
1173 +	| { type: 'failure'; status: number; data?: Failure }
1174  	| { type: 'redirect'; status: number; location: string }
1175  	| { type: 'error'; status?: number; error: any };
1176  
1177  /**
__old hunk__
  *   return ({ result }) => {
  * 		// result is of type ActionResult
  *   };
  * }}
  * ```
  */
 export type ActionResult<
 	Success extends Record<string, unknown> | undefined = Record<string, any>,
-	Invalid extends Record<string, unknown> | undefined = Record<string, any>
 > =
 	| { type: 'success'; status: number; data?: Success }
-	| { type: 'failure'; status: number; data?: Invalid }
 	| { type: 'redirect'; status: number; location: string }
 	| { type: 'error'; status?: number; error: any };
 
 /**

@@ -1235,12 +1235,12 @@ 
__new hunk__
1235  export function text(body: string, init?: ResponseInit): Response;
1236  
1237  /**
1238   * Create an `ActionFailure` object.
1239   * @param status The [HTTP status code](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status#client_error_responses). Must be in the range 400-599.
1240   * @param data Data associated with the failure (e.g. validation errors)
1241   */
1242 +export function fail<T extends Record<string, unknown> | undefined = undefined>(
1243  	status: number,
1244  	data?: T
1245  ): ActionFailure<T>;
1246  
__old hunk__
 export function text(body: string, init?: ResponseInit): Response;
 
 /**
  * Create an `ActionFailure` object.
  * @param status The [HTTP status code](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status#client_error_responses). Must be in the range 400-599.
  * @param data Data associated with the failure (e.g. validation errors)
  */
-export function fail<T extends Record<string, unknown> | undefined>(
 	status: number,
 	data?: T
 ): ActionFailure<T>;
 

@@ -1250,15 +1250,15 @@ 
__new hunk__
1250  export interface ActionFailure<T extends Record<string, unknown> | undefined = undefined>
1251  	extends UniqueInterface {
1252  	/** The [HTTP status code](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status#client_error_responses), in the range 400-599. */
1253  	status: number;
1254  	/** Data associated with the failure (e.g. validation errors) */
1255  	data: T;
1256  }
1257  
1258  export interface SubmitFunction<
1259  	Success extends Record<string, unknown> | undefined = Record<string, any>,
1260 +	Failure extends Record<string, unknown> | undefined = Record<string, any>
1261  > {
1262  	(input: {
1263  		action: URL;
1264  		data: FormData;
__old hunk__
 export interface ActionFailure<T extends Record<string, unknown> | undefined = undefined>
 	extends UniqueInterface {
 	/** The [HTTP status code](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status#client_error_responses), in the range 400-599. */
 	status: number;
 	/** Data associated with the failure (e.g. validation errors) */
 	data: T;
 }
 
 export interface SubmitFunction<
 	Success extends Record<string, unknown> | undefined = Record<string, any>,
-	Invalid extends Record<string, unknown> | undefined = Record<string, any>
 > {
 	(input: {
 		action: URL;
 		data: FormData;

@@ -1266,13 +1266,13 @@ export interface SubmitFunction<
__new hunk__
1266  		controller: AbortController;
1267  		submitter: HTMLElement | null;
1268  		cancel(): void;
1269  	}): MaybePromise<
1270  		| void
1271  		| ((opts: {
1272  				form: HTMLFormElement;
1273  				action: URL;
1274 +				result: ActionResult<Success, Failure>;
1275  				/**
1276  				 * Call this to get the default behavior of a form submission response.
1277  				 * @param options Set `reset: false` if you don't want the `<form>` values to be reset after a successful submission.
1278  				 */
__old hunk__
 		controller: AbortController;
 		submitter: HTMLElement | null;
 		cancel(): void;
 	}): MaybePromise<
 		| void
 		| ((opts: {
 				form: HTMLFormElement;
 				action: URL;
-				result: ActionResult<Success, Invalid>;
 				/**
 				 * Call this to get the default behavior of a form submission response.
 				 * @param options Set `reset: false` if you don't want the `<form>` values to be reset after a successful submission.
 				 */
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: packages/kit/src/utils/http.js
lines: 64
header: CSRF Bypass
content:
The PR drops `.toLowerCase()`, so `is_content_type` now compares media types case-sensitively, although they are case-insensitive. A request sent with e.g. `Content-Type: Application/X-WWW-Form-Urlencoded` or `Multipart/Form-Data` no longer matches the lowercase types. Legitimate clients can be misclassified, and any form-submission or CSRF origin check relying on this helper can be skipped by a cross-origin request.

--- R02 ---
file: packages/kit/src/utils/http.js
lines: 64
header: Case Sensitivity
content:
`is_content_type` no longer lowercases the request's media type before comparing it with `types`. Media types are case-insensitive, so a valid header such as `Content-Type: Application/JSON` or `multipart/Form-Data` now fails to match, where it matched before. Callers will then treat the request as having the wrong content type.

=== END OF REMARKS ===
