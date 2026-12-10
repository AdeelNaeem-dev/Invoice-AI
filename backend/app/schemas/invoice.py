from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UploadResult(BaseModel):
    id: int
    status: str
    duplicate_of_id: int | None = None
    duplicate_kind: str | None = None


class InvoiceSummary(BaseModel):
    id: int
    original_name: str
    status: str
    vendor: str | None
    customer: str | None
    description: str | None
    invoice_number: str | None
    issue_date: str | None
    currency: str | None
    total: str | None  # decimal string, never a float
    validation_flags: list[str]
    duplicate_of_id: int | None
    duplicate_kind: str | None
    min_confidence: float | None
    created_at: datetime


class InvoicePage(BaseModel):
    items: list[InvoiceSummary]
    total: int


class FieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    value: str
    confidence: float
    ocr_score: float
    bbox: list[float] | None
    note: str | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    field: str
    old_value: str | None
    new_value: str | None
    created_at: datetime


class InvoiceDetail(InvoiceSummary):
    content_type: str
    file_size: int
    error: str | None
    method: str | None
    processing_seconds: float | None
    subtotal: str | None
    tax: str | None
    approved_at: datetime | None
    fields: list[FieldOut]
    events: list[EventOut]


class InvoiceUpdate(BaseModel):
    """Only fields present in the request are changed; null clears a value."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    vendor: str | None = Field(None, max_length=200)
    customer: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=500)
    invoice_number: str | None = Field(None, max_length=100)
    issue_date: date | None = None
    currency: str | None = None
    subtotal: str | None = Field(None, max_length=20)
    tax: str | None = Field(None, max_length=20)
    total: str | None = Field(None, max_length=20)

    @field_validator("currency")
    @classmethod
    def iso_code(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.upper()
        if len(value) != 3 or not (value.isascii() and value.isalpha()):
            raise ValueError("Currency must be a 3-letter code such as USD")
        return value


class ApproveRequest(BaseModel):
    # Required to approve a record flagged as duplicate or with totals that do not add up.
    override_warnings: bool = False
