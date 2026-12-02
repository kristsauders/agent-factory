#!/bin/sh
# Runs the factory container in the foreground (used by factory-agents.service).
# Inside, paths mirror the host (/home/krists-auders/factory/...) because LoopTroop hands OpenCode absolute worktree paths.
set -eu
F="$HOME/factory"
D="$F/bin/docker-cli/docker"
mkdir -p "$F/state/gh" "$F/state/azure"
"$D" rm -f factory-agents >/dev/null 2>&1 || true
ENVFILES="--env-file $F/private/secrets.env --env-file $F/private/looptroop-remote.env"
[ -f "$F/private/container.env" ] && ENVFILES="$ENVFILES --env-file $F/private/container.env"
exec "$D" run --rm --name factory-agents --init \
  --tmpfs "$HOME:uid=1000,gid=1000,mode=0755" \
  -v "$F/repos:$F/repos" \
  -v "$F/configs:$F/configs:ro" \
  -v "$F/state/looptroop:$F/state/looptroop" \
  -v "$F/state/xdg-config:$F/state/xdg-config" \
  -v "$F/state/xdg-data:$F/state/xdg-data" \
  -v "$F/state/xdg-state:$F/state/xdg-state" \
  -v "$F/state/xdg-cache:$F/state/xdg-cache" \
  -v "$F/state/gh:$F/state/gh" \
  -v "$F/state/azure:$F/state/azure" \
  $ENVFILES \
  -e HOME="$HOME" \
  -e XDG_CONFIG_HOME="$F/state/xdg-config" -e XDG_DATA_HOME="$F/state/xdg-data" \
  -e XDG_STATE_HOME="$F/state/xdg-state" -e XDG_CACHE_HOME="$F/state/xdg-cache" \
  -e AZURE_CONFIG_DIR="$F/state/azure" -e AZURE_CORE_COLLECT_TELEMETRY=no \
  -e GH_CONFIG_DIR="$F/state/gh" -e npm_config_cache=/tmp/npm \
  -e OPENCODE_CONFIG_DIR="$F/configs/opencode" -e OPENCODE_CONFIG="$F/configs/opencode/opencode.json" \
  -e OPENCODE_DISABLE_AUTOUPDATE=1 \
  -e 'OPENCODE_PERMISSION={"*":"allow","edit":"allow","read":"allow","external_directory":"allow","webfetch":"allow","websearch":"deny","doom_loop":"allow","bash":{"*":"allow","sudo *":"deny","git push*":"deny","rm -rf /*":"deny"}}' \
  -e FACTORY_LLAMA_SWAP_URL=http://172.17.0.1:9292/v1 \
  -e LOOPTROOP_CONFIG_DIR="$F/state/looptroop" \
  -e LOOPTROOP_OPENCODE_BASE_URL=http://127.0.0.1:4096 \
  -e LOOPTROOP_BACKEND_HOST=0.0.0.0 \
  -e NODE_OPTIONS=--require=/opt/factory/node-no-fetch-timeout.cjs \
  -e GIT_AUTHOR_NAME="Local agent factory" -e GIT_AUTHOR_EMAIL=factory@localhost \
  -e GIT_COMMITTER_NAME="Local agent factory" -e GIT_COMMITTER_EMAIL=factory@localhost \
  -e GIT_CONFIG_COUNT=2 \
  -e GIT_CONFIG_KEY_0=credential.https://github.com.helper -e "GIT_CONFIG_VALUE_0=!gh auth git-credential" \
  -e GIT_CONFIG_KEY_1=safe.directory -e GIT_CONFIG_VALUE_1='*' \
  -p 127.0.0.1:3000:3000 \
  -p 0.0.0.0:4096:4096 \
  -w "$F/repos" \
  factory-agents:3
