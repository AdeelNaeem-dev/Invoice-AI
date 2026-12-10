"""End-to-end API tests on generated documents, including error and privacy cases."""
import io
import time

import openpyxl
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from ai.ocr import find_tesseract, page_image


def make_pdf(vendor="Acme Widgets Ltd", number="AW-0042", total="110.00", extra="") -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, invariant=1)
    rows = [vendor, f"Invoice No: {number}", "Invoice Date: 2025-04-02", "Subtotal  USD 100.00",
            "Tax  USD 10.00", f"Total Due  USD {total}", extra]
    for index, row in enumerate(rows):
        c.drawString(60, 780 - index * 24, row)
    c.save()
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INVOICEFLOW_DATA_DIR", str(tmp_path))
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def upload(client, data: bytes, name="invoice.pdf"):
    return client.post("/api/invoices/upload", files={"file": (name, data, "application/octet-stream")})


def wait(client, invoice_id: int) -> dict:
    deadline = time.time() + 90
    while time.time() < deadline:
        record = client.get(f"/api/invoices/{invoice_id}").json()
        if record["status"] not in ("queued", "processing"):
            return record
        time.sleep(0.05)
    raise AssertionError("processing timed out")


def add(client, data: bytes, name="invoice.pdf") -> dict:
    response = upload(client, data, name)
    assert response.status_code == 201, response.text
    return wait(client, response.json()["id"])


def test_upload_review_approve_export_delete(client, tmp_path):
    record = add(client, make_pdf())
    assert record["status"] == "needs_review" and record["method"] == "pdf_text"
    assert (record["vendor"], record["invoice_number"], record["total"]) == ("Acme Widgets Ltd", "AW-0042", "110.00")
    assert record["validation_flags"] == []
    assert all(f["bbox"] and 0 <= f["confidence"] <= 1 for f in record["fields"])
    url = f"/api/invoices/{record['id']}"
    assert client.get(url + "/preview").headers["content-type"] == "image/png"

    approved = client.post(url + "/approve").json()
    assert approved["status"] == "approved"
    stats = client.get("/api/analytics").json()
    assert stats["totals"] == [{"currency": "USD", "total": "110.00", "count": 1}]
    assert stats["monthly"] == [{"currency": "USD", "month": "2025-04", "total": "110.00"}]

    assert "Acme Widgets Ltd" in client.get("/api/export?format=csv").content.decode("utf-8-sig")
    sheet = openpyxl.load_workbook(io.BytesIO(client.get("/api/export?format=xlsx").content)).active
    assert sheet.max_row == 2

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert list((tmp_path / "uploads").iterdir()) == []


def test_correction_is_audited_and_reopens_the_record(client):
    record = add(client, make_pdf(total="999.00"))
    url = f"/api/invoices/{record['id']}"
    assert "totals_mismatch" in record["validation_flags"]
    blocked = client.post(url + "/approve")
    assert blocked.status_code == 409 and blocked.json()["detail"]["warnings"] == ["totals_mismatch"]

    fixed = client.patch(url, json={"total": "110.00"}).json()
    assert fixed["validation_flags"] == []
    assert [(e["field"], e["old_value"], e["new_value"]) for e in fixed["events"]] == [("total", "999.00", "110.00")]
    assert client.post(url + "/approve").json()["status"] == "approved"
    assert client.patch(url, json={"vendor": "Acme Widgets Limited"}).json()["status"] == "needs_review"


@pytest.mark.parametrize("body", [{"total": "1.234"}, {"total": "abc"}, {"currency": "DOLLARS"},
                                  {"issue_date": "2025-02-30"}, {"status": "approved"}])
def test_invalid_corrections_are_rejected(client, body):
    record = add(client, make_pdf())
    assert client.patch(f"/api/invoices/{record['id']}", json=body).status_code == 422


def test_cannot_approve_without_required_fields(client):
    record = add(client, make_pdf())
    url = f"/api/invoices/{record['id']}"
    client.patch(url, json={"total": None})
    assert client.post(url + "/approve", json={"override_warnings": True}).status_code == 422


def test_exact_and_likely_duplicates(client):
    first = add(client, make_pdf())
    exact = add(client, make_pdf())
    likely = add(client, make_pdf(extra="Reissued copy"))
    other = add(client, make_pdf(number="AW-0043"))
    assert first["duplicate_kind"] is None
    assert (exact["duplicate_kind"], exact["duplicate_of_id"]) == ("exact", first["id"])
    assert (likely["duplicate_kind"], likely["duplicate_of_id"]) == ("likely", first["id"])
    assert other["duplicate_kind"] is None
    assert client.post(f"/api/invoices/{exact['id']}/approve").status_code == 409

    # Deleting the original re-points later copies instead of leaving a dangling reference.
    client.delete(f"/api/invoices/{first['id']}")
    assert client.get(f"/api/invoices/{exact['id']}").json()["duplicate_kind"] is None
    assert client.get(f"/api/invoices/{likely['id']}").json()["duplicate_of_id"] == exact["id"]


