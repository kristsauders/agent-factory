"""Hidden acceptance tests for the `sheet` eval. Each test is one point; the score is how many pass."""
import time

import pytest

import sheet
from sheet import Sheet


def S(**cells):
    s = Sheet()
    for k, v in cells.items():
        s.set(k, v)
    return s


def ev(formula, **cells):
    s = S(**cells)
    s.set("Z99", formula)
    return s.get("Z99")


# ---- 1. references
@pytest.mark.parametrize("letters,num", [("A", 1), ("Z", 26), ("AA", 27), ("AZ", 52), ("BA", 53), ("ZZ", 702),
                                         ("AAA", 703), ("XFD", 16384)])
def test_columns_roundtrip(letters, num):
    assert sheet.col_to_num(letters) == num
    assert sheet.num_to_col(num) == letters


def test_lowercase_refs_and_far_cells():
    s = S(aa10="5")
    assert s.get("AA10") == 5.0
    s.set("XFD1048576", "=aa10*2")
    assert s.get("xfd1048576") == 10.0


@pytest.mark.parametrize("bad", ["A0", "XFE1", "1A", "A", "", "A1048577", "AAAA1"])
def test_bad_refs(bad):
    s = Sheet()
    with pytest.raises(ValueError):
        s.set(bad, "1")
    with pytest.raises(ValueError):
        s.get(bad)


def test_out_of_range_ref_in_formula_is_syntax_error():
    s = Sheet()
    with pytest.raises(ValueError):
        s.set("A1", "=A0+1")


# ---- 2. contents
def test_contents_kinds():
    s = Sheet()
    s.set("A1", " 12 ")
    s.set("A2", "true")
    s.set("A3", "  hi ")
    s.set("A4", "=a1 + 1")
    s.set("A5", 3)
    s.set("A6", False)
    s.set("A7", "1e3")
    s.set("A8", ".5")
    s.set("A9", "+7")
    assert s.contents("A1") == 12.0 and s.get("A1") == 12.0
    assert s.contents("A2") is True
    assert s.contents("A3") == "  hi "
    assert s.contents("A4") == "=a1 + 1"
    assert s.get("A4") == 13.0
    assert s.contents("A5") == 3.0 and isinstance(s.contents("A5"), float)
    assert s.get("A6") is False
    assert s.get("A7") == 1000.0 and s.get("A8") == 0.5 and s.get("A9") == 7.0
    assert s.contents("B1") is None


def test_clear():
    s = S(A1="5", A2="=A1")
    s.set("A1", "")
    assert s.get("A1") is None and s.get("A2") == 0.0
    s.set("A2", None)
    assert s.contents("A2") is None


@pytest.mark.parametrize("bad", ["=1+", "=(1", "=1)", "=", "=SUM()", "=IF(1)", "=ROUND(1)", "=NOT(1,2)",
                                 "=1 2", "=A1:", "=@"])
def test_syntax_errors_keep_old_contents(bad):
    s = S(A1="=2*3")
    with pytest.raises(ValueError):
        s.set("A1", bad)
    assert s.contents("A1") == "=2*3"
    assert s.get("A1") == 6.0


def test_unknown_function_is_not_syntax_error():
    assert ev("=FOO(1/0)") == "#NAME?"
    assert ev("=foo+1") == "#NAME?"


# ---- 3. syntax and precedence
@pytest.mark.parametrize("f,want", [
    ("=10-3-2", 5.0), ("=12/3/2", 2.0), ("=2^3^2", 64.0), ("=-2^2", 4.0), ("=2^-1", 0.5),
    ("=2+3*4", 14.0), ("=(2+3)*4", 20.0), ("=2*3^2", 18.0), ("=-(1+2)*-3", 9.0), ("=+5", 5.0),
    ("= 1 + 2 ", 3.0), ("=1e3/4", 250.0), ("=.5*4", 2.0), ("=1+2=3", True), ("=1+2<>3", False),
    ("=2^0.5*2^0.5", pytest.approx(2.0)), ("=--3", 3.0),
])
def test_precedence(f, want):
    assert ev(f) == want


def test_dollar_refs_and_ranges_any_corner():
    s = S(A1="1", B1="2", A2="3", B2="4")
    s.set("C1", "=$A$1+A$2+$B1")
    s.set("C2", "=SUM(B2:A1)")
    assert s.get("C1") == 6.0
    assert s.get("C2") == 10.0


