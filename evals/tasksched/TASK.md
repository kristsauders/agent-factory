Work in this repository (a small Python package `tasksched`, standard library only). Do all of the following, then make
sure `python3 -m pytest -q` passes. Commit your work on the current branch when you are done.

1. Bug: `parse` keeps whitespace in dependency names (`"app: lib, util"` gives `" lib"`, `" util"`). Dependency names
   must be stripped. Also support comments: a `#` starts a comment that runs to the end of the line (whole-line or
   trailing), and lines that are empty after removing the comment are skipped.
2. Bug: `parse` must reject a task defined twice with `ValueError` whose message starts with `line N:` (N = physical
   line number, first line is 1), and a line without `:` the same way.
3. Bug: `order` must break ties by priority. Repeatedly pick, among the tasks whose dependencies are all already
   placed, the one with the highest `priority`; if several share it, the alphabetically first name.
   Example: `a` (priority 0), `b` (priority 5), `c` depends on `a` (priority 9) gives `["b", "a", "c"]`.
4. Bug: `order` must raise `tasksched.CycleError` (a new subclass of `ValueError`, importable from `tasksched`) when the
   dependencies contain a cycle; its message must contain the name of every task on the cycle. A dependency on a task
   that does not exist raises `ValueError` mentioning both names (never `KeyError`). Today a cycle recurses forever.
5. Feature: `tasksched.critical_path(tasks)` returns `(total_duration, [names])` for the dependency chain with the largest
   sum of `duration`, listed from first to last. If several chains tie, return the one whose name list is smallest
   when compared as Python lists. An empty dict gives `(0, [])`.
6. Feature: `tasksched.schedule(tasks, workers)` simulates running the tasks on `workers` identical workers (an int >= 1,
   otherwise `ValueError`) and returns `{name: (start, end)}` with integer times starting at 0, `end = start +
   duration`. Whenever workers are free, start ready tasks (all dependencies finished at or before now) in the same
   priority-then-name order as rule 3; never leave a worker idle when a ready task exists.
7. Add tests for all of the above to `tests/`.
