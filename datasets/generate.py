"""Generate synthetic invoices (text PDFs and degraded scans) with exact ground truth.

Every company and number here is invented. Layouts A-C are for development; layouts
D-F are held out and the extraction rules must not be tuned against them.

    python datasets/generate.py
"""
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4, A5
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
SAMPLES, TRUTH = ROOT / "samples", ROOT / "ground_truth"
W, H = A4

VENDORS = [
    "Northwind Traders Ltd", "Blue Harbor Supplies", "Cedar Peak Solutions LLC", "Marigold Office Mart",
    "Quartz Lane Studio", "Falcon Ridge Services", "Indus Valley Enterprises", "Silverbrook Pharmacy",
    "Orchard Street Cafe", "Pinecone Technologies Inc", "Granite Works GmbH", "Saffron Route Stores",
]
ITEMS = ["Paper ream A4", "USB-C cable", "Consulting hours", "Desk lamp", "Printer toner", "Coffee beans",
         "Hosting plan", "Courier fee", "Notebook set", "Maintenance visit", "Keyboard", "Cleaning kit"]


def make_record(rng: random.Random, vendor: str, number: str) -> dict:
    currency, rate = rng.choice([("USD", 8), ("EUR", 19), ("GBP", 20), ("PKR", 18), ("AED", 5)])
    items = []
    for name in rng.sample(ITEMS, rng.randint(2, 5)):
        qty = rng.randint(1, 6)
        price = Decimal(rng.randint(150, 45000)) / 100
        items.append((name, qty, price, qty * price))
    subtotal = sum(i[3] for i in items)
    tax = (subtotal * rate / 100).quantize(Decimal("0.01"))
    return {
        "vendor": vendor,
        "invoice_number": number,
        "issue_date": (date(2025, 1, 1) + timedelta(days=rng.randint(0, 600))).isoformat(),
        "currency": currency,
        "subtotal": f"{subtotal:.2f}",
        "tax": f"{tax:.2f}",
        "total": f"{subtotal + tax:.2f}",
        "_rate": rate,
        "_items": items,
    }


def money(value) -> str:
    return f"{Decimal(value):,.2f}"


def table(c, r, y, left, right, size=10, ruled=False):
    c.setFont("Helvetica-Bold", size)
    c.drawString(left, y, "Description")
    c.drawRightString(right - 160, y, "Qty")
    c.drawRightString(right - 80, y, "Unit price")
    c.drawRightString(right, y, "Amount")
    c.line(left, y - 6, right, y - 6)
    c.setFont("Helvetica", size)
    for name, qty, price, amount in r["_items"]:
        y -= 22
        c.drawString(left, y, name)
        c.drawRightString(right - 160, y, str(qty))
        c.drawRightString(right - 80, y, money(price))
        c.drawRightString(right, y, money(amount))
        if ruled:
            c.line(left, y - 7, right, y - 7)
    return y - 30


def summary(c, rows, y, label_x, value_x, size=10):
    for index, (label, value) in enumerate(rows):
        bold = index == len(rows) - 1
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size + (2 if bold else 0))
        c.drawString(label_x, y, label)
        c.drawRightString(value_x, y, value)
        y -= 20


# ------------------------------------------------------------------ development layouts
def layout_a(c, r):
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, H - 60, r["vendor"])
    c.drawRightString(W - 50, H - 60, "INVOICE")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 78, "14 Example Road, Sampletown")
    d = date.fromisoformat(r["issue_date"])
    c.drawString(50, H - 120, "Bill To: Demo Customer")
    c.drawRightString(W - 50, H - 105, f"Invoice Number: {r['invoice_number']}")
    c.drawRightString(W - 50, H - 120, f"Invoice Date: {d:%d %B %Y}")
    c.drawRightString(W - 50, H - 135, f"Due Date: {d + timedelta(days=30):%d %B %Y}")
    c.drawRightString(W - 50, H - 150, f"Currency: {r['currency']}")
    y = table(c, r, H - 200, 50, W - 50)
    summary(c, [("Subtotal", money(r["subtotal"])), (f"Tax ({r['_rate']}%)", money(r["tax"])),
                ("Total Due", f"{r['currency']} {money(r['total'])}")], y, W - 240, W - 50)


def layout_b(c, r):
    c.setFont("Helvetica-Bold", 26)
    c.drawString(60, H - 70, "TAX INVOICE")
    c.setFont("Helvetica", 11)
    c.drawString(60, H - 105, f"From: {r['vendor']}")
    c.drawString(60, H - 130, f"Invoice No: {r['invoice_number']}")
    c.drawString(60, H - 146, f"Date: {r['issue_date']}")
    c.drawString(60, H - 175, "Billed To: Sample Buyer")
    y = table(c, r, H - 225, 60, W - 60, ruled=True)
    code = r["currency"]
    summary(c, [("Sub Total", f"{code} {money(r['subtotal'])}"), (f"VAT {r['_rate']}%", f"{code} {money(r['tax'])}"),
                ("Grand Total", f"{code} {money(r['total'])}")], y, 60, W - 60)


def layout_c(c, r):
    width, height = A5
    c.setFont("Courier-Bold", 14)
    c.drawCentredString(width / 2, height - 45, r["vendor"].upper())
    c.setFont("Courier", 10)
    c.drawCentredString(width / 2, height - 62, "22 Market Lane")
    d = date.fromisoformat(r["issue_date"])
    c.drawString(40, height - 95, f"Receipt #: {r['invoice_number']}")
    c.drawString(40, height - 110, f"Date: {d:%d-%b-%Y}")
    y = height - 140
    for name, qty, _price, amount in r["_items"]:
        c.drawString(40, y, f"{qty} x {name}")
        c.drawRightString(width - 40, y, money(amount))
        y -= 16
    c.line(40, y, width - 40, y)
    for label, value in [("SUBTOTAL", r["subtotal"]), (f"TAX {r['_rate']}%", r["tax"]),
                         (f"TOTAL {r['currency']}", r["total"])]:
        y -= 18
        c.drawString(40, y, label)
        c.drawRightString(width - 40, y, money(value))
    c.drawCentredString(width / 2, y - 35, "Thank you for your visit")


