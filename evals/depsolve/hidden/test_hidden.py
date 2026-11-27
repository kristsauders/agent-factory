"""Hidden acceptance tests for the `depsolve` eval. Each test is one point."""
import time

import pytest

from depsolve import Range, ResolutionError, Version, resolve


# ---- 1. parsing
@pytest.mark.parametrize("text,canon", [
    ("1.2.3", "1.2.3"), ("v1.2.3", "1.2.3"), (" 0.0.0 ", "0.0.0"), ("1.2.3-alpha.1", "1.2.3-alpha.1"),
    ("1.2.3+build.5", "1.2.3+build.5"), ("1.2.3-rc-1+001", "1.2.3-rc-1+001"), ("10.20.30-x.7.z.92", "10.20.30-x.7.z.92"),
])
def test_parse_valid(text, canon):
    assert str(Version.parse(text)) == canon


@pytest.mark.parametrize("bad", ["1.2", "01.2.3", "1.02.3", "1.2.3-", "1.2.3-a..b", "1.0.0-01", "1.2.3+", "a.b.c",
                                 "1.2.3.4", "", "1.2.3 4", "-1.2.3"])
def test_parse_invalid(bad):
    with pytest.raises(ValueError):
        Version.parse(bad)


# ---- 2. ordering
ORDER = ["1.0.0-0", "1.0.0-1", "1.0.0-2", "1.0.0-10", "1.0.0-Beta", "1.0.0-alpha", "1.0.0-alpha.1",
         "1.0.0-alpha.2", "1.0.0-alpha.10", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0",
         "1.0.1-0", "1.0.1", "1.2.0", "1.10.0", "2.0.0"]


def test_total_order():
    vs = [Version.parse(s) for s in ORDER]
    for i in range(len(vs)):
        for j in range(len(vs)):
            assert (vs[i] < vs[j]) == (i < j), (ORDER[i], ORDER[j])


def test_sorting_shuffled():
    import random
    rnd = random.Random(7)
    shuffled = ORDER[:]
    rnd.shuffle(shuffled)
    assert [str(v) for v in sorted(Version.parse(s) for s in shuffled)] == ORDER


def test_build_ignored():
    a, b = Version.parse("1.0.0+a"), Version.parse("1.0.0+b")
    assert a == b and hash(a) == hash(b) and not a < b
    assert len({a, b, Version.parse("1.0.0")}) == 1


def test_compare_with_strings():
    v = Version.parse("1.2.3")
    assert v == "1.2.3" and v < "1.2.4" and "1.2.2" < v and v >= "1.2.3-beta"


