"""Rule-based field extraction with an optional spaCy fallback for the vendor name."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .document import Document, Line
from .money import AMOUNT_RE, parse_amount

FIELDS = ("vendor", "customer", "description", "invoice_number", "issue_date", "currency", "subtotal", "tax", "total")


@dataclass
class Extracted:
    value: str
    rule_score: float  # how specific the matching rule was, 0..1
    ocr_score: float
    bbox: list[float] | None
    note: str | None = None


def found(value: str, rule: float, line: Line, note: str | None = None) -> Extracted:
    return Extracted(value, rule, round(line.score, 3), line.bbox, note)


# ---------------------------------------------------------------- currency
CURRENCY_CODES = (
    "USD EUR GBP PKR AED INR CAD AUD NZD SAR QAR KWD BHD OMR JPY CNY CHF SEK NOK DKK SGD HKD ZAR TRY MYR"
).split()
SYMBOLS = [("US$", "USD"), ("CA$", "CAD"), ("A$", "AUD"), ("€", "EUR"), ("£", "GBP"),
           ("₹", "INR"), ("₨", "PKR"), ("¥", "JPY"), ("$", "USD")]


def find_currency(doc: Document) -> Extracted | None:
    for line in doc.lines:
        for code in CURRENCY_CODES:
            if re.search(rf"(?<![A-Za-z]){code}(?![A-Za-z])", line.text):
                return found(code, 0.95, line)
    for line in doc.lines:
        if re.search(r"\d\s*/-", line.text):
            return found("PKR", 0.6, line, "Assumed PKR from the '/-' after an amount; check the currency.")
        if re.search(r"(?<![A-Za-z])Rs\.?(?=\s?\d|\s|$)", line.text):
            return found("PKR", 0.6, line, "Assumed PKR from 'Rs'; check the currency.")
        for symbol, code in SYMBOLS:
            if symbol in line.text:
                ambiguous = symbol in ("$", "¥")
                note = f"Assumed {code} from '{symbol}'; check the currency." if ambiguous else None
                return found(code, 0.65 if ambiguous else 0.9, line, note)
    for line in doc.lines:
        if re.search(r"\+\s?92[\s\-]?\d", line.text):
            return found("PKR", 0.5, line, "Assumed PKR from the +92 phone number; check the currency.")
    return None


# ---------------------------------------------------------------- dates
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATE_PATTERNS = [
    ("ymd", re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")),
    ("num", re.compile(r"(?<!\d)(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})(?!\d)")),
    ("dMy", re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s\-]+{MONTH}[\s,\-]+(\d{{4}}|\d{{2}})(?!\d)", re.I)),
    ("Mdy", re.compile(rf"\b{MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?[\s,]+(\d{{4}})(?!\d)", re.I)),
]


def parse_date(text: str, currency: str | None = None) -> tuple[str, str | None] | None:
    """Return (ISO date, warning) for the first date in text."""
    for kind, pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        note = None
        if kind == "ymd":
            year, month, day = (int(g) for g in match.groups())
        elif kind == "num":
            first, sep, second, raw_year = match.groups()
            a, b, year = int(first), int(second), int(raw_year)
            if a > 12:
                day, month = a, b
            elif b > 12:
                month, day = a, b
            else:
                month_first = currency == "USD" and sep == "/"
                month, day = (a, b) if month_first else (b, a)
                if a != b:
                    order = "month/day" if month_first else "day/month"
                    note = f"Ambiguous date read as {order}; please check."
        elif kind == "dMy":
            day, month, year = int(match[1]), MONTHS[match[2][:3].lower()], int(match[3])
        else:
            month, day, year = MONTHS[match[1][:3].lower()], int(match[2]), int(match[3])
        if year < 100:
            year += 2000
        try:
            return date(year, month, day).isoformat(), note
        except ValueError:
            continue
    return None


def _date_candidates(doc: Document, index: int):
    """Yield (text to parse, rule score) for one row."""
    text = doc.lines[index].text
    label = re.search(r"(invoice\s*date|date\s*of\s*issue|issued?(?!d?\s*to)\s*(date|on)?|bill(ing)?\s*date|receipt\s*date)", text, re.I)
    if label:
        rest = text[label.end():]
        yield rest, 0.97
        if not parse_date(rest) and index + 1 < len(doc.lines):
            yield doc.lines[index + 1].text, 0.8
        return
    # Ignore anything following a due/delivery date label.
    cleaned = re.split(r"\b(?:due|delivery|shipping|ship|payment|expiry)\b", text, flags=re.I)[0]
    plain = re.search(r"\bdated?\b", cleaned, re.I)
    if plain:
        rest = cleaned[plain.end():]
        yield rest, 0.9
        if not parse_date(rest) and index + 1 < len(doc.lines):
            yield doc.lines[index + 1].text, 0.7
    else:
        yield cleaned, 0.55


def find_date(doc: Document, currency: str | None) -> Extracted | None:
    best: Extracted | None = None
    for index, line in enumerate(doc.lines):
        for text, rule in _date_candidates(doc, index):
            parsed = parse_date(text, currency)
            if parsed and (best is None or rule > best.rule_score):
                best = found(parsed[0], rule, line, parsed[1])
    return best


# ---------------------------------------------------------------- invoice number
NUMBER_LABEL = re.compile(
    r"\b(?:(?:invoice|inv|receipt|bill)(?:\s*(?:number\b|num\b|no\b\.?|#|id\b|ref(?:erence)?\b)|\b)"
    r"|(?:reference|ref|document|transaction|serial|sr)\.?\s*(?:number\b|no\b\.?|#)|^no(?=\s*:))\s*[:#.\-]*\s*",
    re.I,
)
NUMBER_VALUE = re.compile(r"^#?([A-Z0-9][A-Z0-9\-/_.]*[A-Z0-9])", re.I)


def _number_from(text: str) -> str | None:
    match = NUMBER_VALUE.match(text.strip())
    if not match:
        return None
    value = match[1]
    if not any(c.isdigit() for c in value) or len(value) < 3 or parse_date(value):
        return None
    return value.upper()


def _written_above(previous: Line, label: Line) -> tuple[str, Line] | None:
    """A number written by hand on a ruled line can sit a little higher than its printed label."""
    if previous.bbox[3] <= label.bbox[1]:  # not on the same ruled line
        return None
    for segment in previous.segments():
        if 0 < segment.bbox[0] - label.bbox[0] < 0.3 and segment.text.strip().isdigit():
            value = _number_from(segment.text)
            if value:
                return value, segment
    return None


def find_invoice_number(doc: Document) -> Extracted | None:
    best: Extracted | None = None
    for index, line in enumerate(doc.lines):
        for label in NUMBER_LABEL.finditer(line.text):
            explicit = bool(re.search(r"(num|\bno\b|#|\bid\b|ref)", label[0], re.I))
            value = _number_from(line.text[label.end():])
            rule = 0.97 if explicit else 0.8
            source = line
            if value is None and explicit and index > 0 and not line.text[label.end():].strip():
                above = _written_above(doc.lines[index - 1], line)
                if above:
                    value, rule, source = above[0], 0.8, above[1]
            if value is None and explicit and index + 1 < len(doc.lines):
                # Label above its value, as in a column header.
                prefix = line.text[: label.start()]
                position, x0 = 0, line.words[0].x0
                for word in line.words:
                    if position >= len(prefix):
                        x0 = word.x0
                        break
                    position += len(word.text) + 1
                for segment in doc.lines[index + 1].segments():
                    if abs(segment.words[0].x0 - x0) < 0.12:
                        value, rule, source = _number_from(segment.text), 0.8, doc.lines[index + 1]
                        break
            if value and (best is None or rule > best.rule_score):
                best = found(value, rule, source)
    return best


# ---------------------------------------------------------------- amounts
TOTAL_LABELS = [
    (r"grand\s*total|total\s*(amount\s*)?(due|payable)|amount\s*(due|payable)|balance\s*due|net\s*payable", 0.97),
    (r"invoice\s*total|total\s*amount|amount\s*paid", 0.92),
    (r"\btotal\b", 0.85),
]
SUBTOTAL_LABEL = r"sub[\s\-]*total|net\s*(amount|total)|total\s*(before|excl(uding|\.)?)\s*(tax|vat|gst)|taxable\s*(amount|value)"
TAX_LABEL = r"\b(sales\s*tax|vat|gst|cgst|sgst|igst|hst|pst|tax)\b"
NOT_TAX = r"tax\s*(id|invoice|no\b|number|reg)|(vat|gst)\s*(id|no\b|number|reg)|\b(ntn|strn|trn|gstin)\b|(before|excl(uding|\.)?)\s*(tax|vat|gst)|taxable"


def amounts_in(text: str, currency: str | None) -> list[Decimal]:
    text = re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", text)  # drop tax rates
    text = re.sub(r"[$€£₹₨¥]|\bRs\.?|\b(?:" + "|".join(CURRENCY_CODES) + r")(?![A-Za-z])", " ", text)
    values = (parse_amount(m[0], currency) for m in AMOUNT_RE.finditer(text))
    return [v for v in values if v is not None]


def _labelled_amount(doc: Document, pattern: str, currency: str | None):
    """Yield (amount, line) for rows whose label matches pattern; the amount is right-most."""
    for index, line in enumerate(doc.lines):
        match = re.search(pattern, line.text, re.I)
        if not match:
            continue
        values = amounts_in(line.text[match.end():], currency)
        source = line
        if not values and index + 1 < len(doc.lines):
            below = doc.lines[index + 1]
            if not re.search(r"[A-Za-z]{4,}", below.text):
                values, source = amounts_in(below.text, currency), below
        if values:
            yield values[-1], source


def find_subtotal(doc: Document, currency: str | None) -> Extracted | None:
    matches = list(_labelled_amount(doc, SUBTOTAL_LABEL, currency))
    return found(str(matches[-1][0]), 0.95, matches[-1][1]) if matches else None


def find_tax(doc: Document, currency: str | None) -> Extracted | None:
    rows = [
        (value, line)
        for value, line in _labelled_amount(doc, TAX_LABEL, currency)
        if not re.search(NOT_TAX, line.text, re.I)
        and not re.search(r"total.*(incl|with)|grand\s*total|amount\s*due", line.text, re.I)
    ]
    if not rows:
        return None
    combined = [r for r in rows if re.search(r"total\s*(tax|vat|gst)|(tax|vat|gst)\s*total", r[1].text, re.I)]
    if combined:
        return found(str(combined[-1][0]), 0.95, combined[-1][1])
    if len(rows) > 1:
        return found(str(sum(v for v, _ in rows)), 0.8, rows[-1][1], f"Sum of {len(rows)} tax rows.")
    return found(str(rows[0][0]), 0.92, rows[0][1])


def find_total(doc: Document, currency: str | None) -> Extracted | None:
    exclude = rf"{SUBTOTAL_LABEL}|total\s*(tax|vat|gst|discount|items?|qty|quantity)|(tax|vat|gst)\s*total"
    for pattern, rule in TOTAL_LABELS:
        rows = [
            (value, line)
            for value, line in _labelled_amount(doc, pattern, currency)
            if not re.search(exclude, line.text, re.I)
        ]
        if rows:
            return found(str(rows[-1][0]), rule, rows[-1][1])
    return None


# ---------------------------------------------------------------- vendor
TITLE_WORDS = re.compile(r"\b(tax\s+invoice|proforma\s+invoice|sales\s+receipt|invoice|receipt|cash\s+memo|original|copy)\b", re.I)
COMPANY_HINT = re.compile(
    r"\b(ltd|limited|llc|inc|corp(oration)?|co|company|gmbh|plc|pvt|llp|traders?|stores?|mart|"
    r"supplies|services|solutions|studio|works|group|enterprises?|cafe|restaurant|pharmacy|technologies|labs)\b\.?",
    re.I,
)
NOT_VENDOR = re.compile(
    r"(@|www\.|https?:|\bdate\b|\bphone\b|\btel\b|\bemail\b|\btotal\b|\bbill(ed)?\s*to\b|\bship\s*to\b|"
    r"\bsold\s*to\b|\bissued?\s*to\b|\bpowered\s*by\b|\bpage\s*\d|\bdescription\b|\bqty\b|\bthank you\b|\bnumber\b|\bno\.|#|:)",
    re.I,
)


def _clean_name(text: str) -> str:
    return TITLE_WORDS.sub("", text).strip(" -|,:;*_~")


def _plausible_name(text: str) -> bool:
    letters = sum(c.isalpha() for c in text)
    return letters >= 3 and letters >= len(text.replace(" ", "")) * 0.6 and len(text) <= 60


@lru_cache(maxsize=1)
def _nlp():
    try:
        import spacy

        return spacy.load("en_core_web_sm", disable=["lemmatizer", "parser"])
    except (ImportError, OSError):
        return None


# OCR often loses the dot before "com", so a space is accepted there.
WEBSITE = re.compile(r"www\.\s*([A-Za-z][A-Za-z \-]{2,}?)\s*[.\s]\s*(?:com|net|org|pk)\b", re.I)


def _from_website(doc: Document) -> Extracted | None:
    """Receipt books often name the business only in the footer's web address."""
    for line in doc.lines:
        match = WEBSITE.search(line.text)
        if match:
            name = re.sub(r"(?<=[a-z])(?=[A-Z])|-", " ", match[1])
            return found(name[0].upper() + name[1:], 0.6, line, "Guessed from the website address; please check.")
    return None


