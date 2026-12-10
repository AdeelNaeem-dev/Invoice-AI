"""Load, bound and clean page images before OCR."""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000  # refuse decompression bombs before decoding
MAX_SIDE = 2600
MIN_WIDTH = 1600


class DocumentError(Exception):
    """A user-facing problem with the uploaded document."""


def load_image(path: Path) -> Image.Image:
    try:
        with Image.open(path) as img:
            if img.width * img.height > MAX_PIXELS:
                raise DocumentError("Image dimensions are too large (over 40 megapixels).")
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                background = Image.new("RGBA", rgba.size, "white")
                img = Image.alpha_composite(background, rgba)
            out = img.convert("RGB")
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("The image file is corrupt or unreadable.") from exc
    out.thumbnail((MAX_SIDE, MAX_SIDE))
    return out


def estimate_skew(gray: np.ndarray) -> float:
    """Angle (degrees) that makes text rows sharpest in a horizontal projection."""
    scale = 800 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    binary = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    h, w = binary.shape

    def sharpness(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        rotated = cv2.warpAffine(binary, matrix, (w, h), flags=cv2.INTER_NEAREST)
        return float(np.var(rotated.sum(axis=1, dtype=np.float64)))

    best = max(np.arange(-5.0, 5.01, 0.25), key=sharpness)
    return float(best) if sharpness(best) > sharpness(0.0) * 1.02 else 0.0


def prepare_for_ocr(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return (cleaned grayscale image, 2x3 matrix mapping its pixels back to the input)."""
    gray = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    scale = 1.0
    if w < MIN_WIDTH:
        scale = max(1.0, min(MIN_WIDTH / w, MAX_SIDE / max(h, w), 2.5))
    if scale > 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    h, w = gray.shape
    angle = estimate_skew(gray)
    rotation = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    if angle:
        gray = cv2.warpAffine(
            gray, rotation, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
    # Slightly thicken dark strokes so thin fonts keep their decimal points.
    gray = cv2.erode(gray, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)))
    inverse = cv2.invertAffineTransform(rotation) / scale
    return gray, inverse
