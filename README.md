# Local agent factory

Everything runs on this machine. Nothing is sent to a cloud model. All configs live in this folder, under git
(`git -C ~/factory log`). Models, binaries, state, secrets and repos are not tracked; see `.gitignore`.

```
RTX 3090 (CUDA0) + RTX 2070 SUPER (CUDA1)
   └─ llama.cpp llama-server  (one process per loaded model, started on demand)
        └─ llama-swap  127.0.0.1:9292   one OpenAI-compatible endpoint; the model name picks weights, context and GPUs
             └─ OpenCode server + web UI  :4096 (password)   agents: build, plan, reviewer, architect, deep-reader…
                  └─ LoopTroop  127.0.0.1:3000   council planning → beads → Ralph-loop execution in git worktrees
factory-watchdog.timer: every minute, nudges stalled sessions and stops LoopTroop if the disk runs low
```

## Status and start/stop

```bash
systemctl --user status llama-swap opencode-web looptroop factory-watchdog.timer
systemctl --user restart llama-swap        # also: opencode-web, looptroop
systemctl --user stop looptroop opencode-web llama-swap   # stop everything (frees the GPUs)
journalctl --user -u llama-swap -f         # live logs (same for the other services)
curl -s 127.0.0.1:9292/running             # which models are loaded right now
nvidia-smi                                 # VRAM per GPU
tail -f ~/factory/logs/watchdog.log
```

All four start automatically at boot (user services, lingering is on). Loaded models unload after 30 idle minutes,
so the GPUs are free again for games. To free them right away: `curl -s -X POST 127.0.0.1:9292/api/models/unload`
(or the llama-swap UI), or stop llama-swap.

## Web UIs

| What | Local | Notes |
|---|---|---|
| llama-swap: models, logs, live activity | http://127.0.0.1:9292/ui | localhost only |
| OpenCode web: chat with agents, watch sessions | http://192.168.202.132:4096 | LAN, user `opencode`, password in `private/secrets.env` |
| LoopTroop: tickets, council, beads | http://127.0.0.1:3000 | sign-in link: `scripts/lt-link` |

From a phone or the Mac **at home** you can open OpenCode web on the LAN address now. For LoopTroop from other
devices, and for anything away from home, use Tailscale: run `sudo sh ~/factory/scripts/setup-tailscale.sh` once,
then `sh ~/factory/scripts/tailscale-serve.sh`. That gives private HTTPS links (LoopTroop only allows remote browsers
over HTTPS). Then switch OpenCode web to local-only by changing `--hostname 0.0.0.0` to `127.0.0.1` in
`configs/systemd/opencode-web.service`.

From the Mac over SSH, without Tailscale: `ssh -L 3000:127.0.0.1:3000 -L 4096:127.0.0.1:4096 -L 9292:127.0.0.1:9292 krists-auders@<this machine>`,
then open the `localhost` links on the Mac.

## Models (what agents ask for)

| Name | Weights | Context | GPUs | Speed (measured) | Use |
|---|---|---|---|---|---|
| `coder` | Qwen3.8-27B Q6_K + MTP | 128K | both | ~44 tok/s @8K, ~29 @100K | default worker |
| `coder-solo` | Qwen3.8-27B Q4_K_XL + MTP | 96K | 3090 | ~47 tok/s | worker that leaves the 2070S free for `helper` |
| `coder-long` | Qwen3.8-27B Q4_K_XL + MTP | 262K | both (nearly full) | ~50 @8K, ~25 @200K | only for huge contexts |
| `planner` | Qwen3.8-27B Q8_0 | 32K | both | ~20 tok/s | planning, max precision, xhigh reasoning |
| `reviewer` | Muse Glimmer 30B Q4_K_M + DFlash | 128K | 3090 | ~57–68 tok/s | independent reviewer (different family) |
| `helper` | Qwen3.5-9B Q4_K_XL | 64K | 2070S | ~56 tok/s | cheap lookups and summaries |

Details and raw numbers: `BENCHMARKS.md`. Which models may be loaded together: the `routing.matrix` in
`configs/llama-swap.yaml` (`reviewer` or `coder-solo` can share the machine with `helper`; the others run alone).
A swap takes about 10–35 s.

Reasoning effort: append `:low` `:medium` `:high` `:xhigh` to a name (`coder:xhigh`), or pick a variant in
OpenCode/LoopTroop. Defaults: workers `high`, planner and reviewer `xhigh`.

## Common changes

**Change an agent's model.** Edit `configs/opencode/opencode.json` (`model`, `agent.*.model`) or the agent file in
`configs/opencode/agent/*.md` (`model: local/<name>`), then `systemctl --user restart opencode-web`.
LoopTroop's models are set in its Configuration screen (current values: `configs/looptroop-profile.json`).

