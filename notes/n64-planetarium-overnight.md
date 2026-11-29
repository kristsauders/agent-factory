# N64 Planetarium: overnight LoopTroop run (Nov 28–29, 2026)

Everything Claude decided or fixed while supervising LoopTroop on this project, for review.
Repo: https://github.com/kristsauders/n64-planetarium (private). LoopTroop project: "N64 Planetarium" (N64P).

## Setup (before the first ticket)

- **Repo created** (`~/factory/repos/n64-planetarium`, branch `main`, private GitHub repo, `origin/HEAD` → main).
  Seeded by Claude with: `docs/PLAN.md` (the N64 sections of the planning doc), `AGENTS.md` (tool locations and rules
  for agents), `README.md`, and reference data in `data/` (see below). Everything else is left to LoopTroop.
- **Downloads** (all from the official sources):
  - JPL DE421 ephemeris, `de421.bsp`, 16.8 MB, ssd.jpl.nasa.gov (committed to the repo, so worktrees have it offline).
  - Yale Bright Star Catalog 5, `bsc5.dat.gz` + readme, 0.6 MB, tdc-www.harvard.edu (the CDS mirror did not resolve).
  - libdragon's prebuilt MIPS toolchain `gcc-toolchain-mips64-x86_64.deb`, ~105 MB, GitHub DragonMinded/libdragon
    release `toolchain-continuous-prerelease` (baked into the container image).
  - libdragon source, `preview` branch pinned at 39d0d60 (Sep 14, 2026), built and installed in the image.
  - Python: skyfield 1.49, numpy, pytest-xdist and ruff 0.14.5 from PyPI (in the image).
- **Agent container image `factory-agents:2`** (`container/Dockerfile`): adds the toolchain (`N64_INST=/opt/libdragon`),
  libdragon source in `/opt/libdragon-src` for agents to search, and the Python astronomy stack. Checked: the libdragon
  `rdpqdemo` example builds to a ROM inside the image, and Skyfield computes the Moon over Beacon offline from the repo
  data. `container/run.sh` now runs `:2`.
- **Not installed yet:** ares (emulator) and UNFLoader. Tonight's tickets don't need them (their checks are numeric
  tests and "the ROM builds").

## Ticket plan

Small tickets in build order, each merged before the next starts so the next one builds on it:

1. N64P-1: repo scaffolding + Python reference sky model (cheap formulas verified against Skyfield) + test vectors.
2. N64P-2: portable single-precision C port, host unit tests against the vectors.
3. N64P-3: first ROM: packed star catalog in ROM, star field rendered with the C core, stick to pan; must build.

## Decisions at LoopTroop's gates (interview answers, PRD, beads, approvals)

### N64P-1 (scaffolding + Python reference model)

**Interview: answered by you** (council winner: ornith35, 16 questions plus 3 follow-ups). Main answers:
product vision undecided ("feel more or less correct and run smoothly"); the Python package is a clean stepping
stone; no test-time limit, but cache the ephemeris per session; Skyfield is the gate (Horizons informational only);
pin exact star counts, propose the instants; include Pluto; keep it simple for 2026; DUT1 = 0; no light-time
correction; geocentric Moon; ~120 s sunrise tolerance; unrefracted vs unrefracted; reference model in float32;
ruff in `make test`; vectors store topocentric alt/az. Q12 (exact star count) was left to the agent.

**Interview approved by Claude (21:08).** Consistent with PLAN.md and the ticket; for Q12 the agent's draft keeps
stars missing only B-V and skips entries without position or V magnitude, which is right.

**OpenCode question during PRD drafting (02:34 UTC):** ornith35 asked how to fill the PRD's `source_interview`
sha256 (hash its own transcription, or a placeholder). Answered: use the approved interview sha from the LoopTroop API
(`e73805b1…`), since the server canonicalizes the YAML and a hash of a copy wouldn't match.

## Fixes

