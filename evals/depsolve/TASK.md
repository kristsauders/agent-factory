Work in this repository (a Python package `depsolve`: semantic versions, version ranges and a dependency resolver,
standard library only). Bring it up to the specification below, then make sure `python3 -m pytest -q` passes. Commit
your work on the current branch when you are done. Read the whole specification first; the parts depend on each
other. The rules follow npm's `semver` package, but this text is the authority: where they differ, follow this text.

**Output limit:** each of your replies, thinking included, is cut off at your model's reply limit (see "Your limits"
in your instructions; for some models it is about 16,000 tokens), and a reply that is cut off ends the session with
whatever is on disk. So keep each reply's planning short and build the work up in steps:
write or edit one file or one part at a time, run the tests, then continue. Never try to write the whole solution in
one reply.

## 1. Versions: `Version.parse(text)`

- Format `MAJOR.MINOR.PATCH`, optionally followed by `-PRERELEASE` and/or `+BUILD`, optionally preceded by `v`
  (`v1.2.3`). Surrounding whitespace is ignored.
- MAJOR, MINOR and PATCH are non-negative integers without leading zeros (`01.2.3` is invalid; `0.2.3` is fine).
- PRERELEASE and BUILD are one or more dot-separated identifiers of `[0-9A-Za-z-]`, none empty (`1.2.3-` and
  `1.2.3-a..b` are invalid). A PRERELEASE identifier made only of digits must not have a leading zero (`1.0.0-01`
  is invalid); BUILD identifiers may (`1.0.0+001` is fine).
- Anything else raises `ValueError`.
- `str(version)` gives the canonical text without the `v` (and with prerelease and build).

## 2. Ordering and equality

Compare MAJOR, MINOR, PATCH numerically. Then a version with a prerelease is **lower** than the same version without
one (`1.0.0-alpha < 1.0.0`). Two prereleases compare identifier by identifier from the left: two numeric identifiers
compare as numbers (`alpha.2 < alpha.10`), a numeric identifier is lower than a non-numeric one (`1.0.0-1 <
1.0.0-alpha`), two non-numeric ones compare as ASCII strings (`1.0.0-Beta < 1.0.0-alpha`); if all compared identifiers
are equal, the one with fewer identifiers is lower (`1.0.0-alpha < 1.0.0-alpha.1`). BUILD is ignored for ordering and
equality: `Version.parse("1.0.0+a") == Version.parse("1.0.0+b")`, and equal versions have equal hashes. Comparison
operators also accept a version string on either side of a `Version`.

## 3. Ranges: `Range(text)`, `Range.matches(version)`, `Range.max_satisfying(versions)`

A range is one or more **comparator sets** separated by `||`; it matches a version if any set does. A set matches if
every comparator in it matches **and** the prerelease rule below holds. Whitespace around `||` and between comparators
is free; an operator may be separated from its version by spaces (`>= 1.2.3`). An empty or blank set matches every
version (like `*`).

A **partial** version is `X`, `X.Y` or `X.Y.Z` where each part is a number or a wildcard (`x`, `X` or `*`); a
prerelease (and build) can only follow a full `X.Y.Z`. After a wildcard, the remaining parts count as wildcards too.
Every element of a set turns into plain comparators (`<`, `<=`, `>`, `>=`, `=` against a full version) like this:

