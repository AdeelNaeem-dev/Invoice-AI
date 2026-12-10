import type { FieldName, Status } from "@/types";

export const STATUS_LABELS: Record<Status, string> = {
  queued: "Queued",
  processing: "Processing",
  needs_review: "Needs review",
  approved: "Approved",
  failed: "Failed",
};

export const FIELD_LABELS: Record<FieldName, string> = {
  vendor: "Vendor",
  customer: "Customer (issued to)",
  description: "Description",
  invoice_number: "Invoice number",
  issue_date: "Issue date",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  total: "Total",
};

export const LOW_CONFIDENCE = 0.7;

export function flagLabel(flag: string): string {
  const text = flag.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Group thousands on the decimal string itself so no precision is lost to floats. */
export function formatMoney(amount: string | null, currency: string | null): string {
  if (amount === null) return "—";
  const [whole, fraction] = amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${currency ? currency + " " : ""}${grouped}${fraction ? "." + fraction : ""}`;
}

/** The fields the user actually edited, with blank input meaning "clear". */
export function changedFields(
  original: Record<FieldName, string>,
  draft: Record<FieldName, string>,
): Partial<Record<FieldName, string | null>> {
  const changes: Partial<Record<FieldName, string | null>> = {};
  for (const key of Object.keys(draft) as FieldName[]) {
    const value = draft[key].trim();
    if (value !== original[key]) changes[key] = value || null;
  }
  return changes;
}
