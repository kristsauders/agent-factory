# LoopTroop auto-approval log

Decision log for LoopTroop gates the host OpenCode session handles on the user's
behalf. Every interview answer, phase approval, and PR merge gets an entry here:
date, ticket, phase, decision, and rationale.

## Delegation

- **2026-12-05:** User delegated all LoopTroop interview questions and approvals to
  the host OpenCode session ("handle all the interview questions and any approvals
  that come up. Make reasonable decisions and document them, and just keep looptroop
  moving so it doesn't stop and wait for me"). Scope as understood:
  - Answer interview/AI questions with reasonable, documented decisions grounded in
    the ticket's own description, docs/PLAN.md, AGENTS.md and existing specs.
  - Approve phase gates as they appear (interview, PRD, beads, execution-setup-plan).
  - Merge a ticket's PR when it reaches WAITING_PR_REVIEW, provided its final tests
    passed and no review findings are unaddressed; otherwise flag instead of merging.
  - Keep the queue moving: N64P-11 starts when N64P-8 completes (user-approved);
    N64P-12 waits for the user.
  - Exceptions escalated to the user instead of decided: anything destructive
    (branch/deletion/force-push), anything touching secrets, scope changes beyond
    the ticket's stated goal, or repeated failures of the same gate.

## Decisions

- 2026-12-05 22:09 | N64P-8 | interview batch 1 (Q01a/Q01b/Q01c) | answered via
  /answer-batch: Q01a=opt1 (L steps the speed ladder downward, time always advances
  forward), Q01b=opt2 (both-together resets to 1x AND snaps the clock to the live
  wall-clock source), Q01c=opt1 (time controls active in the normal sky view only).
  Rationale: the ticket's "L does the same backwards" parallels R's ladder steps and
  the separate both-together reset covers the return to live; negative time flow would
  complicate ephemeris stepping and tonight-mode semantics for no step-5-part-1 gain.
  "Return to real time" must actually show real time (after 3600x the sim clock can be
  far ahead; keeping the offset would be fake). Set-time edits the instant directly and
  tonight mode keeps the sky static per N64P-7's recompute-on-change design, so the
  flowing-speed controls belong to the normal view only.
- Planned positions for compiled questions not yet in a batch (answer if they surface):
  Q02 (DE421 1900-2050 bounds): clamp time at the boundary, hold; no wrap, no rejecting
  speed steps. Q03 (smoke acceptance): keep the single fixed deep-night smoke frame;
  adjust checker thresholds only for deliberate pixel shifts; twilight/moon-phase frame
  verification is host-test territory for this ticket, not a new smoke frame.