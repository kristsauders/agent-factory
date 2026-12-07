# Local agent factory

A self-hosted "agent factory" on one machine and two consumer GPUs (RTX 3090 +
RTX 2070 SUPER). Local models serve through llama-swap and
[Strata](https://github.com/Niko1221/Strata) behind a single OpenAI-compatible endpoint;
two agent runtimes drive them — OpenCode for interactive work, LoopTroop for the
overnight ticket→PR pipeline — inside a Docker sandbox. Nothing is sent to a cloud
model. The repo holds every config and script; models, binaries, state, secrets and
the working repos are not tracked (see `.gitignore`).

```
RTX 3090 (CUDA0) + RTX 2070 SUPER (CUDA1)
   └─ llama.cpp llama-server  (one process per loaded model, started on demand)
        └─ llama-swap  127.0.0.1:9292   one OpenAI-compatible endpoint; the model name picks weights, context and GPUs
             └─ Docker container "factory-agents" (sandbox: sees only ~/factory/repos, configs read-only, its own state)
                  ├─ OpenCode server + web UI  :4096 (password)   agents: build, plan, reviewer, architect, deep-reader…
                  └─ LoopTroop  127.0.0.1:3000   council planning → beads → Ralph-loop execution in git worktrees
factory-watchdog.timer: every minute, nudges stalled sessions and stops LoopTroop if the disk runs low
```

## What's in the box

| Path | What it is |
|---|---|
| `configs/llama-swap.yaml` | the model entries: weights, context, GPU split, which models may be loaded together |
| `configs/opencode/` | the sandboxed OpenCode: server config, agent files, and the AGENTS.md every agent reads |
| `configs/opencode-host/AGENTS.md` | rules for the OpenCode session that runs on the host instead of in the sandbox |
| `configs/looptroop-templates/` | LoopTroop prompt overrides (a lean set, plus the originals it replaced) and the gardening-ticket template |
| `docs/LOOPTROOP-PROCESS.md` | How tickets move through LoopTroop: gate rules, PRD size, interviews, gardening, lessons |
| `configs/strata/` | Strata run configs for the Strata-engine models |
| `configs/systemd/` | the user units: llama-swap, the container, Caddy TLS, watchdog |
| `container/` | Dockerfile + run.sh for the `factory-agents` sandbox |
| `scripts/` | model fetch/benchmark, eval drivers, watchdog, Tailscale setup, day-to-day helpers |
| `evals/` | the coding evals models are scored on, with reference solutions and hidden tests |
| `bench/` | scorecards and the raw eval results behind them |
| `notes/` | the decision log: why each model is in, out, or re-wired, and what broke along the way |
| `BENCHMARKS.md` | raw speed and VRAM numbers per model, with the exact commands |

## Models

What agents ask for by name; the router maps each to weights, context and GPUs.

| Name | Weights | Context | GPUs | Speed (measured) | Role |
|---|---|---|---|---|---|
| `strata-flashnext` | Qwen3.8-Flash-Next 125B MoE (7.3B active) IQ3_XXS on **Strata**, DFlash2 drafter, experts in RAM | 128K | 3090 + RAM | 93 tok/s, prompt ~1500 tok/s | **main implementer** (LoopTroop + OpenCode `build`, `plan`, `general`) and chat |
| `strata-hy4` | Tencent Hy4-Flash SQ-64 on **Strata** (156B, 12B active), Engram shard on SSD | 128K | 3090 + RAM | 11 tok/s | `architect` and `reviewer` agents (hard plans, second opinion, the one review per ticket) |
| `strata-inkling` | Inkling 2 Mini SQ-20 on **Strata** (26B, 3.4B active) | 64K | 3090 | 62 tok/s | LoopTroop council member |
| `ornith35` | Ornith-1.5 35B-A3B Q6_K (Qwen3.5-based MoE) | 128K | both | 101 tok/s, prompt ~2190 tok/s | council member; fallback implementer |
| `coder` | Qwen3.8-27B Q6_K + MTP | 128K | both | 39 tok/s | spare |
| `coder-solo` | Qwen3.8-27B Q4_K_XL + MTP | 96K | 3090 | ~47 tok/s | worker that leaves the 2070S free for `helper` |
| `coder-long` | Qwen3.8-27B Q4_K_XL + MTP | 262K | both | ~50 @8K, ~25 @200K | only for huge contexts |
| `planner` | Qwen3.8-27B Q8_0 | 32K | both | ~20 tok/s | planning, max precision |
| `reviewer` | Muse Glimmer 30B Q4_K_M + DFlash | 128K | 3090 | ~57–68 tok/s | spare |
| `helper` | Qwen3.5-9B Q4_K_XL | 64K | 2070S | ~56 tok/s | titles, summaries and `explore`; stays loaded next to the Strata models |
| `bolt` | Nemotron 3.5 Bolt 74B-A9B (NVIDIA 2-bit) + LiLiCorr drafter | 128K | both | 84 tok/s | spare |

Retired models (gpt-oss-120b, Ornith-1.5 122B, Mistral Small 4 119B, Inkling 2 Mini on
llama.cpp) and the numbers that retired them are in `BENCHMARKS.md` and `notes/`.

Strata is a second inference engine next to llama.cpp (MIT); llama-swap starts it with
`strata serve --profile launch-<name>`. Reasoning effort is a name suffix (`:low` …
`:xhigh`). A swap takes about 10–35 s; `configs/llama-swap.yaml` says which models may
be loaded together (`routing.matrix`).

## How the agents work

* **Interactive:** OpenCode web → open a project under `repos/` → talk to `build` (or
  `plan`). `build` asks `architect` before big changes and verifies with tests and lint.
  Rules every agent lives by: `configs/opencode/AGENTS.md`.
* **Overnight:** LoopTroop → add a project (a repo under `repos/` with a GitHub
  `origin`) → new ticket → answer the interview → approve PRD and beads → it codes in
  git worktrees and opens a PR at the end. Council = three models, quorum 2; the
  implementer always sits on the council.
* **Sandboxed:** the container sees only `repos/` (read-write), `configs/` (read-only)
  and its own `state/`; the rest of the home, keys and `private/` are invisible to it.
  Inside it agents run without prompts, except `sudo`, `git push` and web search, which
  are denied. On the host, shell commands still ask.
* **Model choice is evidence, not vibes:** `evals/` holds hard coding tasks (a
  spreadsheet engine, a semver resolver, a bug-repair suite) with hidden tests and
  reference solutions; `scripts/run_hard_evals.sh` scores them. `bench/SCORECARD.md`
  is the current scoreboard; `notes/` records what each score changed.

## Running it on your machine

Honest note first: this is one working setup, not a product. The configs are tuned for
this machine (2 GPUs, 64 GB RAM, one LAN), so reusing it means editing paths and
addresses. The rough order:

1. Clone to `~/factory`. Create `private/` (mode 700) with `secrets.env` (OpenCode web
   user/password), `container.env` (`GH_TOKEN`, from `gh auth token`) and
   `looptroop-remote.env`. Never commit it.
2. Edit the machine-specific values: `configs/Caddyfile` (your LAN IP),
   `configs/strata/*.json` (your home for Strata data), `container/run.sh`, and the
   systemd units in `configs/systemd/`.
3. Fetch weights: add entries to `configs/extra-models.json`, run
   `python3 -I scripts/fetch_models.py <name>`; then benchmark and wire them into
   `configs/llama-swap.yaml` (runbook: `docs/OPERATIONS.md`).
4. Build the container image (`container/Dockerfile`) and enable the systemd user
   units. Everything starts at boot; models unload after 30 idle minutes so the GPUs
   are free for other work.

Day to day:

```bash
systemctl --user status llama-swap factory-agents factory-https factory-watchdog.timer
journalctl --user -u llama-swap -f         # live logs
curl -s 127.0.0.1:9292/running             # which models are loaded right now
game-mode on / game-mode off               # free the GPUs entirely (for games), then resume
```

The full runbook — web UIs, adding/changing models, upgrading llama.cpp, the gotchas
found during setup, and the safety notes — is in [docs/OPERATIONS.md](docs/OPERATIONS.md).

## Docs for agents

* `configs/opencode/AGENTS.md` — model limits and working rules for sandboxed agents.
* `configs/opencode-host/AGENTS.md` — rules for host-side agent sessions.
* `notes/` — the decision log, in the order decisions were made.