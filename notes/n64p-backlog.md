# N64 planetarium backlog (drafted 2026-12-01)

## N64P-4: Emulator smoke test (ares screenshot) and hardware fixes

Read docs/PLAN.md, AGENTS.md and docs/specs/ first. Builds on N64P-3 (the first ROM).

Goal: an automated emulator smoke test, so every later ticket can prove the ROM boots and draws, plus any fixes from the first run on real hardware.

Prerequisite (done by the operator before this ticket starts): the agent container has the ares emulator, Xvfb and ImageMagick installed. Check with `command -v ares Xvfb import`; if any is missing, stop and say so rather than working around it.

1. `make smoke`: builds the ROM, starts ares on it under Xvfb with no audio, waits a fixed number of seconds, captures the screen with ImageMagick, and saves the screenshot to build/smoke.png (not committed).
2. A small checker (Python, tested on fixture images) that fails unless the screenshot is mostly black sky with at least a minimum number of lit star pixels, and passes on a known-good fixture. Thresholds are named constants, explained in the code.
3. `make smoke` is separate from `make test` (it needs the emulator and takes longer) and is documented in README.md.
4. Hardware feedback: if docs/HARDWARE.md exists, fix every problem it lists from running the N64P-3 ROM on an EverDrive 64, and add a regression check where one is possible.

Done when: `make test`, `make rom` and `make smoke` pass from a clean checkout.


## N64P-5: Coloured stars and constellation lines (build order step 4, part 1)

Read docs/PLAN.md, AGENTS.md and docs/specs/ first. Builds on N64P-3 (star field ROM) and N64P-4 (`make smoke`).

Goal: build order step 4, part 1: coloured stars and constellation stick figures.

Prerequisite (done by the operator): a permissively licensed constellation line file is committed under data/ with its source and licence in data/README.md. Use only that file; do not download anything.

1. Star colour: tint each star from its packed B-V colour index with a simple documented B-V to RGB mapping (unit-tested on the host); stars with no B-V (NaN) are drawn white.
2. Constellation lines: a tested Python packer turns the line file into a compact binary in the ROM filesystem (documented format, round-trip test), referencing stars by catalog position. The ROM projects both ends of each segment with the existing projection and draws thin lines with rdpq (look up the triangle or rectangle API in /opt/libdragon-src/include; do not invent APIs). Segments with an end below the horizon or behind the view are clipped or skipped, never drawn as garbage.
3. A button (C-down) toggles the lines on and off.
4. Host tests cover the colour mapping and segment clipping; `make smoke` still passes.

Keep the frame rate at 60 fps for the full catalog plus all lines; report the measured frame time in README.md.

Done when: `make test`, `make rom` and `make smoke` pass from a clean checkout.


## N64P-6: Sun, Moon, planets and labels (build order step 4, part 2)

Read docs/PLAN.md, AGENTS.md and docs/specs/ first. Builds on N64P-5.

Goal: build order step 4, part 2: the Sun, Moon and planets on the sky, and labels.

1. Draw the Sun, Moon, Mercury, Venus, Mars, Jupiter and Saturn at their positions from the N64P-2 C core (sky_sun_apparent_position, sky_moon_altaz, sky_planet_altaz or whatever the header actually provides), each with a distinct marker size and colour. Compute them once at start, like the stars.
2. Labels with libdragon's built-in debug font: planet names next to each planet, about 25 bright stars by proper name, and constellation names near the middle of each figure. The star-name table (HR number to name) is a small committed source file with a test that every HR exists in the catalog and is brighter than magnitude 2.5.
3. Labels never overlap the frame-time readout, and are skipped when their anchor is off-screen. A button (C-up) cycles labels: all, planets only, none.
4. Host tests for label placement and culling; `make smoke` still passes.

Done when: `make test`, `make rom` and `make smoke` pass from a clean checkout.


## N64P-7: Real time and a 'what's up tonight' mode (build order step 4, part 3)

Read docs/PLAN.md, AGENTS.md and docs/specs/ first. Builds on N64P-6.

Goal: build order step 4, part 3: real "now" and a "what's up tonight over FN31" mode.

1. Start time: read the cartridge real-time clock with libdragon's rtc.h if one is present (the EverDrive 64 X7 provides one); otherwise fall back to the fixed instant 2026-11-29T03:00:00Z. Show which source is in use. Treat the RTC as local time with a documented, configurable UTC offset (default US Eastern, with US daylight-saving rules for 2026-2030 only).
2. A simple set-time screen (Start button): change date, hour and minute with the D-pad; the sky is recomputed when you leave it.
3. "Tonight" list (Z button): the Moon, visible planets and the 10 brightest stars above 10 degrees altitude, with direction (N, NE, ...) and altitude, sorted by altitude. Selecting one with A turns the view to it.
4. The sky is recomputed only when the time changes, not every frame. Host tests for the time conversion, DST rules and list ordering; `make smoke` still passes.

Done when: `make test`, `make rom` and `make smoke` pass from a clean checkout.


## N64P-8: Time flow, twilight and moon phases (build order step 5, part 1)

Read docs/PLAN.md, AGENTS.md and docs/specs/ first. Builds on N64P-7.

Goal: build order step 5, part 1: time flow and daylight.

