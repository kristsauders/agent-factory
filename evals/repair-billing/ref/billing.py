"""Subscription billing helpers. Amounts are integer cents. Standard library only."""
import datetime as dt
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal


def is_leap(year):
    return (year % 4 == 0) != (year % 100 == 0) or year % 400 == 0


def days_in_month(year, month):
    if month == 2:
        return 29 if is_leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def add_months(day, months):
    """Same day-of-month `months` later (or earlier); clamped to the last day of a shorter month."""
    total = day.year * 12 + (day.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    return dt.date(year, month, min(day.day, days_in_month(year, month)))


def days_between(start, end):
    """Number of days from start to end, both included."""
    if end < start:
        raise ValueError("end before start")
    return (end - start).days + 1


def prorate(amount, used_start, used_end, period_start, period_end):
    """Part of `amount` for the days used, rounded half to even."""
    used = days_between(used_start, used_end)
    total = days_between(period_start, period_end)
    if used > total:
        raise ValueError("used more days than the period has")
    return int((Decimal(amount) * used / total).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def tax(amount, rate_percent):
    """Tax on `amount` at `rate_percent` (a string like "8.25"), rounded half up."""
    return int((Decimal(amount) * Decimal(rate_percent) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def split_evenly(total, parts):
    """Split `total` into `parts` integers that differ by at most 1; the larger ones come first."""
    if parts < 1:
        raise ValueError("parts must be >= 1")
    base, extra = divmod(total, parts)
    return [base + 1 if i < extra else base for i in range(parts)]


def installments(total, max_per_payment):
    """Fewest equal-ish payments, none above max_per_payment."""
    if max_per_payment <= 0:
        raise ValueError("max_per_payment must be positive")
    count = -(-total // max_per_payment)
    return split_evenly(total, max(count, 1))


def apply_discounts(amount, discounts=None):
    """Apply percentage discounts one after another (each on the already-discounted amount), rounding down after
    each step. Returns (final_amount, applied) where applied lists the cents taken off by each discount."""
    applied = []
    for pct in discounts or []:
        if not 0 <= pct <= 100:
            raise ValueError(f"bad discount {pct}")
        off = amount * pct // 100
        applied.append(off)
        amount -= off
    return amount, applied


def invoice_lines(items):
    """items: iterable of (description, quantity, unit_cents). Returns (lines, total) where lines are
    "description x quantity = cents" strings in input order and total is the sum."""
    items = list(items)
    total = sum(q * c for _, q, c in items)
    lines = [f"{d} x {q} = {q * c}" for d, q, c in items]
    return lines, total


def drop_zero_lines(items):
    """Remove (in place) items whose quantity is 0; return how many were removed."""
    removed = 0
    for i in range(len(items) - 1, -1, -1):
        if items[i][1] is not None and items[i][1] == 0:
            del items[i]
            removed += 1
    return removed


def sort_invoices(invoices):
    """Sort by due date (earliest first), then amount (largest first), then id (smallest first)."""
    return sorted(invoices, key=lambda inv: (inv["due"], -inv["amount"], inv["id"]))


def is_power_of_two(n):
    return n > 0 and (n & (n - 1)) == 0


def next_billing_dates(anchor, count):
    """The next `count` monthly billing dates after `anchor`, each computed from the anchor (not from the previous
    date), so a 31st anchor gives Feb 28/29 and then Mar 31 again."""
    return [add_months(anchor, k) for k in range(1, count + 1)]


def clamp(x, lo, hi):
    return max(lo, min(x, hi))
