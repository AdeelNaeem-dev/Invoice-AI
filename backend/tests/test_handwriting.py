"""Routing and safety rules for handwriting, tested without loading any model."""
import pytest

from ai import handwriting
from ai.document import Word

from .test_api import add, client, make_pdf  # noqa: F401  (fixture re-use)


@pytest.mark.parametrize(
    "raw,expected",
    [("1,050. 00", "1,050.00"), ("InvoiceNumber:A-1", "Invoice Number:A-1"), ("TOTALUSD", "TOTAL USD"),
     ("Date:11September2025", "Date:11 September 2025"), ("AW-4821", "AW-4821"), ("TAX8%", "TAX 8%"), ("InVoice No", "InVoice No"), ("USD 1,0D0.00", "USD 1,000.00"),
     ("50.DD", "50.00"), ("DO-100", "DO-100"), ("20,0001-", "20,000/-"), ("20,000 1-", "20,000/-"), ("20,001-", "20,001-")],
)
def test_tidy(raw, expected):
    assert handwriting.tidy(raw) == expected


def test_receipt_book_wording():
    """The wording of a pre-printed receipt filled in by hand (values are made up)."""
    from ai.document import Document, group_rows
    from ai.extraction import extract_fields

    rows = [["+Powered By AI"], ["Sr.No:", "207"], ["Date Issued:", "05-03-26", "Issue to:", "Sam"],
            ["NO", "DESCRIPTION", "PRICE", "SUB TOTAL"], ["Visa appointment", "12.00"],
            ["GRAND TOTAL", "45000/-"], ["info@example.test www.Example Travel com"]]
    words = [Word(text, 0.05 + c * 0.22, 0.1 + r * 0.08, 0.2 + c * 0.22, 0.13 + r * 0.08)
             for r, row in enumerate(rows) for c, text in enumerate(row)]
    got = {k: v.value for k, v in extract_fields(Document(group_rows(words), "handwriting")).items()}
    assert got == {"vendor": "Example Travel", "invoice_number": "207", "issue_date": "2026-03-05",
                   "currency": "PKR", "total": "45000", "description": "Visa appointment"}


def test_handwritten_records_are_always_marked_for_checking(client, monkeypatch, tmp_path):  # noqa: F811
    from ai.ocr import page_image

    rows = ["Acme Widgets Ltd", "Invoice No: AW-1", "Date: 2025-04-02", "Total USD 110.00"]
    words = [Word(text, 0.1, 0.1 + i * 0.1, 0.6, 0.14 + i * 0.1, 0.9) for i, text in enumerate(rows)]
    monkeypatch.setenv("INVOICEFLOW_OCR_MODE", "handwriting")
    monkeypatch.setattr(handwriting, "read_words", lambda image: (words, True))

    source = tmp_path / "source.pdf"
    source.write_bytes(make_pdf())
    page_image(source).save(tmp_path / "note.png")
    record = add(client, (tmp_path / "note.png").read_bytes(), "note.png")

    assert record["method"] == "handwriting" and "handwritten" in record["validation_flags"]
    assert record["total"] == "110.00"
    assert record["fields"] and all(f["confidence"] <= 0.65 for f in record["fields"])
    fixed = client.patch(f"/api/invoices/{record['id']}", json={"total": "111.00"}).json()
    assert "handwritten" in fixed["validation_flags"]


def test_number_written_slightly_above_its_label():
    from ai.document import Document, group_rows
    from ai.extraction import extract_fields

    lines = group_rows([Word("207", 0.22, 0.10, 0.30, 0.13)]) + group_rows([Word("Sr.No:", 0.05, 0.12, 0.15, 0.14)])
    assert extract_fields(Document(lines, "handwriting"))["invoice_number"].value == "207"


def test_cropped_number_label_and_issue_to_beside_the_date():
    from ai.document import Document, group_rows
    from ai.extraction import extract_fields

    def line(y, text, x=0.01):
        return group_rows([Word(text, x, y, x + 0.4, y + 0.025)])

    lines = (line(0.28, "207", 0.12) + line(0.30, "No:") + line(0.33, "elssued: 05-03-26 Issue to:Sam")
             + line(0.84, "+92 300 0000000"))
    got = {k: v.value for k, v in extract_fields(Document(lines, "handwriting")).items()}
    assert (got["invoice_number"], got["issue_date"], got["currency"]) == ("207", "2026-03-05", "PKR")