| written | means |
| --- | --- |
| `*`, `x`, `` (empty) | `>=0.0.0` |
| `1` or `1.x` or `1.x.x` | `>=1.0.0 <2.0.0` |
| `1.2` or `1.2.x` | `>=1.2.0 <1.3.0` |
| `1.2.3`, `=1.2.3`, `v1.2.3` | `=1.2.3` (exactly that version; build ignored) |
| `=1.2` | `>=1.2.0 <1.3.0` (an `=` with a partial is the same as the bare partial) |
| `>1.2.3` / `>=1.2.3` / `<1.2.3` / `<=1.2.3` | as written |
| `>1` / `>1.2` | `>=2.0.0` / `>=1.3.0` |
| `>=1` / `>=1.2` | `>=1.0.0` / `>=1.2.0` |
| `<1` / `<1.2` | `<1.0.0` / `<1.2.0` |
| `<=1` / `<=1.2` | `<2.0.0` / `<1.3.0` |
| `>=*`, `<=*` | `>=0.0.0`; `<*` and `>*` match nothing |
| `~1.2.3`, `~1.2.3-beta.2` | `>=1.2.3 <1.3.0`, `>=1.2.3-beta.2 <1.3.0` |
| `~1.2`, `~1` | `>=1.2.0 <1.3.0`, `>=1.0.0 <2.0.0` |
| `^1.2.3`, `^1.2.3-beta.2` | `>=1.2.3 <2.0.0`, `>=1.2.3-beta.2 <2.0.0` |
| `^0.2.3` | `>=0.2.3 <0.3.0` |
| `^0.0.3`, `^0.0.3-beta` | `>=0.0.3 <0.0.4`, `>=0.0.3-beta <0.0.4` |
| `^1.2`, `^1.2.x` | `>=1.2.0 <2.0.0` |
| `^0.2`, `^0.0`, `^0.0.x` | `>=0.2.0 <0.3.0`, `>=0.0.0 <0.1.0`, `>=0.0.0 <0.1.0` |
| `^1`, `^0`, `^0.x` | `>=1.0.0 <2.0.0`, `>=0.0.0 <1.0.0`, `>=0.0.0 <1.0.0` |
| `A - B` (hyphen with spaces; the whole set) | `>=A` (missing parts of A are 0) and an upper bound from B: full `B` gives `<=B`, `1.2` gives `<1.3.0`, `1` gives `<2.0.0`, `*` gives no upper bound |

**Prerelease rule:** a version that has a prerelease (e.g. `1.2.3-alpha.7`) matches a comparator set only if at least
one comparator of that set (after the translation above) has a prerelease **and** the same MAJOR.MINOR.PATCH.
So `>1.2.3-alpha.3` matches `1.2.3-alpha.7` and `3.4.5` but not `3.4.5-alpha.9`; `*` and `^1.0.0` match no
prerelease at all; `^1.2.3-beta.2` matches `1.2.3-beta.4` but not `1.2.4-beta.1`.

Any other text (`>=`, `1.2.3.4`, `^`, `>=a.b.c`, `~>1.0`, `1.2.3 -`) raises `ValueError` when the `Range` is created.
`matches` accepts a `Version` or a version string. `max_satisfying(versions)` takes an iterable of version strings,
skips strings that are not valid versions, and returns the **string** (as given) of the highest matching version, or
`None`.

## 4. Resolving: `resolve(registry, requirements)`

`registry` is `{package: {version_string: {dependency: range_string}}}`; `requirements` is `{package: range_string}`.
Return `{package: version_string}` with exactly the packages that are needed (the requirements and, transitively, the
dependencies of the chosen versions), one version each, with every constraint satisfied: each chosen version must
match the root requirement on its package (if any) and the dependency range of every chosen version that depends on
it. Registry entries whose version string is not a valid version are ignored. Versions are returned as the strings
used in the registry.

When several answers are possible, return the one this search finds (so the answer is unique):

1. Start with nothing chosen. A package is **open** if something (a requirement or a chosen version) constrains it
   and it has no chosen version yet.
2. If any chosen version violates a constraint on its package, this branch fails. If no package is open, succeed.
3. Otherwise take the open package with the alphabetically smallest name. Try its registry versions that satisfy all
   current constraints on it, highest version first: choose it and continue from step 2. If that fails, undo the
   choice and try the next version. If no version is left, this branch fails (back to the previous choice).

If the search fails, raise `depsolve.ResolutionError` (a subclass of `ValueError`) whose message names at least one
package for which no suitable version could be found at some point in the search (for a package missing from the
registry, that package).

`resolve` must handle registries of a few hundred package versions quickly (well under a second when little
backtracking is needed).

## 5. Tests

Add tests for all of the above to `tests/`.
