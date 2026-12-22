#!/usr/bin/env bash
# Opens one pull request per repository of your organisation (GITHUB_ORG in rollout/site.env) that adds the Qodo (PR-Agent) caller workflow.
# Nothing is merged here. The switch that turns reviews on is the organisation variable PR_AGENT_ENABLED.
#   enable-qodo-repos.sh --list      print the target repositories
#   enable-qodo-repos.sh --run       open the pull requests (skips repositories that already have the file or the PR)
#   enable-qodo-repos.sh --bump      for callers already merged: a pull request that moves the pinned workflow commit
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/site.sh"
need GITHUB_ORG
org=$GITHUB_ORG
branch=ci/pr-agent
file=.github/workflows/pr-agent.yml
skip=" ${QODO_SKIP_REPOS:-} .github "     # QODO_SKIP_REPOS (site.env); .github holds reusable workflows
targets() {
  gh repo list "$org" --limit 300 --no-archived --json name,isEmpty -q '.[]|select(.isEmpty|not)|.name' | sort | while read -r r; do
    case "$skip" in *" $r "*) continue;; esac
    echo "$r"
  done
}
# the caller with your reusable workflow in it (site.env: QODO_WORKFLOW)
caller=""
if [ "${1:-}" = "--run" ] || [ "${1:-}" = "--bump" ]; then
  need QODO_WORKFLOW
  rendered=$(mktemp -d)
  trap 'rm -rf -- "${rendered:?}"' EXIT
  python3 -I -B "$here/render.py" "$rendered" caller || exit 1
  caller=$rendered/pr-agent-caller.yml