# ---- 4. values, conversion, errors
def test_text_and_bool_formulas():
    assert ev('="abc"') == "abc"
    assert ev("=TRUE") is True
    assert ev("=true+1") == 2.0
    assert ev("=A1", A1="hello") == "hello"
    assert ev("=A1") == 0.0


@pytest.mark.parametrize("f,want", [
    ("=1/0", "#DIV/0!"), ("=0^-1", "#DIV/0!"), ("=(-8)^(1/3)", "#NUM!"), ("=10^400", "#NUM!"),
    ('="x"+1', "#VALUE!"), ("=1/0+\"x\"*2", "#DIV/0!"), ('="x"*2+1/0', "#VALUE!"), ("=-\"a\"", "#VALUE!"),
])
def test_errors(f, want):
    assert ev(f) == want


def test_error_propagates_through_cells():
    s = S(A1="=1/0", A2="=A1+1", A3='="t"', A4="=A3*2", A5="=A4+A2")
    assert s.get("A2") == "#DIV/0!"
    assert s.get("A5") == "#VALUE!"


def test_range_result_and_range_in_arithmetic():
    assert ev("=A1:A3", A1="1") == "#VALUE!"
    assert ev("=A1:A2+1", A1="1") == "#VALUE!"


@pytest.mark.parametrize("f,want", [
    ('="abc"="ABC"', True), ('="a"<"B"', True), ("=1<\"a\"", True), ('="z"<FALSE', True), ("=TRUE>FALSE", True),
    ("=FALSE<0", False), ("=A1=0", True), ('=A1=""', True), ("=A1=FALSE", True), ("=A1=A2", True),
    ("=2>=2", True), ("=3<=2", False),
])
def test_comparisons(f, want):
    assert ev(f) is want


# ---- 5. functions
def test_sum_family_ranges_skip_text_bool_empty():
    s = S(A1="1", B1="text", A2="TRUE", B2="4", A3="=2*3")
    s.set("C1", "=SUM(A1:B3)")
    s.set("C2", "=AVERAGE(A1:B3)")
    s.set("C3", "=MIN(A1:B3)")
    s.set("C4", "=MAX(A1:B3)")
    s.set("C5", "=COUNT(A1:B3)")
    assert s.get("C1") == 11.0
    assert s.get("C2") == pytest.approx(11 / 3)
    assert s.get("C3") == 1.0 and s.get("C4") == 6.0
    assert s.get("C5") == 3.0


def test_single_ref_argument_acts_like_range():
    s = S(A1="text", A2="TRUE")
    s.set("B1", "=SUM(A1, A2, 5)")
    assert s.get("B1") == 5.0


def test_direct_arguments():
    assert ev("=SUM(TRUE, 2, 3)") == 6.0
    assert ev('=SUM("a", 1)') == "#VALUE!"
    assert ev("=SUM(1, 1/0)") == "#DIV/0!"


def test_empty_results():
    assert ev("=SUM(A1:A3)") == 0.0
    assert ev("=MIN(A1:A3)") == 0.0
    assert ev("=MAX(A1:A3)") == 0.0
    assert ev("=AVERAGE(A1:A3)") == "#DIV/0!"


def test_first_error_row_by_row():
    s = S(A2="=1/0", B1='="x"*1')
    s.set("C1", "=SUM(A1:B2)")
    assert s.get("C1") == "#VALUE!"


def test_count_never_errors():
    s = S(A1="=1/0", A2="2", A3="x")
    s.set("B1", '=COUNT(A1:A3, "y", TRUE, 1/0, 4)')
    assert s.get("B1") == 3.0


def test_if():
    assert ev("=IF(TRUE, 1, 1/0)") == 1.0
    assert ev("=IF(0, 1/0, 2)") == 2.0
    assert ev("=IF(0, 1)") is False
    assert ev("=IF(A1, 1, 2)") == 2.0
    assert ev('=IF("x", 1, 2)') == "#VALUE!"
    assert ev("=IF(1/0, 1, 2)") == "#DIV/0!"
    assert ev("=IF(A1:A2, 1, 2)") == "#VALUE!"
    assert ev("=if(2>1, \"yes\", \"no\")") == "yes"


def test_and_or_not():
    s = S(A1="1", A2="x", A3="FALSE")
    s.set("B1", "=AND(A1:A3)")
    s.set("B2", "=OR(A2)")
    s.set("B3", "=NOT(A3)")
    assert s.get("B1") is False
    assert s.get("B2") == "#VALUE!"
    assert s.get("B3") is True
    assert ev("=AND(1, TRUE)") is True
    assert ev('=OR(0, "x")') == "#VALUE!"
    assert ev("=NOT(0)") is True


