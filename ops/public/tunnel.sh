#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$HOME/apps/onlynaiwas-public"
auth="$PWD/run/auth"
cert="$auth/.cloudflared/cert.pem"
credentials="$PWD/tunnel.json"
tunnel_id() {
    python3 -c 'import uuid,json;print(uuid.UUID(json.load(open("tunnel.json"))["TunnelID"]))'
}
render() {
    cat <<EOF
tunnel: $1
credentials-file: $credentials
protocol: http2
edge-ip-version: "4"
ingress:
  - hostname: onlynaiwas.top
    service: http://127.0.0.1:18088
  - hostname: www.onlynaiwas.top
    service: http://127.0.0.1:18088
  - service: http_status:404
EOF
}
case "${1:-status}" in
  enable)
    exec 9>run/enable.lock
    flock -n 9 || { echo "Setup already running"; exit 1; }
    curl --noproxy '*' -fsS --max-time 10 -H 'Host: onlynaiwas.top' -H 'X-Forwarded-Proto: https' http://127.0.0.1:18088/api/health |
      python3 -c 'import sys,json;sys.exit(json.load(sys.stdin).get("ok") is not True)'
    if [[ -s "$credentials" && -s tunnel.yml ]]; then
      id=$(tunnel_id)
      if [[ -e "run/$id-onlynaiwas.top.routed" && -e "run/$id-www.onlynaiwas.top.routed" ]]; then
        bash ops/public/tunnel.sh start
        exit 0
      fi
    fi
    bash ops/public/tunnel.sh login
    bash ops/public/tunnel.sh connect
    ;;
  login)
    mkdir -p "$auth"
    test ! -s "$cert" || exit 0
    HOME="$auth" BROWSER=/bin/false ./cloudflared tunnel login
    ;;
  check)
    tmp=$(mktemp --suffix=.yml run/check.XXXXXX)
    trap 'rm -f -- "$tmp"' EXIT
    render 00000000-0000-0000-0000-000000000000 >"$tmp"
    ./cloudflared tunnel --config "$tmp" ingress validate
    for name in onlynaiwas.top www.onlynaiwas.top unused.invalid; do
      ./cloudflared tunnel --config "$tmp" ingress rule "https://$name/api/health"
    done
    ;;
  connect)
    test -s "$cert" || { echo "Run tunnel.sh login first"; exit 1; }
    if [[ ! -e "$credentials" ]]; then
      ./cloudflared tunnel --origincert "$cert" create --credentials-file "$credentials" onlynaiwas-3080
    fi
    chmod 600 "$credentials"
    id=$(tunnel_id)
    render "$id" > tunnel.next.yml
    ./cloudflared tunnel --config "$PWD/tunnel.next.yml" ingress validate
    mv tunnel.next.yml tunnel.yml
    systemctl --user enable --now onlynaiwas-cloudflared
    for name in onlynaiwas.top www.onlynaiwas.top; do
      if [[ ! -e "run/$id-$name.routed" ]]; then
        ./cloudflared tunnel --origincert "$cert" route dns "$id" "$name"
        touch "run/$id-$name.routed"
      fi
    done
    rm -f -- "$cert"
    ;;
  stop) systemctl --user disable --now onlynaiwas-cloudflared ;;
  start) test -s tunnel.yml && systemctl --user enable --now onlynaiwas-cloudflared ;;
  status) systemctl --user is-active onlynaiwas-public onlynaiwas-cloudflared ;;
  *) exit 2 ;;
esac
