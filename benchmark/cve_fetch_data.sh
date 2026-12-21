#!/usr/bin/env bash
# Rebuild cases_cve_data.json from scratch (read-only GitHub API calls through `gh`, nothing from the data is executed).
# Datasets go to new empty folders; every script that reads them runs as `python3 -I` from outside them.
#   1. ghsa-advisories  GitHub Advisory Database (CC BY 4.0), reviewed advisories of npm, pip, composer, actions:
#                       recent = published 2025-01-01..today, old = 2020-01-01..2024-12-31
#   2. ghsa-fixcommits  the fix commit (files + patches) of a random sample of advisories with exactly one fix commit
#   3. ghsa-fixfiles    source files of the fix at the fix commit and at its parent, plus one ordinary earlier commit
#                       of the same repository as distractor (written by build_cve_cases.py --fetch)
set -euo pipefail
cd "$(dirname "$0")"
. ./bench_env.sh
DATA=${DATA:-$BENCH_DATA}
WORK=${WORK:-/tmp/cve-work}
mkdir -p "$WORK"
for d in ghsa-advisories ghsa-fixcommits ghsa-fixfiles; do
  [ -e "$DATA/$d" ] && [ -n "$(ls -A "$DATA/$d")" ] && { echo "$DATA/$d exists and is not empty: use a new folder"; exit 1; }
  mkdir -p "$DATA/$d"
done
for eco in npm pip composer actions; do
  for period in recent:2025-01-01..2026-12-31 old:2020-01-01..2024-12-31; do
    gh api --paginate --slurp -H "X-GitHub-Api-Version: 2022-11-28" \
      "/advisories?type=reviewed&ecosystem=$eco&published=${period#*:}&per_page=100" > "$DATA/ghsa-advisories/${eco}_${period%%:*}.json"
  done
done
python3 -I cve_extract_candidates.py "$DATA/ghsa-advisories" "$WORK/candidates.json"
python3 -I cve_fetch_commits.py "$WORK/candidates.json" "$DATA/ghsa-fixcommits"
python3 -I build_cve_cases.py --advisories "$DATA/ghsa-advisories" --commits "$DATA/ghsa-fixcommits" \
  --files "$DATA/ghsa-fixfiles" --out cases_cve_data.json --fetch
python3 -B cases_cve.py | head -1
