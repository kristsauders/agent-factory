# LoopTroop process (applies to every project)

How tickets move through LoopTroop here, and the rules whoever supervises it (Claude, or the OpenCode
`looptroop-watch` automation) applies at each gate. The prompt side lives in `configs/looptroop-templates/`
(`apply_lean.py`); the profile values are recorded in `configs/looptroop-profile.json`.

What we keep: the PRD as a decision history, automatic retries, per-bead review (Strata Inkling) and one
strong final review (`reviewer-hy4`) split from the fixes. What we cut: questions that don't block,
long PRDs, tests that grep source or docs, and docs that grow without limit.

## Starting a project

1. The repo needs `AGENTS.md` (tools, data, rules) and `docs/PLAN.md` (goal, architecture, build order).
   If the project has gates beyond its unit tests (an emulator, a device, a browser), name them in `AGENTS.md`
   with the paths that trigger them; the templates make every bead touching those paths run them.
2. Project settings: council of 1–2 members, quorum 1 (several big models on one GPU time out);
   `interviewQuestions` 3; `perIterationTimeout` 3 h if the final review runs long.
3. Profile defaults (already set): `coverageFollowUpBudgetPercent` 0 (no follow-up interview batch),
   `maxCoveragePasses` 1, PRD and beads coverage passes 2 (LoopTroop's minimum).

## Gates

**Interview.** The default is no questions. When the only question is `Q01` starting with `NO-BLOCKERS`,
finish the interview with `POST /api/tickets/<id>/skip`
(`{"batchNumber": <n>, "bulkSkipReason": "no blocking questions; open points decided in the PRD"}`) and
log it. Real questions (at most 3) get a reasoned answer from the ticket, PLAN.md, AGENTS.md and docs/specs/.

**PRD.** Check the size of the refined PRD before approving:
- up to 22,000 characters: review and approve normally;
- 22,000–30,000: approve if it is on goal, and log the size so the trend is visible;
- over 30,000: don't approve; report it (LoopTroop has no edit-PRD endpoint, so the fix is a retry with a
  note to cut it, or cancelling and restarting the ticket with a tighter description).

Also refuse acceptance criteria that can only be checked by grepping source or docs.

**Beads.** Approve when `record-spec`, `final-review` and `review-fixes` are present, the order makes sense,
and no bead's test is a source or README text check. Required gates from `AGENTS.md` must appear in the
test commands of beads that touch the gated paths.

**PR merge.** Merge through LoopTroop only, after the final test passed and the review record shows every
high or medium finding fixed or rejected with a reason. Never push review fixes to the PR branch
(LoopTroop refuses to merge a head it didn't test); they go in the next ticket.

## Gardening

After every 4 completed feature tickets in a project, draft one gardening ticket from
`configs/looptroop-templates/gardening-ticket.md` (fill in the project specifics), and leave it as a DRAFT
for the user to start. Gardening tickets change no behaviour; they delete or replace brittle tests, merge
duplicated harnesses, trim docs, and backfill `docs/DECISIONS.md`.

## History

Each ticket leaves:
- `docs/specs/<ID>-prd.yaml` and `-interview.yaml`: the exact approved artifacts, for the full record;
- `docs/DECISIONS.md`: one section per ticket with its `Decision:` items, the readable history;
- `docs/reviews/<ID>-final-review.md`: the hy4 review and the verdict on each finding.

## Lessons behind these rules (N64 Planetarium, Nov–Dec 2026)

- Most of the 8 days went to process overhead: council timeouts, a PRD that grew to 116K characters and
  overflowed the output limit, bead-count mismatches, and reviews that timed out and lost their fixes on retry.
- The quality came from the plan (reference model → host tests → ROM → emulator) and one strong reviewer.
  hy4 caught the only bugs you could see on screen (a mirrored sky, bodies drawn below the horizon); cheaper
  per-bead reviewers missed them.
- "A failing test first" for fixes that can't be seen from outside produced tests that grep source files
  (68 in one file) and README wording (39): brittle, and they slowed every later ticket.
- The emulator smoke test caught what unit tests couldn't (a black screen because the container had no Vulkan).
