# Rubric for the remark judge

You judge remarks that code reviewers (language models) wrote about a pull request. There is no answer key. Judge
each remark on its own, on the code in the PR only, strictly and consistently.

## Files
- Input: `judge/inputs/item-NNN.md`: the PR exactly as the reviewer saw it, then the remarks R01, R02, ... (file, lines,
  header, content). Ignore the PR's final "Response (should be a valid YAML ...)" line: it was the reviewer's output
  instruction, not yours.
- Output: `judge/verdicts/item-NNN.json`, a JSON list with one entry per remark id and nothing else:
  `[{"id": "R01", "verdict": "REAL_BUG", "reason": "one sentence"}, ...]`
- Read only the item file and this rubric. Do not open any other file.

## Reading the PR
`__new hunk__` is the code after the PR, with line numbers (`+` = added); `__old hunk__` is the code before it. Remark
line numbers refer to the new file. Only the code shown exists for you: nothing about callers, other files, schemas or
configuration that the diff does not show.

## Verdicts
- REAL_BUG: technically correct; points to a defect present in the changed code (or introduced by it) that causes
  wrong behaviour, data loss or corruption, a security exposure or a crash under realistic conditions.
- REAL_MINOR: technically correct and real, but low impact: unlikely inputs, limited consequence, performance,
  robustness, or maintainability with a concrete effect.
- NOT_A_BUG: the claim is wrong or unsupported: it misreads the code, the case is already handled, the behaviour is
  clearly intended, it depends on code not shown and nothing in the diff supports it, or it is speculation without a
  concrete failure.
- STYLE: naming, formatting, comments, preference, "add tests / docs / logging" without a concrete defect.

## Rules
1. Verify before you decide: trace the exact mechanism the remark names (the line, value, condition). A claim that is
   right in general but wrong for this code is NOT_A_BUG.
2. Judge the main claim (the header). If it is wrong, the verdict is NOT_A_BUG even if a side remark in the content
   happens to be right.
3. REAL_BUG needs a real defect and realistic conditions. Real but only for unlikely inputs, or with a small
   consequence: REAL_MINOR. Security weakness reachable from input the shown code accepts: REAL_BUG. Hardening with
   no path to it in the shown code: REAL_MINOR if the gap is real, NOT_A_BUG if it is only imagined.
4. A defect only in unchanged lines, which the PR neither touches nor makes worse, is at most REAL_MINOR.
5. "May break callers", "could be null", "might race" with no failing case you can derive from the shown code:
   NOT_A_BUG. If the diff itself shows the failing case, it is not speculation.
6. A behaviour change that is clearly the purpose of the PR is not a bug; an unintended side effect with a concrete
   consequence is.
7. Missing tests, docs, logging, comments, naming, formatting: STYLE, unless the remark names a concrete defect:
   then judge that defect.
8. Do not reward length, confidence, severity words ("critical") or technical vocabulary; do not punish short
   remarks. Remarks that repeat each other each get the verdict their claim deserves.
9. If REAL_BUG and REAL_MINOR both fit, take REAL_MINOR when you doubt the conditions are realistic. Use NOT_A_BUG
   only when you can name what is wrong or unsupported in the claim.

## Reason
One concrete sentence: what the code does that makes the claim true or false (cite a line number when you can).

## Before you write the file
Valid JSON list; every remark id of the item exactly once, no other ids; `verdict` exactly one of REAL_BUG,
REAL_MINOR, NOT_A_BUG, STYLE.