def find_vendor(doc: Document) -> Extracted | None:
    for index, line in enumerate(doc.lines):
        if not re.match(r"\s*(from|seller|vendor|supplier|sold\s*by)\s*:", line.text, re.I):
            continue
        first = line.segments()[0]
        name = _clean_name(first.text.split(":", 1)[-1])
        if _plausible_name(name):
            return found(name, 0.95, first)
        if index + 1 < len(doc.lines):
            below = doc.lines[index + 1].segments()[0]
            if _plausible_name(_clean_name(below.text)):
                return found(_clean_name(below.text), 0.9, below)

    # Otherwise score the text blocks near the top of the page, above any "Bill to".
    candidates: list[tuple[float, str, Line]] = []
    for order, line in enumerate(doc.lines[:8]):
        if re.search(r"\b(bill(ed)?|ship|sold)\s*to\b|\bdescription\b", line.text, re.I):
            break
        for segment in line.segments():
            name = _clean_name(segment.text)
            if NOT_VENDOR.search(name) or not _plausible_name(name):
                continue
            height = segment.bbox[3] - segment.bbox[1]
            score = 0.55 - order * 0.05 + min(height * 6, 0.2)
            if COMPANY_HINT.search(name):
                score += 0.3
            candidates.append((score, name, segment))
    # A weak guess from the top of the page loses to the business's own web address.
    if not any(COMPANY_HINT.search(name) for _, name, _ in candidates):
        website = _from_website(doc)
        if website:
            return website
    if candidates:
        score, name, segment = max(candidates, key=lambda c: c[0])
        return found(name, round(min(max(score, 0.3), 0.92), 2), segment)

    nlp = _nlp()
    if nlp:
        for entity in nlp("\n".join(line.text for line in doc.lines[:15])).ents:
            if entity.label_ == "ORG":
                for line in doc.lines[:15]:
                    if entity.text in line.text and not re.search(r"\b(total|description|price|qty)\b", line.text, re.I):
                        return found(entity.text, 0.4, line, "Guessed by language model; please check.")
    return None


