import { describe, expect, it } from "vitest";
import { toApiError } from "../lib/api";
import { fromIso, presetRange, rangeLabel, rangeQuery, toIso } from "../lib/date-range";
import { changedFields, flagLabel, formatMoney } from "../lib/format";

describe("formatMoney", () => {
  it("groups thousands without losing precision", () => {
    expect(formatMoney("1234567.80", "USD")).toBe("USD 1,234,567.80");
    expect(formatMoney("12345678901234.01", null)).toBe("12,345,678,901,234.01");
    expect(formatMoney("5000", "JPY")).toBe("JPY 5,000");
    expect(formatMoney(null, "USD")).toBe("—");
  });
});

describe("changedFields", () => {
  const base = {
    vendor: "Acme",
    customer: "",
    description: "",
    invoice_number: "1",
    issue_date: "",
    currency: "USD",
    subtotal: "",
    tax: "",
    total: "10.00",
  };

  it("returns only edits, and null for cleared values", () => {
    expect(changedFields(base, { ...base, total: " 12.00 ", vendor: "" })).toEqual({ total: "12.00", vendor: null });
    expect(changedFields(base, { ...base })).toEqual({});
  });
});

describe("errors", () => {
  it("reads every FastAPI error shape", () => {
    expect(toApiError(404, { detail: "Invoice not found" }).message).toBe("Invoice not found");
    expect(toApiError(422, { detail: [{ loc: ["body", "total"], msg: "bad" }] }).message).toBe("total: bad");
    const warned = toApiError(409, { detail: { message: "Warnings", warnings: ["totals_mismatch"] } });
    expect(warned.warnings.map(flagLabel)).toEqual(["Totals mismatch"]);
    expect(toApiError(500, null).message).toBe("Request failed (500)");
  });
});

describe("date ranges", () => {
  it("handles month and year boundaries", () => {
    const january = new Date(2026, 0, 15);
    expect(presetRange("last_month", january)).toEqual({ from: "2025-12-01", to: "2025-12-31" });
    expect(presetRange("last_3_months", january)).toEqual({ from: "2025-11-01", to: "2026-01-31" });
    expect(presetRange("this_month", new Date(2028, 1, 1)).to).toBe("2028-02-29");
    expect(rangeQuery(presetRange("all"))).toBe("");
    expect(rangeQuery({ from: "2026-01-01", to: "" })).toBe("date_from=2026-01-01");
  });
});

describe("calendar helpers", () => {
  it("round-trips local dates and labels ranges", () => {
    expect(toIso(fromIso("2026-03-01")!)).toBe("2026-03-01");
    expect(rangeLabel({ from: "", to: "" })).toBe("All time");
    expect(rangeLabel({ from: "2020-11-03", to: "2020-12-05" })).toBe("3 Nov 2020 – 5 Dec 2020");
    expect(rangeLabel({ from: "2020-11-03", to: "2020-11-03" })).toBe("3 Nov 2020");
  });
});