**Add a model.**
1. Add `"name": ["hf-org/repo", "file.gguf"]` to `configs/extra-models.json`, then run
   `python3 -I scripts/fetch_models.py name`. It resumes, and checks the file against the repo's SHA-256.
2. Benchmark it: `python3 -I scripts/bench.py my-test --ctx-points 8000,8000,60000 -- -m models/<repo>/<file> -c 65536 --device CUDA0 -np 1 -fa on -ngl 99 --jinja`
   (results are appended to `BENCHMARKS.md`).
3. Add an entry to `configs/llama-swap.yaml` (copy an existing one). It reloads automatically. Check with
   `bin/llama-swap/llama-swap -config configs/llama-swap.yaml -validate` and `python3 -I scripts/test_router.py <name>`.
4. Add it under `provider.local.models` in `configs/opencode/opencode.json` and restart `opencode-web`.

**Use the factory models in your own terminal:** `~/factory/scripts/oc` is OpenCode with this config
(for example `cd some/repo && ~/factory/scripts/oc`). Your personal `opencode` and its config are untouched.

**Upgrade llama.cpp:** download a newer `llama-bXXXXX-bin-ubuntu-cuda-12.8-x64.tar.gz` and its `cudart-…` file from
github.com/ggml-org/llama.cpp/releases into `bin/llama.cpp/`. Extract both into one folder, point the `current` symlink at it,
run `scripts/test_router.py`, and keep the old folder until it passes. Use the CUDA 12.8 build: driver 580 supports CUDA ≤ 13.0.

## Using it

* **Interactive:** OpenCode web → open a project folder under `~/factory/repos` → talk to `build` (or `plan`).
  `build` asks `architect` before big changes and `reviewer` before finishing (see `configs/opencode/AGENTS.md`).
* **Long unattended work:** LoopTroop → Add Project (a repo under `~/factory/repos` with a GitHub `origin`) →
  new ticket → answer the interview → approve PRD and beads → it codes overnight in worktrees → you review the PR.
  Council = `coder` + `reviewer` + `planner`; implementer = `coder`.

## Gotchas found during setup (already handled)

* **5-minute cut-off in LoopTroop.** Node's built-in `fetch` aborts a request that has no response headers after
  300 s. LoopTroop waits for each model answer in one long request, so local models queued behind model swaps timed out
  ("OpenCode returned no prompt response … after 5.0m"). `scripts/node-no-fetch-timeout.cjs` is preloaded into
  LoopTroop (`NODE_OPTIONS` in `looptroop.service`) to lift that limit. LoopTroop's own phase timeouts (1 h, set in
  its profile) still apply.
* **Council members run in parallel; the GPUs do not.** llama-swap queues requests for models that cannot be
  loaded together and swaps between them. Expect each council step to take the sum of the members' times plus
  10–35 s per swap. If planning feels too slow, drop `planner` from the council (Configuration screen).
  `coder` + `reviewer` is still a real two-family council.
* **Ollama is still installed and listening on :11434.** If something loads an Ollama model while the factory runs,
  both compete for VRAM and a load can fail out-of-memory. Stop it while the factory works overnight if that happens:
  `sudo systemctl stop ollama`.
* The `opencode run` CLI without `--attach` sometimes hung at startup here. Use the server instead:
  `scripts/oc run --attach http://127.0.0.1:4096 --dir <repo> "task"` (needs `OPENCODE_SERVER_PASSWORD`
  from `private/secrets.env` in the environment).

## Safety notes

* LoopTroop runs OpenCode **without permission prompts** (its design) as your user. Worktrees protect the repo,
  not the machine: an agent could read anything your account can read (e.g. `~/openrouter_key`, `~/.ssh`) or
  break things. Sandboxing options (each needs one `sudo` step):
  1. **Container (preferred).** Fix Docker first: after a snap refresh, AppArmor blocks the snap `dockerd` from DNS
     (`apparmor="DENIED" … profile="snap.docker.dockerd" … faddr=127.0.0.53`). This also breaks image pulls and
     probably the restarting `openclaw` container. Usually fixed by `sudo snap restart docker`. Then OpenCode and
     LoopTroop can move into a container that only sees `~/factory/repos`.
  2. **A separate Linux user** `factory` that owns the repos and runs OpenCode and LoopTroop. Your home is mode 750,
     so it can't read your files.
  3. Rootless Podman (`sudo apt install podman`), same idea as 1.
  User-level sandboxing without sudo (systemd `ProtectHome`, bubblewrap) does not work here:
  `kernel.apparmor_restrict_unprivileged_userns=1`.
* Agents never push. LoopTroop opens a PR only at its final human-approved step and uses your `gh` login.
* `private/` holds the passwords (mode 600). Do not commit or share it.
