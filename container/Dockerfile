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
# N64 homebrew toolchain (Nov 28, for repos/n64-planetarium): libdragon's prebuilt MIPS GCC, libdragon itself (preview
# branch, pinned) built and installed into N64_INST, its source kept in /opt/libdragon-src for agents to search, and
# the Python astronomy stack used for reference models.
ARG LIBDRAGON_SHA=39d0d6096130836a65710da6730290701d060272
RUN curl -fsSL -o /tmp/tc.deb https://github.com/DragonMinded/libdragon/releases/download/toolchain-continuous-prerelease/gcc-toolchain-mips64-x86_64.deb \
    && apt-get update && apt-get install -y --no-install-recommends /tmp/tc.deb git libpng-dev \
    && rm -rf /var/lib/apt/lists/* /tmp/tc.deb
ENV N64_INST=/opt/libdragon PATH=/opt/libdragon/bin:$PATH
RUN git clone --filter=blob:none https://github.com/DragonMinded/libdragon.git /opt/libdragon-src \
    && cd /opt/libdragon-src && git checkout -q $LIBDRAGON_SHA \
    && make -j"$(nproc)" install && make -j"$(nproc)" tools-install
RUN pip3 install --no-cache-dir --break-system-packages skyfield==1.49 numpy pytest-xdist ruff==0.14.5
COPY entrypoint.sh /usr/local/bin/factory-entrypoint
COPY node-no-fetch-timeout.cjs /opt/factory/node-no-fetch-timeout.cjs
RUN chmod 755 /usr/local/bin/factory-entrypoint
USER node
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/factory-entrypoint"]
