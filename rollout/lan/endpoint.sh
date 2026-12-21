#!/usr/bin/env bash
# The HTTPS endpoint of the model host: an nginx vhost on port 443 in front of the dispatcher, for the runners of your network.
# Run as root; safe to run again. Settings: rollout/site.env (see site.env.example). You provide the certificate and renew it.
# `bash rollout/lan/endpoint.sh --render DIR` only writes the vhost to DIR (no root, nothing installed).
#   sudo bash rollout/lan/endpoint.sh
#   sudo bash rollout/lan/endpoint.sh --rollback
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
. "$here/site.sh"
if [ "${1:-}" = "--render" ]; then
  [ -n "${2:-}" ] || { echo "usage: $0 --render DIR" >&2; exit 2; }
  exec python3 -I -B "$here/render.py" "$2" vhost
fi
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
need QODO_HOSTNAME
name=$QODO_HOSTNAME
ngx=${NGINX_BIN:-nginx}
service=${NGINX_SERVICE:-nginx}
vhost=${NGINX_CONF_DIR:-/etc/nginx/conf.d}/$name.conf
logs=${NGINX_LOG_DIR:-/var/log/nginx}
unit=qodo-endpoint-address.service

if [ "${1:-}" = "--rollback" ]; then
  rm -f -- "${vhost:?}"
  "$ngx" -t -q && systemctl reload "$service"
  systemctl disable --now "$unit" 2>/dev/null || true
  echo "rolled back: vhost removed, address service stopped (certificate files kept)"
  exit 0
fi

need QODO_ENDPOINT_ADDR QODO_ALLOWED_NET QODO_TLS_CERT QODO_TLS_KEY
addr=$QODO_ENDPOINT_ADDR
[ -s "$QODO_TLS_CERT" ] && [ -s "$QODO_TLS_KEY" ] || { echo "no certificate or key: $QODO_TLS_CERT, $QODO_TLS_KEY" >&2; exit 1; }
case "$addr" in
  *:*) listen_ip="[$addr]"; prefix=64; nonlocal=net.ipv6.ip_nonlocal_bind; family=-6 ;;
  *) listen_ip="$addr"; prefix=32; nonlocal=net.ipv4.ip_nonlocal_bind; family=-4 ;;
esac
version=$("$ngx" -v 2>&1 | sed -n 's#.*nginx/\([0-9.]*\).*#\1#p')
NGINX_OLD_HTTP2=no
[ -n "$version" ] && [ "$(printf '%s\n1.25.1\n' "$version" | sort -V | head -n1)" != 1.25.1 ] && NGINX_OLD_HTTP2=yes
export NGINX_OLD_HTTP2

if [ -n "${QODO_ENDPOINT_DEV:-}" ]; then
  # nginx may start before the address is there.
  printf '%s=1\n' "$nonlocal" > /etc/sysctl.d/90-qodo-endpoint.conf
  sysctl -q -w "$nonlocal=1"
  # preferred_lft 0 (IPv6): the address is only listened on, never used as the source of outgoing connections.
  extra=""
  [ "$family" = -6 ] && extra=" preferred_lft 0"
  cat > "/etc/systemd/system/$unit" <<UNIT
[Unit]
Description=Address of $name
After=network-online.target
Wants=network-online.target
Before=$service.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/ip $family addr replace $addr/$prefix dev $QODO_ENDPOINT_DEV$extra
ExecStop=-/usr/sbin/ip $family addr del $addr/$prefix dev $QODO_ENDPOINT_DEV

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable --now "$unit"
fi

out=$(mktemp -d)
python3 -I -B "$here/render.py" "$out" vhost
# The vhost of an earlier run (a file or a link) is kept aside and put back if nginx refuses the new configuration.
had=no
if [ -e "$vhost" ]; then cp -P -- "$vhost" "$out/previous"; had=yes; fi
install -m 644 "$out/vhost.conf" "$vhost"
if ! "$ngx" -t -q; then
  rm -f -- "${vhost:?}"
  [ "$had" = no ] || cp -P -- "$out/previous" "$vhost"
  rm -rf -- "${out:?}"
  echo "nginx refused the configuration: the vhost is as it was before this run" >&2
  exit 1
fi
rm -rf -- "${out:?}"
systemctl reload "$service"
sleep 2
code=$(curl -s -o /dev/null -w '%{http_code}' -m 10 -k --resolve "$name:443:$listen_ip" "https://$name/v1/models" 2>/dev/null || true)
[ "$code" = 401 ] || { echo "expected 401 without a key from https://$name/v1/models, got $code" >&2; exit 1; }
echo "OK: https://$name answers on $addr (401 without a key, as it should)"
