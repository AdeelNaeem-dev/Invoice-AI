"""Expense summaries and exports. Different currencies are never added together."""
import io
from collections import defaultdict
from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai.money import from_minor

from .. import services
from ..db.database import get_session
from ..db.models import Invoice

router = APIRouter(prefix="/api", tags=["reporting"])


@router.get("/analytics")
def analytics(
    date_from: date | None = None, date_to: date | None = None, session: Session = Depends(get_session)
):
    in_range = services.issued_between(date_from, date_to)
    by_status = select(Invoice.status, func.count()).where(*in_range).group_by(Invoice.status)
    counts = dict(session.execute(by_status).all())
    approved = session.scalars(select(Invoice).where(Invoice.status == "approved", *in_range)).all()

    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    vendors: dict[tuple, int] = defaultdict(int)
    vendor_counts: dict[tuple, int] = defaultdict(int)
    months: dict[tuple, int] = defaultdict(int)
    customers: dict[tuple, list] = {}
    for invoice in approved:
        amount, currency = invoice.total_minor or 0, invoice.currency
        totals[currency][0] += amount
        totals[currency][1] += 1
        key = (currency, invoice.vendor_id, invoice.vendor.name if invoice.vendor else "Unknown")
        vendors[key] += amount
        vendor_counts[key] += 1
        name = invoice.customer or "Unknown"
        row = customers.setdefault((currency, name.casefold()), [name, 0, 0])
        row[1] += amount
        row[2] += 1
        if invoice.issue_date:
            months[(currency, invoice.issue_date[:7])] += amount

    return {
        "counts": {s: counts.get(s, 0) for s in ("queued", "processing", "needs_review", "approved", "failed")},
        "totals": [
            {"currency": c, "total": from_minor(t, c), "count": n} for c, (t, n) in sorted(totals.items())
        ],
        "vendors": [
            {"currency": c, "vendor_id": vid, "vendor": name, "total": from_minor(t, c), "count": vendor_counts[(c, vid, name)]}
            for (c, vid, name), t in sorted(vendors.items(), key=lambda kv: (kv[0][0], -kv[1]))
        ],
        "customers": [
            {"currency": c, "customer": name, "total": from_minor(t, c), "count": n}
            for (c, _), (name, t, n) in sorted(customers.items(), key=lambda kv: (kv[0][0], -kv[1][1]))
        ],
        "monthly": [
            {"currency": c, "month": m, "total": from_minor(t, c)} for (c, m), t in sorted(months.items())
        ],
    }


def _safe(value):
    """Stop spreadsheet apps from running text taken from a document as a formula."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


COLUMNS = ["id", "status", "vendor", "customer", "description", "invoice_number", "issue_date", "currency",
           "subtotal", "tax", "total", "file", "duplicate", "flags"]


@router.get("/export")
def export(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    status: str = Query("approved", pattern="^(approved|needs_review|failed|all)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    session: Session = Depends(get_session),
):
    query = (
        select(Invoice)
        .where(*services.issued_between(date_from, date_to))
        .order_by(Invoice.issue_date, Invoice.id)
    )
    if status != "all":
        query = query.where(Invoice.status == status)
    rows = [
        {
            "id": i.id,
            "status": i.status,
            "vendor": _safe(i.vendor.name) if i.vendor else "",
            "customer": _safe(i.customer or ""),
            "description": _safe(i.description or ""),
            "invoice_number": _safe(i.invoice_number or ""),
            "issue_date": i.issue_date or "",
            "currency": i.currency or "",
            "subtotal": from_minor(i.subtotal_minor, i.currency),
            "tax": from_minor(i.tax_minor, i.currency),
            "total": from_minor(i.total_minor, i.currency),
            "file": _safe(i.original_name),
            "duplicate": i.duplicate_kind or "",
            "flags": " ".join(i.validation_flags or []),
        }
        for i in session.scalars(query)
    ]
    frame = pd.DataFrame(rows, columns=COLUMNS)
    if format == "csv":
        content = frame.to_csv(index=False).encode("utf-8-sig")  # BOM so Excel reads UTF-8
        media = "text/csv"
    else:
        buffer = io.BytesIO()
        # Excel cells are numeric for analysis; the CSV and database keep exact decimals.
        for column in ("subtotal", "tax", "total"):
            frame[column] = pd.to_numeric(frame[column])
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            frame.to_excel(writer, index=False, sheet_name="Invoices")
            writer.sheets["Invoices"].freeze_panes = "A2"
        content = buffer.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    period = f"_{date_from or 'start'}_to_{date_to or 'end'}" if date_from or date_to else ""
    return Response(
        content, media_type=media,
        headers={"Content-Disposition": f'attachment; filename="invoices{period}.{format}"'},
    )
