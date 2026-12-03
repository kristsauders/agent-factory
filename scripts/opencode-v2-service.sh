#!/bin/bash
# Run the OpenCode 2 desktop app's shared background service (the one its desktop, terminal, web and mobile clients
# attach to), using the newest CLI the desktop app has installed. Bind address and port come from
# `opencode-cli service get` (set to 0.0.0.0:4098 on 2026-12-03). Started by configs/systemd/opencode-v2.service.
# If a server is already up (the desktop app starts its own when it opens first), wait and take over if it stops.
set -uo pipefail
port=4098
while :; do
  if ss -ltn "sport = :$port" | grep -q LISTEN; then sleep 30; continue; fi
  cli=$(ls -d "$HOME"/.config/ai.opencode.desktop/cli/*-x64/opencode-cli 2>/dev/null | sort -V | tail -n 1)
  [ -x "$cli" ] || { echo "no OpenCode desktop CLI under ~/.config/ai.opencode.desktop/cli" >&2; exit 1; }
  echo "starting $cli"
  "$cli" serve --service
  echo "server exited ($?); checking again in 15 s"; sleep 15
done
