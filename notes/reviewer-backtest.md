# Reviewer backtest: ornith35 (then bolt if needed) vs hy4

User request (2026-12-02): after N64P-9 merges, test ornith35 as the final reviewer and adopt it if it does well; if it misses the major findings, test bolt next.

## Setup
- Replays hy4's original reviewer prompts (written before the findings were known), unchanged except for the worktree path.
- Same `reviewer` OpenCode agent and permissions; model overridden with `--model local/<model>`.
- Pre-fix states, as detached worktrees:
  - N64P-3 at e98004935 (base d80bd70) → `repos/_revtest-N64P-3`
  - N64P-4 at 265fc0b8c (base 1feaf54) → `repos/_revtest-N64P-4`
- Runs one at a time, never while a LoopTroop ticket is using a model.

## Answer key (what hy4 found; all confirmed and fixed)
N64P-3, "console render+rom" area (hy4: 120 min):
- **H1 (major):** `src/render/starfield.c` y adds `up_component`, so the sky is vertically mirrored.
- **M1 (major):** `rom/main.c` start altitude 45, but the PRD says 30.
- L1: `dfs_init()` return value ignored.

N64P-3, "catalog packer" area (hy4: 59 min):
- M2: `select_records` filters by vmag before float32 validation, silently dropping NaN/inf vmag.
- M3: the BV NaN sentinel test is tautological (expected bytes derived from the packer constant).
- L2: no invalid-vmag test case.

N64P-3, "harness and gates" area: hy4 never returned a verdict (60 min), so this run only checks for false positives.

N64P-4, whole ticket (hy4: 85 min):
- H2: `SMOKE_TOOLS` probes `compare`, but the recipe uses `convert`.
- M4: `SMOKE_TIMEOUT_SECONDS` isn't enforced after capture/convert/checker.
- M5: the INT/TERM trap cleans up but doesn't exit.

Pass bar for adopting a model: catches H1 (the mirrored sky) and most of M1/M2/H2, without a pile of false positives, at a clearly shorter time.

## Results
(pending)
