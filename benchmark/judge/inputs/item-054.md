# Judge input item-054

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-054.json. Use only this file and the rubric.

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

@@ -189,8 +189,26 @@ jobs:
__new hunk__
189          uses: ./
190          with:
191            debug: true
192  
193        - name: test custom GitHub token
194          uses: ./
195          with:
196            token: ${{ secrets.CUSTOM_TOKEN }}
197 +
198 +      - name: Test exit code set in steps-output
199 +        id: lychee_exit_code_test
200 +        uses: ./
201 +        with:
202 +          args: -- inputdoesnotexist
203 +        continue-on-error: true
204 +
205 +      - name: Check exit code in steps.outputs
206 +        run: |
207 +          echo "Lychee exit code: ${{ steps.lychee_exit_code_test.outputs.exit_code }}"
208 +          if [[ "${{ steps.lychee_exit_code_test.outputs.exit_code }}" == "1" ]]; then
209 +            echo "Lychee correctly failed with exit code 1"
210 +          else
211 +            echo "Unexpected exit code: ${{ steps.lychee_exit_code_test.outputs.exit_code }}"
212 +            echo "Expected exit code 1"
213 +            exit 1
214 +          fi


## File: 'action.yml'

@@ -60,23 +60,23 @@ runs:
__new hunk__
60          rm -rf lychee
61          rm -f "${{ steps.lychee-filename.outputs.filename }}"
62        shell: bash
63  
64      - name: Download and extract lychee
65        id: lychee-setup
66        run: |
67          # Determine filename and download URL based on version
68 +        if [[ '${{ inputs.lycheeVersion }}' =~ ^v0\.0|^v0\.1[0-5]\. ]]; then
69 +          FILENAME="lychee-${{ inputs.lycheeVersion }}-x86_64-unknown-linux-gnu.tar.gz"
70 +          DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/${{ inputs.lycheeVersion }}/${FILENAME}"
71          else
72            FILENAME="lychee-x86_64-unknown-linux-gnu.tar.gz"
73 +          if [[ '${{ inputs.lycheeVersion }}' == 'nightly' ]]; then
74              DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/nightly/${FILENAME}"
75 +          elif [[ '${{ inputs.lycheeVersion }}' == 'latest' ]]; then
76              DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/latest/download/${FILENAME}"
77            else
78 +            DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/lychee-${{ inputs.lycheeVersion }}/${FILENAME}"
79            fi
80          fi
81  
82          echo "Downloading from: ${DOWNLOAD_URL}"
__old hunk__
         rm -rf lychee
         rm -f "${{ steps.lychee-filename.outputs.filename }}"
       shell: bash
 
     - name: Download and extract lychee
       id: lychee-setup
       run: |
         # Determine filename and download URL based on version
-        if [[ "${LYCHEE_VERSION}" =~ ^v0\.0|^v0\.1[0-5]\. ]]; then
-          FILENAME="lychee-${LYCHEE_VERSION}-x86_64-unknown-linux-gnu.tar.gz"
-          DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/${LYCHEE_VERSION}/${FILENAME}"
         else
           FILENAME="lychee-x86_64-unknown-linux-gnu.tar.gz"
-          if [[ "${LYCHEE_VERSION}" == 'nightly' ]]; then
             DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/nightly/${FILENAME}"
-          elif [[ "${LYCHEE_VERSION}" == 'latest' ]]; then
             DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/latest/download/${FILENAME}"
           else
-            DOWNLOAD_URL="https://github.com/lycheeverse/lychee/releases/download/lychee-${LYCHEE_VERSION}/${FILENAME}"
           fi
         fi
 
         echo "Downloading from: ${DOWNLOAD_URL}"