# ---- 3. ranges
CASES = [
    ("*", "1.2.3", True), ("*", "1.2.3-beta", False), ("", "0.0.1", True), ("x", "9.9.9", True),
    ("1", "1.9.9", True), ("1", "2.0.0", False), ("1.x", "1.0.0", True), ("1.x.x", "0.9.9", False),
    ("1.2", "1.2.9", True), ("1.2", "1.3.0", False), ("1.2.*", "1.2.0", True),
    ("1.2.3", "1.2.3+b1", True), ("=1.2.3", "1.2.4", False), ("v1.2.3", "1.2.3", True), ("=1.2", "1.2.7", True),
    (">1.2.3", "1.2.4", True), (">1.2.3", "1.2.3", False), ("<=1.2.3", "1.2.3", True), ("<1.2.3", "1.2.3", False),
    (">1", "1.9.0", False), (">1", "2.0.0", True), (">1.2", "1.2.9", False), (">1.2", "1.3.0", True),
    (">=1", "1.0.0", True), (">=1.2", "1.1.9", False), ("<1", "0.9.9", True), ("<1", "1.0.0", False),
    ("<1.2", "1.1.9", True), ("<1.2", "1.2.0", False), ("<=1", "1.9.9", True), ("<=1", "2.0.0", False),
    ("<=1.2", "1.2.9", True), ("<=1.2", "1.3.0", False), (">=*", "0.0.0", True), ("<*", "0.0.0", False),
    (">*", "5.0.0", False),
    ("~1.2.3", "1.2.9", True), ("~1.2.3", "1.3.0", False), ("~1.2.3", "1.2.2", False), ("~1.2", "1.2.0", True),
    ("~1", "1.9.0", True), ("~1", "2.0.0", False), ("~1.2.3-beta.2", "1.2.3-beta.4", True),
    ("~1.2.3-beta.2", "1.2.4-beta.1", False), ("~1.2.3-beta.2", "1.2.5", True),
    ("^1.2.3", "1.9.9", True), ("^1.2.3", "2.0.0", False), ("^1.2.3", "1.2.2", False), ("^0.2.3", "0.2.9", True),
    ("^0.2.3", "0.3.0", False), ("^0.0.3", "0.0.3", True), ("^0.0.3", "0.0.4", False),
    ("^0.0.3-beta", "0.0.3-pr.2", True), ("^0.0.3-beta", "0.0.3", True), ("^1.2.3-beta.2", "1.2.3-beta.4", True),
    ("^1.2.3-beta.2", "1.2.4-beta.1", False), ("^1.2.3-beta.2", "1.9.0", True), ("^1.2", "1.9.0", True),
    ("^1.2.x", "1.1.0", False), ("^0.2", "0.2.5", True), ("^0.2", "0.3.0", False), ("^0.0", "0.0.9", True),
    ("^0.0", "0.1.0", False), ("^0.0.x", "0.0.5", True), ("^1", "1.5.0", True), ("^0", "0.9.0", True),
    ("^0", "1.0.0", False), ("^0.x", "0.5.5", True), ("^1.0.0", "1.1.0-alpha", False),
    ("1.2.3 - 2.3.4", "2.3.4", True), ("1.2.3 - 2.3.4", "2.3.5", False), ("1.2 - 2.3.4", "1.2.0", True),
    ("1.2.3 - 2.3", "2.3.9", True), ("1.2.3 - 2.3", "2.4.0", False), ("1.2.3 - 2", "2.9.9", True),
    ("1.2.3 - 2", "3.0.0", False), ("1.2.3 - *", "99.0.0", True), ("1.2.3 - 2.3.4", "1.2.2", False),
    (">=1.2.3 <2", "1.5.0", True), (">= 1.2.3  < 2", "2.0.0", False), (">=1.0.0 <=1.0.0", "1.0.0", True),
    ("1.2.7 || >=1.2.9 <2.0.0", "1.2.8", False), ("1.2.7 || >=1.2.9 <2.0.0", "1.4.6", True),
    ("<1.0.0 || >=2.0.0", "1.5.0", False), (" || 1.0.0", "3.0.0", True),
    (">1.2.3-alpha.3", "1.2.3-alpha.7", True), (">1.2.3-alpha.3", "3.4.5", True),
    (">1.2.3-alpha.3", "3.4.5-alpha.9", False), (">=1.2.3-alpha.3 <1.2.4", "1.2.3-beta", True),
    ("<2.0.0", "2.0.0-alpha", False), ("1.x || >=2.5.0-rc.1", "2.5.0-rc.2", True),
]


@pytest.mark.parametrize("rng,ver,want", CASES)
def test_range(rng, ver, want):
    assert Range(rng).matches(ver) is want


def test_matches_accepts_version_object():
    assert Range("^1.0.0").matches(Version.parse("1.4.0"))


@pytest.mark.parametrize("bad", [">=", "1.2.3.4", "^", ">=a.b.c", "~>1.0", "1.2.3 -", "1.2.3 - 2.3.4 - 5", "!1.0.0"])
def test_bad_ranges(bad):
    with pytest.raises(ValueError):
        Range(bad)


def test_max_satisfying():
    vs = ["1.2.3", "v1.9.0", "1.10.0", "2.0.0", "not-a-version", "1.10.1-beta"]
    assert Range("^1.2.0").max_satisfying(vs) == "1.10.0"
    assert Range("~1.9").max_satisfying(vs) == "v1.9.0"
    assert Range(">=3").max_satisfying(vs) is None
    assert Range(">=1.10.1-alpha").max_satisfying(vs) == "2.0.0"


# ---- 4. resolver
def test_resolve_needs_backtracking():
    reg = {
        "a": {"2.0.0": {"c": "^2.0.0"}, "1.0.0": {"c": "^1.0.0"}},
        "b": {"1.0.0": {"c": "^1.0.0"}},
        "c": {"1.0.0": {}, "1.5.0": {}, "2.0.0": {}},
    }
    assert resolve(reg, {"a": "*", "b": "*"}) == {"a": "1.0.0", "b": "1.0.0", "c": "1.5.0"}