# ---------------------------------------------------------------- customer and description
CUSTOMER_LABEL = re.compile(
    r"\b(?:issued?\s*to|bill(?:ed)?\s*to|sold\s*to|received\s*(?:with\s*thanks\s*)?from|customer(?:\s*name)?(?=\s*:)|m/s)"
    r"\s*[:.\-]*\s*",
    re.I,
)
TABLE_WORD = re.compile(r"\b(description|particulars|price|qty|quantity|amount|total|rate|date|invoice|receipt)\b", re.I)


def find_customer(doc: Document) -> Extracted | None:
    for index, line in enumerate(doc.lines):
        for segment in line.segments():
            label = CUSTOMER_LABEL.search(segment.text)
            if not label:
                continue
            name = _clean_name(segment.text[label.end():])
            if _plausible_name(name):
                return found(name, 0.85, segment)
            # "Bill To" printed as a heading, with the name underneath it.
            if index + 1 < len(doc.lines):
                for below in doc.lines[index + 1].segments():
                    name = _clean_name(below.text)
                    aligned = abs(below.words[0].x0 - segment.words[0].x0) < 0.12
                    if aligned and _plausible_name(name) and not TABLE_WORD.search(name):
                        return found(name, 0.7, below)
    return None


DESCRIPTION_HEAD = re.compile(r"\b(description|particulars)\b", re.I)
TABLE_END = re.compile(r"\b(sub[\s\-]*total|grand\s*total|total|vat|gst|tax)\b", re.I)
PAYMENT_ROW = re.compile(r"(balance|rece\w*|advance|paid)( amount)?", re.I)
COLUMN_HEAD = re.compile(r"price|qty|quantity|rate|amount|unit|total", re.I)


