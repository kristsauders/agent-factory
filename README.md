# Local agent factory

Everything runs on this machine. Nothing is sent to a cloud model. All configs live in this folder, under git
(`git -C ~/factory log`). Models, binaries, state, secrets and repos are not tracked; see `.gitignore`.

```
RTX 3090 (CUDA0) + RTX 2070 SUPER (CUDA1)
   └─ llama.cpp llama-server  (one process per loaded model, started on demand)
        └─ llama-swap  127.0.0.1:9292   one OpenAI-compatible endpoint; the model name picks weights, context and GPUs
             └─ Docker container "factory-agents" (sandbox: sees only ~/factory/repos, configs read-only, its own state)
                  ├─ OpenCode server + web UI  :4096 (password)   agents: build, plan, reviewer, architect, deep-reader…
                  └─ LoopTroop  127.0.0.1:3000   council planning → beads → Ralph-loop execution in git worktrees
factory-watchdog.timer: every minute, nudges stalled sessions and stops LoopTroop if the disk runs low
```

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

All four start automatically at boot (user services, lingering is on). Loaded models unload after 30 idle minutes,
so the GPUs are free again for games. To free them right away: `curl -s -X POST 127.0.0.1:9292/api/models/unload`
(or the llama-swap UI), or stop llama-swap.

## Web UIs

| What | Address (home LAN or VPN) | Login |
|---|---|---|
| OpenCode web: chat with agents, watch every session | http://192.168.202.132:4096 | user `opencode`, password in `private/secrets.env` |
| LoopTroop: tickets, council, beads | https://192.168.202.132:8443 | bookmark https://192.168.202.132:8443/login (OpenCode user/password; signs you in even after restarts). Or a one-time link: `scripts/lt-link` |
| llama-swap: loaded models, logs, live activity | https://192.168.202.132:9443/ui | same user/password as OpenCode web |

The two HTTPS addresses use a self-signed certificate from Caddy (`factory-https.service`, `configs/Caddyfile`):
accept the browser warning once per device. LoopTroop only allows remote browsers over HTTPS
(`private/looptroop-remote.env`). Tailscale is optional; the scripts for it are in `scripts/`.

From the Mac over SSH, without Tailscale: `ssh -L 3000:127.0.0.1:3000 -L 4096:127.0.0.1:4096 -L 9292:127.0.0.1:9292 krists-auders@<this machine>`,
then open the `localhost` links on the Mac.

## Models (what agents ask for)