def test_resolve_alphabetical_order_decides():
    # deciding "a" first (highest) forces the lower "z"; that is the required answer
    reg = {
        "a": {"2.0.0": {"z": "1.0.0"}, "1.0.0": {}},
        "z": {"2.0.0": {}, "1.0.0": {}},
    }
    assert resolve(reg, {"z": "*", "a": "*"}) == {"a": "2.0.0", "z": "1.0.0"}


def test_resolve_deep_backtracking():
    reg = {
        "a": {"3.0.0": {"b": "^3.0.0"}, "2.0.0": {"b": "^2.0.0"}, "1.0.0": {"b": "^1.0.0"}},
        "b": {"3.0.0": {"d": "^3.0.0"}, "2.0.0": {"d": "^2.0.0"}, "1.0.0": {"d": "^1.0.0"}},
        "d": {"3.0.0": {"e": "^9.0.0"}, "2.0.0": {"e": "^2.0.0"}, "1.0.0": {"e": "^1.0.0"}},
        "e": {"1.0.0": {}, "2.0.0": {}},
    }
    assert resolve(reg, {"a": "*"}) == {"a": "2.0.0", "b": "2.0.0", "d": "2.0.0", "e": "2.0.0"}


def test_resolve_later_constraint_on_chosen_package():
    # x is chosen before y; y's highest version conflicts with the chosen x, so a lower y is used
    reg = {
        "x": {"1.0.0": {}, "2.0.0": {}},
        "y": {"2.0.0": {"x": "^1.0.0"}, "1.0.0": {"x": "*"}},
    }
    assert resolve(reg, {"x": "*", "y": "*"}) == {"x": "2.0.0", "y": "1.0.0"}


def test_resolve_only_needed_packages_and_registry_strings():
    reg = {
        "app": {"v1.0.0": {"lib": "~1.1"}, "garbage": {"nope": "*"}},
        "lib": {"1.1.0": {}, "1.1.5": {}, "1.2.0": {}},
        "unused": {"1.0.0": {}},
    }
    assert resolve(reg, {"app": "1"}) == {"app": "v1.0.0", "lib": "1.1.5"}


def test_resolve_prerelease_only_when_asked():
    reg = {"p": {"1.0.0": {}, "1.1.0-beta.1": {}}}
    assert resolve(reg, {"p": "^1.0.0"}) == {"p": "1.0.0"}
    assert resolve(reg, {"p": "^1.1.0-beta.0"}) == {"p": "1.1.0-beta.1"}


def test_resolve_conflict_names_package():
    reg = {
        "a": {"1.0.0": {"c": "^1.0.0"}},
        "b": {"1.0.0": {"c": "^2.0.0"}},
        "c": {"1.0.0": {}, "2.0.0": {}},
    }
    with pytest.raises(ResolutionError) as e:
        resolve(reg, {"a": "*", "b": "*"})
    assert "c" in str(e.value)
    assert isinstance(e.value, ValueError)


def test_resolve_missing_package():
    with pytest.raises(ResolutionError) as e:
        resolve({"a": {"1.0.0": {"ghost": "^1.0.0"}}}, {"a": "*"})
    assert "ghost" in str(e.value)


def test_resolve_root_requirement_on_dependency():
    reg = {"a": {"1.0.0": {"b": ">=1.0.0"}}, "b": {"1.0.0": {}, "3.0.0": {}}}
    assert resolve(reg, {"a": "*", "b": "<2"}) == {"a": "1.0.0", "b": "1.0.0"}


def test_resolve_empty():
    assert resolve({}, {}) == {}


def test_resolve_cyclic_dependencies():
    reg = {"a": {"1.0.0": {"b": "^1.0.0"}}, "b": {"1.0.0": {"a": "^1.0.0"}, "1.1.0": {"a": "^2.0.0"}}}
    assert resolve(reg, {"a": "*"}) == {"a": "1.0.0", "b": "1.0.0"}


def test_resolve_big_registry_fast():
    reg = {}
    for i in range(40):
        reg[f"p{i:02d}"] = {f"1.{j}.0": ({f"p{i + 1:02d}": "^1.0.0"} if i < 39 else {}) for j in range(15)}
    t = time.time()
    res = resolve(reg, {"p00": "^1.0.0"})
    assert time.time() - t < 1.0
    assert len(res) == 40 and all(v == "1.14.0" for v in res.values())
