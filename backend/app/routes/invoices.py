import hashlib
import io
import re
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ai.money import to_minor
from ai.ocr import page_image
from ai.preprocessing import DocumentError

from .. import services
from ..config import MAX_UPLOAD_BYTES, data_dir
from ..db.database import get_session
from ..db.models import Invoice, ReviewEvent, Vendor, now
from ..schemas.invoice import ApproveRequest, InvoiceDetail, InvoicePage, InvoiceUpdate, UploadResult
from ..worker import worker

router = APIRouter(prefix="/api/invoices", tags=["invoices"])

# The type is decided by content, never by the client's file name or header.
SIGNATURES = (
    (b"%PDF-", ".pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
    (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
)


def load(session: Session, invoice_id: int) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    return invoice


def file_path(invoice: Invoice) -> Path:
    path = data_dir() / "uploads" / invoice.stored_name
    if not path.is_file():
        raise HTTPException(404, "The stored file is missing")
    return path


@router.post("/upload", response_model=UploadResult, status_code=201)
def upload(file: UploadFile, session: Session = Depends(get_session)):
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    kind = next(((ext, mime) for magic, ext, mime in SIGNATURES if data.startswith(magic)), None)
    if kind is None:
        raise HTTPException(415, "Only PDF, JPG and PNG files are supported")

    extension, content_type = kind
    name = re.split(r"[\\/]", file.filename or "document")[-1]
    name = "".join(c for c in name if c.isprintable())[-200:] or "document"
    stored = uuid.uuid4().hex + extension
    (data_dir() / "uploads" / stored).write_bytes(data)

    invoice = Invoice(
        original_name=name,
        stored_name=stored,
        content_type=content_type,
        file_size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    session.add(invoice)
    session.flush()
    invoice.duplicate_of_id, invoice.duplicate_kind = services.find_duplicate(session, invoice)
    session.commit()
    result = UploadResult(
        id=invoice.id,
        status=invoice.status,
        duplicate_of_id=invoice.duplicate_of_id,
        duplicate_kind=invoice.duplicate_kind,
    )
    worker.submit(invoice.id)
    return result


@router.get("", response_model=InvoicePage)
def list_invoices(
    q: str | None = Query(None, max_length=100),
    status: str | None = None,
    vendor_id: int | None = None,
    flagged: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: str = Query("created_at", pattern="^(created_at|issue_date|total|vendor|status)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(Invoice).outerjoin(Vendor, Invoice.vendor_id == Vendor.id)
    if q:
        term = "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        query = query.where(
            or_(*(column.ilike(term, escape="\\") for column in (
                Vendor.name, Invoice.customer, Invoice.description, Invoice.invoice_number, Invoice.original_name
            )))
        )
    if status:
        query = query.where(Invoice.status == status)
    if vendor_id:
        query = query.where(Invoice.vendor_id == vendor_id)
    if flagged is not None:
        has_flag = or_(func.json_array_length(Invoice.validation_flags) > 0, Invoice.duplicate_kind.is_not(None))
        query = query.where(has_flag if flagged else ~has_flag)
    query = query.where(*services.issued_between(date_from, date_to))
    total = session.scalar(select(func.count()).select_from(query.subquery()))

    column = {
        "created_at": Invoice.created_at,
        "issue_date": Invoice.issue_date,
        "total": Invoice.total_minor,
        "vendor": func.lower(Vendor.name),
        "status": Invoice.status,
    }[sort]
    direction = column.asc() if order == "asc" else column.desc()
    rows = session.scalars(query.order_by(direction.nulls_last(), Invoice.id.desc()).limit(limit).offset(offset))
    return InvoicePage(items=[services.summary(i) for i in rows.unique()], total=total)


@router.get("/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(invoice_id: int, session: Session = Depends(get_session)):
    return services.detail(load(session, invoice_id))


@router.get("/{invoice_id}/file")
def download_original(invoice_id: int, session: Session = Depends(get_session)):
    invoice = load(session, invoice_id)
    return FileResponse(
        file_path(invoice),
        media_type=invoice.content_type,
        filename=invoice.original_name,
        content_disposition_type="inline",
    )


@router.get("/{invoice_id}/preview")
def preview(invoice_id: int, session: Session = Depends(get_session)):
    """Page 1 as PNG, so field positions can be highlighted for PDFs and images alike."""
    path = file_path(load(session, invoice_id))
    try:
        image = page_image(path)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, "Preview is not available for this file") from exc
    image.thumbnail((1400, 2000))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.patch("/{invoice_id}", response_model=InvoiceDetail)
def update_invoice(invoice_id: int, changes: InvoiceUpdate, session: Session = Depends(get_session)):
    invoice = load(session, invoice_id)
    if invoice.status in ("queued", "processing"):
        raise HTTPException(409, "The invoice is still being processed")
    data = changes.model_dump(exclude_unset=True, mode="json")
    before = services.detail(invoice).model_dump()
    currency = data.get("currency", invoice.currency)

    # Re-express existing amounts too: changing currency can change the number of decimals.
    amounts = {n: data[n] if n in data else before[n] for n in ("subtotal", "tax", "total")}
    try:
        minor = {n: to_minor(v, currency) for n, v in amounts.items()}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    if "vendor" in data:
        invoice.vendor = services.get_or_create_vendor(session, data["vendor"])
        if invoice.vendor and data["vendor"]:
            invoice.vendor.name = data["vendor"]  # accept spelling corrections
    for name in ("customer", "description"):
        if name in data:
            setattr(invoice, name, data[name] or None)
    if "invoice_number" in data:
        invoice.invoice_number = data["invoice_number"] or None
    if "issue_date" in data:
        invoice.issue_date = data["issue_date"]
    invoice.currency = currency
    invoice.subtotal_minor, invoice.tax_minor, invoice.total_minor = minor["subtotal"], minor["tax"], minor["total"]

    after = services.detail(invoice).model_dump()
    changed = [n for n in InvoiceUpdate.model_fields if before[n] != after[n]]
    if changed:
        invoice.events.extend(ReviewEvent(field=n, old_value=before[n], new_value=after[n]) for n in changed)
        invoice.status, invoice.approved_at, invoice.error = "needs_review", None, None
        services.revalidate(invoice)
        services.refresh_duplicates(session)
        services.prune_vendors(session)
    session.commit()
    session.refresh(invoice)
    return services.detail(invoice)


@router.post("/{invoice_id}/approve", response_model=InvoiceDetail)
def approve(invoice_id: int, body: ApproveRequest | None = None, session: Session = Depends(get_session)):
    invoice = load(session, invoice_id)
    if invoice.status == "approved":
        return services.detail(invoice)
    if invoice.status != "needs_review":
        raise HTTPException(409, f"An invoice with status '{invoice.status}' cannot be approved")
    services.revalidate(invoice)
    flags = invoice.validation_flags
    missing = [f for f in ("missing_vendor", "missing_issue_date", "missing_currency", "missing_total") if f in flags]
    if missing:
        raise HTTPException(422, "Fill in required fields first: " + ", ".join(f[8:].replace("_", " ") for f in missing))
    warnings = [f for f in ("totals_mismatch", "non_positive_total", "future_date") if f in flags]
    if invoice.duplicate_kind:
        warnings.append(f"{invoice.duplicate_kind}_duplicate")
    if warnings and not (body and body.override_warnings):
        raise HTTPException(409, {"message": "This record has warnings", "warnings": warnings})
    invoice.status, invoice.approved_at = "approved", now()
    invoice.events.append(
        ReviewEvent(field="status", old_value="needs_review", new_value="approved" + (" (override)" if warnings else ""))
    )
    session.commit()
    session.refresh(invoice)
    return services.detail(invoice)


@router.post("/{invoice_id}/retry", response_model=UploadResult)
def retry(invoice_id: int, session: Session = Depends(get_session)):
    invoice = load(session, invoice_id)
    if invoice.status != "failed":
        raise HTTPException(409, "Only failed invoices can be retried")
    invoice.status, invoice.error = "queued", None
    session.commit()
    worker.submit(invoice.id)
    return UploadResult(id=invoice.id, status="queued")


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, session: Session = Depends(get_session)):
    invoice = load(session, invoice_id)
    path = data_dir() / "uploads" / invoice.stored_name
    session.delete(invoice)
    session.flush()
    services.refresh_duplicates(session)
    services.prune_vendors(session)
    # Remove the file first: if that fails the record survives and delete can be retried.
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        session.rollback()
        raise HTTPException(409, "The file is in use; try again in a moment") from exc
    session.commit()
    return Response(status_code=204)