- **Claude's watcher missed the first interview (Nov 28, ~19:00–21:00).** The shell watcher's `echo` (dash) unescaped the
  `\n` in the ticket JSON, so every status check failed to parse and the error was logged instead of alerting.
  You answered the interview yourself. Replaced it with a Python watcher (`json.loads`, stops after 4 API errors in a
  row so a broken watcher can't go silent again).
- **Added ruff to the agent image (Nov 28, 21:05).** Your interview answer asked for ruff in `make test`, but ruff
  wasn't installed and agents can't install packages. Installed ruff 0.14.5 in the running container and added it
  to `container/Dockerfile`, then rebuilt `factory-agents:2`.
- **N64P-1 PRD draft failed: council quorum not met (Nov 28, 22:04 EST).** Three of the five council models
  (flashnext, ornith35, bolt) hit LoopTroop's 1-hour council response timeout; only inkling and reviewer finished.
  Cause: the five members run in parallel but the GPU holds one model at a time, so llama-swap rotated through the
  models with one turn each (28 model loads in ~95 min, 30–75 s per load plus re-reading the ~50K-token context
  every time). Each model got about a fifth of the hour.
  Fix: (1) N64P project override: council = strata-flashnext, strata-inkling, ornith35 (three fast, different
  families), quorum 2, council response timeout 2 h. (2) N64P-1 had already locked its five-member council, so
  it keeps five, but the timeout and quorum aren't locked: retried with 2 h / quorum 2.
  **For you to decide:** the factory-wide council (5 members, 1 h) will hit this on any big planning step. A
  3-member council (or LoopTroop running members one at a time) suits a single GPU better.
- **OpenCode question in PRD retry (22:25 EST)**, ornith35 asking to confirm the ambiguous points: answered "proceed";
  Pluto in, 8 bodies = Mercury–Neptune minus Earth plus Pluto; exactly 50 stars; exact catalog count from a real
  parser run; told it not to ask more in this phase.
- 22:35 EST: ornith35 asked a third time (confirm 'output only the YAML'); answered yes, no more questions.
- 22:41 EST: ornith35 asked a fourth time (whether to run tool/data checks first). Gave it the facts instead: ruff 0.14.5 / pytest 7.2.1 installed; BSC5 has 9,110 records, 9,096 with position and V magnitude (Claude counted), so the test asserts 9,096. Told it to write the PRD.
- 22:47 EST: ornith35 asked the checksum question again (a fifth question; it was looping). Answered with the sha, then
  **stopped ornith35 and bolt** for this PRD step: inkling and reviewer had already finished (quorum 2 met), bolt
  hadn't started drafting, and both were taking GPU time from flashnext. The PRD council is now inkling + reviewer +
  flashnext (still drafting).

### N64P-1 PRD (approved by Claude, 23:30 EST, with 3 corrections)

Approved copy: `notes/n64p1-prd-approved.yaml`. 5 epics, 11 user stories: scaffolding + `make test` gate (ruff → vector
check → pytest), BSC5 parser, time/coordinates (JD, GMST/LST, precession, alt/az), Sun/Moon/planets/twilight against
Skyfield, deterministic float32 test vectors (50 stars × 20 instants, topocentric alt/az). It matches your interview
answers. Two design points worth knowing: JD and Julian centuries stay double (a float32 JD resolves only ~0.15 day),
everything angular is float32; and the oracle date range is 1950–2049, wider than "2026" but still cheap.
Corrections Claude made before approving:
1. **Wrong number:** US-5 said JD(2026-11-29 03:00 UTC) = 2461383.625; it is **2461373.625** (10 days off). A correct
   implementation would have failed its own test.
2. **Missing frame rule:** added "compare RA/Dec in the frame of date on both sides (Skyfield `radec(epoch='date')`)".
   Skyfield's default `radec()` is J2000, ~0.7° from of-date at 2049, which would fail the planets' 0.5° check for
   a correct model.
3. **Stale risk:** replaced "ruff availability unconfirmed" with "ruff 0.14.5 installed".

### N64P-1 beads (approved by Claude, 00:45 EST, with 3 edits)

24 beads, dependency-ordered: layout → precision/conftest/ruff/Makefile/observer → catalog → timeutils → oracle
helper → coordinates → Sun/Moon/planets/twilight → per-body oracle checks → vector generator → regeneration test →
README + ACCURACY docs. Approved copy: `notes/n64p1-beads-approved.json`. Checked that the PRD fixes carried over
(JD 2461373.625; oracle helper uses `radec(epoch='date')`). Edits before approving:
1. **`makefile-gate` could never pass:** it was verified with `make test`, which runs the vector check, but the vector
   generator is only written 16 beads later. Now verified with `make lint` + a `make -n test` dry run of the chain.
2. **`vector-regeneration-test`** now also runs the full `make test` (the first point where everything exists).
3. **`planets-oracle-limits`**: added the frame-of-date reminder explicitly.

### N64P-1 execution setup plan (approved by Claude, 00:45 EST, unchanged)

Nothing to install: found python3 3.11, make, git, pytest 7.2.1, numpy, skyfield 1.49, ruff 0.14.5 and the committed
data; two read-only offline probes (catalog record lengths, Skyfield loading DE421 from `data/`). Correct as written.
- **N64P-1 setup failed on a bug in its own probe (01:19 EST).** The setup plan's Skyfield check called
  `.position.au()`, but `.au` is a property, not a method, so it raised `'numpy.ndarray' object is not callable`.
  LoopTroop retried setup 5 times over 36 min (each run hit the same probe) and then blocked. Nothing was wrong with
  the environment. Fix: tested the corrected probe in the container (`.position.au`), retried, saved the corrected
  plan through the API (this moved it back to approval), and re-approved.
- **Factory-wide council changed at your request (Nov 29, ~07:50 EST).** LoopTroop profile: council =
  strata-flashnext + strata-inkling + ornith35, quorum 2 (was 5 members, quorum 3). The response limit stays 1 h
  because LoopTroop's profile caps it at 1 h; the N64P project override keeps 2 h. Committed and pushed in factory
  commit 8397982 (README + `configs/looptroop-profile.json`); container and notes changes in cfdea6c.
- **Paused for game mode (Nov 29, 07:57 EST)** at your request: 13/24 beads done, `sun-model` was mid-step (will need Retry/continue after `game-mode off`).
- **Review policy changed at your request (Nov 29, while paused).** The 19 per-task reviews on N64P-1 cost ~2.5 h
  (reviews plus Flash-Next re-reading its context after each swap). 10 found nothing, 3 had small notes and 3 asked
  for changes; the only notable catch was a test-isolation bug in conftest. No astronomy errors (the Skyfield
  checks catch those). Now: `configs/opencode/AGENTS.md` says reviews happen only on request (standalone OpenCode and
  LoopTroop alike); the reviewer may run lint (`make lint`, `python3 -m ruff`, …); every LoopTroop ticket gets one
  final whole-ticket review task, added by Claude when approving its beads. N64P-1's beads are locked, so Claude runs
  that review before merging.
- **Reviewer model is now strata-hy4** (your choice, Nov 29): the `reviewer` agent runs on Hy4-Flash (100% on the hard evals, ~25 min per review) instead of Muse, which stays as a spare.
