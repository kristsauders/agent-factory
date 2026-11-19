#!/bin/sh
# One-time: install Tailscale and publish the factory UIs privately over HTTPS on your tailnet.
# Run in your own terminal:   sudo sh ~/factory/scripts/setup-tailscale.sh
# It prints a login link: open it, sign in to (or create) your Tailscale account, then install the Tailscale app on the
# iPhone/Mac with the same account. Nothing is exposed to the public internet (tailscale serve, not funnel).
set -eu
USER_NAME=${SUDO_USER:-$(logname)}
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

if ! command -v tailscale >/dev/null 2>&1; then
  # Official install script from tailscale.com (adds their apt repo and installs the package).
  curl -fsSL https://tailscale.com/install.sh | sh
fi
systemctl enable --now tailscaled
# --operator lets your normal user manage `tailscale serve` without sudo later.
tailscale up --operator="$USER_NAME" --ssh=false
echo
echo "Tailscale is up. Now tell Claude 'Tailscale is installed' and it will publish:"
echo "  https://<this-machine>.<tailnet>.ts.net        -> LoopTroop   (127.0.0.1:3000)"
echo "  https://<this-machine>.<tailnet>.ts.net:8443   -> OpenCode web (127.0.0.1:4096)"
echo "  https://<this-machine>.<tailnet>.ts.net:10000  -> llama-swap UI (127.0.0.1:9292)"
echo "Or do it yourself:  sh ~/factory/scripts/tailscale-serve.sh"
