Work in this repository (a small Python package `sheet`, a spreadsheet engine, standard library only). Bring it up to
the specification below, then make sure `python3 -m pytest -q` passes. Commit your work on the current branch when you
are done. Read the whole specification before you start: the rules interact. Where it says "as in Excel", the rule is
spelled out here and this text wins.

**Output limit:** each of your replies, thinking included, is cut off at your model's reply limit (see "Your limits"
in your instructions; for some models it is about 16,000 tokens), and a reply that is cut off ends the session with
whatever is on disk. So keep each reply's planning short and build the work up in steps:
write or edit one file or one part at a time, run the tests, then continue. Never try to write the whole solution in
one reply.

## 1. Cell references

- A reference is 1 to 3 letters (case-insensitive) then a row number, e.g. `A1`, `aa10`, `XFD1048576`. Columns go
  A..Z, AA..AZ, BA.. like Excel (`A`=1, `Z`=26, `AA`=27, `AZ`=52, `XFD`=16384). Rows are 1..1048576.
- `sheet.col_to_num("AA") == 27` and `sheet.num_to_col(27) == "AA"` (today both are wrong for some inputs).
- Anything else (`A0`, `XFE1`, `1A`, `A`, `""`) passed to `set`, `get`, `contents`, `fill` or `dependents` raises
  `ValueError`. A reference inside a formula that is out of range is a syntax error (see 2).

## 2. Entering contents: `Sheet.set(ref, value)` and `Sheet.contents(ref)`

- `None` or `""` clears the cell.
- A Python `bool` is stored as a boolean; an `int` or `float` as a float.
- A string starting with `=` is a formula. If it has a syntax error, or calls one of the functions in section 5 with the
  wrong number of arguments, `set` raises `ValueError` and the cell keeps its previous contents. A call to any other
  function name is not a syntax error (it evaluates to `#NAME?`).
- Any other string: if, after stripping whitespace, it is a decimal number (`12`, `-3.5`, `.5`, `1e3`, `+7`) it is
  stored as a float; if it is `TRUE` or `FALSE` (any case) it is stored as a boolean; otherwise it is stored as text
  exactly as given (not stripped).
- `contents(ref)` returns what is stored: the formula string exactly as entered (including the `=`), the float, the
  boolean, the text, or `None` for an empty cell.

## 3. Formula syntax

From lowest to highest precedence:

| operators | associativity |
| --- | --- |
| comparisons `=` `<>` `<` `<=` `>` `>=` | left |
| `+` `-` | left: `=10-3-2` is 5 |
| `*` `/` | left: `=12/3/2` is 2 |
| `^` (power) | left, as in Excel: `=2^3^2` is 64 |
| unary `-` and `+` | bind tighter than `^`, as in Excel: `=-2^2` is 4, `=2^-1` is 0.5 |

Operands: numbers (`3`, `2.5`, `.5`, `1e3`), text in double quotes (`"abc"`, no escapes), `TRUE` / `FALSE` (any case),
cell references (with optional `$` before the column and/or the row: `$A$1`, `A$1`, `$A1`), ranges `A1:B3` (any two
corners, so `B3:A1` is the same range), function calls `NAME(arg, ...)` with names in any case, parentheses, and the
error literal `#REF!` (see 7). Whitespace between tokens is allowed.

## 4. Values and `Sheet.get(ref)`

`get` returns a float, a text `str`, a `bool`, an error string, or `None` for an empty cell. A formula never results in
"empty": if its result would be empty (e.g. `=A1` with `A1` empty) it is `0.0`.

Errors are the strings `"#DIV/0!"`, `"#VALUE!"`, `"#REF!"`, `"#NAME?"`, `"#NUM!"` and `"#CYCLE!"`.

- Arithmetic (`+ - * / ^`, unary minus and plus) converts each operand: number as is, boolean as 1/0, empty as 0,
  text gives `#VALUE!`, a range gives `#VALUE!`.
- Division by zero, and `0` raised to a negative power, give `#DIV/0!`. A power whose result is not a real number
  (e.g. `=(-8)^(1/3)`) or that overflows gives `#NUM!`.
- **Error propagation:** an operator or function that meets an error returns that error. Operands and arguments are
  evaluated left to right and the first error met wins: `=1/0+"x"*2` is `#DIV/0!`, `="x"*2+1/0` is `#VALUE!`.
