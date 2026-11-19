#!/bin/sh
# Publish the factory UIs on the tailnet over HTTPS (needs setup-tailscale.sh once; no sudo after that).
# Also switches LoopTroop to remote-browser mode, which requires exactly this HTTPS origin.
set -eu
DNS=$(tailscale status --json | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
tailscale serve --bg --https=443   http://127.0.0.1:3000
tailscale serve --bg --https=8443  http://127.0.0.1:4096
tailscale serve --bg --https=10000 http://127.0.0.1:9292
tailscale serve status

# LoopTroop: allow the HTTPS origin (it still binds 127.0.0.1; tailscale serve proxies to it).
ENV="$HOME/factory/private/looptroop-remote.env"
umask 077
TOKEN=$(python3 -I -c 'import secrets; print(secrets.token_hex(32))')
printf 'LOOPTROOP_ALLOW_REMOTE_API=1\nLOOPTROOP_BACKEND_HOST=127.0.0.1\nLOOPTROOP_API_TOKEN=%s\nLOOPTROOP_PUBLIC_ORIGIN=https://%s\n' "$TOKEN" "$DNS" > "$ENV"
mkdir -p "$HOME/.config/systemd/user/looptroop.service.d"
printf '[Service]\nEnvironmentFile=%s\n' "$ENV" > "$HOME/.config/systemd/user/looptroop.service.d/remote.conf"
systemctl --user daemon-reload
systemctl --user restart looptroop.service
echo
echo "LoopTroop:     https://$DNS"
echo "OpenCode web:  https://$DNS:8443   (user: opencode, password: see ~/factory/private/secrets.env)"
echo "llama-swap UI: https://$DNS:10000/ui"
echo "Sign in to LoopTroop on a new device with:  ~/factory/scripts/lt-link"
