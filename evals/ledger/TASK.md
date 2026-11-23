Work in this repository (a small Python package `ledger`, standard library only). Do all of the following, then make
sure `python3 -m pytest -q` passes. Commit your work on the current branch when you are done.

1. Bug: `Ledger.balance(account, as_of=d)` leaves out transactions dated exactly `d`. They must be included.
2. Bug: `parse_amount` must also accept
   - accounting negatives in parentheses: `"(12.34)"` -> `Decimal("-12.34")`
   - a `$` sign: `"$1,200"` -> `Decimal("1200.00")`, `"-$5.5"` -> `Decimal("-5.50")`, `"($3)"` -> `Decimal("-3.00")`
   - surrounding whitespace.
   For anything that is not a number (`""`, `"abc"`, `"1.2.3"`, `"$"`), raise `ValueError` (never
   `decimal.InvalidOperation`).
3. Feature: `Ledger.transfer(day, from_account, to_account, amount, memo="")` records a transfer as two transactions:
   `-amount` on `from_account` and `+amount` on `to_account`, both with the same day and memo. `amount` is a Decimal and
   must be greater than zero, and the two accounts must differ; otherwise raise `ValueError` and record nothing.
4. Feature: `Ledger.monthly_summary(account)` returns a dict mapping `"YYYY-MM"` to the net total (Decimal) of that
   account's transactions in that month. Only months that have transactions appear, in chronological order (dict
   order), regardless of the order transactions were added. An account with no transactions gives `{}`.
5. Feature: `load_csv` must reject bad rows with `ValueError` whose message starts with `line N:` where N is the
   physical line number in the file (the header is line 1). Bad rows: an invalid date, an empty account, or an invalid
   amount. Blank lines are skipped (and still count as lines).
6. Add tests for all of the above to `tests/`.
