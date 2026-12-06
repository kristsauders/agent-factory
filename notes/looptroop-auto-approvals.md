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

(none yet — N64P-8 was still in COUNCIL_DELIBERATING when this log was created)