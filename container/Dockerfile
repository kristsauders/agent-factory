# Sandbox for the agent factory: OpenCode server + LoopTroop in one container.
# It sees only ~/factory/repos (read-write), ~/factory/configs (read-only) and ~/factory/state/{looptroop,xdg-*}.
FROM looptroopai/looptroop:0.6.4
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python3-venv python3-pytest build-essential ripgrep jq less procps tini \
    && rm -rf /var/lib/apt/lists/*
# OpenCode CLI (same version as on the host) and undici for the fetch-timeout preload
RUN npm install -g --no-fund --no-audit opencode-ai@1.19.6 undici@7 \
    && opencode --version
COPY entrypoint.sh /usr/local/bin/factory-entrypoint
COPY node-no-fetch-timeout.cjs /opt/factory/node-no-fetch-timeout.cjs
RUN chmod 755 /usr/local/bin/factory-entrypoint
USER node
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/factory-entrypoint"]
