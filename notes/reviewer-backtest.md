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
## Results (2026-12-02)

Same prompts as hy4's original reviews; worktrees at the pre-fix commits. "default" = OpenCode fell back to its
default agent (reviewer.md is subagent-only); later runs use `configs/opencode/agent/revtest-reviewer.md`, a
primary-mode copy with the same prompt and permissions.

| Case | hy4 (original) | ornith35 default | ornith35 reviewer | bolt reviewer |
|---|---|---|---|---|
| P3 render+rom: H1 mirrored sky | caught | **missed** | **missed** | **missed** |
| P3 render+rom: M1 start alt 45 vs 30 | caught | caught | missed | missed |
| P3 render+rom: L1 dfs_init unchecked | caught | missed | missed | missed |
| P3 packer: M2 silent vmag drop | caught | missed | - | missed |
| P3 packer: M3 tautological NaN test | caught | missed | - | missed |
| P4: H2 convert not probed | caught | missed | - | caught (as medium) |
| P4: M4 timeout after capture, M5 trap | caught | missed | - | missed |
| False positives | - | 1 (worktree artefact: .ticket/ absent) | 0 (but said bash was blocked) | 0 |
| Time (render+rom / packer / p4) | ~25-80 min each | 9.4 / 6.8 / 25 min | 21 min | 12.5 / 10.4 / 14.7 min |

Verdict: neither passes the bar. Neither caught H1, the only user-visible bug in the set; both approved the
render+rom diff. bolt caught 1 of 7 real findings, ornith35 at best 1 of 7. hy4 stays the reviewer for now.
Options for speed instead: fix hy4's cache misses (thinking dropped from history), or scope reviews smaller.


## Per-bead backtest (2026-12-03, after llama.cpp b12948 / Strata 0.2.24)

Same planted bugs, but each reviewer sees one bead at a time: the bead's description, acceptance criteria and test
commands, the PRD, and `git diff <bead base>..<bead head>`. Neutral prompt (no hint of what is wrong).
Cases: b3-projection (H1), b3-rommain (M1, L1), b3-packer (M2), b3-packtests (M3, L2), b4-smoke (H2, M4, M5).

| Planted bug | ornith35 | bolt | Muse (reviewer) | strata-inkling |
|---|---|---|---|---|
| H1 mirrored sky | missed (APPROVE) | missed (APPROVE) | missed (APPROVE) | **caught** (medium, exact fix, and noted the oracle copies the sign) |
| M1 start alt 45 vs 30 | caught | caught (low, still APPROVE) | caught (high) | caught |
| L1 dfs_init unchecked | missed | missed | missed | missed |
| M2 silent NaN/inf vmag drop | missed | caught (in the tests bead) | missed | missed |
| M3 tautological NaN test | missed | missed | missed | missed |
| L2 no invalid-vmag test | missed | caught (same finding) | missed | missed |
| H2 convert not probed | missed | missed | missed | caught (low) |
| M4 timeout not enforced late | missed | missed | missed | missed |
| M5 trap doesn't exit | missed | missed | missed | caught (medium) |
| **Caught** | 1/9 | 3/9 | 1/9 | **4/9, incl. H1** |
| False positives (high) | 2 (smoke awk/xwininfo "broken") | 2 (same) | 3 (same 2 + rdpq float args) | 0 |
| Total time, 5 beads | 48 min | 91 min | 43 min | **11 min** |

False-positive check: the smoke `xwininfo -children | awk` crop and the `"rom":` sed are unchanged on main and
`make smoke` works (N64P-5 produced build/smoke.png), so those "high" findings are wrong. `rdpq_fill_rectangle` is
a libdragon macro that takes floats, and the ROM built with -Werror.
"Missing tests" on the packer bead (all four flagged it) is a scope artefact: the tests were the next bead.

Takeaways:
- Smaller scope did not rescue ornith35, bolt or Muse: all three still approved the mirrored sky.
- strata-inkling is the only non-hy4 model to catch H1, with no high false positives, at ~2 min per bead
  (4x faster than the next fastest). It still misses about half (L1, M2, M3, L2, M4), so it is not a full hy4 replacement.
- Single run per model; two more strata-inkling passes running to check consistency.

### strata-inkling consistency (3 runs, same prompts)

| Bug | run 1 | run 2 | run 3 |
|---|---|---|---|
| H1 mirrored sky | caught (medium, REQUEST_CHANGES) | raised only as a low "question" | missed (APPROVE) |
| M1 start alt | caught | caught | caught |
| H2 convert not probed | low | low | low |
| M5 trap doesn't exit | caught | caught | caught |
| L1, M2, M3, L2, M4 | missed | missed | missed |
| Time, 5 beads | 11.4 min | 9.6 min | 11 min |

Extra consistent finding not in hy4's answer key: tests/test_catalog_pack.py compares the RA error in hours
against the 0.05 deg tolerance (15x too loose); runs 2 and 3, and Muse. Looks real.
Also flags "kill without wait" in the smoke cleanup (pgrep race); plausible.

Verdict: strata-inkling per bead is cheap (~2 min/bead) and steady on 4 of the 9 bugs, but it catches the
critical mirrored sky only 1 time in 3. Not enough to drop hy4. Next per plan: the hy4 cache fix.
