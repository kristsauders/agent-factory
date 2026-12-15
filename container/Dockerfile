# Sandbox for the agent factory: OpenCode server + LoopTroop in one container.
# It sees only ~/factory/repos (read-write), ~/factory/configs (read-only) and ~/factory/state/{looptroop,xdg-*}.
# ares (N64 emulator, Dec 1, for the n64-planetarium smoke test): no Linux release binary, so build v148 from
# source in its own stage on the same base and copy the install across. CMake >= 3.28 comes from pip (bookworm has 3.25).
FROM looptroopai/looptroop:0.6.4 AS ares
USER root
ARG ARES_TAG=v148
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential git ca-certificates ninja-build pkg-config python3-pip \
      libsdl2-dev libgtk-3-dev libao-dev libopenal-dev libgl-dev libudev-dev libxrandr-dev libpulse-dev libasound2-dev \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir --break-system-packages "cmake>=3.28,<4.2"
RUN git clone --depth 1 --branch $ARES_TAG https://github.com/ares-emulator/ares.git /src/ares \
    && cd /src/ares \
    && cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DENABLE_CCACHE=OFF -DARES_BUILD_LOCAL=OFF \
         -DARES_CORES=n64 -DCMAKE_INSTALL_PREFIX=/opt/ares \
    && cmake --build build \
    && cmake --install build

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
# PyYAML is not astronomy: tests/test_spec_records.py parses the docs/specs records with it, and without it
# `make test` in repos/n64-planetarium dies at collection (found 2026-12-15 building the N64P-12 ROM).
RUN pip3 install --no-cache-dir --break-system-packages skyfield==1.49 numpy pytest-xdist ruff==0.14.5 pyyaml
# ares runtime (its N64 RDP is paraLLEl-RDP: needs Vulkan, here Mesa lavapipe) plus a headless display and screenshot tools for `make smoke`: run ares under Xvfb (Mesa llvmpipe for GL),
# grab the window with ImageMagick `import`, compare with `compare`/`convert`.
COPY --from=ares /opt/ares /opt/ares
RUN apt-get update && apt-get install -y --no-install-recommends \
      libsdl2-2.0-0 libgtk-3-0 libao4 libopenal1 libgl1 libopengl0 libglx0 libegl1 libgl1-mesa-dri libudev1 libxrandr2 libpulse0 libasound2 \
      xvfb xauth x11-utils xdotool imagemagick libvulkan1 mesa-vulkan-drivers vulkan-tools \
    && rm -rf /var/lib/apt/lists/*
RUN ln -sfn /opt/ares/bin/ares /usr/local/bin/ares
ENV PATH=/opt/ares/bin:$PATH
COPY entrypoint.sh /usr/local/bin/factory-entrypoint
COPY node-no-fetch-timeout.cjs /opt/factory/node-no-fetch-timeout.cjs
RUN chmod 755 /usr/local/bin/factory-entrypoint
USER node
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/factory-entrypoint"]
