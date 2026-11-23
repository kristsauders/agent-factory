from datetime import date
from decimal import Decimal

from ledger import Ledger, Transaction, fmt, parse_amount


def test_parse_simple():
    assert parse_amount("12.345") == Decimal("12.35")
    assert parse_amount("1,234.5") == Decimal("1234.50")


def test_fmt():
    assert fmt(Decimal("-1234.5")) == "-1,234.50"


def test_balance_total():
    led = Ledger()
    led.add(Transaction(date(2026, 1, 5), "checking", Decimal("100.00")))
    led.add(Transaction(date(2026, 1, 9), "checking", Decimal("-30.00")))
    led.add(Transaction(date(2026, 1, 9), "savings", Decimal("5.00")))
    assert led.balance("checking") == Decimal("70.00")
    assert led.accounts() == ["checking", "savings"]