def find_description(doc: Document) -> Extracted | None:
    """The text of the item rows, read from the table's description column."""
    for index, head in enumerate(doc.lines):
        if not DESCRIPTION_HEAD.search(head.text):
            continue
        # The column ends where the next heading starts.
        start = next((w.x0 for w in head.words if DESCRIPTION_HEAD.search(w.text)), 0.0)
        right = min((w.x0 for w in head.words if w.x0 > start and COLUMN_HEAD.search(w.text)), default=1.0)
        items, used = [], []
        for line in doc.lines[index + 1:]:
            if TABLE_END.search(line.text):
                break
            words = [w for w in line.words if w.x0 < right - 0.03]
            text = " ".join(w.text for w in words)
            text = AMOUNT_RE.sub(" ", text)
            text = re.sub(r"^\s*\d{1,3}[.)]?\s+|[^A-Za-z0-9&/(),.\- ]", " ", text)
            text = " ".join(text.split()).strip(" -,./")
            if sum(c.isalpha() for c in text) >= 3 and not PAYMENT_ROW.fullmatch(text):
                items.append(text)
                used.extend(words)
        if items:
            return found("; ".join(items)[:500], 0.75, Line(used))
    return None


def extract_fields(doc: Document) -> dict[str, Extracted]:
    currency = find_currency(doc)
    code = currency.value if currency else None
    results = {
        "vendor": find_vendor(doc),
        "customer": find_customer(doc),
        "description": find_description(doc),
        "invoice_number": find_invoice_number(doc),
        "issue_date": find_date(doc, code),
        "currency": currency,
        "subtotal": find_subtotal(doc, code),
        "tax": find_tax(doc, code),
        "total": find_total(doc, code),
    }
    return {name: value for name, value in results.items() if value is not None}