@@ -83,13 +83,11 @@ runs:
__new hunk__
83          curl -sfLO "${DOWNLOAD_URL}"
84  
85          echo "Extracting ${FILENAME}"
86          tar -xvzf "${FILENAME}"
87  
88          # Output filename for use in later steps
89          echo "filename=${FILENAME}" >> $GITHUB_OUTPUT
90        shell: bash
91  
92      - name: Install lychee
93        run: |
__old hunk__
         curl -sfLO "${DOWNLOAD_URL}"
 
         echo "Extracting ${FILENAME}"
         tar -xvzf "${FILENAME}"
 
         # Output filename for use in later steps
         echo "filename=${FILENAME}" >> $GITHUB_OUTPUT
-      env:
-        LYCHEE_VERSION: ${{ inputs.lycheeVersion }}
       shell: bash
 
     - name: Install lychee
       run: |


## File: 'entrypoint.sh'

@@ -64,12 +64,12 @@ 
__new hunk__
64  if [ "${INPUT_FORMAT}" == "markdown" ]; then
65    if [ "${INPUT_JOBSUMMARY}" = true ]; then
66      cat "${LYCHEE_TMP}" > "${GITHUB_STEP_SUMMARY}"
67    fi
68  fi
69  
70  # Pass lychee exit code to next step
71 +echo "exit_code=$exit_code" >> $GITHUB_OUTPUT
72  
73  # If `fail` is set to `true` (and it is by default), propagate the real exit
74  # value to the workflow runner. This will cause the pipeline to fail on 
75  # `exit != # 0`.
__old hunk__
 if [ "${INPUT_FORMAT}" == "markdown" ]; then
   if [ "${INPUT_JOBSUMMARY}" = true ]; then
     cat "${LYCHEE_TMP}" > "${GITHUB_STEP_SUMMARY}"
   fi
 fi
 
 # Pass lychee exit code to next step
-echo "lychee_exit_code=$exit_code" >> $GITHUB_ENV
 
 # If `fail` is set to `true` (and it is by default), propagate the real exit
 # value to the workflow runner. This will cause the pipeline to fail on 
 # `exit != # 0`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: action.yml
lines: 68-78
header: Script Injection
content:
`${{ inputs.lycheeVersion }}` is now expanded directly into the shell script text, replacing the `LYCHEE_VERSION` environment variable. A value containing a single quote or `$(...)` can break out of the quoting or run in the double-quoted `FILENAME`/`DOWNLOAD_URL` assignments, executing arbitrary commands on the runner. This matters when a caller workflow fills this input from untrusted data. Restore the `env: LYCHEE_VERSION: ${{ inputs.lycheeVersion }}` block on this step and use `"${LYCHEE_VERSION}"` throughout the script.

--- R02 ---
file: entrypoint.sh
lines: 71
header: Breaking Change
content:
The `lychee_exit_code` variable is no longer written to `$GITHUB_ENV`. Existing workflows that use a condition such as `if: env.lychee_exit_code != 0` will now see an empty value, which compares equal to 0, so follow-up steps (for example, reporting broken links) are silently skipped. Keep exporting the old variable alongside the new output, unless this break is intended and released as such.

--- R03 ---
file: entrypoint.sh
lines: 71
header: Breaking Change
content:
The exit code is no longer exported as `lychee_exit_code` to `GITHUB_ENV`; it is only written as the `exit_code` step output. Existing user workflows that check `env.lychee_exit_code` in later steps will silently get an empty value, so their conditions can stop triggering. Keep the environment export alongside the new output unless this break is intended.

--- R04 ---
file: action.yml
lines: 68-78
header: Script Injection
content:
`${{ inputs.lycheeVersion }}` is now expanded directly into the shell script source, replacing the safer `LYCHEE_VERSION` environment variable. If a caller passes a value influenced by untrusted data, a `'` can break out of the test expression, or `$(...)` can execute inside the double-quoted assignments, running arbitrary commands on the runner. Even a legitimate value containing a quote would break the script. Restore the step's `env: LYCHEE_VERSION: ${{ inputs.lycheeVersion }}` block and reference `"${LYCHEE_VERSION}"` throughout.

=== END OF REMARKS ===