| Name | Weights | Context | GPUs | Speed (measured) | Use |
|---|---|---|---|---|---|
| `coder` | Qwen3.8-27B Q6_K + MTP | 128K | both | 39 tok/s (Nov 28 check) | spare; former implementer and council member (same family as `strata-flashnext`) |
| `coder-solo` | Qwen3.8-27B Q4_K_XL + MTP | 96K | 3090 | ~47 tok/s | worker that leaves the 2070S free for `helper` |
| `coder-long` | Qwen3.8-27B Q4_K_XL + MTP | 262K | both (nearly full) | ~50 @8K, ~25 @200K | only for huge contexts |
| `planner` | Qwen3.8-27B Q8_0 | 32K | both | ~20 tok/s | planning, max precision, xhigh reasoning |
| `reviewer` | Muse Glimmer 30B Q4_K_M + DFlash | 128K | 3090 | ~57–68 tok/s | spare; was the `reviewer` agent until Nov 29 |
| `helper` | Qwen3.5-9B Q4_K_XL | 64K | 2070S | ~56 tok/s | OpenCode titles, summaries and `explore`; stays loaded next to the Strata models |
| `bolt` | Nemotron 3.5 Bolt 74B-A9B (NVIDIA 2-bit 24GB build) + LiLiCorr drafter | 128K | both (85/15) | 84 tok/s | spare; second reviewer (NVIDIA family; left the council Nov 29) |
| `ornith35` | Ornith-1.5 35B-A3B Q6_K (Qwen3.5-based MoE) | 128K | both (auto-fit) | 101 tok/s, prompt ~2190 tok/s | council member; fallback implementer (was main implementer Nov 23–28) |
| `gptoss` | OpenAI gpt-oss-120b MXFP4, experts partly in RAM | 128K | both + RAM | 21 tok/s | retired Nov 28 (69.6% on the hard evals; timed out on sheet) |
| `ornith122` | Ornith-1.5 122B UD-Q2_K_XL, experts partly in RAM | 64K | both + RAM | 26 tok/s | retired Nov 28 (85% on the hard evals; timed out on sheet and depsolve) |
| `mistral4` | Mistral Small 4 119B-A6B Q3_K_XL, experts partly in RAM | 64K | both + RAM | ~20 tok/s | retired Nov 23 (26/31 on the ledger task; others 31/31) |
| `inkling` | Inkling 2 Mini Q8_K_XL (looped MoE), llama.cpp b12651 | 32K | both | ~15 tok/s, prompt ~280 tok/s: too slow for now | candidate; recheck when llama.cpp optimizes looped models |
| `strata-inkling` | Inkling 2 Mini SQ-20 on **Strata** (26B, 3.4B active) | 64K | 3090 | 62 tok/s | LoopTroop council member (Thinking Machines family); 98% on the hard evals in 40 min |
| `strata-flashnext` | Qwen3.8-Flash-Next 125B MoE (7.3B active) IQ3_XXS on **Strata**, DFlash2 drafter, experts in RAM | 128K | 3090 + RAM | 93 tok/s, prompt ~1500 tok/s | **main implementer** (LoopTroop + OpenCode `build`, `plan`, `general`) and LoopTroop chat since Nov 28; 99.7% on the hard evals in 52 min |
| `strata-hy4` | Tencent Hy4-Flash SQ-64 on **Strata** (156B, 12B active), Engram shard on SSD | 128K | 3090 + RAM | 11 tok/s | `architect` and `reviewer` agents (hard plans, second opinion, the one review per LoopTroop ticket, ~25 min); 100% on the hard evals but slow; uses most of the RAM while loaded |

Strata (github.com/Niko1221/Strata, MIT) is a second inference engine next to llama.cpp, installed in `~/.local/share/strata`
with its CLI at `~/.local/bin/strata` (models in `~/.local/share/strata/Strata-data`). It runs only its supported model
families. llama-swap starts it with `strata serve --profile launch-<name>`; the profiles come from
`strata launch --preset <name>` (settings in `~/.config/strata/profiles/`). Effort for Strata models is sent as a
top-level `reasoning_effort` (the `:low`…`:xhigh` suffixes do this). Setup logs: `logs/strata-setup-*.log`.
`strata-flashnext` uses the profile `launch-flashnext-128k`: a copy of the run config
`~/.local/state/strata/launch/flashnext.json` with `--max-context 131072` (`flashnext-128k.json`), registered with
`strata profile create --from-config <that file> launch-flashnext-128k`. Strata's profiles live outside this repo.

Details and raw numbers: `BENCHMARKS.md`. Which models may be loaded together: the `routing.matrix` in
`configs/llama-swap.yaml` (`helper` can stay loaded next to `reviewer`, `coder-solo` and the three Strata models;
the others run alone).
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

* **Permissions:** inside the sandbox container agents run without prompts (`OPENCODE_PERMISSION` in `container/run.sh`),
  except `sudo`, `git push` and web search, which are denied. On the host (`scripts/oc`) shell commands still ask.
* **Interactive:** OpenCode web → open a project folder under `~/factory/repos` → talk to `build` (or `plan`).
  `build` asks `architect` before big changes; it verifies with tests and lint and calls `reviewer` only when a
  review is asked for (Nov 29: per-task reviews cost ~2.5 h per LoopTroop ticket and rarely found more than minor
  issues; LoopTroop tickets now get one review task before the PR, done by `strata-hy4`). See `configs/opencode/AGENTS.md`.
* Every agent is told its own context and per-reply output limits (thinking counts toward the latter) through a table
  in `AGENTS.md`, so it plans briefly and works in steps instead of being cut off mid-plan. The table is generated:
  after changing any `limit` in `opencode.json`, run `scripts/sync_model_limits.py && docker restart factory-agents`.
