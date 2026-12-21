# Judge input item-065

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-065.json. Use only this file and the rubric.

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


## File: '.github/workflows/test.yml'

@@ -96,8 +96,38 @@ jobs:
__new hunk__
96            echo "Default Branch: ${{ steps.branch-names-strip_branch_prefix.outputs.default_branch }}"
97            echo "Current Branch: ${{ steps.branch-names-strip_branch_prefix.outputs.current_branch }}"
98            echo "Base Ref: ${{ steps.branch-names-strip_branch_prefix.outputs.base_ref_branch }}"
99            echo "Head Ref: ${{ steps.branch-names-strip_branch_prefix.outputs.head_ref_branch }}"
100            echo "Ref: ${{ steps.branch-names-strip_branch_prefix.outputs.ref_branch }}"
101            echo "Is Default: ${{ steps.branch-names-strip_branch_prefix.outputs.is_default }}"
102            echo "Is Tag: ${{ steps.branch-names-strip_branch_prefix.outputs.is_tag }}"
103            echo "Current tag: ${{ steps.branch-names-strip_branch_prefix.outputs.tag }}"
104 +
105 +      - name: Run test replace_slashes_with_hyphens
106 +        id: branch-names-replace-slashes
107 +        uses: ./
108 +        with:
109 +          replace_slashes_with_hyphens: 'true'
110 +      - name: Show output with replaced slashes
111 +        run: |
112 +          echo "Default Branch: ${{ steps.branch-names-replace-slashes.outputs.default_branch }}"
113 +          echo "Current Branch: ${{ steps.branch-names-replace-slashes.outputs.current_branch }}"
114 +          echo "Base Ref: ${{ steps.branch-names-replace-slashes.outputs.base_ref_branch }}"
115 +          echo "Head Ref: ${{ steps.branch-names-replace-slashes.outputs.head_ref_branch }}"
116 +          echo "Ref: ${{ steps.branch-names-replace-slashes.outputs.ref_branch }}"
117 +          echo "Is Default: ${{ steps.branch-names-replace-slashes.outputs.is_default }}"
118 +          echo "Is Tag: ${{ steps.branch-names-replace-slashes.outputs.is_tag }}"
119 +          echo "Current tag: ${{ steps.branch-names-replace-slashes.outputs.tag }}"
120 +      - name: Test slash replacement in branch names
121 +        if: contains(github.event_name, 'pull_request')
122 +        shell: bash
123 +        run: |
124 +          head_ref="${{ steps.branch-names-replace-slashes.outputs.head_ref_branch }}"
125 +          if [[ "$head_ref" == *"/"* ]]; then
126 +            echo "Slash found in head_ref_branch after replacement: $head_ref"
127 +            exit 1
128 +          fi
129 +          current_branch="${{ steps.branch-names-replace-slashes.outputs.current_branch }}"
130 +          if [[ "$current_branch" == *"/"* ]]; then
131 +            echo "Slash found in current_branch after replacement: $current_branch"
132 +            exit 1
133 +          fi


## File: 'action.yml'

