"""Common text representation shared by the PDF text layer and OCR."""
from dataclasses import dataclass, field


@dataclass
class Word:
    text: str
    x0: float  # coordinates are normalised to 0..1 of the page, origin top-left
    y0: float
    x1: float
    y1: float
    score: float = 1.0  # OCR confidence 0..1; 1.0 for an embedded PDF text layer
    row_y: float | None = None  # de-skewed vertical centre, used only for row grouping

    @property
    def centre(self) -> float:
        return self.row_y if self.row_y is not None else (self.y0 + self.y1) / 2


@dataclass
class Line:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def score(self) -> float:
        total = sum(len(w.text) for w in self.words) or 1
        return sum(w.score * len(w.text) for w in self.words) / total

    @property
    def bbox(self) -> list[float]:
        return [
            round(min(w.x0 for w in self.words), 4),
            round(min(w.y0 for w in self.words), 4),
            round(max(w.x1 for w in self.words), 4),
            round(max(w.y1 for w in self.words), 4),
        ]

    def segments(self) -> list["Line"]:
        """Split a row at wide horizontal gaps (i.e. separate columns)."""
        parts: list[list[Word]] = [[self.words[0]]]
        for prev, word in zip(self.words, self.words[1:]):
            height = max(prev.y1 - prev.y0, word.y1 - word.y0)
            if word.x0 - prev.x1 > max(height * 1.8, 0.03):
                parts.append([])
            parts[-1].append(word)
        return [Line(p) for p in parts]


@dataclass
class Document:
    lines: list[Line] = field(default_factory=list)
    method: str = "pdf_text"  # or "ocr"
    page_count: int = 1

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


def group_rows(words: list[Word]) -> list[Line]:
    """Group words into visual rows so that 'Total ....... 120.00' stays together."""
    rows: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.centre, w.x0)):
        if rows:
            row = rows[-1]
            row_centre = sum(w.centre for w in row) / len(row)
            row_height = sum(w.y1 - w.y0 for w in row) / len(row)
            if abs(word.centre - row_centre) < max(row_height, word.y1 - word.y0) * 0.55:
                row.append(word)
                continue
        rows.append([word])
    return [Line(sorted(row, key=lambda w: w.x0)) for row in rows]
