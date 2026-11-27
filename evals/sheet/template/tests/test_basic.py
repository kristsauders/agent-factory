from sheet import Sheet


def test_numbers_and_text():
    s = Sheet()
    s.set("A1", "12")
    s.set("A2", "hello")
    assert s.get("A1") == 12.0
    assert s.get("A2") == "hello"
    assert s.get("B7") is None


def test_simple_formula():
    s = Sheet()
    s.set("A1", "2")
    s.set("A2", "3")
    s.set("A3", "=A1*A2+1")
    assert s.get("A3") == 7.0
    s.set("A1", "10")
    assert s.get("A3") == 31.0