def test_list_search_filter_and_sort(client):
    add(client, make_pdf())
    add(client, make_pdf(vendor="Beta Supplies", number="BS-9", total="500.00"))
    assert client.get("/api/invoices?q=beta").json()["total"] == 1
    assert client.get("/api/invoices?q=%25").json()["total"] == 0  # wildcards are literal
    assert client.get("/api/invoices?flagged=true").json()["total"] == 1
    totals = [i["total"] for i in client.get("/api/invoices?sort=total&order=asc").json()["items"]]
    assert totals == ["110.00", "500.00"]


@pytest.mark.parametrize("data,status", [(b"", 400), (b"MZ not an invoice", 415), (b"%PDF-" + b"0" * (11 * 1024 * 1024), 413)])
def test_bad_uploads(client, data, status):
    assert upload(client, data).status_code == status


def test_corrupt_file_fails_recoverably(client):
    record = add(client, b"%PDF-1.7 garbage", "../../evil.pdf")
    assert record["status"] == "failed" and "corrupt" in record["error"]
    assert record["original_name"] == "evil.pdf"
    assert client.post(f"/api/invoices/{record['id']}/retry").status_code == 200
    assert wait(client, record["id"])["status"] == "failed"


def test_export_neutralises_spreadsheet_formulas(client):
    record = add(client, make_pdf())
    client.patch(f"/api/invoices/{record['id']}", json={"vendor": "=HYPERLINK(1)"})
    assert "'=HYPERLINK(1)" in client.get("/api/export?status=all").text


def test_other_websites_cannot_write_or_rebind(client):
    foreign = {"origin": "https://example.com"}
    files = {"file": ("a.pdf", make_pdf(), "application/pdf")}
    assert client.post("/api/invoices/upload", files=files, headers=foreign).status_code == 403
    assert "access-control-allow-origin" not in client.get("/api/invoices", headers=foreign).headers
    assert client.get("/api/invoices", headers={"host": "attacker.example"}).status_code == 400


@pytest.mark.skipif(not find_tesseract(), reason="Tesseract is not installed")
def test_image_upload_uses_ocr(client, tmp_path):
    source = tmp_path / "source.pdf"
    source.write_bytes(make_pdf())
    image = io.BytesIO()
    page_image(source).save(image, "PNG")
    record = add(client, image.getvalue(), "scan.png")
    assert record["method"] == "ocr" and record["total"] == "110.00"


def test_date_range_filters_dashboard_figures(client):
    record = add(client, make_pdf())  # issued 2025-04-02
    client.post(f"/api/invoices/{record['id']}/approve")
    for query, expected in [("date_from=2025-04-02&date_to=2025-04-02", 1), ("date_from=2025-04-03", 0),
                            ("date_to=2025-04-01", 0), ("date_from=2025-01-01", 1)]:
        assert client.get(f"/api/invoices?{query}").json()["total"] == expected, query
        stats = client.get(f"/api/analytics?{query}").json()
        assert stats["counts"]["approved"] == expected and len(stats["totals"]) == expected, query
    assert client.get("/api/analytics?date_from=yesterday").status_code == 422


def test_export_follows_the_date_range(client):
    record = add(client, make_pdf())  # issued 2025-04-02
    client.post(f"/api/invoices/{record['id']}/approve")
    inside = client.get("/api/export?format=xlsx&date_from=2025-04-01&date_to=2025-04-30")
    assert openpyxl.load_workbook(io.BytesIO(inside.content)).active.max_row == 2
    assert "invoices_2025-04-01_to_2025-04-30.xlsx" in inside.headers["content-disposition"]
    outside = client.get("/api/export?format=xlsx&date_from=2025-05-01")
    assert openpyxl.load_workbook(io.BytesIO(outside.content)).active.max_row == 1  # header only


def test_customer_and_description(client):
    record = add(client, make_pdf(extra="Bill To: Example Buyer"))
    assert record["customer"] == "Example Buyer"
    url = f"/api/invoices/{record['id']}"
    changed = client.patch(url, json={"description": "Visa appointment"}).json()
    assert changed["description"] == "Visa appointment"
    assert client.get("/api/invoices", params={"q": "appointment"}).json()["total"] == 1
    assert client.post(url + "/approve", json={}).status_code == 200
    assert client.get("/api/analytics").json()["customers"][0]["customer"] == "Example Buyer"
    assert "Visa appointment" in client.get("/api/export").text


def test_old_database_gains_the_new_columns(tmp_path, monkeypatch):
    from sqlalchemy import inspect, text

    from app.db import database

    monkeypatch.setenv("INVOICEFLOW_DATA_DIR", str(tmp_path))
    database.init_db()
    with database._engine.begin() as connection:
        connection.execute(text("ALTER TABLE invoices DROP COLUMN customer"))
        connection.execute(text("ALTER TABLE invoices DROP COLUMN description"))
    database.init_db()
    columns = {c["name"] for c in inspect(database._engine).get_columns("invoices")}
    assert {"customer", "description"} <= columns