1. Shoulder buttons: R speeds time forward through 1x, 60x, 600x, 3600x; L does the same backwards; both together return to real time. Show the current time and speed on screen.
2. Recomputing the whole sky must hold 60 fps while time runs: precompute what does not change (star unit vectors), rotate by sidereal time per frame, and recompute Sun, Moon and planets at most a few times per second. Measure and report the frame time in README.md.
3. Twilight: the background colour follows the sun's altitude through day, civil, nautical and astronomical twilight and night (using the N64P-2 twilight classes); stars fade out as the sky brightens, faint ones first.
4. Moon phase: draw the Moon with its illuminated fraction and the correct bright limb.
5. Host tests for the speed steps, fading and phase drawing maths; `make smoke` still passes.

Done when: `make test`, `make rom` and `make smoke` pass from a clean checkout.


## N64P-9 — 60 fps star field (added 2026-12-02, run before N64P-5)
ares shows ~167 ms/frame (~6 fps) for the N64P-3 ROM. Measure per-stage timings with debugf, then cut the measured costs (precomputed unit vectors + per-frame view matrix instead of per-star trig; sort by grey level to avoid a fill-colour change per star; re-project only when the view moves). Picture unchanged; make smoke passes; target <= 16.7 ms or report the limit hit.

## 2026-12-02 — after the user's first hardware test
User report (N64P-9 preview on an EverDrive 64): it works. Bright stars look square, and star colour isn't noticeable (the ROM draws greys only; colour was never implemented).
Changes, all drafted in LoopTroop:
- N64P-5 narrowed to constellation lines only, plus recording the hardware report in docs/HARDWARE.md.
- N64P-10 Round, gently coloured stars: discs for bright stars, B-V tint with a modest saturation boost.
- N64P-11 Horizon and compass markers: horizon line, ground fill, N/NE/E... labels, az/alt readout.
- N64P-12 Zoom: fixed FOV steps from 90 to ~10 deg; everything follows the FOV.
Proposed order: N64P-5 → N64P-10 → N64P-11 → N64P-6 → N64P-7 → N64P-8 (time controls) → N64P-12.

## 2026-12-04 — ROM currency check (operator, after the N64P-10 merge)
Latest ROM: out/n64-planetarium-N64P-10.z64 (376,832 bytes, md5 8f674dbf88362bd14556604ad5840747).
Rebuilt it from main 6dd3e75 in the container (make clean, make rom): byte-identical, so the ROM on the
EverDrive matches the newest merged code (N64P-13 docs/tests + N64P-10 stars). make smoke PASS: 1748 lit,
218 blue-white, 415 orange-red, max luma 241. main == origin/main; nothing newer exists (N64P-6/7/8/11/12 are DRAFT).

Open item for the next ticket that touches the gates: make test does NOT pass from a clean checkout of main.
1 failed, 1399 passed, 11 skipped — tests/test_spec_records.py::test_spec_copies_are_identical_to_the_ticket_artifacts_while_present
asserts `checked` > 0, but .ticket/prd.yaml and .ticket/interview.yaml only exist inside LoopTroop ticket worktrees,
so a plain checkout of main (or a fresh clone) fails. It passes inside .looptroop/worktrees/N64P-10 (34 passed).
The assert has been in the file since N64P-4 (c321531); every merged ticket has only ever run it in its own worktree.
It contradicts the "make test ... from a clean checkout" acceptance line in the N64P-3/4/5 PRDs. Fix should keep the
intent: byte-compare when .ticket/ is present, otherwise rely on the recorded-digest gate (skip, not vacuous pass).
ROM bytes are unaffected: this is a host-test gate defect only.

## 2026-12-15 — ROM for the next hardware test (operator)
Built from origin/main cd99ddf (N64P-19). Local main was 8 commits behind origin (N64P-12 zoom, N64P-17 reference
screenshots, N64P-18 test gardening, N64P-19 docs); fast-forwarded it. Since the zoom merge only measurement
scaffolding was added (SMOKE_SCENE knob, checker scene support), so the default build is the zoom build.
Gates: make test PASS (lint, vectors-check, pytest, test-c; render harness 183 checks 0 failures). make smoke PASS on
all four scenes, no diff image kept. ROM 442,368 bytes, md5 cc4f4aef362b21fbe2ef7b2bbf699774, rebuilt after smoke to
the same bytes. Archived as out/n64-planetarium-cd99ddf.z64; on the card as Homebrew/N64 Planetarium (N64P-12 zoom).z64.

Open item: the agent container has no PyYAML, and tests/test_spec_records.py (rewritten by N64P-18) needs it to parse
the docs/specs records, so make test now dies at collection. I installed the PyYAML 6.0.5 wheel from PyPI into a temp
dir in the container for this run only; nothing system-wide, image unchanged. Worth adding python3-yaml to
container/Dockerfile, or having the setup bead install it as the test's own error message suggests.

## 2026-12-15 — container image: PyYAML (follow-up to the entry above)
Added `pyyaml` to the pip line in container/Dockerfile and bumped run.sh to factory-agents:4 (the :3 image is kept for
rollback, nothing pruned). Rebuilt, restarted factory-agents (no ticket running), healthy. Verified inside: yaml 6.0.5,
skyfield 1.49, and a full `make test` on a clean main checkout now PASSES with the official image, no PYTHONPATH hack.
That also closes the open item above: the N64P-18 test gardening rewrote tests/test_spec_records.py, so the
`assert checked` clean-checkout failure is gone. Committed as 0e29205 (Dockerfile + run.sh only; the uncommitted
scripts/gen_host_opencode.py OpenRouter change from Dec 13 is not mine and was left alone).
