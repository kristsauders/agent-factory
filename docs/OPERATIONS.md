# Operations runbook

The machine-level how-to for the factory: services, web UIs, model changes, the
gotchas found during setup, and the safety notes. What the factory is and why it is
shaped this way: [../README.md](../README.md). The decision log (why each model is in,
out or re-wired): [../notes/](../notes/).

Placeholder note: addresses below are written as `<this-machine-ip>`; the live value
of this machine is in `configs/Caddyfile`.

## Status and start/stop

```bash
systemctl --user status llama-swap factory-agents factory-https factory-watchdog.timer
systemctl --user restart llama-swap        # also: factory-agents (OpenCode + LoopTroop container), factory-https
game-mode on / game-mode off              # pause everything and free the GPUs (for games), then resume
journalctl --user -u llama-swap -f         # live logs; container: bin/docker-cli/docker logs -f factory-agents
curl -s 127.0.0.1:9292/running             # which models are loaded right now
nvidia-smi                                 # VRAM per GPU
tail -f ~/factory/logs/watchdog.log
```

All four start automatically at boot (user services, lingering is on). Loaded models
unload after 30 idle minutes, so the GPUs are free again for games. To free them right
away: `curl -s -X POST 127.0.0.1:9292/api/models/unload` (or the llama-swap UI), or
stop llama-swap.

## Web UIs

| What | Address (home LAN or VPN) | Login |
|---|---|---|
| OpenCode web: chat with agents, watch every session | http://<this-machine-ip>:4096 | user `opencode`, password in `private/secrets.env` |
| LoopTroop: tickets, council, beads | https://<this-machine-ip>:8443 | bookmark https://<this-machine-ip>:8443/login (OpenCode user/password; signs you in even after restarts). Or a one-time link: `scripts/lt-link` |
| llama-swap: loaded models, logs, live activity | https://<this-machine-ip>:9443/ui | same user/password as OpenCode web |

The two HTTPS addresses use a self-signed certificate from Caddy
(`factory-https.service`, `configs/Caddyfile`): accept the browser warning once per
device. LoopTroop only allows remote browsers over HTTPS
(`private/looptroop-remote.env`). Tailscale is optional; the scripts for it are in
`scripts/`.

From another machine over SSH, without Tailscale:
`ssh -L 3000:127.0.0.1:3000 -L 4096:127.0.0.1:4096 -L 9292:127.0.0.1:9292 <your-user>@<this machine>`,
then open the `localhost` links there.

## Common changes

**Change an agent's model.** Edit `configs/opencode/opencode.json` (`model`,
`agent.*.model`) or the agent file in `configs/opencode/agent/*.md`
(`model: local/<name>`), then `systemctl --user restart opencode-web`. LoopTroop's
models are set in its Configuration screen (current values:
`configs/looptroop-profile.json`).

**Add a model.**
1. Add `"name": ["hf-org/repo", "file.gguf"]` to `configs/extra-models.json`, then run
   `python3 -I scripts/fetch_models.py name`. It resumes, and checks the file against
   the repo's SHA-256.
2. Benchmark it: `python3 -I scripts/bench.py my-test --ctx-points 8000,8000,60000 -- -m models/<repo>/<file> -c 65536 --device CUDA0 -np 1 -fa on -ngl 99 --jinja`
   (results are appended to `BENCHMARKS.md`).
3. Add an entry to `configs/llama-swap.yaml` (copy an existing one). It reloads
   automatically. Check with `bin/llama-swap/llama-swap -config configs/llama-swap.yaml -validate`
   and `python3 -I scripts/test_router.py <name>`.
4. Add it under `provider.local.models` in `configs/opencode/opencode.json` and
   restart `opencode-web`.

**Use the factory models in your own terminal:** `~/factory/scripts/oc` is OpenCode
with this config (for example `cd some/repo && ~/factory/scripts/oc`). Your personal
`opencode` and its config are untouched.

**Upgrade llama.cpp:** download a newer `llama-bXXXXX-bin-ubuntu-cuda-12.8-x64.tar.gz`
and its `cudart-…` file from github.com/ggml-org/llama.cpp/releases into
`bin/llama.cpp/`. Extract both into one folder, point the `current` symlink at it, run
`scripts/test_router.py`, and keep the old folder until it passes. Use the CUDA 12.8
build: driver 580 supports CUDA ≤ 13.0.

## Using it

* **Permissions:** inside the sandbox container agents run without prompts
  (`OPENCODE_PERMISSION` in `container/run.sh`), except `sudo`, `git push` and web
  search, which are denied. On the host (`scripts/oc`) shell commands still ask.
