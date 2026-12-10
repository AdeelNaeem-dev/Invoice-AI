"""Money and number helpers. Amounts are stored as integer minor units, never floats."""
import re
from decimal import Decimal, InvalidOperation

MINOR_DIGITS = {"JPY": 0, "KRW": 0, "BHD": 3, "KWD": 3, "OMR": 3, "JOD": 3}

# 1,234.56 | 1.234,56 | 1 234,56 | 1,23,456.00 | 99
AMOUNT_RE = re.compile(
    r"(?<![\w.,])-?(?:\d{1,3}(?:(?:[,.]\d{2,3})+|(?:[  ]\d{3})+(?:[.,]\d{1,3})?)|\d+(?:[.,]\d{1,3})?)(?![\w]|[.,]\d)"
)


def minor_digits(currency: str | None) -> int:
    return MINOR_DIGITS.get((currency or "").upper(), 2)


def parse_amount(raw: str, currency: str | None = None) -> Decimal | None:
    """Parse a printed amount in either decimal-point or decimal-comma style."""
    text = raw.strip().replace(" ", "").replace(" ", "")
    if not re.fullmatch(r"-?\d[\d.,]*", text):
        return None
    last = max(text.rfind("."), text.rfind(","))
    if last != -1:
        tail = len(text) - last - 1
        head = text[:last]
        other = "." if text[last] == "," else ","
        # A final group of 3 digits is a thousands group unless the currency has 3 decimals
        # or the other separator already appeared (1.234,567).
        is_decimal = tail in (1, 2) or (tail == 3 and (minor_digits(currency) == 3 or other in head))
        if is_decimal:
            text = re.sub(r"[.,]", "", head) + "." + text[last + 1 :]
        else:
            text = re.sub(r"[.,]", "", text)
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def to_minor(value: str | Decimal | None, currency: str | None = None) -> int | None:
    """Canonical decimal string -> integer minor units. Raises ValueError if not representable."""
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"'{value}' is not a decimal amount") from exc
    if not number.is_finite() or abs(number) >= Decimal("1e12"):
        raise ValueError("Amount is out of range")
    scaled = number.scaleb(minor_digits(currency))
    if scaled != scaled.to_integral_value():
        raise ValueError(f"Too many decimal places for {currency or 'this currency'}")
    return int(scaled)


def from_minor(value: int | None, currency: str | None = None) -> str | None:
    if value is None:
        return None
    digits = minor_digits(currency)
    return f"{Decimal(value).scaleb(-digits):.{digits}f}"
