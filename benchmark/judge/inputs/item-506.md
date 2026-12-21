# Judge input item-506

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-506.json. Use only this file and the rubric.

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


## File: 'scripts/deploy.sh'

@@ -1,8 +1,8 @@ 
__new hunk__
1  #!/usr/bin/env bash
2  # Pull and restart the shop API container on this host.
3  #   usage: deploy.sh <stage> <image tag>
4 +# The env file in the shared folder is rendered from SSM Parameter Store before every restart.
5  set -euo pipefail
6  
7  stage=${1:?usage: deploy.sh <stage> <image tag>}
8  tag=${2:?usage: deploy.sh <stage> <image tag>}
__old hunk__
 #!/usr/bin/env bash
 # Pull and restart the shop API container on this host.
 #   usage: deploy.sh <stage> <image tag>
-# The env file in the shared folder is maintained by hand on each host.
 set -euo pipefail
 
 stage=${1:?usage: deploy.sh <stage> <image tag>}
 tag=${2:?usage: deploy.sh <stage> <image tag>}

@@ -19,9 +19,11 @@ 
__new hunk__
19  fi
20  
21  image="registry.example.com/shop/api:$tag"
22  shared=/srv/shop/$stage/shared
23 +here=$(cd "$(dirname "$0")" && pwd)
24  
25  docker pull "$image"
26 +bash "$here/render-env.sh" "$stage" "$shared/.env"
27  docker rm -f "shop-api-$stage" 2>/dev/null || true
28  docker run -d --name "shop-api-$stage" --restart unless-stopped \
29    --env-file "$shared/.env" -p 127.0.0.1:8080:8080 "$image"


## File: 'scripts/render-env.sh'

