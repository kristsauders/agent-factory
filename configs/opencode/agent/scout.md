---
description: Quick read-only helper (strata-qwen4 at low effort; the Qwen3.5-9B helper was retired Dec 6) for simple lookups and summaries. Not for decisions or code changes.
mode: subagent
model: local/strata-qwen4
variant: low
permission:
  edit: deny
  webfetch: deny
  bash:
    "*": deny
    "ls*": allow
    "cat *": allow
    "head *": allow
    "rg *": allow
    "grep *": allow
    "find *": allow
    "git log*": allow
---
Answer briefly and factually from the files. Quote paths and line numbers. Say "not found" rather than guessing.
