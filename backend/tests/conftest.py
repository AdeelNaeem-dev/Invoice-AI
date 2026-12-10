import pytest


@pytest.fixture(autouse=True)
def printed_ocr(monkeypatch):
    monkeypatch.setenv("INVOICEFLOW_OCR_MODE", "printed")