* **Interactive:** OpenCode web → open a project folder under `~/factory/repos` → talk
  to `build` (or `plan`). `build` asks `architect` before big changes; it verifies with
  tests and lint and calls `reviewer` only when a review is asked for (per-task reviews
  cost ~2.5 h per LoopTroop ticket and rarely found more than minor issues; LoopTroop
  tickets now get one review task before the PR, done by `strata-hy4`). See
  `configs/opencode/AGENTS.md`.
* Every agent is told its own context and per-reply output limits (thinking counts
  toward the latter) through a table in `AGENTS.md`, so it plans briefly and works in
  steps instead of being cut off mid-plan. The table is generated: after changing any
  `limit` in `opencode.json`, run `scripts/sync_model_limits.py && docker restart
  factory-agents`.
* **Long unattended work:** LoopTroop → Add Project (a repo under `~/factory/repos`
  with a GitHub `origin`) → new ticket → answer the interview → approve PRD and beads →
  it codes overnight in worktrees → you review the PR. Council = `strata-flashnext` +
  `strata-inkling` + `ornith35`, quorum 2, 1 h per response (LoopTroop's maximum in the
  profile; a project override can go higher); implementer and chat =
  `strata-flashnext` (LoopTroop always includes the implementer in the council). If
  `strata-flashnext` causes trouble, switch the implementer back to `ornith35` in the
  Configuration screen (and `build` in `opencode.json`).

## Gotchas found during setup (already handled)

* **5-minute cut-off in LoopTroop.** Node's built-in `fetch` aborts a request that has
  no response headers after 300 s. LoopTroop waits for each model answer in one long
  request, so local models queued behind model swaps timed out ("OpenCode returned no
  prompt response … after 5.0m"). `scripts/node-no-fetch-timeout.cjs` is preloaded into
  LoopTroop (`NODE_OPTIONS` in `looptroop.service`) to lift that limit. LoopTroop's own
  phase timeouts (1 h, set in its profile) still apply.
* **Council members run in parallel; the GPUs do not.** llama-swap queues requests for
  models that cannot be loaded together and swaps between them, and it swaps after
  almost every turn: each member gets one turn, then the next model loads (10–35 s,
  about a minute for the Strata models) and re-reads its whole context. A five-member
  council once made 28 model loads in 95 minutes and three members hit the 1 h response
  limit. Hence three members and quorum 2. For a big planning step, a project override
  (`PATCH /api/projects/:id` with `councilResponseTimeout`) can allow more time. A
  council member that loops or lags can be stopped once quorum is met
  (`POST /api/tickets/:id/council/members/stop`).
* **Ollama is still installed and listening on :11434.** If something loads an Ollama
  model while the factory runs, both compete for VRAM and a load can fail
  out-of-memory. Stop it while the factory works overnight if that happens:
  `sudo systemctl stop ollama`.
* The `opencode run` CLI without `--attach` sometimes hung at startup here. Use the
  server instead: `scripts/oc run --attach http://127.0.0.1:4096 --dir <repo> "task"`
  (needs `OPENCODE_SERVER_PASSWORD` from `private/secrets.env` in the environment).

## Safety notes

* LoopTroop runs OpenCode **without permission prompts** (its design) as your user.
  Worktrees protect the repo, not the machine: an agent could read anything your
  account can read (e.g. `~/.ssh`) or break things. That is why the sandbox container
  exists; alternatives that also work: a separate Linux user `factory` that owns the
  repos (with your home at mode 750 so it can't read your files), or rootless Podman
  with the same idea as the container. User-level sandboxing without sudo (systemd
  `ProtectHome`, bubblewrap) needs `kernel.apparmor_restrict_unprivileged_userns=0`
  here, which is left at 1.
* Agents never push. LoopTroop opens a PR only at its final human-approved step and
  uses your `gh` login.
* `private/` holds the passwords (mode 600). Do not commit or share it.

## The sandbox container (factory-agents)

OpenCode and LoopTroop run in the Docker container `factory-agents` (image built from
`container/Dockerfile`, started by `container/run.sh` via `factory-agents.service`).
Inside it, paths mirror the host (`~/factory/...`) but only `repos/` (read-write),
`configs/` (read-only) and `state/` exist; the rest of your home, `~/.ssh`, keys and
`private/` are not visible. It reaches llama-swap via the Docker bridge
(`172.17.0.1:9292`, served by Caddy). GitHub access uses your `gh` token from
`private/container.env` (regenerate with
`printf 'GH_TOKEN=%s\n' "$(gh auth token)" > ~/factory/private/container.env`).
Rebuild after changing the Dockerfile:
`bin/docker-cli/docker build -t factory-agents:1 container && systemctl --user restart factory-agents`.
The old native `opencode-web.service` / `looptroop.service` files are kept in
`configs/systemd/` but disabled.