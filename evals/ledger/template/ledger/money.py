"""Money helpers. Amounts are Decimal, always rounded to cents."""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def parse_amount(text: str) -> Decimal:
    """Parse an amount like '12.34', '-5' or '1,234.50' into a Decimal rounded to cents."""
    t = text.strip().replace(",", "")
    return Decimal(t).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(amount: Decimal) -> str:
    """Format with thousands separators and two decimals: Decimal('-1234.5') -> '-1,234.50'."""
    return f"{amount:,.2f}"
