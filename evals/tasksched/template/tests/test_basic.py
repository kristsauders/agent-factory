from tasksched import Task, order, parse


def test_order_chain():
    tasks = {"a": Task("a"), "b": Task("b", ["a"]), "c": Task("c", ["b"])}
    assert order(tasks) == ["a", "b", "c"]


def test_parse_simple():
    tasks = parse("lib:\napp: lib [priority=2] [duration=3]\n")
    assert [d.strip() for d in tasks["app"].deps] == ["lib"]
    assert tasks["app"].priority == 2
    assert tasks["app"].duration == 3
