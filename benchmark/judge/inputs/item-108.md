# Judge input item-108

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-108.json. Use only this file and the rubric.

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


## File: 'src/pricing/total.ts'

@@ -1,9 +1,10 @@ 
__new hunk__
1  import { Line } from '../types'
2  
3 +export function netTotal(lines: Line[]): number {
4 +  return lines.reduce((sum, line) => sum + line.unitCents * line.qty, 0)
5 +}
6 +
7 +export function total(lines: Line[], vatRate: number): number {
8 +  const net = netTotal(lines)
9    return net + Math.round(net * vatRate)
10  }
__old hunk__
 import { Line } from '../types'
 
-export function total(lines: Line[], vatRate: number) {
-  let net = 0
-  for (const line of lines) {
-    net += line.unitCents * line.qty
-  }
   return net + Math.round(net * vatRate)
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (1) ===

--- R01 ---
file: src/pricing/total.ts
lines: 7-9
header: Syntax Error
content:
The `total` function is missing its closing brace `}`. The function starts at line 7 but never closes, causing a syntax error that will prevent the code from compiling or running.

=== END OF REMARKS ===
