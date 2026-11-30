# LoopTroop prompt overrides (lean, spec-driven process)

LoopTroop reads its prompts from `state/looptroop/templates/` (falls back to the built-in prompt if a file fails
validation). `original/` is the stock set as installed (Nov 19). `apply_lean.py` appends `[lean]` operator instructions
to ten of them and saves them through LoopTroop's API (`PUT /api/prompts/:id`), which validates and applies them live;
`lean/` holds the result. Re-run it after a LoopTroop upgrade; `POST /api/prompts/<id>/revert` restores a stock prompt.

What the lean set does (Nov 30, your request: Flash-Next alone for planning and coding, hy4 for the final review):
- Interview (PROM1): at most 3 blocking questions; everything else is decided in the PRD.
- PRD (PROM10b/12/13/13b): ~20K-character budget, few epics/stories, one-line criteria, no unrequested extras;
  undecided points become `Decision:` items; read `docs/specs/` first.
- Beads (PROM20/22/23/24/25): every ticket gets `record-spec` (copies the approved PRD and interview to
  `docs/specs/<ID>-*.yaml` and indexes them in `docs/specs/README.md`) and `final-review` (hy4 `reviewer` subagent on
  `git diff main...HEAD`, the agent fixes high/medium findings, max 2 rounds).

Settings that go with it: N64P project council = `[local/strata-flashnext]`, quorum 1, interview questions 3;
profile `maxPrdCoveragePasses` and `maxBeadsCoveragePasses` = 2 (the minimum; per-project values are not accepted).
