"""Turn a PDF or image into positioned text: embedded PDF text first, Tesseract otherwise."""
import os
import shutil
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image
from pypdf import PdfReader

from . import handwriting
from .document import Document, Word, group_rows
from .preprocessing import MAX_SIDE, DocumentError, load_image, prepare_for_ocr

RENDER_SCALE = 200 / 72  # about 200 DPI, never beyond MAX_SIDE pixels


def find_tesseract() -> str | None:
    candidates = [
        os.environ.get("TESSERACT_CMD"),
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    ]
    return next((c for c in candidates if c and Path(c).is_file()), None)


def check_pdf(path: Path) -> int:
    """Return the page count, rejecting encrypted or broken files."""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise DocumentError("Password-protected PDFs are not supported.")
        count = len(reader.pages)
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("The PDF file is corrupt or unreadable.") from exc
    if count == 0:
        raise DocumentError("The PDF has no pages.")
    return count


def render_pdf_page(path: Path) -> Image.Image:
    with pdfium.PdfDocument(path) as pdf:
        page = pdf[0]
        width, height = page.get_size()
        scale = min(RENDER_SCALE, MAX_SIDE / max(width, height, 1))
        return page.render(scale=scale).to_pil().convert("RGB")


def page_image(path: Path) -> Image.Image:
    return render_pdf_page(path) if path.suffix.lower() == ".pdf" else load_image(path)


def pdf_text_words(path: Path) -> list[Word]:
    """Words from the embedded text layer of page 1, with positions."""
    words: list[Word] = []
    with pdfium.PdfDocument(path) as pdf:
        page = pdf[0]
        left, bottom, right, top = page.get_bbox()
        width, height = right - left, top - bottom
        textpage = page.get_textpage()
        current: list[tuple[str, tuple[float, float, float, float]]] = []

        def flush() -> None:
            if current:
                boxes = [b for _, b in current]
                words.append(
                    Word(
                        text="".join(c for c, _ in current),
                        x0=(min(b[0] for b in boxes) - left) / width,
                        y0=(top - max(b[3] for b in boxes)) / height,
                        x1=(max(b[2] for b in boxes) - left) / width,
                        y1=(top - min(b[1] for b in boxes)) / height,
                    )
                )
                current.clear()

        for index in range(textpage.count_chars()):
            char = textpage.get_text_range(index, 1)
            if not char or char.isspace():
                flush()
                continue
            box = textpage.get_charbox(index, loose=True)
            if current:
                prev = current[-1][1]
                size = max(box[3] - box[1], 1)
                if box[0] - prev[2] > size * 0.6 or box[0] < prev[0] - size or abs(box[1] - prev[1]) > size * 0.5:
                    flush()
            current.append((char, box))
        flush()
    return words


def ocr_words(image: Image.Image) -> list[Word]:
    command = find_tesseract()
    if not command:
        raise DocumentError("Tesseract OCR is not installed. See the README setup steps.")
    pytesseract.pytesseract.tesseract_cmd = command
    gray, back = prepare_for_ocr(image)
    data = pytesseract.image_to_data(
        gray, lang="eng", config="--oem 1 --psm 6", output_type=pytesseract.Output.DICT, timeout=90
    )
    words: list[Word] = []
    for i, raw in enumerate(data["text"]):
        text = raw.strip()
        confidence = float(data["conf"][i])
        # Table borders and logo noise show up as symbol-only, low-confidence "words".
        if not text or confidence < 0 or (confidence < 40 and not any(c.isalnum() for c in text)):
            continue
        w, h = data["width"][i], data["height"][i]
        cx, cy = data["left"][i] + w / 2, data["top"][i] + h / 2
        # Boxes are reported on the original image; rows are grouped on de-skewed positions.
        ox = back[0][0] * cx + back[0][1] * cy + back[0][2]
        oy = back[1][0] * cx + back[1][1] * cy + back[1][2]
        ow, oh = w * abs(back[0][0]), h * abs(back[1][1])
        words.append(
            Word(
                text=text,
                x0=max((ox - ow / 2) / image.width, 0),
                y0=max((oy - oh / 2) / image.height, 0),
                x1=min((ox + ow / 2) / image.width, 1),
                y1=min((oy + oh / 2) / image.height, 1),
                score=confidence / 100,
                row_y=cy / gray.shape[0],
            )
        )
    return words


def ocr_mode() -> str:
    """"handwriting" or "printed"; by default handwriting whenever its model is installed."""
    mode = os.environ.get("INVOICEFLOW_OCR_MODE", "auto").lower()
    if mode in ("handwriting", "printed"):
        return mode
    return "handwriting" if handwriting.installed() else "printed"


def read_image(image: Image.Image, pages: int) -> Document:
    if ocr_mode() == "handwriting":
        words, used_handwriting = handwriting.read_words(image)
        return Document(group_rows(words), "handwriting" if used_handwriting else "ocr", pages)
    return Document(group_rows(ocr_words(image)), "ocr", pages)


def read_document(path: Path) -> Document:
    if path.suffix.lower() == ".pdf":
        pages = check_pdf(path)
        words = pdf_text_words(path)
        if sum(len(w.text) for w in words) >= 30:
            return Document(group_rows(words), "pdf_text", pages)
        return read_image(render_pdf_page(path), pages)
    return read_image(load_image(path), 1)
