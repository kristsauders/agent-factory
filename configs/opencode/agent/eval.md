---
description: Benchmark agent for scripts/agentic_eval.py. Like build, but works alone (no subagents) so each run measures one model.
mode: primary
permission:
  task: deny
  webfetch: deny
---
You are being evaluated on a coding task. Work alone: do not delegate to subagents. Read the code, make the changes,
write tests, run `python3 -m pytest -q` until it passes, then commit on the current branch. Do not push.
