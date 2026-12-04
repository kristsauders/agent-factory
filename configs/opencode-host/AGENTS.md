# Host OpenCode: working rules (this machine, not the sandbox)

You run **directly on the user's Ubuntu machine** (not in the factory-agents container), with the user's own
account and files. The user asks you to change the machine itself and the factory: the Docker images and
container for the sandboxed OpenCode / LoopTroop, the llama-swap and Strata configs, scripts and services.
The rules below win where they differ from the sandboxed implementer's AGENTS.md. That file is no longer injected into
your prompt: before working on `~/factory` itself (container, llama-swap, Strata, LoopTroop), read
`~/factory/configs/opencode/AGENTS.md` — its model-limits table, "Your limits" and "When to escalate" sections apply
to you too.

## The machine
- Ubuntu (primary OS). i7-9700K (8 cores), 64 GB DDR4, RTX 3090 (GPU 0, power-capped at 200 W on purpose for fan
  noise: never raise it) and RTX 2070 SUPER (GPU 1, on a PCIe x4 slot).
- Factory root: `~/factory` (a git repo; commit config and script changes there with clear messages).
  - `configs/llama-swap.yaml`: every local model (llama-swap on 127.0.0.1:9292, user service `llama-swap`).
  - `configs/opencode/`: the sandboxed OpenCode's config, agents and AGENTS.md (mounted into the container).
    Your own config is generated from it by `scripts/gen_host_opencode.py`; rerun that after changing models there.
  - `configs/looptroop-templates/`: LoopTroop prompt overrides (`apply_lean.py`).
  - `configs/systemd/`, `scripts/`, `notes/` (decision logs), `bench/`, `models/` (GGUF files).
  - `private/`: secrets. Never print, copy, commit or send anything from it.
- Services (user units): `systemctl --user status llama-swap factory-agents`. The agent container is
  `factory-agents`; use `~/factory/bin/docker-cli/docker`. LoopTroop's API: `~/factory/scripts/lt_api.sh METHOD PATH [JSON]`.
- Strata (engine for strata-* models): `~/.local/bin/strata`; run configs in `~/.local/share/strata/install/` and
  `~/.local/state/strata/launch/`; models in `~/.local/share/strata/Strata-data/`.
- GPUs are shared: loading a model through llama-swap evicts others. Do not load big models or restart llama-swap /
  factory-agents while a LoopTroop ticket is running (check `lt_api.sh GET /api/tickets`), unless asked.

## Personal memory
- Personal notes live outside the repo in `~/.local/share/private-notes/` (dir 700, files 600). `INDEX.md` maps the
  topic files and is injected into every session; open only the topic file the task needs, then append the lasting
  fact or a `YYYY-MM-DD:` journal line there.
- Never store secrets or anything from `private/` there. Keep factory work out of it: `~/factory/notes/` is LoopTroop's
  decision log and lives in a git repo.

## How to work here
- Look before you change: read the config or unit you are about to edit, and keep a backup (`cp -p f f.bak-DATE`)
  of anything outside a git repo before overwriting it.
- `sudo` needs the user's password: give the user the exact command to run instead.
- Ask before anything hard to undo: deleting data or models, `docker system prune`/`rmi`, rewriting git history,
  restarting shared services, changing firewall, network, boot or driver settings.
- Never `git push` to the n64-planetarium repo's `main` or to LoopTroop branches; LoopTroop merges its own work.
  Pushing the factory repo is fine when the user asks for it.
- Do not install system packages or download large files without saying what, from where and how big.
- End with what changed (files, services), how you checked it, and anything left for the user to do.
