#!/bin/sh
# Build the monitoring image (monitoring/Containerfile) with Docker or Podman. POSIX sh, no bash needed.
#   monitoring/build-image.sh                       image localhost/qodo-monitoring:latest, for this machine's platform
#   monitoring/build-image.sh qodo-monitoring:1.0   another name
#   ENGINE=podman monitoring/build-image.sh         force the engine (default: docker, else podman)
# For a registry and two platforms use docker buildx (see .github/workflows/monitoring-image.yml).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
name=${1:-localhost/qodo-monitoring:latest}
engine=${ENGINE:-}
if [ -z "$engine" ]; then
  if command -v docker >/dev/null 2>&1; then engine=docker; elif command -v podman >/dev/null 2>&1; then engine=podman; else
    echo "neither docker nor podman is installed" >&2; exit 1
  fi
fi
# Both FROM lines must carry a digest: a tag alone can change under you.
if grep -E '^FROM ' "$here/Containerfile" | grep -v '@sha256:[0-9a-f]\{64\}' >/dev/null; then
  echo "monitoring/Containerfile: a FROM line without a digest" >&2; exit 1
fi
exec "$engine" build -f "$here/Containerfile" -t "$name" "$root"
