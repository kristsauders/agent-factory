from depsolve import Range, Version, resolve


def test_version_order():
    assert Version.parse("1.2.3") < Version.parse("1.10.0")


def test_simple_ranges():
    assert Range(">=1.2.0 <2.0.0").matches("1.5.0")
    assert not Range("^1.2.0").matches("2.0.0")
    assert Range("1.0.0 || 2.0.0").matches("2.0.0")


def test_resolve_simple():
    registry = {
        "app": {"1.0.0": {"lib": "^1.0.0"}},
        "lib": {"1.0.0": {}, "1.3.0": {}, "2.0.0": {}},
    }
    assert resolve(registry, {"app": "^1.0.0"}) == {"app": "1.0.0", "lib": "1.3.0"}
