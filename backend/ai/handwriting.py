"""OCR for photos and handwriting using the PaddleOCR line reader (via RapidOCR, offline).

An earlier version re-read unsure lines with TrOCR. On a real handwritten receipt that
replaced mostly correct text with invented words, so it was removed.
"""
import importlib.util
import re
from functools import lru_cache

import numpy as np
from PIL import Image

from .document import Word
from .preprocessing import DocumentError

TARGET_WIDTH = 1800  # small handwriting reads much better from an enlarged photo
MAX_SIDE = 3200
UNCLEAR = 0.9  # a line below this suggests handwriting or a poor photo

CODES = "USD|EUR|GBP|PKR|AED|INR|SAR|CAD|AUD"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def tidy(text: str) -> str:
    """Undo spacing mistakes that would stop labels and amounts from being recognised."""
    # Inside a number, a letter O or D is a misread zero: 1,0D0.00
    text = re.sub(r"(?<![\w-])\d[\d.,]*[ODo][\dODo.,]*(?![\w-])", lambda m: re.sub("[ODo]", "0", m[0]), text)
    # The "/-" written after an amount is often read as "1-": 20,0001- cannot be a number.
    text = re.sub(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+)\s*[1Il|]\s*-(?!\d)", r"\1/-", text)
    text = re.sub(r"(\d)\s*([.,])\s*(\d{2})(?!\d)", r"\1\2\3", text)  # 1,050. 00
    text = re.sub(r"(?<=[a-z]{2})(?=[A-Z][a-z])", " ", text)  # InvoiceNumber
    text = re.sub(rf"(?<=[A-Za-z])(?=(?:{CODES})(?![a-z]))", " ", text)  # TOTALUSD
    text = re.sub(rf"(?<=\d)(?=(?:{MONTHS}))", " ", text)  # 11September
    text = re.sub(rf"({MONTHS})(?=\d)", r"\1 ", text)  # September2025
    text = re.sub(r"(?<=[A-Za-z])(?=\d+(?:\.\d+)?\s*%)", " ", text)  # TAX8%
    return text.strip(" |")


def installed() -> bool:
    return importlib.util.find_spec("rapidocr_onnxruntime") is not None


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()  # its models ship inside the package, so nothing is downloaded


def read_words(image: Image.Image) -> tuple[list[Word], bool]:
    """Return positioned text and whether it looks handwritten or unclear."""
    scale = max(1.0, min(TARGET_WIDTH / image.width, MAX_SIDE / max(image.size)))
    if scale > 1:
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.BICUBIC)
    try:
        # use_cls=False: the rotation guesser turns some handwritten lines upside down.
        found, _ = _engine()(np.array(image)[:, :, ::-1], use_cls=False, box_thresh=0.3, text_score=0.3)
    except (MemoryError, OSError) as exc:
        raise DocumentError("The text reader could not run. Close other programs and retry.") from exc

    words, unclear = [], False
    for box, raw, score in found or []:
        text = tidy(raw)
        if not text:
            continue
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        unclear = unclear or float(score) < UNCLEAR
        words.append(
            Word(
                text=text,
                x0=max(min(xs) / image.width, 0.0),
                y0=max(min(ys) / image.height, 0.0),
                x1=min(max(xs) / image.width, 1.0),
                y1=min(max(ys) / image.height, 1.0),
                score=max(0.0, min(float(score), 1.0)),
            )
        )
    return words, unclear
