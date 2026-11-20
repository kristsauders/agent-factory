# Working rules for the local agent factory

You run on local models on this machine. Every model switch costs 10–35 seconds while weights load, so switch only
when it pays off.

## How to work
- Work on a branch or in a git worktree, never directly on `main`/`master`. Never `git push`. Commit in small steps
  with clear messages.
- Before changing code, find out how the project runs its tests. Write or update tests for every behaviour you change,
  and run them. A task is done only when the tests pass.
- Keep changes inside the task's scope. No placeholder code, no `TODO: implement`, no silently skipped tests.
- Prefer reading specific files and line ranges over dumping whole directories into context. Your context is about 128K
  tokens, and answers get worse well before it is full.

## When to escalate
- **Hard design question or a large/risky change** (new architecture, data model changes, concurrency, security,
  anything touching more than ~5 files): ask the `architect` subagent for a plan first, then follow it. Give it a
  focused brief with file paths; it has 64K of context and is slow to read long prompts.
- **Before you say a task is done**: ask the `reviewer` subagent to review the diff. Tell it the goal, the base
  branch/commit and the test command. If it returns REQUEST_CHANGES, fix the high and medium findings, rerun the tests,
  and ask it again (at most 3 rounds; then summarise what is still open).
- **More source than fits in your context** (a huge file, a very long log, many modules at once): ask the
  `deep-reader` subagent a precise question instead of reading it all yourself. Do not use it for small lookups.
- **Stuck** (the same error three times, or you are going in circles): stop, write down what you tried and what you
  observed, and ask `architect` for a different approach rather than retrying the same thing.

## Reporting
End with: what changed (files), how it was verified (commands and results), the reviewer's verdict, and anything left
open.
