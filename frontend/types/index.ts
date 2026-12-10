export type Status = "queued" | "processing" | "needs_review" | "approved" | "failed";

export interface InvoiceSummary {
  id: number;
  original_name: string;
  status: Status;
  vendor: string | null;
  customer: string | null;
  description: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  currency: string | null;
  total: string | null;
  validation_flags: string[];
  duplicate_of_id: number | null;
  duplicate_kind: "exact" | "likely" | null;
  min_confidence: number | null;
  created_at: string;
}

export type FieldName = "vendor" | "customer" | "description" | "invoice_number" | "issue_date" | "currency" | "subtotal" | "tax" | "total";

export interface ExtractedField {
  name: FieldName;
  value: string;
  confidence: number;
  ocr_score: number;
  bbox: [number, number, number, number] | null;
  note: string | null;
}

export interface InvoiceDetail extends InvoiceSummary {
  content_type: string;
  file_size: number;
  error: string | null;
  method: "pdf_text" | "ocr" | "handwriting" | null;
  processing_seconds: number | null;
  subtotal: string | null;
  tax: string | null;
  approved_at: string | null;
  fields: ExtractedField[];
  events: { field: string; old_value: string | null; new_value: string | null; created_at: string }[];
}

export interface Analytics {
  counts: Record<Status, number>;
  totals: { currency: string; total: string; count: number }[];
  vendors: { currency: string; vendor_id: number | null; vendor: string; total: string; count: number }[];
  customers: { currency: string; customer: string; total: string; count: number }[];
  monthly: { currency: string; month: string; total: string }[];
}
