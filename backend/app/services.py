"""Record-level logic shared by the worker and the API."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.money import from_minor
from ai.validation import normalise_name, normalise_number, validate

from .db.models import Invoice, Vendor
from .schemas.invoice import InvoiceDetail, InvoiceSummary


def issued_between(date_from: date | None, date_to: date | None) -> list:
    """SQL conditions for an inclusive issue-date range. Undated records fall outside any range."""
    conditions = []
    if date_from:
        conditions.append(Invoice.issue_date >= date_from.isoformat())
    if date_to:
        conditions.append(Invoice.issue_date <= date_to.isoformat())
    return conditions


def get_or_create_vendor(session: Session, name: str | None) -> Vendor | None:
    if not name:
        return None
    key = normalise_name(name) or name.lower()
    vendor = session.scalar(select(Vendor).where(Vendor.normalised == key))
    if vendor is None:
        vendor = Vendor(name=name, normalised=key)
        session.add(vendor)
        session.flush()
    return vendor


def prune_vendors(session: Session) -> None:
    session.flush()
    used = select(Invoice.vendor_id).where(Invoice.vendor_id.is_not(None))
    for vendor in session.scalars(select(Vendor).where(Vendor.id.not_in(used))):
        session.delete(vendor)


def find_duplicate(session: Session, invoice: Invoice) -> tuple[int | None, str | None]:
    """Compare only with older records, so the first copy is never flagged."""
    older = select(Invoice.id).where(Invoice.id < invoice.id).order_by(Invoice.id)
    exact = session.scalar(older.where(Invoice.sha256 == invoice.sha256).limit(1))
    if exact:
        return exact, "exact"
    if invoice.number_key and invoice.vendor_id:
        likely = session.scalar(
            older.where(Invoice.number_key == invoice.number_key, Invoice.vendor_id == invoice.vendor_id).limit(1)
        )
        if likely:
            return likely, "likely"
    return None, None


def refresh_duplicates(session: Session) -> None:
    """Re-evaluate after an edit or delete changes which records match."""
    session.flush()
    for invoice in session.scalars(select(Invoice).order_by(Invoice.id)):
        invoice.duplicate_of_id, invoice.duplicate_kind = find_duplicate(session, invoice)


def values_of(invoice: Invoice) -> dict:
    return {
        "vendor": invoice.vendor.name if invoice.vendor else None,
        "invoice_number": invoice.invoice_number,
        "issue_date": invoice.issue_date,
        "currency": invoice.currency,
        "subtotal_minor": invoice.subtotal_minor,
        "tax_minor": invoice.tax_minor,
        "total_minor": invoice.total_minor,
    }


def revalidate(invoice: Invoice) -> None:
    invoice.number_key = normalise_number(invoice.invoice_number) or None
    flags = validate(values_of(invoice))
    # Facts about the document itself survive corrections.
    flags += [f for f in ("multi_page", "handwritten") if f in (invoice.validation_flags or [])]
    invoice.validation_flags = flags


def summary(invoice: Invoice) -> InvoiceSummary:
    return InvoiceSummary(
        id=invoice.id,
        original_name=invoice.original_name,
        status=invoice.status,
        vendor=invoice.vendor.name if invoice.vendor else None,
        customer=invoice.customer,
        description=invoice.description,
        invoice_number=invoice.invoice_number,
        issue_date=invoice.issue_date,
        currency=invoice.currency,
        total=from_minor(invoice.total_minor, invoice.currency),
        validation_flags=invoice.validation_flags or [],
        duplicate_of_id=invoice.duplicate_of_id,
        duplicate_kind=invoice.duplicate_kind,
        min_confidence=min((f.confidence for f in invoice.fields), default=None),
        created_at=invoice.created_at,
    )


def detail(invoice: Invoice) -> InvoiceDetail:
    return InvoiceDetail(
        **summary(invoice).model_dump(),
        content_type=invoice.content_type,
        file_size=invoice.file_size,
        error=invoice.error,
        method=invoice.method,
        processing_seconds=invoice.processing_seconds,
        subtotal=from_minor(invoice.subtotal_minor, invoice.currency),
        tax=from_minor(invoice.tax_minor, invoice.currency),
        approved_at=invoice.approved_at,
        fields=invoice.fields,
        events=invoice.events,
    )
