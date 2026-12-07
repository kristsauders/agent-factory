# LoopTroop prompt overrides (lean, spec-driven process)

LoopTroop reads its prompts from `state/looptroop/templates/` (falls back to the built-in prompt if a file fails
validation). `original/` is the stock set as installed (Nov 19). `apply_lean.py` appends `[lean]` operator instructions
to ten of them and saves them through LoopTroop's API (`PUT /api/prompts/:id`), which validates and applies them live;
`lean/` holds the result. Re-run it after a LoopTroop upgrade; `POST /api/prompts/<id>/revert` restores a stock prompt.

What the lean set does (updated Dec 7; the process and gate rules are in docs/LOOPTROOP-PROCESS.md):
- Interview (PROM1, PROM5): no questions by default. Up to 3 only for blocking decisions; otherwise a single
  `Q01` "NO-BLOCKERS: ..." question that the supervisor finishes with `POST /api/tickets/<id>/skip`.
  Coverage reports only blocking gaps. (LoopTroop needs at least one question, and 0 means "no limit".)
- PRD (PROM10b/12/13/13b): 10-15K characters, 20K hard ceiling (gates refuse >30K), few epics and stories,
  one-line criteria; undecided points become `Decision:` items; read `docs/specs/` first.
- Test quality, docs and gates (PRD, beads and coding prompts): behavioural tests only, no grepping
  source or docs; extend shared harnesses rather than copying them per ticket; README about 250 lines;
  gates that AGENTS.md requires (e.g. an emulator smoke test) run on every bead touching their paths.
- Beads (PROM20/22/23/24/25): every ticket gets `record-spec` (copies the approved PRD and interview to
  `docs/specs/`, indexes them, and appends the PRD's `Decision:` items to `docs/DECISIONS.md`), `final-review`
  (one `reviewer-hy4` call, reply committed) and `review-fixes` (fixes confirmed high/medium findings).
- Coding (PROM_CODING): per-bead review by the `reviewer` subagent (Strata Inkling, ~2 min) on the bead's
  diff; real high/medium findings fixed; one line `Review: ...` in the commit message.
- `gardening-ticket.md`: the template for the gardening ticket drafted after every 4 feature tickets.

Settings that go with it: N64P project council = `[local/strata-flashnext]`, quorum 1, interview questions 3;
profile `interviewQuestions` 3, `coverageFollowUpBudgetPercent` 0, `maxCoveragePasses` 1, `maxPrdCoveragePasses` and
`maxBeadsCoveragePasses` 2 (the minimum; per-project values are not accepted).
