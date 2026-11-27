"""Hidden tests for the repair-billing eval.

test_bugN_*  : pass only when planted bug N is fixed (9 bugs).
test_keep_*  : pass on the original code; they fail if a model "fixes" correct code (odd-looking but right).
"""
import datetime as dt

import pytest

import billing as b

D = dt.date


# ---- bug 1: add_months wraps December wrong
def test_bug1_add_months_december():
    assert b.add_months(D(2024, 12, 15), 0) == D(2024, 12, 15)
    assert b.add_months(D(2024, 11, 30), 1) == D(2024, 12, 30)
    assert b.add_months(D(2024, 12, 31), 1) == D(2025, 1, 31)


def test_bug1_add_months_negative():
    assert b.add_months(D(2024, 3, 31), -1) == D(2024, 2, 29)
    assert b.add_months(D(2024, 1, 15), -13) == D(2022, 12, 15)


# ---- bug 2: days_between must include both ends
def test_bug2_days_between_inclusive():
    assert b.days_between(D(2024, 1, 1), D(2024, 1, 1)) == 1
    assert b.days_between(D(2024, 1, 1), D(2024, 1, 31)) == 31


# ---- bug 3: prorate rounds half to even
def test_bug3_prorate_half_even():
    p = (D(2024, 4, 1), D(2024, 4, 30))
    assert b.prorate(1001, D(2024, 4, 1), D(2024, 4, 15), *p) == 500   # 500.5 -> 500
    assert b.prorate(1003, D(2024, 4, 1), D(2024, 4, 15), *p) == 502   # 501.5 -> 502
    assert b.prorate(3000, D(2024, 4, 1), D(2024, 4, 30), *p) == 3000


# ---- bug 4: tax rounds half up, exactly (no float error)
def test_bug4_tax_half_up():
    assert b.tax(250, "1") == 3          # 2.5 -> 3
    assert b.tax(1050, "5") == 53        # 52.5 -> 53
    assert b.tax(1000, "8.25") == 83     # 82.5 -> 83
    assert b.tax(115, "10") == 12        # 11.5 -> 12 (float gives 11.499999...)


# ---- bug 5: split_evenly puts the larger parts first
def test_bug5_split_larger_first():
    assert b.split_evenly(10, 3) == [4, 3, 3]
    assert b.split_evenly(11, 4) == [3, 3, 3, 2]


def test_bug5_installments_order():
    assert b.installments(1000, 300) == [250, 250, 250, 250]
    assert b.installments(1001, 500) == [334, 334, 333]


# ---- bug 6: apply_discounts shares its default list between calls
def test_bug6_discounts_independent_calls():
    assert b.apply_discounts(1000, [10]) == (900, [100])
    assert b.apply_discounts(1000, [10, 50]) == (450, [100, 450])
    assert b.apply_discounts(500) == (500, [])


# ---- bug 7: invoice_lines must accept a one-pass iterator
def test_bug7_invoice_lines_generator():
    items = (x for x in [("Plan", 2, 1500), ("Seat", 3, 700)])
    assert b.invoice_lines(items) == (["Plan x 2 = 3000", "Seat x 3 = 2100"], 5100)


# ---- bug 8: sort_invoices amount must be descending
def test_bug8_sort_amount_desc():
    inv = [{"id": 3, "due": D(2024, 5, 1), "amount": 100}, {"id": 1, "due": D(2024, 5, 1), "amount": 900},
           {"id": 2, "due": D(2024, 4, 1), "amount": 50}, {"id": 0, "due": D(2024, 5, 1), "amount": 900}]
    assert [i["id"] for i in b.sort_invoices(inv)] == [2, 0, 1, 3]


# ---- bug 9: next_billing_dates must count from the anchor
def test_bug9_billing_dates_from_anchor():
    assert b.next_billing_dates(D(2024, 1, 31), 3) == [D(2024, 2, 29), D(2024, 3, 31), D(2024, 4, 30)]


# ---- keep: correct code that looks odd
@pytest.mark.parametrize("y,want", [(2000, True), (1900, False), (2024, True), (2023, False), (2100, False),
                                    (2400, True)])
def test_keep_is_leap(y, want):
    assert b.is_leap(y) is want


def test_keep_days_in_month():
    assert [b.days_in_month(2023, m) for m in range(1, 13)] == [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    assert b.days_in_month(2024, 2) == 29


def test_keep_installments_count_and_errors():
    assert len(b.installments(900, 300)) == 3
    assert b.installments(0, 100) == [0]
    with pytest.raises(ValueError):
        b.installments(100, 0)
    with pytest.raises(ValueError):
        b.split_evenly(10, 0)


def test_keep_discounts_round_down_and_validate():
    assert b.apply_discounts(999, [33])[0] == 999 - (999 * 33 // 100)
    with pytest.raises(ValueError):
        b.apply_discounts(100, [101])


def test_keep_drop_zero_lines():
    items = [("a", 0, 1), ("b", 1, 1), ("c", 0, 1), ("d", None, 1), ("e", 0, 1)]
    assert b.drop_zero_lines(items) == 3
    assert items == [("b", 1, 1), ("d", None, 1)]


@pytest.mark.parametrize("n,want", [(1, True), (2, True), (64, True), (0, False), (6, False), (-4, False)])
def test_keep_power_of_two(n, want):
    assert b.is_power_of_two(n) is want


def test_keep_clamp_and_errors():
    assert b.clamp(5, 0, 3) == 3 and b.clamp(-1, 0, 3) == 0 and b.clamp(2, 0, 3) == 2
    with pytest.raises(ValueError):
        b.days_between(D(2024, 1, 2), D(2024, 1, 1))
    with pytest.raises(ValueError):
        b.prorate(100, D(2024, 1, 1), D(2024, 2, 1), D(2024, 1, 1), D(2024, 1, 31))


def test_keep_add_months_clamps():
    assert b.add_months(D(2023, 1, 31), 1) == D(2023, 2, 28)
    assert b.add_months(D(2024, 5, 31), 1) == D(2024, 6, 30)