@pytest.mark.parametrize("f,want", [
    ("=ROUND(2.5,0)", 3.0), ("=ROUND(-2.5,0)", -3.0), ("=ROUND(2.675,2)", 2.68), ("=ROUND(0.125,2)", 0.13),
    ("=ROUND(1250,-2)", 1300.0), ("=ROUND(3.14159,2.9)", 3.14), ("=ROUND(-0.375,2)", -0.38), ("=ABS(-4)", 4.0),
])
def test_round_abs(f, want):
    assert ev(f) == pytest.approx(want, abs=1e-12)


def test_function_names_any_case():
    assert ev("=sum(1,2)+Max(3,4)") == 7.0


# ---- 6. cycles and size
def test_cycle_cells_and_dependents():
    s = S(A1="=B1+1", B1="=A1", C1="=A1*2", D1="5")
    assert s.get("A1") == "#CYCLE!"
    assert s.get("B1") == "#CYCLE!"
    assert s.get("C1") == "#CYCLE!"
    assert s.get("D1") == 5.0
    s.set("B1", "7")
    assert s.get("A1") == 8.0 and s.get("C1") == 16.0


def test_self_cycle_via_untaken_branch_and_range():
    s = S(A1="=IF(TRUE, 1, A1)", B5="=SUM(B1:B10)")
    assert s.get("A1") == "#CYCLE!"
    assert s.get("B5") == "#CYCLE!"


def test_cycle_does_not_poison_untaken_branch():
    s = S(A1="=B1", B1="=A1", C1="=IF(FALSE, A1, 3)")
    assert s.get("C1") == 3.0


def test_long_chain():
    s = Sheet()
    s.set("A1", "1")
    for i in range(2, 10001):
        s.set(f"A{i}", f"=A{i - 1}+1")
    assert s.get("A10000") == 10000.0
    s.set("A1", "101")
    t = time.time()
    assert s.get("A10000") == 10100.0
    assert time.time() - t < 1.0


def test_long_cycle():
    s = Sheet()
    for i in range(1, 5001):
        s.set(f"A{i}", f"=A{i % 5000 + 1}+1")
    assert s.get("A2500") == "#CYCLE!"


# ---- 7. fill
def test_fill_example():
    s = S(A2="=sum(A1, $B$1) + C$1")
    s.fill("A2", "B4")
    assert s.contents("B4") == "=sum(B3, $B$1) + D$1"


def test_fill_range_values_and_formulas():
    s = S(A1="1", A2="2", A3="3", B1="=A1*10")
    s.fill("B1", "B1:B3")
    assert [s.get(f"B{i}") for i in (1, 2, 3)] == [10.0, 20.0, 30.0]
    assert s.contents("B3") == "=A3*10"
    s.set("C1", "hello")
    s.fill("C1", "D2:C2")
    assert s.contents("C2") == "hello" and s.contents("D2") == "hello"


def test_fill_keeps_text_in_quotes_and_names():
    s = S(B2='=IF(A1>0, "A1 ok", Sum(A1:A3))')
    s.fill("B2", "C3")
    assert s.contents("C3") == '=IF(B2>0, "A1 ok", Sum(B2:B4))'


def test_fill_off_sheet_gives_ref():
    s = S(B3="=A2+$D$1+SUM(A1:B2)", A2="1")
    s.fill("B3", "A2")
    assert s.contents("A2") == "=#REF!+$D$1+SUM(#REF!:A1)"
    assert s.get("A2") == "#REF!"
    s2 = S(B2="=SUM(A1:B2)")
    s2.fill("B2", "A2")
    assert s2.get("A2") == "#REF!"


def test_fill_empty_source_clears():
    s = S(A1="5", B1="6")
    s.fill("C1", "A1:B1")
    assert s.get("A1") is None and s.get("B1") is None


def test_fill_lowercase_ref_written_upper():
    s = S(A1="=b1*2")
    s.fill("A1", "A2")
    assert s.contents("A2") == "=B2*2"


# ---- 8. dependents
def test_dependents_sorted_row_then_column():
    s = S(A1="1", B2="=A1", A10="=B2", C10="=SUM(A1:A2)", D3="=7", B1="=A10")
    assert s.dependents("A1") == ["B1", "B2", "A10", "C10"]
    assert s.dependents("a2") == ["C10"]
    assert s.dependents("D3") == []


def test_dependents_with_cycle_excludes_self():
    s = S(A1="=B1", B1="=A1")
    assert s.dependents("A1") == ["B1"]
