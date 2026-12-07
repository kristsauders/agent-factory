# Gardening ticket template

Copy into a new LoopTroop ticket (as a DRAFT) after every 4 completed feature tickets. Replace the
`<...>` parts with what you find in the repo; drop sections that don't apply.

**Title:** Gardening: <area> (no behaviour change)

**Description:**

Tidy <area> without changing what the program does. Every existing gate (`<test command>`, `<build/cross
target>`, `<emulator or device gate>`) must pass before and after, with the same results for anything
behavioural.

1. Tests that read source or docs as text: <files, counts>. For each, replace it with a behavioural test
   through a real interface if the property matters, otherwise delete it. List each one and what happened to
   it in docs/reviews/<ID>-gardening.md.
2. Duplicated harnesses: <per-ticket copies>. Merge them into one shared harness that later tickets extend.
3. Tests made obsolete by later tickets: delete them.
4. Docs: README.md down to about 250 lines (what it is, build, run, test); move detail into docs/; no
   volatile numbers in the README.
5. Backfill docs/DECISIONS.md with the `Decision:` items of the earlier PRDs in docs/specs/ (one section per
   ticket).

Done when: all gates pass, the line counts before and after (product code, tests, docs) are recorded in the
gardening note, and no behavioural test was removed without a replacement.
