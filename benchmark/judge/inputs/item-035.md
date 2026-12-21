# Judge input item-035

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-035.json. Use only this file and the rubric.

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


## File: 'packages/happy-dom/src/module/ECMAScriptModuleCompiler.ts'

@@ -48,20 +48,15 @@ 
__new hunk__
48  const SYNTAX_REGEXP = /(\/)|(\(|\))|({|})|(\[|\])|(\${)|(`)|(')|(")|(\n)/gm;
49  
50  /**
51   * Import regexp.
52   *
53   * Group 1: Import braces.
54   * Group 2: Import all as.
55   * Group 3: Import default.
56   */
57  const IMPORT_REGEXP = /{([^}]+)}|\*\s+as\s+([a-zA-Z0-9-_$]+)|([a-zA-Z0-9-_$]+)/gm;
58  
59  /**
60   * Valid preceding token before a statement.
61   */
62  const PRECEDING_STATEMENT_TOKEN_REGEXP = /['"`(){}\s;=><\[\]+-,:&]/;
__old hunk__
 const SYNTAX_REGEXP = /(\/)|(\(|\))|({|})|(\[|\])|(\${)|(`)|(')|(")|(\n)/gm;
 
 /**
  * Import regexp.
  *
  * Group 1: Import braces.
  * Group 2: Import all as.
  * Group 3: Import default.
  */
 const IMPORT_REGEXP = /{([^}]+)}|\*\s+as\s+([a-zA-Z0-9-_$]+)|([a-zA-Z0-9-_$]+)/gm;
 
-/**
- * Strip invalid variable name characters regexp.
- */
-const VALID_VARIABLE_NAME_REGEXP = /^[a-zA-Z_$][a-zA-Z0-9_$]*$/;
-
 /**
  * Valid preceding token before a statement.
  */
 const PRECEDING_STATEMENT_TOKEN_REGEXP = /['"`(){}\s;=><\[\]+-,:&]/;

@@ -377,13 +372,13 @@ export default class ECMAScriptModuleCompiler {
__new hunk__
372  				// Export object
373  
374  				const parts = this.removeMultilineComments(match[16]).split(/\s*,\s*/);
375  				const exportCode: string[] = [];
376  				for (const part of parts) {
377  					const nameParts = part.trim().split(/\s+as\s+/);
378  					const exportName = (nameParts[1] || nameParts[0]).replace(/["']/g, '');
379  					const importName = nameParts[0].replace(/["']/g, '');
380 +					if (exportName && importName) {
381  						exportCode.push(`$happy_dom.exports['${exportName}'] = ${importName}`);
382  					}
383  				}
384  				newCode += exportCode.join(';\n');
__old hunk__
 				// Export object
 
 				const parts = this.removeMultilineComments(match[16]).split(/\s*,\s*/);
 				const exportCode: string[] = [];
 				for (const part of parts) {
 					const nameParts = part.trim().split(/\s+as\s+/);
 					const exportName = (nameParts[1] || nameParts[0]).replace(/["']/g, '');
 					const importName = nameParts[0].replace(/["']/g, '');
-					if (exportName && importName && VALID_VARIABLE_NAME_REGEXP.test(importName)) {
 						exportCode.push(`$happy_dom.exports['${exportName}'] = ${importName}`);
 					}
 				}
 				newCode += exportCode.join(';\n');


## File: 'packages/happy-dom/src/nodes/html-element/HTMLElementUtility.ts'

@@ -55,13 +55,14 @@ export default class HTMLElementUtility {
__new hunk__
55  	 */
56  	public static focus(element: HTMLElement | SVGElement): void {
57  		const target = element[PropertySymbol.proxy] || element;
58  		const document = target[PropertySymbol.ownerDocument];
59  
60  		if (
61  			document[PropertySymbol.activeElement] === target ||
62  			!target[PropertySymbol.isConnected] ||
63 +			(<any>target).disabled ||
64 +			this.isInert(<HTMLElement | SVGElement>target)
65  		) {
66  			return;
67  		}
68  
__old hunk__
 	 */
 	public static focus(element: HTMLElement | SVGElement): void {
 		const target = element[PropertySymbol.proxy] || element;
 		const document = target[PropertySymbol.ownerDocument];
 
 		if (
 			document[PropertySymbol.activeElement] === target ||
 			!target[PropertySymbol.isConnected] ||
-			(<any>target).disabled
 		) {
 			return;
 		}
 

@@ -91,9 +92,28 @@ export default class HTMLElementUtility {
__new hunk__
92  		target.dispatchEvent(
93  			new FocusEvent('focusin', {
94  				relatedTarget,
95  				bubbles: true,
96  				composed: true
97  			})
98  		);
99  	}
100 +
101 +	/**
102 +	 * Returns whether an element or any of its ancestors has the inert attribute.
103 +	 *
104 +	 * @param element Element to check.
105 +	 * @returns True if the element is in an inert tree.
106 +	 */
107 +	private static isInert(element: HTMLElement | SVGElement): boolean {
108 +		let current: HTMLElement | SVGElement | null = <HTMLElement | SVGElement>(
109 +			(element[PropertySymbol.proxy] || element)
110 +		);
111 +		while (current && typeof current.getAttribute === 'function') {
112 +			if (current.getAttribute('inert') !== null) {
113 +				return true;
114 +			}
115 +			current = <HTMLElement | SVGElement | null>current[PropertySymbol.parentNode];
116 +		}
117 +		return false;
118 +	}
119  }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: packages/happy-dom/src/module/ECMAScriptModuleCompiler.ts
lines: 374
header: Possible Bug
content:
Without the identifier check, any non-empty part of an export list is emitted into the generated code. `removeMultilineComments` appears to leave `//` comments in place. In a multiline `export { ... }`, a comment after a comma becomes part of the next entry, producing a quoted key with a raw newline, which is a `SyntaxError` for the whole module. A comment after the last entry instead exports it under a name that includes the comment text. Strip line comments before splitting.

--- R02 ---
file: packages/happy-dom/src/module/ECMAScriptModuleCompiler.ts
lines: 374
header: Invalid Output
content:
With the identifier check removed, any non-empty part of an `export { ... }` list is emitted as code. If the list contains a `//` line comment (and `removeMultilineComments` strips only block comments, as its name suggests), the comment stays attached to the next name. For `a, // note` followed by `b` on the next line, the generated `exports['...']` key contains a raw newline, which is a syntax error for the whole module. Previously that entry was only skipped. Stripping line comments before splitting fixes this without restoring the ASCII-only check.

--- R03 ---
file: packages/happy-dom/src/nodes/html-element/HTMLElementUtility.ts
lines: 111-116
header: Shadow DOM
content:
`isInert` stops at a shadow root, because the root has no `getAttribute` and no parent node. An element inside the shadow tree of an `inert` host, or of a host with an `inert` ancestor, can therefore still be focused. The walk should continue from the shadow root to its `host`.

--- R04 ---
file: packages/happy-dom/src/nodes/html-element/HTMLElementUtility.ts
lines: 108-116
header: Shadow DOM
content:
The ancestor walk in `isInert` stops at a `ShadowRoot`, which has no `getAttribute` and does not reach its host through `parentNode`. An element inside a shadow tree can therefore still be focused when the shadow host, or one of the host's ancestors, has `inert`. Continue the walk through the shadow root's `host`.

=== END OF REMARKS ===
