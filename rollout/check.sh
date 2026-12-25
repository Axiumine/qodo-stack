#!/usr/bin/env bash
# Report what is missing before (or after) an install, all at once. It only reads: nothing is installed, started or changed.
#   bash rollout/check.sh                     the model host (default)
#   bash rollout/check.sh endpoint database   one or more of: model-host endpoint database monitoring github
# Settings: rollout/site.env (model host, endpoint, database, github); monitoring/qodo-monitoring.env or /etc/qodo-monitoring (monitoring).
# Exit code 1 when something required is missing.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/site.sh"
missing=0
ok()   { printf '  ok       %s\n' "$*"; }
warn() { printf '  warning  %s\n' "$*"; }
bad()  { printf '  MISSING  %s\n' "$*"; missing=$((missing + 1)); }
have() { command -v "$1" >/dev/null 2>&1; }
# why a path was not found: a folder above it that this user cannot enter
closed() { local d=$1; while [ "$d" != / ] && [ "$d" != . ]; do d=$(dirname -- "$d"); [ ! -d "$d" ] || { [ -x "$d" ] || printf ' (%s is closed to this user: run as root)' "$d"; return 0; }; done; }
command_needed() { if have "$1"; then ok "$1"; else bad "command $1 ($2)"; fi; }
setting() { local n; for n in "$@"; do if [ -n "${!n:-}" ]; then ok "setting $n"; else bad "setting $n (rollout/site.env, see site.env.example)"; fi; done; }
python_at_least() { have python3 && python3 -I -c "import sys; sys.exit(0 if sys.version_info >= ($1, $2) else 1)"; }
model_file() { case "$1" in /*) echo "$1" ;; *) echo "${MODELS_DIR:-}/$1" ;; esac; }
# llama_server SETTING LIBRARY_PATH: the llama-server of the folder named by SETTING runs, knows the router mode and the model user may run it
llama_server() {
  local dir=${!1}
  if [ -x "$dir/llama-server" ]; then
    if LD_LIBRARY_PATH="$2" "$dir/llama-server" --help 2>&1 | grep -q -- --models-preset; then
      ok "llama-server with router mode in $1"
    else
      bad "a llama-server that knows --models-preset in $1=$dir (mainline llama.cpp b4169 or newer)"
    fi
    if [ "$(id -u)" = 0 ] && id "$QODO_LLM_USER" >/dev/null 2>&1; then
      runuser -u "$QODO_LLM_USER" -- test -x "$dir/llama-server" || bad "permission for user $QODO_LLM_USER to run $dir/llama-server"
    fi
  else
    bad "executable $dir/llama-server (build llama.cpp, docs/INSTALL.md)$(closed "$dir/llama-server")"
  fi
}
# a_model SETTING: the model file of the setting is readable, also by the model user
a_model() {
  local file
  file=$(model_file "${!1}")
  if [ -r "$file" ]; then
    ok "model $file"
    if [ "$(id -u)" = 0 ] && id "$QODO_LLM_USER" >/dev/null 2>&1; then
      runuser -u "$QODO_LLM_USER" -- test -r "$file" || bad "read permission for user $QODO_LLM_USER on $file"
    fi
  else
    bad "model file $file ($1; docs/INSTALL.md says where to download it)$(closed "$file")"
  fi
}

check_model_host() {
  echo "model host (NVIDIA GPU, Linux with systemd)"
  [ -f "$site" ] || bad "settings file $site (copy rollout/site.env.example)"
  [ -d /run/systemd/system ] && ok systemd || bad "systemd (the units and the install scripts need it)"
  if python_at_least 3 11; then ok "python3 3.11 or newer"; else bad "python3 3.11 or newer (the dispatcher needs it)"; fi
  command_needed openssl "makes the keys"
  command_needed curl "health checks"
  setting LLAMA_DIR CUDA_LIB_DIR MODELS_DIR QODO_REVIEW_MODEL QODO_BACKUP_MODEL
  if have nvidia-smi && total=$(nvidia-smi -i "$QODO_GPU" --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null) && [ -n "$total" ]; then
    ok "NVIDIA GPU $QODO_GPU with $total MiB"
    need_mib=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["gpu"]["qodo-review"]["vram_mib"])' "${QODO_SETTINGS_FILE:-$here/settings.example.json}" 2>/dev/null)
    [ -n "$need_mib" ] && [ "$total" -lt "$need_mib" ] && warn "the main model is set to need $need_mib MiB and the GPU has $total (settings.json: allow_cpu_offload, or a smaller model)"
  else
    bad "NVIDIA GPU: nvidia-smi does not answer for GPU $QODO_GPU (only NVIDIA is supported)"
  fi
  if [ -n "${CUDA_LIB_DIR:-}" ]; then [ -d "$CUDA_LIB_DIR" ] && ok "CUDA libraries in $CUDA_LIB_DIR" || bad "folder CUDA_LIB_DIR=$CUDA_LIB_DIR"; fi
  [ -z "${LLAMA_DIR:-}" ] || llama_server LLAMA_DIR "$LLAMA_DIR:${CUDA_LIB_DIR:-}"
  local review=QODO_REVIEW_MODEL name option options
  if two_engines; then
    llama_server QODO_REVIEW_LLAMA_DIR "${QODO_REVIEW_LIB_PATH:-$QODO_REVIEW_LLAMA_DIR:${CUDA_LIB_DIR:-}}"
    if [ -n "$QODO_REVIEW_ENGINE_MODEL" ]; then
      review=QODO_REVIEW_ENGINE_MODEL
      [ -z "${QODO_REVIEW_MODEL:-}" ] || [ -r "$(model_file "$QODO_REVIEW_MODEL")" ] \
        || warn "no model file $(model_file "$QODO_REVIEW_MODEL") (QODO_REVIEW_MODEL): setup-qodo.sh --single-engine needs it"
    fi
  elif [ -n "$QODO_REVIEW_LLAMA_DIR" ]; then
    warn "one engine only, as chosen with setup-qodo.sh --single-engine (--two-engines goes back)"
  fi
  for name in "$review" QODO_BACKUP_MODEL; do
    [ -z "${!name:-}" ] || a_model "$name"
  done
  for name in QODO_REVIEW_OPTIONS QODO_REVIEW_ENGINE_OPTIONS; do
    read -ra options <<<"${!name}"
    for option in "${options[@]}"; do
      [[ $option =~ ^[a-z][a-z0-9-]*=.+$ && $option != model=* ]] || bad "$name as key=value preset lines separated by spaces"
    done
  done
  [[ -z $QODO_REVIEW_THINK_RESERVE || $QODO_REVIEW_THINK_RESERVE =~ ^[1-9][0-9]{0,5}$ ]] || bad "QODO_REVIEW_THINK_RESERVE as a number of tokens, or empty"
  for name in LLAMA_DIR MODELS_DIR QODO_REVIEW_LLAMA_DIR; do
    case "${!name:-}" in /home/*|/root/*) bad "$name outside /home: the services cannot see home folders" ;; esac
  done
  if two_engines; then
    case "$QODO_BACKUP_ROUTER_PORT" in "$QODO_ROUTER_PORT"|"$QODO_DISPATCHER_PORT") bad "a QODO_BACKUP_ROUTER_PORT of its own" ;; esac
    if ! systemctl is-active --quiet qodo-llm-backup.service 2>/dev/null && have ss; then
      if ss -Hltn "sport = :$QODO_BACKUP_ROUTER_PORT" 2>/dev/null | grep -q .; then bad "free loopback port $QODO_BACKUP_ROUTER_PORT (in use: change QODO_BACKUP_ROUTER_PORT)"; else ok "port $QODO_BACKUP_ROUTER_PORT free"; fi
    fi
  fi
  if ! systemctl is-active --quiet qodo-llm.service qodo-dispatcher.service 2>/dev/null && have ss; then
    for port in "$QODO_ROUTER_PORT" "$QODO_DISPATCHER_PORT"; do
      if ss -Hltn "sport = :$port" 2>/dev/null | grep -q .; then bad "free loopback port $port (in use: change QODO_ROUTER_PORT or QODO_DISPATCHER_PORT)"; else ok "port $port free"; fi
    done
  fi
  if [ -n "$QODO_PG_ADDR" ]; then
    /usr/bin/python3 -I -c 'import psycopg' 2>/dev/null && ok "psycopg for /usr/bin/python3 (request log)" || bad "psycopg 3 for /usr/bin/python3, which the units run, for the request log (Debian, Ubuntu: apt install python3-psycopg; Fedora: dnf install python3-psycopg3)"
  fi
  [ -d "$QODO_TEXTFILE_DIR" ] && ok "textfile folder $QODO_TEXTFILE_DIR" || warn "no $QODO_TEXTFILE_DIR: needed only for the exporter (deploy/install-exporter.sh); set QODO_TEXTFILE_DIR"
}

check_endpoint() {
  echo "HTTPS endpoint (nginx on the model host)"
  setting QODO_HOSTNAME QODO_ENDPOINT_ADDR QODO_ALLOWED_NET QODO_TLS_CERT QODO_TLS_KEY
  command_needed "${NGINX_BIN:-nginx}" "TLS front of the dispatcher"
  command_needed openssl "certificate checks"
  [ -d "${NGINX_CONF_DIR:-/etc/nginx/conf.d}" ] && ok "nginx configuration folder" || bad "folder NGINX_CONF_DIR=${NGINX_CONF_DIR:-/etc/nginx/conf.d}"
  crt=${QODO_TLS_CERT:-} key=${QODO_TLS_KEY:-}
  if [ -n "$crt" ] && [ -r "$crt" ]; then
    openssl x509 -in "$crt" -noout -checkend 604800 >/dev/null 2>&1 && ok "certificate valid for 7 days or more" || bad "a certificate that is valid for at least 7 more days: $crt"
    openssl x509 -in "$crt" -noout -checkhost "${QODO_HOSTNAME:-}" 2>/dev/null | grep -q 'does match' && ok "certificate is for ${QODO_HOSTNAME:-}" || bad "a certificate for ${QODO_HOSTNAME:-}: $crt is for another name"
    if [ -n "$key" ] && [ -r "$key" ]; then
      [ "$(openssl x509 -in "$crt" -noout -pubkey 2>/dev/null)" = "$(openssl pkey -in "$key" -pubout 2>/dev/null)" ] && ok "key belongs to the certificate" || bad "the key of $crt: $key is another one"
    else
      bad "readable private key QODO_TLS_KEY=$key (run as root to check it)"
    fi
  else
    bad "certificate QODO_TLS_CERT=$crt$(closed "${crt:-.}")"
  fi
  if [ -z "${QODO_ENDPOINT_DEV:-}" ] && [ -n "${QODO_ENDPOINT_ADDR:-}" ] && have ip; then
    ip -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -qxF "$QODO_ENDPOINT_ADDR" && ok "address $QODO_ENDPOINT_ADDR is on this host" \
      || bad "address $QODO_ENDPOINT_ADDR on a network device (add it, or set QODO_ENDPOINT_DEV)"
  fi
}

check_database() {
  echo "PostgreSQL (optional part)"
  setting QODO_PG_ADDR
  command_needed psql "db/create-qodo-db.sh (package postgresql-client)"
  command_needed python3 "password hashes"
  if [ "$QODO_PG_SSLMODE" != require ]; then
    [ -r "${QODO_PG_CA_CERT:-/nonexistent}" ] && ok "CA certificate" || bad "CA certificate QODO_PG_CA_CERT=${QODO_PG_CA_CERT:-} (or QODO_PG_SSLMODE=require)$(closed "${QODO_PG_CA_CERT:-.}")"
  fi
  if [ -n "$QODO_PG_ADDR" ] && have pg_isready; then
    pg_isready -q -t 5 -h "$QODO_PG_ADDR" -p "$QODO_PG_PORT" && ok "server answers on $QODO_PG_ADDR:$QODO_PG_PORT" || bad "a PostgreSQL server that answers on $QODO_PG_ADDR:$QODO_PG_PORT"
  fi
}

check_monitoring() {
  echo "monitoring host"
  dir=${QODO_CONFIG_DIR:-/etc/qodo-monitoring}
  if have docker || have podman; then ok "container engine"
  elif python_at_least 3 9; then ok "python3 3.9 or newer (install without containers)"
  else bad "docker or podman, or python3 3.9 or newer"; fi
  [ -f "$here/../monitoring/qodo-monitoring.env" ] || [ -f "$dir/qodo.env" ] && ok "settings file" \
    || bad "monitoring/qodo-monitoring.env (containers) or $dir/qodo.env (without): copy monitoring/qodo-monitoring.env.example"
  for file in receiver/webhook.secret receiver/pg.pass recorder/pg.pass; do
    # the folders are closed to other users: existence may only be visible to root
    if [ -s "$dir/$file" ]; then ok "secret $dir/$file"; elif [ -d "$dir/${file%/*}" ] && [ ! -x "$dir/${file%/*}" ]; then warn "cannot look into $dir/${file%/*}: run as root"; else bad "secret file $dir/$file"; fi
  done
}

check_github() {
  echo "GitHub (read-only requests)"
  setting GITHUB_ORG QODO_WORKFLOW
  if ! have gh; then bad "command gh (GitHub CLI)"; return; fi
  gh auth status >/dev/null 2>&1 && ok "gh is logged in" || { bad "a login: gh auth login (an owner of the organisation)"; return; }
  [ -n "${GITHUB_ORG:-}" ] || return
  if [[ "${QODO_WORKFLOW:-}" =~ ^([^/]+/[^/]+)/(.+)@(v[0-9]+|[0-9a-f]{40})$ ]]; then
    repo=${BASH_REMATCH[1]} path=${BASH_REMATCH[2]} ref=${BASH_REMATCH[3]}
    gh api "repos/$repo/contents/$path?ref=$ref" >/dev/null 2>&1 && ok "reusable workflow at the configured tag or commit" || bad "file $path of $repo at $ref"
    [ "$(gh api "repos/$repo" -q .visibility 2>/dev/null)" = public ] && ok "the workflow repository is public" || warn "$repo is not public: other repositories can use its workflow only if its Actions settings allow it"
  else
    bad "QODO_WORKFLOW as <owner>/<repo>/.github/workflows/<file>.yml@<v1 or 40 hex commit id>"
  fi
  local secrets variables runners
  if secrets=$(gh api "orgs/$GITHUB_ORG/actions/secrets" --paginate -q '.secrets[].name' 2>/dev/null); then
    for name in PR_AGENT_API_BASE PR_AGENT_API_KEY; do grep -qx "$name" <<<"$secrets" && ok "organisation secret $name" || bad "organisation secret $name"; done
  else
    warn "cannot list the organisation's secrets (needs an owner's login with the admin:org scope)"
  fi
  if variables=$(gh api "orgs/$GITHUB_ORG/actions/variables" --paginate -q '.variables[].name' 2>/dev/null); then
    for name in PR_AGENT_ENABLED PR_AGENT_MODEL; do grep -qx "$name" <<<"$variables" && ok "organisation variable $name" || bad "organisation variable $name"; done
  else
    warn "cannot list the organisation's variables"
  fi
  if runners=$(gh api "orgs/$GITHUB_ORG/actions/runners" --paginate -q '.runners[] | select(.status=="online") | .labels[].name' 2>/dev/null); then
    grep -qx "$QODO_RUNNER_LABEL" <<<"$runners" && ok "an online runner with the label $QODO_RUNNER_LABEL" || bad "an online self-hosted runner with the label $QODO_RUNNER_LABEL"
  else
    warn "cannot list the organisation's runners"
  fi
}

roles=("$@")
[ ${#roles[@]} -gt 0 ] || roles=(model-host)
for role in "${roles[@]}"; do
  case "$role" in
    model-host) check_model_host ;;
    endpoint) check_endpoint ;;
    database) check_database ;;
    monitoring) check_monitoring ;;
    github) check_github ;;
    *) echo "usage: $0 [model-host] [endpoint] [database] [monitoring] [github]" >&2; exit 2 ;;
  esac
done
if [ "$missing" -gt 0 ]; then echo "$missing item(s) missing"; exit 1; fi
echo "nothing required is missing"
