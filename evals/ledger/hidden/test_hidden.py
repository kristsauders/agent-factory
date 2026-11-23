"""Hidden acceptance tests for TASK.md. The model never sees this file."""
import decimal
from datetime import date
from decimal import Decimal

import pytest

from ledger import Ledger, Transaction, load_csv, parse_amount

D = Decimal


def mk(*rows):
    led = Ledger()
    for day, acct, amt in rows:
        led.add(Transaction(day, acct, D(amt)))
    return led


# 1. balance as_of inclusive
def test_balance_as_of_includes_same_day():
    led = mk((date(2026, 1, 5), "c", "10"), (date(2026, 1, 6), "c", "5"), (date(2026, 1, 7), "c", "1"))
    assert led.balance("c", as_of=date(2026, 1, 6)) == D("15")


def test_balance_as_of_before_everything():
    led = mk((date(2026, 1, 5), "c", "10"))
    assert led.balance("c", as_of=date(2026, 1, 4)) == D("0")


def test_balance_without_as_of_unchanged():
    led = mk((date(2026, 1, 5), "c", "10"), (date(2030, 1, 5), "c", "-3"))
    assert led.balance("c") == D("7")


# 2. parse_amount
@pytest.mark.parametrize("text,want", [
    ("(12.34)", "-12.34"), ("$1,200", "1200.00"), ("-$5.5", "-5.50"), ("($3)", "-3.00"),
    ("  7.005 ", "7.01"), ("0", "0.00"), ("1,234.5", "1234.50"), ("-0.004", "0.00"),
])
def test_parse_amount_formats(text, want):
    got = parse_amount(text)
    assert got == D(want)
    assert got.as_tuple().exponent == -2


@pytest.mark.parametrize("text", ["", "abc", "1.2.3", "$", "()", "   "])
def test_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_parse_amount_not_invalid_operation():
    try:
        parse_amount("abc")
    except ValueError:
        pass
    except decimal.InvalidOperation:  # InvalidOperation subclasses ArithmeticError, not ValueError
        pytest.fail("raised InvalidOperation")


# 3. transfer
def test_transfer_records_two_sides():
    led = Ledger()
    led.transfer(date(2026, 2, 1), "checking", "savings", D("25.00"), memo="move")
    assert led.balance("checking") == D("-25.00")
    assert led.balance("savings") == D("25.00")
    txs = led.transactions()
    assert len(txs) == 2
    assert {t.memo for t in txs} == {"move"}
    assert {t.day for t in txs} == {date(2026, 2, 1)}


@pytest.mark.parametrize("amount,frm,to", [(D("0"), "a", "b"), (D("-1"), "a", "b"), (D("5"), "a", "a")])
def test_transfer_rejects(amount, frm, to):
    led = Ledger()
    with pytest.raises(ValueError):
        led.transfer(date(2026, 2, 1), frm, to, amount)
    assert led.transactions() == []


# 4. monthly_summary
def test_monthly_summary_sorted_and_netted():
    led = mk((date(2026, 3, 2), "c", "5"), (date(2026, 1, 31), "c", "10"), (date(2026, 1, 1), "c", "-4"),
             (date(2025, 12, 31), "c", "1"), (date(2026, 3, 1), "x", "100"))
    s = led.monthly_summary("c")
    assert list(s.items()) == [("2025-12", D("1")), ("2026-01", D("6")), ("2026-03", D("5"))]


def test_monthly_summary_empty():
    assert Ledger().monthly_summary("nobody") == {}


def test_monthly_summary_zero_month_kept():
    led = mk((date(2026, 4, 1), "c", "5"), (date(2026, 4, 2), "c", "-5"))
    assert led.monthly_summary("c") == {"2026-04": D("0")}


# 5. load_csv errors with physical line numbers
def write(tmp_path, text):
    p = tmp_path / "t.csv"
    p.write_text(text)
    return p


def test_load_csv_ok_with_blank_lines(tmp_path):
    p = write(tmp_path, "date,account,amount,memo\n2026-01-01,c,10,a\n\n2026-01-02,c,(2.50),\n")
    led = load_csv(p)
    assert led.balance("c") == D("7.50")


@pytest.mark.parametrize("bad,line", [
    ("2026-13-01,c,1,m", 4), ("2026-01-01,,1,m", 4), ("2026-01-01, ,1,m", 4), ("2026-01-01,c,abc,m", 4),
])
def test_load_csv_reports_line(tmp_path, bad, line):
    p = write(tmp_path, "date,account,amount,memo\n2026-01-01,c,10,a\n\n" + bad + "\n")
    with pytest.raises(ValueError) as e:
        load_csv(p)
    assert str(e.value).startswith(f"line {line}:"), str(e.value)


def test_load_csv_memo_optional(tmp_path):
    p = write(tmp_path, "date,account,amount\n2026-01-01,c,10\n")
    led = load_csv(p)
    assert led.transactions()[0].memo == ""
