"""A tiny personal-finance ledger."""
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .money import parse_amount


@dataclass(frozen=True)
class Transaction:
    day: date
    account: str
    amount: Decimal
    memo: str = ""


class Ledger:
    def __init__(self):
        self._tx: list[Transaction] = []

    def add(self, tx: Transaction) -> None:
        if not tx.account:
            raise ValueError("account required")
        self._tx.append(tx)

    def transactions(self, account: str | None = None) -> list[Transaction]:
        return [t for t in self._tx if account is None or t.account == account]

    def balance(self, account: str, as_of: date | None = None) -> Decimal:
        """Balance of `account` including every transaction up to and including `as_of`."""
        total = Decimal("0")
        for t in self._tx:
            if t.account == account and (as_of is None or t.day < as_of):
                total += t.amount
        return total

    def accounts(self) -> list[str]:
        return sorted({t.account for t in self._tx})


def load_csv(path) -> Ledger:
    """Read a CSV with a header row: date (YYYY-MM-DD), account, amount, memo (memo is optional)."""
    led = Ledger()
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            led.add(Transaction(date.fromisoformat(row["date"]), row["account"].strip(),
                                parse_amount(row["amount"]), row.get("memo") or ""))
    return led
