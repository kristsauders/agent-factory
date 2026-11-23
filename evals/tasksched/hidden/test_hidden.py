"""Hidden acceptance tests for the tasksched task (never shown to the model)."""
import pytest

import tasksched
from tasksched import Task, order, parse


def T(name, deps=(), priority=0, duration=1):
    return Task(name, list(deps), priority, duration)


def tasks_of(*ts):
    return {t.name: t for t in ts}


# 1. parse: stripped deps, comments
def test_parse_strips_deps():
    t = parse("lib:\nutil:\napp: lib,  util \n")
    assert t["app"].deps == ["lib", "util"]


def test_parse_no_empty_deps():
    t = parse("a:\nb: a, \n")
    assert t["b"].deps == ["a"]
    assert t["a"].deps == []


def test_parse_comments():
    text = "# build file\n\na: [duration=2]  # first\n   # indented comment\nb: a [priority=3] # trailing, with comma\n"
    t = parse(text)
    assert set(t) == {"a", "b"}
    assert t["b"].deps == ["a"] and t["b"].priority == 3 and t["a"].duration == 2


def test_parse_options_any_order():
    t = parse("x: [duration=4] [priority=-1]\n")
    assert t["x"].duration == 4 and t["x"].priority == -1


# 2. parse errors
def test_parse_duplicate_line_number():
    with pytest.raises(ValueError, match=r"^line 4:"):
        parse("a:\n# c\nb: a\na: b\n")


def test_parse_missing_colon():
    with pytest.raises(ValueError, match=r"^line 2:"):
        parse("a:\nb a\n")


# 3. priority order
def test_order_priority_example():
    t = tasks_of(T("a"), T("b", priority=5), T("c", ["a"], priority=9))
    assert order(t) == ["b", "a", "c"]


def test_order_priority_then_name():
    t = tasks_of(T("d", priority=1), T("c", priority=1), T("b"), T("a", ["b"], priority=7))
    assert order(t) == ["c", "d", "b", "a"]


def test_order_ready_set_recomputed():
    # after placing z (priority 3), y becomes ready with priority 10 and must beat x (priority 2)
    t = tasks_of(T("z", priority=3), T("x", priority=2), T("y", ["z"], priority=10))
    assert order(t) == ["z", "y", "x"]


def test_order_respects_deps():
    t = tasks_of(T("a", ["b", "c"], priority=100), T("b", ["c"]), T("c"))
    assert order(t) == ["c", "b", "a"]


def test_order_empty():
    assert order({}) == []


# 4. cycles and unknown deps
def test_cycle_error_type():
    assert issubclass(tasksched.CycleError, ValueError)


def test_cycle_two():
    with pytest.raises(tasksched.CycleError) as e:
        order(tasks_of(T("a", ["b"]), T("b", ["a"])))
    assert "a" in str(e.value) and "b" in str(e.value)


def test_cycle_names_all_members():
    t = tasks_of(T("start"), T("alpha", ["start", "gamma"]), T("beta", ["alpha"]), T("gamma", ["beta"]))
    with pytest.raises(tasksched.CycleError) as e:
        order(t)
    msg = str(e.value)
    assert all(n in msg for n in ("alpha", "beta", "gamma"))


def test_self_cycle():
    with pytest.raises(tasksched.CycleError):
        order(tasks_of(T("solo", ["solo"])))


def test_unknown_dep():
    with pytest.raises(ValueError) as e:
        order(tasks_of(T("app", ["ghost"])))
    assert not isinstance(e.value, KeyError)
    assert "app" in str(e.value) and "ghost" in str(e.value)


# 5. critical path
def test_critical_path_basic():
    t = tasks_of(T("a", duration=2), T("b", ["a"], duration=3), T("c", ["a"], duration=1), T("d", ["b", "c"], duration=4))
    assert tasksched.critical_path(t) == (9, ["a", "b", "d"])


def test_critical_path_independent_longest():
    t = tasks_of(T("x", duration=10), T("y", duration=3), T("z", ["y"], duration=3))
    assert tasksched.critical_path(t) == (10, ["x"])


def test_critical_path_tie_smallest_list():
    t = tasks_of(T("b", duration=2), T("a", duration=2), T("c", ["a", "b"], duration=1))
    assert tasksched.critical_path(t) == (3, ["a", "c"])


def test_critical_path_tie_different_lengths():
    # (4, ["m"]) vs (4, ["k", "l"]): ["k", "l"] < ["m"]
    t = tasks_of(T("m", duration=4), T("k", duration=2), T("l", ["k"], duration=2))
    assert tasksched.critical_path(t) == (4, ["k", "l"])


def test_critical_path_empty():
    assert tasksched.critical_path({}) == (0, [])


# 6. schedule
def test_schedule_one_worker_follows_order():
    t = tasks_of(T("a", duration=2), T("b", priority=5, duration=1), T("c", ["a"], priority=9, duration=3))
    assert tasksched.schedule(t, 1) == {"b": (0, 1), "a": (1, 3), "c": (3, 6)}


def test_schedule_two_workers():
    t = tasks_of(T("a", duration=3), T("b", duration=1), T("c", ["b"], duration=1), T("d", ["a", "c"], duration=2))
    assert tasksched.schedule(t, 2) == {"a": (0, 3), "b": (0, 1), "c": (1, 2), "d": (3, 5)}


def test_schedule_no_idle_worker():
    t = tasks_of(T("long", priority=9, duration=5), T("x"), T("y"), T("z"))
    s = tasksched.schedule(t, 2)
    assert s["long"] == (0, 5)
    assert sorted(s[n] for n in "xyz") == [(0, 1), (1, 2), (2, 3)]
    assert s["x"] == (0, 1) and s["y"] == (1, 2) and s["z"] == (2, 3)


def test_schedule_dep_finishes_exactly_now():
    t = tasks_of(T("a", duration=2), T("b", duration=2), T("c", ["a"], duration=1), T("d", priority=-1, duration=1))
    s = tasksched.schedule(t, 2)
    assert s["a"] == (0, 2) and s["b"] == (0, 2)
    assert s["c"] == (2, 3) and s["d"] == (2, 3)


def test_schedule_priority_when_worker_frees():
    t = tasks_of(T("a", duration=1), T("b", duration=4), T("lo", priority=1, duration=1), T("hi", ["a"], priority=5, duration=1))
    # time 0: lo (priority 1) and a start; time 1: hi (priority 5) beats b
    s = tasksched.schedule(t, 2)
    assert s["lo"] == (0, 1)
    assert s["a"] == (0, 1)
    assert s["hi"] == (1, 2)
    assert s["b"] == (1, 5)


def test_schedule_many_workers():
    t = tasks_of(T("a"), T("b"), T("c", ["a", "b"]))
    assert tasksched.schedule(t, 10) == {"a": (0, 1), "b": (0, 1), "c": (1, 2)}


@pytest.mark.parametrize("bad", [0, -1])
def test_schedule_bad_workers(bad):
    with pytest.raises(ValueError):
        tasksched.schedule(tasks_of(T("a")), bad)


def test_schedule_empty():
    assert tasksched.schedule({}, 3) == {}
