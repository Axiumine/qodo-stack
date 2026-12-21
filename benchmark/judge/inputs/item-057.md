# Judge input item-057

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-057.json. Use only this file and the rubric.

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


## File: 'action.yml'

@@ -29,12 +29,15 @@ runs:
__new hunk__
29      - name: Get HEAD branch name
30        id: head
31        if: ${{ fromJSON(inputs.create-pull-request) == true }}
32        run: git remote show origin | grep 'HEAD branch' | cut -d ":" -f2 | sed 's/ /name=/' >> $GITHUB_OUTPUT
33        shell: bash
34  
35      - name: Create pull request
36        if: ${{ fromJSON(inputs.create-pull-request) == true }}
37 +      run: gh pr create -B $HEAD_BRANCH -H $REF_NAME --title 'Merge $REF_NAME into $HEAD_BRANCH' --body '$PR_BODY'
38        env:
39 +          HEAD_BRANCH: ${{ steps.head.outputs.name }}
40 +          REF_NAME: ${{ github.head_ref || github.ref_name }}
41 +          PR_BODY: ${{ inputs.pull-request-body }}
42            GITHUB_TOKEN: ${{ inputs.github-token }}
43        shell: bash
__old hunk__
     - name: Get HEAD branch name
       id: head
       if: ${{ fromJSON(inputs.create-pull-request) == true }}
       run: git remote show origin | grep 'HEAD branch' | cut -d ":" -f2 | sed 's/ /name=/' >> $GITHUB_OUTPUT
       shell: bash
 
     - name: Create pull request
       if: ${{ fromJSON(inputs.create-pull-request) == true }}
-      run: gh pr create -B ${{ steps.head.outputs.name }} -H ${{ github.head_ref || github.ref_name }} --title 'Merge ${{ github.head_ref || github.ref_name }} into ${{ steps.head.outputs.name }}' --body '${{ inputs.pull-request-body }}'
       env:
           GITHUB_TOKEN: ${{ inputs.github-token }}
       shell: bash
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: action.yml
lines: 137
header: Literal Variables
content:
`--title` and `--body` are single-quoted, so bash does not expand the new environment variables. Every created PR gets the literal title `Merge $REF_NAME into $HEAD_BRANCH` and the literal body `$PR_BODY`, and the `pull-request-body` input is lost. Use double quotes; expanded variable values are not re-evaluated as shell code.

--- R02 ---
file: action.yml
lines: 37
header: Broken Expansion
content:
`--title` and `--body` are single-quoted, so bash does not expand the new environment variables. Whenever this step runs, the PR is created with the literal title `Merge $REF_NAME into $HEAD_BRANCH` and the literal body `$PR_BODY`, and the user's `pull-request-body` input is lost. Use double quotes; the expanded values are not re-evaluated as shell code, so the injection protection from using `env` is kept.

=== END OF REMARKS ===
