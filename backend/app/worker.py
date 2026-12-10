"""A single background thread: one OCR job at a time keeps memory use predictable."""
import logging
import queue
import threading
import time

from sqlalchemy import select

from ai.confidence import field_confidence
from ai.extraction import extract_fields
from ai.money import to_minor
from ai.ocr import read_document
from ai.preprocessing import DocumentError
from ai.validation import totals_match

from . import services
from .config import data_dir
from .db.database import SessionLocal
from .db.models import ExtractedField, Invoice

log = logging.getLogger("invoiceflow.worker")


def _minor(fields: dict, name: str, currency: str | None) -> int | None:
    if name not in fields:
        return None
    try:
        return to_minor(fields[name].value, currency)
    except ValueError:
        return None


def process_invoice(invoice_id: int) -> None:
    with SessionLocal() as session:
        invoice = session.get(Invoice, invoice_id)
        if invoice is None or invoice.status not in ("queued", "processing"):
            return
        invoice.status, invoice.error = "processing", None
        session.commit()
        path = data_dir() / "uploads" / invoice.stored_name

    started = time.perf_counter()
    document, fields, error = None, {}, None
    try:
        document = read_document(path)
        if not document.lines:
            raise DocumentError("No readable text was found in this document.")
        fields = extract_fields(document)
    except DocumentError as exc:
        error = str(exc)
    except Exception as exc:  # keep the worker alive; the record stays retryable
        # Log the type only: exception messages can contain document text.
        log.error("Processing invoice %s failed: %s", invoice_id, type(exc).__name__)
        error = "Processing failed unexpectedly. You can retry."

    with SessionLocal() as session:
        invoice = session.get(Invoice, invoice_id)
        if invoice is None:  # deleted while we were working
            return
        invoice.processing_seconds = round(time.perf_counter() - started, 3)
        if error:
            invoice.status, invoice.error = "failed", error
            session.commit()
            return

        value = {name: item.value for name, item in fields.items()}
        currency = value.get("currency")
        invoice.method = document.method
        vendor = services.get_or_create_vendor(session, value.get("vendor"))
        invoice.vendor = vendor
        invoice.customer = value.get("customer")
        invoice.description = value.get("description")
        invoice.invoice_number = value.get("invoice_number")
        invoice.issue_date = value.get("issue_date")
        invoice.currency = currency
        invoice.subtotal_minor = _minor(fields, "subtotal", currency)
        invoice.tax_minor = _minor(fields, "tax", currency)
        invoice.total_minor = _minor(fields, "total", currency)

        handwritten = document.method == "handwriting"
        totals_ok = totals_match(invoice.subtotal_minor, invoice.tax_minor, invoice.total_minor, currency)
        invoice.fields = [
            ExtractedField(
                name=name,
                value=item.value,
                confidence=field_confidence(name, item, totals_ok, handwritten),
                ocr_score=item.ocr_score,
                bbox=item.bbox,
                note=item.note,
            )
            for name, item in fields.items()
        ]
        invoice.validation_flags = ["multi_page"] if document.page_count > 1 else []
        if handwritten:
            invoice.validation_flags = [*invoice.validation_flags, "handwritten"]
        services.revalidate(invoice)
        invoice.status = "needs_review"
        services.refresh_duplicates(session)
        session.commit()


class Worker:
    def __init__(self) -> None:
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._queue = queue.Queue()
        # Resume anything interrupted by a restart.
        with SessionLocal() as session:
            pending = select(Invoice.id).where(Invoice.status.in_(["queued", "processing"])).order_by(Invoice.id)
            for invoice_id in session.scalars(pending):
                self._queue.put(invoice_id)
        self._thread = threading.Thread(target=self._run, name="ocr-worker", daemon=True)
        self._thread.start()

    def submit(self, invoice_id: int) -> None:
        self._queue.put(invoice_id)

    def stop(self) -> None:
        if self._thread:
            self._queue.put(None)
            self._thread.join(timeout=100)
            self._thread = None

    def _run(self) -> None:
        while (invoice_id := self._queue.get()) is not None:
            try:
                process_invoice(invoice_id)
            except Exception as exc:
                log.error("Worker error on invoice %s: %s", invoice_id, type(exc).__name__)


worker = Worker()