* **Long unattended work:** LoopTroop → Add Project (a repo under `~/factory/repos` with a GitHub `origin`) →
  new ticket → answer the interview → approve PRD and beads → it codes overnight in worktrees → you review the PR.
  Since Nov 29: council = `strata-flashnext` (Qwen3.8) + `strata-inkling` (Thinking Machines) + `ornith35` (Ornith),
  quorum 2, 1 h per response (LoopTroop's maximum in the profile; a project override can go higher); implementer and
  chat = `strata-flashnext` (LoopTroop always includes the implementer in the council). Strata models run at their
  default effort (as in the evals). `bolt` and `reviewer` left the council on Nov 29: with five members the first
  real PRD step timed out (see the gotcha below). If `strata-flashnext` causes trouble, switch the implementer back to `ornith35` in the Configuration
  screen (and `build` in `opencode.json`).
  Why: the Nov 27–28 hard evals, summarised in `bench/SCORECARD.md` (rebuild with `scripts/build_scorecard.py`;
  speed checks with `scripts/speed_probe.py`). `strata-flashnext` scored 99.7% in 52 min for all three tasks,
  `coder` 99.3% in 155 min, `ornith35` 97.0% in 159 min. `gptoss` and `ornith122` were dropped (69.6%, 85.0%, timeouts).
  One run per model and task, so differences of a point or two may be noise.
  Model comparison: `bench/agentic-eval.jsonl` (`scripts/agentic_eval.py`; tasks ledger, tasksched, logstats in `evals/`) and `bench/review-eval.jsonl`.
  Those easy tasks are saturated (every main model scores 100%). Harder ones (Nov 27), scored by partial credit:
  `sheet` (spreadsheet engine: precedence, error propagation, cycles, 10K-cell chains, formula fill; 102 hidden tests),
  `depsolve` (semver ordering, npm-style ranges with the prerelease rule, backtracking resolver; 136 hidden tests) and
  `repair-billing` (`scripts/repair_eval.py`: fix 9 planted bugs from docstrings without breaking 18 tests of correct
  but odd-looking code; replaces the keyword-matched review test). Each has a reference solution in `evals/<task>/ref`
  that `scripts/verify_evals.py` checks against the hidden tests. Run them all with `scripts/run_hard_evals.sh`
  (hours; restarts factory-agents first). Finished work is moved to `eval-archive/`, out of the agents' reach.

## Gotchas found during setup (already handled)

* **5-minute cut-off in LoopTroop.** Node's built-in `fetch` aborts a request that has no response headers after
  300 s. LoopTroop waits for each model answer in one long request, so local models queued behind model swaps timed out
  ("OpenCode returned no prompt response … after 5.0m"). `scripts/node-no-fetch-timeout.cjs` is preloaded into
  LoopTroop (`NODE_OPTIONS` in `looptroop.service`) to lift that limit. LoopTroop's own phase timeouts (1 h, set in
  its profile) still apply.
* **Council members run in parallel; the GPUs do not.** llama-swap queues requests for models that cannot be
  loaded together and swaps between them, and it swaps after almost every turn: each member gets one turn, then the
  next model loads (10–35 s, about a minute for the Strata models) and re-reads its whole context. On Nov 28 the
  five-member council's first real PRD step made 28 model loads in 95 minutes and three members hit the 1 h
  response limit. Hence three members and quorum 2. For a big planning step, a project override
  (`PATCH /api/projects/:id` with `councilResponseTimeout`) can allow more time. A council member that loops
  or lags can be stopped once quorum is met (`POST /api/tickets/:id/council/members/stop`).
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

## The sandbox container (factory-agents)

OpenCode and LoopTroop run in the Docker container `factory-agents` (image built from `container/Dockerfile`,
started by `container/run.sh` via `factory-agents.service`). Inside it, paths mirror the host
(`/home/krists-auders/factory/...`) but only `repos/` (read-write), `configs/` (read-only) and `state/` exist; the
rest of your home, `~/.ssh`, keys and `private/` are not visible. It reaches llama-swap via the Docker bridge
(`172.17.0.1:9292`, served by Caddy). GitHub access uses your `gh` token from `private/container.env`
(regenerate with `printf 'GH_TOKEN=%s\n' "$(gh auth token)" > ~/factory/private/container.env`).
Rebuild after changing the Dockerfile: `bin/docker-cli/docker build -t factory-agents:1 container && systemctl --user restart factory-agents`.
The old native `opencode-web.service` / `looptroop.service` files are kept in `configs/systemd/` but disabled.