fi
# A runner group that is restricted to workflows runs your reusable workflow only at the commits listed in it. A new pin must be
# added to that list, or the review jobs of the repositories that use it wait for a runner for ever.
allow_pin() {
  local id have args=() entry=$QODO_WORKFLOW
  [[ $entry =~ @(v[0-9]+)$ ]] && entry="${entry%@*}@refs/tags/${BASH_REMATCH[1]}"   # the group wants a tag as a full ref
  id=$(gh api --paginate "orgs/$org/actions/runner-groups" -q ".runner_groups[]|select(.name==\"$QODO_RUNNER_GROUP\")|.id") && [ -n "$id" ] || { echo "no runner group $QODO_RUNNER_GROUP (site.env: QODO_RUNNER_GROUP, docs/runners.md)" >&2; return 1; }
  have=$(gh api "orgs/$org/actions/runner-groups/$id" -q 'select(.restricted_to_workflows)|.selected_workflows[]')
  [ -n "$have" ] || return 0                                   # the group is not restricted: nothing to add
  if printf '%s\n' "$have" | grep -qxF "$entry"; then return 0; fi
  while read -r w; do args+=(-f "selected_workflows[]=$w"); done <<< "$have"
  args+=(-f "selected_workflows[]=$entry")
  gh api -X PATCH "orgs/$org/actions/runner-groups/$id" "${args[@]}" >/dev/null || { echo "could not add $entry to the runner group" >&2; return 1; }
  echo "runner group $QODO_RUNNER_GROUP: added $entry"
}
case "${1:-}" in
  --list) targets; echo "count: $(targets | wc -l)" >&2;;
  --run)
    allow_pin || exit 1
    ok=0; had=0; fail=0
    for r in $(targets); do
      full="$org/$r"
      def=$(gh api "repos/$full" -q .default_branch 2>/dev/null) || { echo "FAIL  $r: repo"; fail=$((fail+1)); continue; }
      if gh api "repos/$full/contents/$file?ref=$def" >/dev/null 2>&1; then echo "HAS   $r: file on $def"; had=$((had+1)); continue; fi
      sha=$(gh api "repos/$full/git/ref/heads/$def" -q .object.sha 2>/dev/null) || { echo "FAIL  $r: ref $def"; fail=$((fail+1)); continue; }
      gh api -X POST "repos/$full/git/refs" -f ref="refs/heads/$branch" -f sha="$sha" >/dev/null 2>&1 || true
      want=$(base64 -w0 "$caller")
      cur=$(gh api "repos/$full/contents/$file?ref=$branch" -q '.sha+" "+(.content|gsub("\\n";""))' 2>/dev/null) || cur=""
      if [ -n "$cur" ] && ! printf '%s' "${cur#* }" | base64 -d 2>/dev/null | grep -qE 'workflows/pr-agent(-review)?[.]yml@'; then
        echo "FAIL  $r: $file on $branch is not a Qodo caller: left alone"; fail=$((fail+1)); continue
      fi
      if [ "${cur#* }" != "$want" ]; then
        args=(-f message="ci: add PR-Agent review on own runners" -f content="$want" -f branch="$branch")
        [ -n "$cur" ] && args+=(-f sha="${cur%% *}")
        gh api -X PUT "repos/$full/contents/$file" "${args[@]}" >/dev/null 2>&1 || { echo "FAIL  $r: file"; fail=$((fail+1)); continue; }
      fi
      url=$(gh pr list -R "$full" --head "$branch" --state open --json url -q '.[0].url' 2>/dev/null)
      if [ -n "$url" ]; then echo "OK    $r: $url (existing PR, file current)"; ok=$((ok+1)); sleep 1; continue; fi
      out=$(gh pr create -R "$full" --base "$def" --head "$branch" --title "ci: add PR-Agent review on own runners" --body "Adds the caller of the organisation's reusable PR-Agent workflow. It reviews pull requests that ask to merge into the main branch, with the organisation's own model on its own runners. It does nothing until the organisation variable PR_AGENT_ENABLED is \"true\". To leave this repository out, close this PR." 2>&1)
      url=$(printf '%s' "$out" | grep -o 'https://github.com/[^ ]*/pull/[0-9]*' | head -1)
      if [ -n "$url" ]; then echo "OK    $r: $url"; ok=$((ok+1)); else echo "FAIL  $r: pr: $(printf '%s' "$out" | head -c 150)"; fail=$((fail+1)); fi
      sleep 2
    done
    echo "opened=$ok already=$had failed=$fail";;
  --bump)
    allow_pin || exit 1
    # Repositories whose caller is already merged but pins an older workflow commit: one pull request each that moves the pin.
    ok=0; same=0; fail=0
    want=$(base64 -w0 "$caller")
    bbranch=ci/pr-agent-bump
    for r in $(targets); do
      full="$org/$r"
      def=$(gh api "repos/$full" -q .default_branch 2>/dev/null) || { echo "FAIL  $r: repo"; fail=$((fail+1)); continue; }
      cur=$(gh api "repos/$full/contents/$file?ref=$def" -q '.sha+" "+(.content|gsub("\\n";""))' 2>/dev/null) || cur=""
      [ -n "$cur" ] || continue                                   # no caller on the default branch: --run is for this one
      if [ "${cur#* }" = "$want" ]; then echo "SAME  $r"; same=$((same+1)); continue; fi
      if ! printf '%s' "${cur#* }" | base64 -d 2>/dev/null | grep -qE 'workflows/pr-agent(-review)?[.]yml@'; then echo "FAIL  $r: $file is not a Qodo caller: left alone"; fail=$((fail+1)); continue; fi
      sha=$(gh api "repos/$full/git/ref/heads/$def" -q .object.sha 2>/dev/null) || { echo "FAIL  $r: ref $def"; fail=$((fail+1)); continue; }
      gh api -X POST "repos/$full/git/refs" -f ref="refs/heads/$bbranch" -f sha="$sha" >/dev/null 2>&1 || true
      bcur=$(gh api "repos/$full/contents/$file?ref=$bbranch" -q '.sha+" "+(.content|gsub("\\n";""))' 2>/dev/null) || bcur=""
      if [ "${bcur#* }" != "$want" ]; then                       # the bump branch may exist from an earlier run
        gh api -X PUT "repos/$full/contents/$file" -f message="ci: PR-Agent: change the ref of the reusable workflow" -f content="$want" -f branch="$bbranch" -f sha="${bcur%% *}" >/dev/null 2>&1 \
          || gh api -X PUT "repos/$full/contents/$file" -f message="ci: PR-Agent: change the ref of the reusable workflow" -f content="$want" -f branch="$bbranch" -f sha="${cur%% *}" >/dev/null 2>&1 \
          || { echo "FAIL  $r: file"; fail=$((fail+1)); continue; }
      fi
      url=$(gh pr list -R "$full" --head "$bbranch" --state open --json url -q '.[0].url' 2>/dev/null)
      if [ -z "$url" ]; then
        out=$(gh pr create -R "$full" --base "$def" --head "$bbranch" --title "ci: PR-Agent: change the ref of the reusable workflow" --body "Points the caller at the configured ref of the organisation's reusable PR-Agent workflow. With a version tag, later changes of the workflow need no commit here." 2>&1)
        url=$(printf '%s' "$out" | grep -o 'https://github.com/[^ ]*/pull/[0-9]*' | head -1)
      fi
      if [ -n "$url" ]; then echo "OK    $r: $url"; ok=$((ok+1)); else echo "FAIL  $r: pr"; fail=$((fail+1)); fi
      sleep 1
    done
    echo "bump PRs: opened=$ok same=$same failed=$fail";;
  *) echo "usage: $0 --list | --run | --bump" >&2; exit 2;;
esac
