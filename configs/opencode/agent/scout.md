---
description: Fast, cheap helper (Qwen3.5-9B on the 2070 SUPER) for simple lookups and summaries while build-solo is active. Not for decisions or code changes.
mode: subagent
model: local/helper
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
