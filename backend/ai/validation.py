"""Business rules. Flags are advisory and independent of the processing status."""
import re
from datetime import date, timedelta

from .money import minor_digits


def totals_match(subtotal: int | None, tax: int | None, total: int | None, currency: str | None) -> bool | None:
    """None when the check is not applicable (missing subtotal or total)."""
    if subtotal is None or total is None:
        return None
    tolerance = 2 if minor_digits(currency) else 1  # rounding on printed invoices
    return abs(subtotal + (tax or 0) - total) <= tolerance


def validate(values: dict) -> list[str]:
    """values holds vendor, invoice_number, issue_date (ISO), currency and *_minor amounts."""
    flags = [f"missing_{name}" for name in ("vendor", "invoice_number", "issue_date", "currency") if not values.get(name)]
    total = values.get("total_minor")
    if total is None:
        flags.append("missing_total")
    elif total <= 0:
        flags.append("non_positive_total")
    if totals_match(values.get("subtotal_minor"), values.get("tax_minor"), total, values.get("currency")) is False:
        flags.append("totals_mismatch")
    issued = values.get("issue_date")
    if issued and date.fromisoformat(issued) > date.today() + timedelta(days=1):
        flags.append("future_date")
    return flags


def normalise_name(name: str | None) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split()
    suffixes = {"ltd", "limited", "llc", "inc", "co", "company", "pvt", "private", "gmbh", "plc", "corp", "the"}
    return "".join(w for w in words if w not in suffixes)


def normalise_number(number: str | None) -> str:
    # OCR commonly confuses O/0 and I/L/1, so compare them as equal.
    cleaned = re.sub(r"[^A-Z0-9]", "", (number or "").upper())
    return cleaned.translate(str.maketrans("OIL", "011"))
