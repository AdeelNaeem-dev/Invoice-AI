"""A heuristic 0..1 review-priority score. It is not a calibrated probability."""
from .extraction import Extracted


HANDWRITTEN_CAP = 0.65  # below the review screen's "please check" line


def field_confidence(name: str, field: Extracted, totals_ok: bool | None, handwritten: bool = False) -> float:
    score = field.rule_score * (0.4 + 0.6 * field.ocr_score)
    if name in ("subtotal", "tax", "total"):
        if totals_ok is True:
            score += (1 - score) * 0.5
        elif totals_ok is False:
            score *= 0.6
    if field.note and field.note.startswith(("Ambiguous", "Assumed", "Guessed")):
        score = min(score, 0.65)
    if handwritten:
        score = min(score, HANDWRITTEN_CAP)
    return round(max(0.0, min(score, 0.99)), 2)
