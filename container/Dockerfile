# Sandbox for the agent factory: OpenCode server + LoopTroop in one container.
# It sees only ~/factory/repos (read-write), ~/factory/configs (read-only) and ~/factory/state/{looptroop,xdg-*}.
FROM looptroopai/looptroop:0.6.4
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python3-venv python3-pytest build-essential ripgrep jq less procps tini \
    && rm -rf /var/lib/apt/lists/*
# Azure CLI (Microsoft's apt repo for Debian 12). Login state: AZURE_CONFIG_DIR = state/azure (see run.sh)
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && mkdir -p /etc/apt/keyrings \
    && curl -sLS https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /etc/apt/keyrings/microsoft.gpg \
    && echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/microsoft.gpg] https://packages.microsoft.com/repos/azure-cli/ bookworm main" > /etc/apt/sources.list.d/azure-cli.list \
    && apt-get update && apt-get install -y --no-install-recommends azure-cli \
    && rm -rf /var/lib/apt/lists/* && az version
# OpenCode CLI (same version as on the host) and undici for the fetch-timeout preload
RUN npm install -g --no-fund --no-audit opencode-ai@1.19.6 undici@7 \
    && opencode --version
COPY entrypoint.sh /usr/local/bin/factory-entrypoint
COPY node-no-fetch-timeout.cjs /opt/factory/node-no-fetch-timeout.cjs
RUN chmod 755 /usr/local/bin/factory-entrypoint
USER node
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/factory-entrypoint"]
