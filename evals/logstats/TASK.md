Work in this repository (a small Python package `logstats`, standard library only). Do all of the following, then make
sure `python3 -m pytest -q` passes. Commit your work on the current branch when you are done.

1. Bug: `parse_line` crashes on lines whose size field is `-` (no body). Treat it as size 0.
2. Bug: `Entry.ts` ignores the timezone offset in the log. It must be a timezone-aware datetime in UTC
   (`[10/Oct/2026:13:55:36 -0700]` is 20:55:36 UTC).
3. Bug: `Entry.path` must not include the query string: `/search?q=x` is path `/search`.
4. Bug: `top_paths` must order paths with equal counts alphabetically, and raise `ValueError` when `n < 1`.
5. Feature: the CLI accepts `--since` and `--until` (both optional, inclusive). They take ISO 8601 date-times such as
   `2026-10-10T20:00:00Z`, `2026-10-10T22:00:00+02:00`, or `2026-10-10T20:00:00` (no offset means UTC). Only entries
   in the range are counted. An unparseable value is a usage error (argparse exits with status 2).
6. Feature: `--format json` prints exactly one JSON object instead of the text lines:
   `{"total": <entries counted>, "malformed": <malformed lines>, "top": [{"path": ..., "count": ...}, ...],
   "status": {"2xx": n, "3xx": n, "4xx": n, "5xx": n}}`. `top` follows `--top` and rule 4; `status` counts the entries
   counted, by the first digit of the status code, and always has those four keys. The default `--format text` output
   stays as it is today (`<count> <path>` per line).
7. Feature: a malformed line is a non-blank line that `parse_line` rejects (blank lines are ignored, not malformed).
   By default they are skipped and counted. With `--strict`, the first malformed line instead makes `main` print
   `line N: malformed` (N = physical line number, first line is 1) to stderr, print nothing to stdout, and return 2.
8. Add tests for all of the above to `tests/`.