# ------------------------------------------------------------------ held-out layouts
def layout_d(c, r):
    c.rect(40, H - 110, W - 80, 70)
    c.setFont("Times-Bold", 18)
    c.drawString(55, H - 70, r["vendor"])
    c.setFont("Times-Roman", 11)
    c.drawString(55, H - 90, "Accounts Department")
    d = date.fromisoformat(r["issue_date"])
    # Header row with values underneath.
    c.setFont("Times-Bold", 11)
    for x, label in [(55, "Invoice #"), (220, "Issued"), (380, "Currency")]:
        c.drawString(x, H - 150, label)
    c.setFont("Times-Roman", 11)
    for x, value in [(55, r["invoice_number"]), (220, f"{d:%b %d, %Y}"), (380, r["currency"])]:
        c.drawString(x, H - 167, value)
    y = table(c, r, H - 220, 55, W - 55)
    summary(c, [("Net Amount", money(r["subtotal"])), ("Sales Tax", money(r["tax"])),
                ("Amount Due", money(r["total"]))], y, 340, W - 55)


def layout_e(c, r):
    d = date.fromisoformat(r["issue_date"])
    c.setFont("Helvetica", 9)
    c.drawString(50, H - 50, f"Ref No. {r['invoice_number']}")
    c.drawRightString(W - 50, H - 50, f"{d:%d/%m/%Y}")
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(W / 2, H - 100, r["vendor"])
    c.setFont("Helvetica", 11)
    c.drawCentredString(W / 2, H - 120, "Statement of charges")
    y = table(c, r, H - 180, 80, W - 80, size=11)
    code = r["currency"]
    summary(c, [("Total before tax", f"{code} {money(r['subtotal'])}"), ("GST", f"{code} {money(r['tax'])}"),
                ("Total payable", f"{code} {money(r['total'])}")], y, 80, W - 80, size=11)


def layout_f(c, r):
    d = date.fromisoformat(r["issue_date"])
    c.setFont("Helvetica-Bold", 30)
    c.drawString(45, H - 75, "Invoice")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 100, f"Number {r['invoice_number']}")
    c.drawString(45, H - 115, f"Date of issue {d:%d.%m.%Y}")
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(W - 45, H - 70, r["vendor"])
    c.setFont("Helvetica", 9)
    c.drawRightString(W - 45, H - 85, "accounts@example.test")
    y = table(c, r, H - 170, 45, W - 45)
    summary(c, [("Subtotal", money(r["subtotal"])), (f"VAT ({r['_rate']}%)", money(r["tax"])),
                (f"Total ({r['currency']})", money(r["total"]))], y, 360, W - 45)


LAYOUTS = {"a": (layout_a, A4, "dev"), "b": (layout_b, A4, "dev"), "c": (layout_c, A5, "dev"),
           "d": (layout_d, A4, "heldout"), "e": (layout_e, A4, "heldout"), "f": (layout_f, A4, "heldout")}


def render_scan(pdf_path: Path, out: Path, rng: random.Random, dpi: int, angle: float, noise: float, blur: float):
    with pdfium.PdfDocument(pdf_path) as pdf:
        image = pdf[0].render(scale=dpi / 72).to_pil().convert("L")
    image = image.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    pixels = np.asarray(image, dtype=np.float32)
    pixels += np.random.default_rng(rng.randint(0, 2**31)).normal(0, noise, pixels.shape)
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    if out.suffix == ".jpg":
        image.save(out, quality=85)
    else:
        image.save(out)


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    TRUTH.mkdir(exist_ok=True)
    rng = random.Random(42)
    manifest = []
    for layout_index, (key, (draw, size, split)) in enumerate(LAYOUTS.items()):
        for n in range(5):
            vendor = VENDORS[(layout_index * 5 + n) % len(VENDORS)]
            number = f"{vendor[:2].upper()}-{2025 + n % 2}-{rng.randint(1000, 9999)}"
            record = make_record(rng, vendor, number)
            stem = f"{split}_{key}{n + 1}"
            pdf_path = SAMPLES / f"{stem}.pdf"
            c = canvas.Canvas(str(pdf_path), pagesize=size, invariant=1)
            draw(c, record)
            c.save()
            extension = "png" if n % 2 == 0 else "jpg"
            # n == 4 is a deliberately poor scan; the rest count as "clean".
            clean = n < 4
            scan = SAMPLES / f"{stem}_scan.{extension}"
            render_scan(pdf_path, scan, rng, dpi=200 if clean else 130,
                        angle=rng.uniform(-0.8, 0.8) if clean else rng.choice([-2.5, 2.5]),
                        noise=4 if clean else 12, blur=0 if clean else 0.7)
            truth = {k: v for k, v in record.items() if not k.startswith("_")}
            (TRUTH / f"{stem}.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
            manifest.append({"id": stem, "layout": key, "split": split, "pdf": pdf_path.name,
                             "scan": scan.name, "clean_scan": clean, "truth": f"{stem}.json"})
    (TRUTH / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(manifest)} invoices (PDF + scan) to {SAMPLES}")


if __name__ == "__main__":
    main()