@@ -59,13 +59,13 @@ runs:
__new hunk__
59            BASE_REF=$(printf "%q" "$GITHUB_BASE_REF")
60            HEAD_REF=$(printf "%q" "$GITHUB_HEAD_REF")
61            REF=$(printf "%q" "$GITHUB_REF")
62  
63            BASE_REF=${BASE_REF/refs\/heads\//}
64            HEAD_REF=${HEAD_REF/refs\/heads\//}
65            REF_BRANCH=${REF/refs\/pull\//}
66            REF_BRANCH=${REF_BRANCH/refs\/heads\//}
67 +          
68            # Strip branch prefix if provided
69            REF_BRANCH=${REF_BRANCH/$INPUTS_STRIP_BRANCH_PREFIX/}
70            HEAD_REF=${HEAD_REF/$INPUTS_STRIP_BRANCH_PREFIX/}
71  
__old hunk__
           BASE_REF=$(printf "%q" "$GITHUB_BASE_REF")
           HEAD_REF=$(printf "%q" "$GITHUB_HEAD_REF")
           REF=$(printf "%q" "$GITHUB_REF")
 
           BASE_REF=${BASE_REF/refs\/heads\//}
           HEAD_REF=${HEAD_REF/refs\/heads\//}
           REF_BRANCH=${REF/refs\/pull\//}
           REF_BRANCH=${REF_BRANCH/refs\/heads\//}
-
           # Strip branch prefix if provided
           REF_BRANCH=${REF_BRANCH/$INPUTS_STRIP_BRANCH_PREFIX/}
           HEAD_REF=${HEAD_REF/$INPUTS_STRIP_BRANCH_PREFIX/}
 

@@ -72,23 +72,24 @@ runs:
__new hunk__
72            # Replace slashes with hyphens if enabled
73            if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
74              BASE_REF=${BASE_REF//\//-}
75              HEAD_REF=${HEAD_REF//\//-}
76              REF_BRANCH=${REF_BRANCH//\//-}
77            fi
78  
79 +          echo "base_ref_branch=$(eval printf "%s" "$BASE_REF")" >> "$GITHUB_OUTPUT"
80 +          echo "head_ref_branch=$(eval printf "%s" "$HEAD_REF")" >> "$GITHUB_OUTPUT"
81 +          echo "ref_branch=$(eval printf "%s" "$REF_BRANCH")" >> "$GITHUB_OUTPUT"
82          else
83            BASE_REF=$(printf "%q" "$GITHUB_EVENT_BASE_REF")
84            BASE_REF=${BASE_REF/refs\/heads\/$INPUTS_STRIP_TAG_PREFIX/}
85 +          
86            # Replace slashes with hyphens if enabled
87            if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
88              BASE_REF=${BASE_REF//\//-}
89            fi
90 +          
91 +          echo "base_ref_branch=$(eval printf "%s" "$BASE_REF")" >> "$GITHUB_OUTPUT"
92          fi
93        shell: bash
94      - id: current_branch
95        env:
__old hunk__
           # Replace slashes with hyphens if enabled
           if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
             BASE_REF=${BASE_REF//\//-}
             HEAD_REF=${HEAD_REF//\//-}
             REF_BRANCH=${REF_BRANCH//\//-}
           fi
 
-          printf "base_ref_branch=%s\n" "$BASE_REF" >> "$GITHUB_OUTPUT"
-          printf "head_ref_branch=%s\n" "$HEAD_REF" >> "$GITHUB_OUTPUT"
-          printf "ref_branch=%s\n" "$REF_BRANCH" >> "$GITHUB_OUTPUT"
         else
           BASE_REF=$(printf "%q" "$GITHUB_EVENT_BASE_REF")
           BASE_REF=${BASE_REF/refs\/heads\/$INPUTS_STRIP_TAG_PREFIX/}
-
           # Replace slashes with hyphens if enabled
           if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
             BASE_REF=${BASE_REF//\//-}
           fi
-          printf "base_ref_branch=%s\n" "$BASE_REF" >> "$GITHUB_OUTPUT"
         fi
       shell: bash
     - id: current_branch
       env:

@@ -135,13 +136,13 @@ runs:
__new hunk__
136            REF=$(printf "%q" "$GITHUB_REF")
137            TAG="${REF/refs\/tags\/$INPUTS_STRIP_TAG_PREFIX/}"
138  
139            # Replace slashes with hyphens if enabled
140            if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
141              TAG=${TAG//\//-}
142            fi
143  
144 +          echo "tag=$(eval printf "%s" "$TAG")" >> "$GITHUB_OUTPUT"
145            echo "is_tag=true" >> "$GITHUB_OUTPUT"
146          else
147            echo "is_tag=false" >> "$GITHUB_OUTPUT"
148          fi
__old hunk__
           REF=$(printf "%q" "$GITHUB_REF")
           TAG="${REF/refs\/tags\/$INPUTS_STRIP_TAG_PREFIX/}"
 
           # Replace slashes with hyphens if enabled
           if [[ "$INPUTS_REPLACE_SLASHES" == "true" ]]; then
             TAG=${TAG//\//-}
           fi
 
-          printf "tag=%s\n" "$TAG" >> "$GITHUB_OUTPUT"
           echo "is_tag=true" >> "$GITHUB_OUTPUT"
         else
           echo "is_tag=false" >> "$GITHUB_OUTPUT"
         fi
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: .github/workflows/test.yml
lines: 121-129
header: Script Injection
content:
The new test steps expand `${{ ... }}` branch outputs directly into bash source. On a pull request whose branch name contains `$(...)` or backticks, the runner executes it now that the action emits unescaped values. Pass the values through `env:`, and do the same for the new "Show output with replaced slashes" step and the existing output-printing step above it.

--- R02 ---
file: action.yml
lines: 79-81
header: Command Injection
content:
`eval printf "%s"` undoes the `%q` escaping, so the outputs now carry raw ref names. Git allows names such as `x$(id)`. A fork PR with such a branch can run commands in any consumer workflow that interpolates these outputs into a `run:` script, which is especially serious under `pull_request_target`. Keep writing the escaped values here, and also in the `else`-branch `base_ref_branch` write and the `tag` write. This restores the previous behavior, where special characters stay backslash-escaped.

--- R03 ---
file: action.yml
lines: 80-81
header: Empty Output
content:
`%q` escapes `#` only at the start of a string, but prefix stripping can move it there afterwards. `eval` then treats the value as a comment and writes an empty output. For example, branch `#123-fix` gives an empty `ref_branch` after `refs/heads/` is removed, and `feature/#123` with strip prefix `feature/` gives an empty `head_ref_branch`. The `tag` output has the same flaw.

--- R04 ---
file: action.yml
lines: 79-81
header: Lost Value
content:
`eval` re-parses a string that was `%q`-quoted before prefixes were stripped. `%q` escapes `#` only at the start of a string, so a `#` that becomes leading after stripping is read as a comment. For example, branch `#123` (via `refs/heads/` removal), or `feature/#123` with strip prefix `feature/`, produces an empty output. The `tag` output has the same problem. Keeping the raw values (no `%q`, no `eval`) and writing them with `printf` avoids this.

--- R05 ---
file: .github/workflows/test.yml
lines: 122-129
header: Script Injection
content:
The action now writes unescaped ref names to its outputs, and these `${{ }}` expressions paste them into the shell script before bash parses it. A PR branch named like `x$(id)` would execute on the runner. The same applies to the "Show output with replaced slashes" step and the earlier output-printing step. Pass the outputs through `env` in all of them.

=== END OF REMARKS ===
