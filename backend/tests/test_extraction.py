from decimal import Decimal

import pytest

from ai.document import Document, Word, group_rows
from ai.extraction import extract_fields, parse_date
from ai.money import from_minor, parse_amount, to_minor
from ai.validation import normalise_name, normalise_number, validate


def doc(*rows: str) -> Document:
    """Lay out text rows; two or more spaces start a new column."""
    words = []
    for r, row in enumerate(rows):
        x = 0.05
        for column in row.split("  "):
            for token in column.split():
                width = len(token) * 0.008
                words.append(Word(token, x, 0.05 + r * 0.04, x + width, 0.065 + r * 0.04))
                x += width + 0.006
            x += 0.08
    return Document(group_rows(words))


def values(document: Document) -> dict:
    return {name: field.value for name, field in extract_fields(document).items()}


@pytest.mark.parametrize(
    "raw,expected",
    [("1,234.56", "1234.56"), ("1.234,56", "1234.56"), ("1 234,56", "1234.56"), ("1,23,456.00", "123456.00"),
     ("12,500", "12500"), ("99", "99"), ("0.50", "0.50"), ("abc", None)],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == (None if expected is None else Decimal(expected))


def test_money_is_exact_and_currency_aware():
    assert to_minor("0.10", "USD") + to_minor("0.20", "USD") == to_minor("0.30", "USD")
    assert to_minor("500", "JPY") == 500 and from_minor(500, "JPY") == "500"
    assert from_minor(1234567, "KWD") == "1234.567"
    for bad in ("1.005", "abc", "NaN", "1e20"):
        with pytest.raises(ValueError):
            to_minor(bad, "USD")


@pytest.mark.parametrize(
    "text,currency,expected",
    [("2025-03-09", None, "2025-03-09"), ("9 March 2025", None, "2025-03-09"), ("Mar 9, 2025", None, "2025-03-09"),
     ("09-Mar-25", None, "2025-03-09"), ("25/03/2025", None, "2025-03-25"), ("03/25/2025", None, "2025-03-25"),
     ("04/05/2025", "GBP", "2025-05-04"), ("04/05/2025", "USD", "2025-04-05")],
)
def test_parse_date(text, currency, expected):
    assert parse_date(text, currency)[0] == expected


def test_impossible_and_ambiguous_dates():
    assert parse_date("31/02/2025") is None
    assert "Ambiguous" in parse_date("04/05/2025")[1]


def test_full_invoice():
    result = values(doc(
        "Acme Widgets Ltd  INVOICE",
        "Invoice No: AW-0042",
        "Invoice Date: 14 January 2026  Due Date: 13 February 2026",
        "Bill To: Someone Else Inc",
        "Description  Amount",
        "Widget  1,000.00",
        "Subtotal  1,000.00",
        "VAT (20%)  200.00",
        "Total Due  GBP 1,200.00",
    ))
    assert result == {
        "vendor": "Acme Widgets Ltd", "customer": "Someone Else Inc", "description": "Widget",
        "invoice_number": "AW-0042", "issue_date": "2026-01-14",
        "currency": "GBP", "subtotal": "1000.00", "tax": "200.00", "total": "1200.00",
    }


def test_tax_ids_are_not_tax_and_split_taxes_are_summed():
    result = values(doc(
        "Delta Traders", "GST No: 123456789", "Tax Invoice", "Subtotal  100.00",
        "CGST 9%  9.00", "SGST 9%  9.00", "Grand Total  118.00",
    ))
    assert result["tax"] == "18.00" and result["total"] == "118.00"


def test_bill_to_name_is_not_the_vendor_and_missing_fields_stay_missing():
    result = values(doc("INVOICE", "Bill To: Customer Co", "Hello there"))
    assert result.get("vendor") != "Customer Co"
    assert "total" not in result and "invoice_number" not in result


def test_validation_flags():
    base = {"vendor": "A", "invoice_number": "1", "issue_date": "2025-01-01", "currency": "USD",
            "subtotal_minor": 100, "tax_minor": 10, "total_minor": 110}
    assert validate(base) == []
    assert validate({**base, "total_minor": 500}) == ["totals_mismatch"]
    assert validate({**base, "issue_date": "2999-01-01"}) == ["future_date"]
    assert "missing_total" in validate({**base, "total_minor": None})


def test_duplicate_keys_tolerate_ocr_noise():
    assert normalise_name("ACME Widgets Ltd.") == normalise_name("Acme Widgets")
    assert normalise_number("PI-2025-001") == normalise_number("P1 2025 OO1")


def test_item_descriptions_come_from_the_description_column():
    from ai.document import Document, Word, group_rows
    from ai.extraction import extract_fields

    def row(y, *cells):
        return [Word(text, x, y, x + 0.01 * len(text), y + 0.02) for x, text in cells]

    words = (
        row(0.1, (0.05, "Issued to: Example Buyer"))
        + row(0.2, (0.05, "NO"), (0.15, "DESCRIPTION"), (0.6, "PRICE"), (0.8, "SUB TOTAL"))
        + row(0.3, (0.05, "1"), (0.15, "Visa appointment"), (0.6, "30.00"))
        + row(0.4, (0.15, "File preparation 20.00"))
        + row(0.5, (0.15, "Balance"))
        + row(0.6, (0.5, "GRAND TOTAL"), (0.8, "50.00"))
    )
    fields = extract_fields(Document(lines=group_rows(words)))
    assert fields["customer"].value == "Example Buyer"
    assert fields["description"].value == "Visa appointment; File preparation"