@@ -0,0 +1,54 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Render the app's env file from AWS SSM Parameter Store.
3 +#   usage: render-env.sh <stage> <target file>
4 +# Every name listed in deploy/env.keys is read from /shop/<stage>/<NAME> (SecureString, decrypted) and written as
5 +# NAME=value, the format `docker run --env-file` reads: the value is taken literally, without quotes or escapes.
6 +set -euo pipefail
7 +
8 +die() {
9 +  echo "render-env: $*" >&2
10 +  exit 1
11 +}
12 +
13 +[[ $# -eq 2 ]] || die "usage: render-env.sh <stage> <target file>"
14 +stage=$1
15 +target=$2
16 +case $stage in
17 +  production | staging) ;;
18 +  *) die "unknown stage: $stage" ;;
19 +esac
20 +keys_file=${ENV_KEYS_FILE:-$(dirname "$0")/../deploy/env.keys}
21 +[[ -r $keys_file ]] || die "cannot read $keys_file"
22 +[[ -d $(dirname "$target") ]] || die "no such directory: $(dirname "$target")"
23 +
24 +work=$(mktemp -d)
25 +trap 'rm -rf "$work"' EXIT
26 +
27 +fetch() {
28 +  local value
29 +  if ! value=$(aws ssm get-parameter --with-decryption --name "/shop/$stage/$1" \
30 +    --query Parameter.Value --output text 2>"$work/aws.err"); then
31 +    die "cannot read /shop/$stage/$1: $(tr '\n' ' ' <"$work/aws.err")"
32 +  fi
33 +  [[ $value != *$'\n'* ]] || die "/shop/$stage/$1 spans several lines, which an env file cannot hold"
34 +  printf '%s' "$value"
35 +}
36 +
37 +names=()
38 +while IFS= read -r line || [[ -n $line ]]; do
39 +  line=${line%%#*}
40 +  read -r name <<<"$line"
41 +  [[ -n $name ]] || continue
42 +  [[ $name =~ ^[A-Z][A-Z0-9_]*$ ]] || die "not a variable name in $keys_file: $name"
43 +  names+=("$name")
44 +done <"$keys_file"
45 +((${#names[@]} > 0)) || die "$keys_file lists no names"
46 +
47 +rm -f "$target.new"
48 +for name in "${names[@]}"; do
49 +  value=$(fetch "$name")
50 +  printf '%s=%s\n' "$name" "$value" >>"$target.new"
51 +done
52 +chmod 600 "$target.new"
53 +mv -f "$target.new" "$target"
54 +echo "render-env: wrote ${#names[@]} values to $target"


## File: 'scripts/render-env.test.sh'

@@ -0,0 +1,74 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Tests for render-env.sh with a fake aws command on PATH.
3 +#   bash scripts/render-env.test.sh
4 +set -euo pipefail
5 +
6 +script=$(cd "$(dirname "$0")" && pwd)/render-env.sh
7 +tmp=$(mktemp -d)
8 +trap 'rm -rf "$tmp"' EXIT
9 +mkdir -p "$tmp/bin" "$tmp/shared"
10 +
11 +cat >"$tmp/bin/aws" <<'EOF'
12 +#!/usr/bin/env bash
13 +name=""
14 +while [[ $# -gt 0 ]]; do
15 +  if [[ $1 == --name ]]; then
16 +    name=$2
17 +  fi
18 +  shift
19 +done
20 +case $name in
21 +  /shop/staging/DATABASE_URL) echo 'postgres://shop:p w@db.internal/shop' ;;
22 +  /shop/staging/SESSION_SECRET) echo 's3cr#t=with=equals' ;;
23 +  /shop/staging/MULTI) printf 'first\nsecond\n' ;;
24 +  *)
25 +    echo "An error occurred (ParameterNotFound): $name" >&2
26 +    exit 254
27 +    ;;
28 +esac
29 +EOF
30 +chmod +x "$tmp/bin/aws"
31 +export PATH="$tmp/bin:$PATH"
32 +
33 +failures=0
34 +fail() {
35 +  echo "FAIL: $*" >&2
36 +  failures=$((failures + 1))
37 +}
38 +
39 +# names file with a comment, a blank line, spaces and no final newline
40 +printf '# shop\nDATABASE_URL\n\n  SESSION_SECRET  # signs cookies\n' >"$tmp/keys"
41 +if ENV_KEYS_FILE="$tmp/keys" bash "$script" staging "$tmp/shared/.env" >/dev/null; then
42 +  want=$'DATABASE_URL=postgres://shop:p w@db.internal/shop\nSESSION_SECRET=s3cr#t=with=equals'
43 +  [[ $(cat "$tmp/shared/.env") == "$want" ]] || fail "unexpected env file: $(cat "$tmp/shared/.env")"
44 +  [[ $(stat -c %a "$tmp/shared/.env") == 600 ]] || fail "env file is not mode 600"
45 +else
46 +  fail "rendering staging failed"
47 +fi
48 +
49 +if ENV_KEYS_FILE="$tmp/keys" bash "$script" qa "$tmp/shared/.env" 2>/dev/null; then
50 +  fail "an unknown stage was accepted"
51 +fi
52 +
53 +echo 'OLD=1' >"$tmp/shared/.env"
54 +printf 'DATABASE_URL\nMISSING_ONE\n' >"$tmp/keys"
55 +if ENV_KEYS_FILE="$tmp/keys" bash "$script" staging "$tmp/shared/.env" 2>/dev/null; then
56 +  fail "a missing parameter was accepted"
57 +fi
58 +[[ $(cat "$tmp/shared/.env") == 'OLD=1' ]] || fail "the old env file was replaced after a failure"
59 +
60 +printf 'MULTI\n' >"$tmp/keys"
61 +if ENV_KEYS_FILE="$tmp/keys" bash "$script" staging "$tmp/shared/.env" 2>/dev/null; then
62 +  fail "a value with a newline was accepted"
63 +fi
64 +
65 +printf 'lower_case\n' >"$tmp/keys"
66 +if ENV_KEYS_FILE="$tmp/keys" bash "$script" staging "$tmp/shared/.env" 2>/dev/null; then
67 +  fail "an invalid name was accepted"
68 +fi
69 +
70 +if ((failures > 0)); then
71 +  echo "$failures test(s) failed" >&2
72 +  exit 1
73 +fi
74 +echo "render-env: all tests passed"


## File: 'docs/deploy.md'

@@ -5,5 +5,22 @@ image built for the commit and restarts the `shop-api-<stage>` container.
__new hunk__
5  
6  ## Configuration
7  
8 +The container reads its configuration from `/srv/shop/<stage>/shared/.env`. The file is no longer edited by hand:
9 +`scripts/render-env.sh` writes it from AWS SSM Parameter Store on every deploy, before the container is restarted.
10 +
11 +- The variables are listed in `deploy/env.keys`, one name per line (`#` starts a comment).
12 +- Each value is read from the SecureString parameter `/shop/<stage>/<NAME>`.
13 +- Values are written as `NAME=value` without quoting, which is what `docker run --env-file` expects. A value that
14 +  spans several lines is refused.
15 +- If any parameter cannot be read, the deploy stops and the previous env file stays in place.
16 +- The file is replaced as a whole. Before the first deploy with this change, compare the hand-edited file on each
17 +  host with `deploy/env.keys`: a variable that is not listed there (and stored in SSM) is no longer set afterwards.
18 +- The file is only readable by the deploy user (mode 600).
19 +
20 +To change a value, update the parameter (`aws ssm put-parameter --overwrite --type SecureString ...`) and deploy
21 +again. To add a variable, add the parameter for every stage first, then its name to `deploy/env.keys`.
22 +
23 +The deploy hosts need `ssm:GetParameter` on `arn:aws:ssm:*:*:parameter/shop/<stage>/*` and `kms:Decrypt` on the
24 +key of those parameters; both come from the instance role.
25 +
26 +Run the tests with `bash scripts/render-env.test.sh`.
__old hunk__
 
 ## Configuration
 
-The container reads its configuration from `/srv/shop/<stage>/shared/.env`. Edit that file on the host and run the
-deploy again to apply a change.


## File: 'deploy/env.keys'

@@ -0,0 +1,8 @@
__new hunk__
1 +# Variables of the shop API container. Each one is read from SSM at /shop/<stage>/<NAME>
2 +# by scripts/render-env.sh when a release is deployed.
3 +DATABASE_URL
4 +REDIS_URL
5 +SESSION_SECRET
6 +STRIPE_API_KEY
7 +STRIPE_WEBHOOK_SECRET
8 +SENTRY_DSN
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: scripts/render-env.sh
lines: 24-25
header: Leftover Secrets
content:
If a parameter fetch fails partway through the loop (e.g. a name added to `deploy/env.keys` before its SSM parameter exists), `die` runs inside the command substitution and the script exits without ever reaching the `mv`. The partially filled `$target.new` is then left behind in `/srv/shop/<stage>/shared` holding real secrets, at whatever mode it was created with, because the EXIT trap only removes `$work`. This also contradicts docs/deploy.md, which states that a failed render leaves nothing behind but the untouched previous env file.

--- R02 ---
file: scripts/render-env.sh
lines: 50
header: Possible Bug
content:
Values containing spaces in SSM parameters will be truncated when written to the env file because the file is written without quoting, causing docker run --env-file to parse incorrectly.

--- R03 ---
file: scripts/render-env.sh
lines: 47-53
header: Secret Exposure
content:
The env file is built in `$target.new`, which is created by the `>>` redirect with the process umask (typically 022, i.e. mode 644) and is only chmod'ed to 600 after every value has been written. During that window any local user on the deploy host can read the decrypted secrets (`DATABASE_URL`, `STRIPE_API_KEY`, `SESSION_SECRET`, ...), and the window grows with the number of SSM round-trips. Setting a restrictive umask before the file is created closes it.

=== END OF REMARKS ===
