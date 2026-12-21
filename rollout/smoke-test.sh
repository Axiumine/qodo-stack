#!/usr/bin/env bash
# Prove that a review works end to end, in two steps.
#   bash rollout/smoke-test.sh endpoint [--url URL] [--key-file FILE] [--backup]
#       without a key the endpoint answers 401; with the key it lists the model and answers one short request (this loads the model:
#       the first answer can take minutes). URL: default https://$QODO_HOSTNAME. Key file: default /etc/qodo-dispatcher/ci.key (root).
#   bash rollout/smoke-test.sh review OWNER/REPO PR_NUMBER
#       writes the comment "/review" on that pull request (a test one of yours, with the caller workflow merged), waits for the run to
#       succeed and for the review comment. Needs gh, logged in as a member of the organisation.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/site.sh"
fail() { echo "FAILED: $*" >&2; exit 1; }

endpoint() {
  local url="" keyfile=/etc/qodo-dispatcher/ci.key backup=no
  while [ $# -gt 0 ]; do
    case "$1" in
      --url) url=$2; shift 2 ;;
      --key-file) keyfile=$2; shift 2 ;;
      --backup) backup=yes; shift ;;
      *) fail "unknown option $1" ;;
    esac
  done
  if [ -z "$url" ]; then need QODO_HOSTNAME; url="https://$QODO_HOSTNAME"; fi
  [ -r "$keyfile" ] || fail "cannot read the key file $keyfile (run as root on the model host, or pass --key-file)"
  local out code
  out=$(mktemp -d)
  trap 'rm -rf -- "${out:?}"' RETURN
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "$url/v1/models") || fail "no answer from $url (name, address, nginx, CA of the certificate)"
  [ "$code" = 401 ] || fail "$url/v1/models without a key answered $code, not 401"
  echo "ok: 401 without a key"
  # the key goes to curl through a file descriptor: it is on no command line
  auth() { printf 'Authorization: Bearer %s\n' "$(head -n1 "$keyfile")"; }
  code=$(curl -s -o "$out/models" -w '%{http_code}' -m 15 -H @<(auth) "$url/v1/models") || fail "no answer from $url"
  [ "$code" = 200 ] || fail "with the key /v1/models answered $code"
  grep -q '"qodo-review"' "$out/models" || fail "the model qodo-review is not listed"
  echo "ok: the key is accepted and qodo-review is listed"
  local models=(qodo-review) model
  [ "$backup" = yes ] && models+=(qodo-backup)
  for model in "${models[@]}"; do
    echo "asking $model (the model may have to be loaded first)..."
    code=$(curl -s -o "$out/answer" -w '%{http_code}' -m 900 -H @<(auth) -H 'Content-Type: application/json' \
      --data "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with the single word OK.\"}],\"max_tokens\":2000}" \
      "$url/r/${GITHUB_ORG:-smoke}/smoke-test/1/v1/chat/completions") || fail "no answer from $model within 15 minutes"
    [ "$code" = 200 ] || fail "$model answered $code: $(head -c 300 "$out/answer")"
    python3 -I -c 'import json,sys; c=json.load(open(sys.argv[1]))["choices"][0]["message"]; sys.exit(0 if (c.get("content") or c.get("reasoning_content")) else 1)' "$out/answer" \
      || fail "$model sent an empty answer"
    echo "ok: $model answers"
  done
  echo "PASSED: the endpoint works"
}

review() {
  [ $# -eq 2 ] || fail "usage: $0 review OWNER/REPO PR_NUMBER"
  local repo=$1 pr=$2 since run="" state="" i
  command -v gh >/dev/null || fail "gh is not installed"
  since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  gh pr comment "$pr" -R "$repo" --body "/review" >/dev/null || fail "cannot comment on $repo#$pr"
  echo "ok: /review written on $repo#$pr; waiting for the run (up to 40 minutes)..."
  for i in $(seq 1 240); do
    run=$(gh api "repos/$repo/actions/runs?event=issue_comment&created=%3E%3D$since" -q '[.workflow_runs[] | select(.conclusion != "skipped")][0] | "\(.id) \(.status) \(.conclusion)"' 2>/dev/null || true)
    read -r _ state conclusion <<<"$run" || true
    [ "${state:-}" = completed ] && break
    sleep 10
  done
  [ "${state:-}" = completed ] || fail "no finished run: is the caller workflow on the default branch, PR_AGENT_ENABLED true and a runner online?"
  [ "$conclusion" = success ] || fail "the run ended with $conclusion: see the Actions tab of $repo"
  gh api "repos/$repo/issues/$pr/comments?since=$since&per_page=100" -q '.[].body' | grep -q 'PR Reviewer Guide' \
    || fail "the run succeeded but there is no review comment: see the PR-Agent step of the run (PR_AGENT_PUBLISH, the endpoint, the model variables)"
  echo "PASSED: the review was posted on $repo#$pr"
}

case "${1:-}" in
  endpoint) shift; endpoint "$@" ;;
  review) shift; review "$@" ;;
  *) echo "usage: $0 endpoint [--url URL] [--key-file FILE] [--backup] | review OWNER/REPO PR_NUMBER" >&2; exit 2 ;;
esac
