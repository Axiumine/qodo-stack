#!/usr/bin/env bash
# Hands Qodo's CI key to the organisation secret PR_AGENT_API_KEY, for the repositories that get the Qodo caller.
# The key goes through a pipe and is never shown. Run in a terminal: sudo asks for a password.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/site.sh"
need GITHUB_ORG
repos="$("$here/enable-qodo-repos.sh" --list 2>/dev/null | paste -sd,)"
sudo bash "$here/ci-key.sh" | gh secret set PR_AGENT_API_KEY --org "$GITHUB_ORG" --visibility selected --repos "$repos"
gh api "orgs/$GITHUB_ORG/actions/secrets" -q '.secrets[]|select(.name=="PR_AGENT_API_KEY")|"\(.name) set, visibility \(.visibility)"'
