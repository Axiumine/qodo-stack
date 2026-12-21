# Judge input item-226

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-226.json. Use only this file and the rubric.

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


## File: 'deploy/certbot/deploy-hook.sh'

@@ -1,3 +1,72 @@ 
__new hunk__
1 +#!/usr/bin/env bash
2 +# certbot deploy hook: check a renewed certificate, hand copies to the services that need them and reload nginx.
3 +# certbot runs it as root once per renewed certificate, with RENEWED_LINEAGE set to the live directory of that
4 +# certificate, e.g. /etc/letsencrypt/live/shop.example.com.
5 +# Environment for the tests: CERTBOT_LIVE_DIR (default /etc/letsencrypt/live), TLS_COPIES (default /etc/shop/tls-copies).
6 +set -euo pipefail
7 +
8 +LIVE_DIR="${CERTBOT_LIVE_DIR:-/etc/letsencrypt/live}"
9 +TLS_COPIES="${TLS_COPIES:-/etc/shop/tls-copies}"
10 +TAG=certbot-deploy-hook
11 +
12 +log() { logger -t "$TAG" -- "$*"; printf '%s: %s\n' "$TAG" "$*" >&2; }
13 +die() { log "error: $*"; exit 1; }
14 +
15 +copy_tmp=""
16 +trap '[ -z "$copy_tmp" ] || rm -f -- "$copy_tmp"' EXIT
17 +
18 +lineage="${RENEWED_LINEAGE:?RENEWED_LINEAGE is not set; certbot sets it for deploy hooks}"
19 +live_real="$(realpath -e -- "$LIVE_DIR")" || die "live directory $LIVE_DIR does not exist"
20 +real="$(realpath -e -- "$lineage")" || die "certificate directory $lineage does not exist"
21 +case $real in
22 +  "$live_real"/*/*) die "unexpected certificate directory: $lineage" ;;
23 +  "$live_real"/?*) name="${real##*/}" ;;
24 +  *) die "unexpected certificate directory: $lineage" ;;
25 +esac
26 +
27 +cert="$real/fullchain.pem"
28 +key="$real/privkey.pem"
29 +
30 +openssl x509 -in "$cert" -noout -checkend 86400 > /dev/null \
31 +  || die "$name: certificate is missing, unreadable or expires within a day"
32 +if [[ $(openssl x509 -in "$cert" -noout -pubkey | openssl sha256) != "$(openssl pkey -in "$key" -pubout | openssl sha256)" ]]; then
33 +  die "$name: the private key does not match the certificate"
34 +fi
35 +
36 +# Lines of TLS_COPIES: <certificate name> <target file> <uid>:<gid> [<systemd unit to reload>]
37 +units=()
38 +copy_for_services() {
39 +  local entry target owner unit
40 +  [ -f "$TLS_COPIES" ] || return 0
41 +  while read -r entry target owner unit || [ -n "$entry" ]; do
42 +    [[ -z $entry || $entry == \#* ]] && continue
43 +    [ "$entry" = "$name" ] || continue
44 +    [[ $target == /?* && $target != */ ]] || die "$TLS_COPIES: target must be an absolute file name: '$target'"
45 +    [[ $owner =~ ^[0-9]+:[0-9]+$ ]] || die "$TLS_COPIES: owner must be <uid>:<gid>: '$owner'"
46 +    [[ -z $unit || $unit =~ ^[A-Za-z0-9@._-]+\.service$ ]] || die "$TLS_COPIES: not a service unit: '$unit'"
47 +    copy_tmp="$(mktemp -- "$target.XXXXXX")"
48 +    cat -- "$cert" "$key" > "$copy_tmp"
49 +    chown -- "$owner" "$copy_tmp"
50 +    mv -f -- "$copy_tmp" "$target"
51 +    copy_tmp=""
52 +    log "$name: copied to $target for $owner"
53 +    [ -z "$unit" ] || units+=("$unit")
54 +  done < "$TLS_COPIES"
55 +}
56 +
57 +copy_for_services
58 +
59 +if ! nginx -t 2>&1 | logger -t "$TAG"; then
60 +  die "nginx configuration test failed, nginx keeps serving the previous certificate"
61 +fi
62  systemctl reload nginx
63 +log "$name: certificate checked, nginx reloaded"
64 +failed_units=()
65 +for unit in "${units[@]}"; do
66 +  if systemctl reload-or-restart -- "$unit"; then
67 +    log "$name: reloaded $unit"
68 +  else
69 +    failed_units+=("$unit")
70 +  fi
71 +done
72 +[ "${#failed_units[@]}" -eq 0 ] || die "$name: could not reload ${failed_units[*]}"
__old hunk__
-#!/bin/sh
-# certbot deploy hook: make nginx pick up renewed certificates.
 systemctl reload nginx


## File: 'deploy/certbot/install-hook.sh'

@@ -1,3 +1,16 @@ 
__new hunk__
1  #!/usr/bin/env bash
2 +# Installs the certbot deploy hook and, when missing, the list of certificate copies.
3  set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +hooks=/etc/letsencrypt/renewal-hooks/deploy
7 +
8 +[ "$(id -u)" -eq 0 ] || { echo "run as root" >&2; exit 1; }
9 +
10 +install -d -m 0755 "$hooks" /etc/shop
11 +install -m 0755 "$here/deploy-hook.sh" "$hooks/50-shop.sh"
12 +rm -f -- "$hooks/reload-nginx.sh"
13 +if [ ! -e /etc/shop/tls-copies ]; then
14 +  install -m 0644 "$here/tls-copies" /etc/shop/tls-copies
15 +fi
16 +echo "installed $hooks/50-shop.sh"
__old hunk__
 #!/usr/bin/env bash
 set -euo pipefail
-install -m 0755 "$(dirname "$0")/deploy-hook.sh" /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh


## File: 'deploy/certbot/test-deploy-hook.sh'

@@ -0,0 +1,111 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs deploy-hook.sh with throw-away certificates and fake nginx, systemctl, logger and chown.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "$work"' EXIT
8 +
9 +export CERTBOT_LIVE_DIR="$work/live"
10 +export TLS_COPIES="$work/tls-copies"
11 +export CALLS="$work/calls"
12 +mkdir -p "$work/bin" "$CERTBOT_LIVE_DIR" "$work/srv"
13 +
14 +for tool in nginx systemctl logger chown; do
15 +  cat > "$work/bin/$tool" <<'EOF'
16 +#!/usr/bin/env bash
17 +echo "${0##*/} $*" >> "$CALLS"
18 +if [ "${0##*/}" = nginx ] && [ -e "$CALLS.nginx-broken" ]; then
19 +  echo "nginx: [emerg] cannot load certificate" >&2
20 +  exit 1
21 +fi
22 +if [ "${0##*/}" = systemctl ] && [ "${3:-}" = broken.service ]; then
23 +  exit 1
24 +fi
25 +if [ "${0##*/}" = logger ] && [ "$#" -le 2 ]; then
26 +  cat > /dev/null
27 +fi
28 +EOF
29 +  chmod +x "$work/bin/$tool"
30 +done
31 +export PATH="$work/bin:$PATH"
32 +
33 +fail() {
34 +  echo "FAIL: $*" >&2
35 +  exit 1
36 +}
37 +
38 +certificate() { # <name> <days valid>
39 +  local dir="$CERTBOT_LIVE_DIR/$1"
40 +  mkdir -p "$dir"
41 +  openssl req -x509 -newkey rsa:2048 -nodes -subj "/CN=$1" -days "$2" \
42 +    -keyout "$dir/privkey.pem" -out "$dir/fullchain.pem" 2> /dev/null
43 +}
44 +
45 +hook() { # <lineage>
46 +  : > "$CALLS"
47 +  RENEWED_LINEAGE="$1" bash "$here/deploy-hook.sh" 2> /dev/null
48 +}
49 +
50 +called() { grep -q -- "^$1" "$CALLS"; }
51 +
52 +certificate shop.example.com 90
53 +certificate mail.example.com 90
54 +echo "# comment" > "$TLS_COPIES"
55 +echo "mail.example.com $work/srv/mail.pem 1001:1001 shop-mail.service" >> "$TLS_COPIES"
56 +
57 +hook "$CERTBOT_LIVE_DIR/shop.example.com" || fail "a valid certificate was refused"
58 +called "nginx -t" || fail "the nginx configuration was not tested"
59 +called "systemctl reload nginx" || fail "nginx was not reloaded"
60 +[ ! -e "$work/srv/mail.pem" ] || fail "a copy was made for another certificate"
61 +! called "systemctl reload-or-restart" || fail "a service of another certificate was reloaded"
62 +
63 +hook "$CERTBOT_LIVE_DIR/mail.example.com" || fail "a valid certificate with a copy was refused"
64 +[ "$(stat -c %a "$work/srv/mail.pem")" = 600 ] || fail "the copy is readable by others"
65 +cat "$CERTBOT_LIVE_DIR/mail.example.com/fullchain.pem" "$CERTBOT_LIVE_DIR/mail.example.com/privkey.pem" \
66 +  | cmp -s - "$work/srv/mail.pem" || fail "the copy does not hold the chain followed by the key"
67 +called "chown -- 1001:1001 $work/srv/mail.pem." || fail "the copy was not handed to its owner"
68 +[ -z "$(find "$work/srv" -name 'mail.pem.*')" ] || fail "a temporary copy was left behind"
69 +called "systemctl reload-or-restart -- shop-mail.service" || fail "the service of the copy was not reloaded"
70 +
71 +cp "$CERTBOT_LIVE_DIR/mail.example.com/privkey.pem" "$work/other.pem"
72 +certificate shop.example.com 90
73 +cp "$work/other.pem" "$CERTBOT_LIVE_DIR/shop.example.com/privkey.pem"
74 +if hook "$CERTBOT_LIVE_DIR/shop.example.com"; then fail "a key that does not match was accepted"; fi
75 +! called "systemctl" || fail "nginx was reloaded with a key that does not match"
76 +
77 +certificate shop.example.com 1
78 +if hook "$CERTBOT_LIVE_DIR/shop.example.com"; then fail "a certificate that expires within a day was accepted"; fi
79 +
80 +rm "$CERTBOT_LIVE_DIR/shop.example.com/privkey.pem"
81 +if hook "$CERTBOT_LIVE_DIR/shop.example.com"; then fail "a missing key was accepted"; fi
82 +
83 +certificate shop.example.com 90
84 +touch "$CALLS.nginx-broken"
85 +if hook "$CERTBOT_LIVE_DIR/shop.example.com"; then fail "a failed nginx -t was ignored"; fi
86 +! called "systemctl" || fail "nginx was reloaded after a failed configuration test"
87 +rm "$CALLS.nginx-broken"
88 +
89 +echo "mail.example.com relative/mail.pem 1001:1001" > "$TLS_COPIES"
90 +if hook "$CERTBOT_LIVE_DIR/mail.example.com"; then fail "a relative copy target was accepted"; fi
91 +echo "mail.example.com $work/srv/mail.pem mail" > "$TLS_COPIES"
92 +if hook "$CERTBOT_LIVE_DIR/mail.example.com"; then fail "an owner that is not <uid>:<gid> was accepted"; fi
93 +{
94 +  echo "mail.example.com $work/srv/first.pem 1001:1001 broken.service"
95 +  printf 'mail.example.com %s 1001:1001 other.service' "$work/srv/last.pem"
96 +} > "$TLS_COPIES"
97 +if hook "$CERTBOT_LIVE_DIR/mail.example.com"; then fail "a failed unit reload was ignored"; fi
98 +[ -f "$work/srv/last.pem" ] || fail "a last line without a newline was skipped"
99 +called "systemctl reload-or-restart -- other.service" || fail "a failed reload stopped the other reloads"
100 +echo "mail.example.com $work/srv/mail.pem 1001:1001 mail;reboot" > "$TLS_COPIES"
101 +if hook "$CERTBOT_LIVE_DIR/mail.example.com"; then fail "a unit name that is not a service was accepted"; fi
102 +[ -z "$(find "$work/srv" -name 'mail.pem.*')" ] || fail "a temporary copy was left behind after a refusal"
103 +
104 +mkdir -p "$work/elsewhere/live/shop.example.com"
105 +cp "$CERTBOT_LIVE_DIR/shop.example.com/"*.pem "$work/elsewhere/live/shop.example.com/"
106 +if hook "$work/elsewhere/live/shop.example.com"; then fail "a directory outside the live directory was accepted"; fi
107 +if hook "$CERTBOT_LIVE_DIR"; then fail "the live directory itself was accepted"; fi
108 +ln -s "$work/elsewhere/live/shop.example.com" "$CERTBOT_LIVE_DIR/sneaky"
109 +if hook "$CERTBOT_LIVE_DIR/sneaky"; then fail "a symlink leading out of the live directory was accepted"; fi
110 +if env -u RENEWED_LINEAGE bash "$here/deploy-hook.sh" 2> /dev/null; then fail "a run without RENEWED_LINEAGE succeeded"; fi
111 +echo "ok"


## File: 'docs/tls.md'

@@ -1,6 +1,42 @@
__new hunk__
1  # TLS certificates
2  
3  Certificates come from Let's Encrypt through certbot (HTTP-01, webroot `/var/www/acme`). certbot renews them twice
4 +a day when they are close to expiry and then runs its deploy hooks once per renewed certificate.
5  
6 +## Deploy hook
7 +
8 +`deploy/certbot/deploy-hook.sh` is installed as `/etc/letsencrypt/renewal-hooks/deploy/50-shop.sh`. certbot runs it
9 +as root with `RENEWED_LINEAGE` set to the live directory of the renewed certificate. The hook
10 +
11 +1. refuses a directory that is not directly inside `/etc/letsencrypt/live` (after resolving symbolic links),
12 +2. refuses a certificate that cannot be read or expires within a day, and a private key that does not belong to it,
13 +3. writes copies (certificate chain followed by the private key) for the services listed in `/etc/shop/tls-copies`;
14 +   each copy is created with mode 600 next to its target, handed to the listed `<uid>:<gid>` and moved into place in
15 +   one step, so a service never reads half a file,
16 +4. runs `nginx -t` (its output goes to syslog) and reloads nginx only when the test passes,
17 +5. then reloads (or restarts, when the unit cannot reload) the systemd unit named in the optional fourth column of
18 +   each copy that was written.
19 +
20 +A failed step stops the hook with status 1 and certbot reports the failed hook in its log:
21 +
22 +- a failed check (steps 1-2) leaves everything as it was,
23 +- a failed `nginx -t` leaves the copies of step 3 in place but reloads nothing, so nginx keeps serving the previous
24 +  certificate,
25 +- units that cannot be reloaded (step 5) are reported together after nginx and the other units were reloaded.
26 +
27 +The renewed certificate itself stays in place; fix the cause and run the hook by hand:
28 +
29 +    sudo RENEWED_LINEAGE=/etc/letsencrypt/live/<name> /etc/letsencrypt/renewal-hooks/deploy/50-shop.sh
30 +
31 +## Installation
32 +
33 +    sudo deploy/certbot/install-hook.sh
34 +
35 +It installs the hook, removes the old `reload-nginx.sh` hook and installs `deploy/certbot/tls-copies` as
36 +`/etc/shop/tls-copies` unless that file already exists.
37 +
38 +## Tests
39 +
40 +    bash deploy/certbot/test-deploy-hook.sh
41 +
42 +The test creates throw-away certificates with `openssl` and replaces nginx, systemctl, logger and chown with stubs.
__old hunk__
 # TLS certificates
 
 Certificates come from Let's Encrypt through certbot (HTTP-01, webroot `/var/www/acme`). certbot renews them twice
-a day when they are close to expiry and then runs `deploy/certbot/deploy-hook.sh`, which reloads nginx.
 
-Install the hook on a new host with `sudo deploy/certbot/install-hook.sh`.


## File: 'deploy/certbot/tls-copies'

@@ -0,0 +1,4 @@
__new hunk__
1 +# Copies of renewed certificates for services that cannot read /etc/letsencrypt.
2 +# <certificate name> <target file (certificate chain followed by the private key)> <uid>:<gid> [<unit to reload>]
3 +# Example:
4 +#   mail.shop.example.com /srv/mail/tls/mail.pem 1001:1001 shop-mail.service
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: deploy/certbot/test-deploy-hook.sh
lines: 80
header: Test Gap
content:
The preceding test regenerates `shop.example.com` with a 1-day validity and does not replace it before the key is removed. The hook therefore refuses the certificate at the expiry check whether or not `privkey.pem` exists, so "a missing key was accepted" passes without exercising the missing-key path. A regression in the key check would go unnoticed. Regenerate a 90-day certificate before removing the key.

--- R02 ---
file: deploy/certbot/deploy-hook.sh
lines: 47-50
header: Possible Bug
content:
The copy step runs under `set -e` before `nginx -t` and the nginx reload, and none of `mktemp`, `cat`, `chown` or `mv` is guarded. If an entry for the renewed certificate cannot be written (the target directory does not exist, the disk is full, `chown` fails), the hook exits right there. nginx is never reloaded, and the remaining entries and units are skipped. Only the raw tool message reaches stderr, with no `die` line in syslog. certbot runs the hook only when it renews, so a mistake in a side copy leaves nginx on the old certificate until someone reloads it by hand or the old certificate expires. The previous hook always reloaded nginx. Consider recording copy failures (as is done for `failed_units`) and reporting them at the end, or reloading nginx before the copy step.

--- R03 ---
file: deploy/certbot/deploy-hook.sh
lines: 47-50
header: Copy failure blocks reload
content:
`copy_for_services` runs before `nginx -t` and the nginx reload, and under `set -e` any failure in it (for example `mktemp` when the target directory does not exist or is not writable, or a failing `chown` or `mv`) aborts the whole hook. A typo in one `/etc/shop/tls-copies` line for a certificate then means that certificate is never loaded into nginx. nginx keeps serving the old certificate until it expires, even though the renewed certificate is valid. The docs only describe this "leaves everything as it was" behaviour for the checks, not for copy failures. Consider recording the failure, cleaning up the temp file, still reloading nginx, and reporting the failure at the end, as is already done for unit reloads.

=== END OF REMARKS ===
