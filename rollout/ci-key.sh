#!/usr/bin/env bash
# Hand Qodo's CI key to GitHub without showing it:
#   sudo bash ci-key.sh | gh secret set PR_AGENT_API_KEY -R <org>/<repo>
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root: sudo bash $0 | gh secret set ..." >&2; exit 1; }
[ -t 1 ] && { echo "refusing to print a key on a terminal: pipe it into 'gh secret set'" >&2; exit 1; }
head -n1 /etc/qodo-dispatcher/ci.key | tr -d '\n'