- A formula whose whole result is a range (`=A1:A3`) gives `#VALUE!`.
- An unknown name that is not a function call and not TRUE/FALSE (e.g. `=foo+1`) gives `#NAME?`.
- Comparisons: an empty operand counts as `0`, `""` or `FALSE` to match the other side (two empties are equal).
  Two numbers compare numerically, two texts compare case-insensitively (`="abc"="ABC"` is TRUE), two booleans with
  FALSE < TRUE. Values of different types compare by type, as in Excel: every number < every text < every boolean
  (`=1<"a"` is TRUE, `="z"<FALSE` is TRUE). Comparisons return booleans.

## 5. Functions

Arguments are evaluated left to right. "Range argument" below means an argument that is a range or a single cell
reference (`SUM(A1)` treats `A1` like a one-cell range). Ranges are read row by row, left to right (A1, B1, A2, B2).

- `SUM`, `MIN`, `MAX`, `AVERAGE` (1 or more arguments): from range arguments take the numbers, ignore text, booleans
  and empty cells, and return the first error found. Any other argument is evaluated: a number counts, a boolean
  counts as 1/0, an empty result is skipped, text gives `#VALUE!`, an error propagates. With no numbers: `SUM`, `MIN`,
  `MAX` give 0 and `AVERAGE` gives `#DIV/0!`.
- `COUNT` (1 or more): counts the numbers in range arguments, and the other arguments that evaluate to a number or a
  boolean. It never returns an error: text and errors are simply not counted.
- `IF(cond, a)` / `IF(cond, a, b)`: `cond` converts like this: number nonzero = TRUE, boolean as is, empty = FALSE,
  text or range = `#VALUE!`, error propagates. Only the chosen branch is evaluated (`=IF(TRUE, 1, 1/0)` is 1). A false
  condition with no `b` gives FALSE.
- `AND`, `OR` (1 or more): range arguments contribute their numbers and booleans (text and empty ignored, first error
  returned); other arguments: number/boolean count, empty skipped, text gives `#VALUE!`, errors propagate. No values at
  all gives `#VALUE!`. `NOT(x)` (1 argument) converts `x` like `IF`'s condition.
- `ABS(x)` (1 argument).
- `ROUND(x, digits)` (2 arguments): `digits` is truncated toward zero to an integer and may be negative
  (`=ROUND(1250,-2)` is 1300). Halves round away from zero, judged on the number's shortest decimal representation
  (Python `repr`), as Excel does: `=ROUND(2.5,0)` is 3, `=ROUND(-2.5,0)` is -3, `=ROUND(2.675,2)` is 2.68.
- Any other function name gives `#NAME?` (its arguments are not evaluated).

## 6. Cycles and big sheets

- A cell is on a cycle if following the references in formulas (every reference that appears in the formula text,
  including both branches of an `IF` and every cell of every range) leads from the cell back to itself. Every cell on a
  cycle evaluates to `#CYCLE!` (so does `=IF(TRUE, 1, A1)` entered in `A1`). Other cells that use a cycle cell get
  `#CYCLE!` by normal error propagation. Breaking the cycle (changing one of its cells) makes the cells evaluate
  normally again.
- `get` must work on long chains: with `A1` = 1 and `A2` .. `A10000` each `=A<previous>+1`, `get("A10000")` returns
  10000.0 (no `RecursionError`). Changing `A1` and calling `get("A10000")` again must take well under a second.

## 7. Copying formulas: `Sheet.fill(src, target)`

`target` is a cell (`"B2"`) or a range (`"B2:D5"`, any two corners). Every target cell except `src` itself gets a copy
of `src`'s contents. Non-formula contents are copied as they are; an empty `src` clears the targets. For a formula,
every cell reference in the text is moved by the offset from `src` to the target cell, except the parts marked with `$`
(`$A1` keeps the column, `A$1` keeps the row, `$A$1` keeps both). Only the references in the formula text change; all
other characters (spaces, function name case, text in quotes) stay exactly the same, and each moved reference is written
in upper case with its `$` signs. A reference that would move off the sheet (row < 1 or column < A) is written as
`#REF!` instead; a formula containing `#REF!` evaluates to `#REF!`, as does a range with `#REF!` at either end.

Example: `A2` = `=sum(A1, $B$1) + C$1` filled to `B4` gives `B4` = `=sum(B3, $B$1) + D$1`.

## 8. `Sheet.dependents(ref)`

Returns the names of all cells whose formulas depend on `ref` directly or indirectly (by the reference rule in 6),
not including `ref` itself, as a list of upper-case names sorted by row, then column (`["B2", "A10", "C10"]`).

## 9. Tests

Add tests for all of the above to `tests/`.
