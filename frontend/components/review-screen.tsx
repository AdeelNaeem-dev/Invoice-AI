"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote } from "@/components/error-note";
import { Flags, StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { API_URL, ApiError, api } from "@/lib/api";
import { FIELD_LABELS, LOW_CONFIDENCE, changedFields, flagLabel } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import type { FieldName, InvoiceDetail } from "@/types";

const NAMES = Object.keys(FIELD_LABELS) as FieldName[];
const pending = (i: InvoiceDetail) => i.status === "queued" || i.status === "processing";

const values = (invoice: InvoiceDetail) =>
  Object.fromEntries(NAMES.map((n) => [n, invoice[n] ?? ""])) as Record<FieldName, string>;

export function ReviewScreen({ id }: { id: string }) {
  const router = useRouter();
  const { data: invoice, error, reload, setData } = useApi<InvoiceDetail>(`/api/invoices/${id}`, pending);
  const [edits, setEdits] = useState<Partial<Record<FieldName, string>>>({});
  const [active, setActive] = useState<FieldName | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  if (!invoice) {
    return error ? <ErrorNote message={error} /> : <p className="text-slate-500">Loading…</p>;
  }

  const original = values(invoice);
  const draft = { ...original, ...edits };
  const changes = changedFields(original, draft);
  const dirty = Object.keys(changes).length > 0;
  const box = invoice.fields.find((f) => f.name === active)?.bbox;

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setActionError(null);
    setWarnings([]);
    try {
      await action();
    } catch (e) {
      if (e instanceof ApiError && e.warnings.length) setWarnings(e.warnings);
      else setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    run(async () => {
      setData(await api<InvoiceDetail>(`/api/invoices/${id}`, { method: "PATCH", body: JSON.stringify(changes) }));
      setEdits({});
    });
  const approve = (override: boolean) =>
    run(async () => {
      const body = JSON.stringify({ override_warnings: override });
      await api(`/api/invoices/${id}/approve`, { method: "POST", body });
      router.push("/");
    });
  const retry = () =>
    run(async () => {
      await api(`/api/invoices/${id}/retry`, { method: "POST" });
      reload();
    });
  const remove = () => {
    if (!confirm("Delete this record and its file? This cannot be undone.")) return;
    run(async () => {
      await api(`/api/invoices/${id}`, { method: "DELETE" });
      router.push("/invoices");
    });
  };

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">
          #{invoice.id} {invoice.original_name}
        </h1>
        <StatusBadge status={invoice.status} />
        <Flags invoice={invoice} />
      </div>
      <ErrorNote message={actionError ?? error ?? invoice.error} />
      {invoice.duplicate_of_id && (
        <p className="mb-4 text-sm">
          Compare with{" "}
          <Link href={`/invoices/${invoice.duplicate_of_id}`} className="text-teal-700 underline">
            record #{invoice.duplicate_of_id}
          </Link>
          .
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="self-start">
          <div className="mb-3 flex justify-between">
            <CardTitle className="mb-0">Original (page 1)</CardTitle>
            <a
              href={`${API_URL}/api/invoices/${id}/file`}
              target="_blank"
              rel="noreferrer"
              className="text-sm text-teal-700 underline"
            >
              Open file
            </a>
          </div>
          <div className="relative">
            {/* eslint-disable-next-line @next/next/no-img-element -- local API image, no optimisation needed */}
            <img
              src={`${API_URL}/api/invoices/${id}/preview`}
              alt={`Preview of ${invoice.original_name}`}
              className="w-full border border-slate-200"
            />
            {box && (
              <div
                aria-hidden
                className="pointer-events-none absolute rounded border-2 border-teal-600 bg-teal-400/25"
                style={{
                  left: `${box[0] * 100 - 0.5}%`,
                  top: `${box[1] * 100 - 0.3}%`,
                  width: `${(box[2] - box[0]) * 100 + 1}%`,
                  height: `${(box[3] - box[1]) * 100 + 0.6}%`,
                }}
              />
            )}
          </div>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardTitle>Extracted fields</CardTitle>
            {pending(invoice) ? (
              <p className="text-sm text-slate-500">Reading the document…</p>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (dirty) save();
                }}
                className="space-y-3"
              >
                {NAMES.map((name) => {
                  const field = invoice.fields.find((f) => f.name === name);
                  const corrected = invoice.events.some((ev) => ev.field === name);
                  const low = !corrected && (!field || field.confidence < LOW_CONFIDENCE);
                  return (
                    <label key={name} className="grid grid-cols-[8rem_1fr] items-start gap-3 text-sm">
                      <span className="pt-2 font-medium">{FIELD_LABELS[name]}</span>
                      <span>
                        {name === "description" ? (
                          <textarea
                            rows={3}
                            maxLength={500}
                            value={draft[name]}
                            onFocus={() => setActive(name)}
                            onChange={(e) => setEdits({ ...edits, [name]: e.target.value })}
                            className={cn(
                              "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm",
                              low && "border-amber-500 bg-amber-50",
                            )}
                          />
                        ) : (
                        <Input
                          type={name === "issue_date" ? "date" : "text"}
                          inputMode={["subtotal", "tax", "total"].includes(name) ? "decimal" : undefined}
                          value={draft[name]}
                          onFocus={() => setActive(name)}
                          onChange={(e) => setEdits({ ...edits, [name]: e.target.value })}
                          className={cn("w-full", low && "border-amber-500 bg-amber-50")}
                        />
                        )}
                        <span className="mt-1 block text-xs text-slate-500">
                          {corrected
                            ? "Corrected by you"
                            : field
                              ? `Confidence ${Math.round(field.confidence * 100)}%${low ? " — please check" : ""}`
                              : "Not found in the document"}
                          {field?.note && !corrected ? `. ${field.note}` : ""}
                        </span>
                      </span>
                    </label>
                  );
                })}
                <div className="flex flex-wrap gap-3 pt-2">
                  <Button type="submit" variant="outline" disabled={!dirty || busy}>
                    Save corrections
                  </Button>
                  <Button disabled={busy || dirty || invoice.status !== "needs_review"} onClick={() => approve(false)}>
                    {invoice.status === "approved" ? "Approved" : "Approve"}
                  </Button>
                  {invoice.status === "failed" && (
                    <Button disabled={busy} onClick={retry}>
                      Retry processing
                    </Button>
                  )}
                  <Button variant="destructive" disabled={busy} onClick={remove} className="ml-auto">
                    Delete
                  </Button>
                </div>
                {dirty && <p className="text-xs text-slate-500">Save your corrections before approving.</p>}
              </form>
            )}
            {warnings.length > 0 && (
              <div role="alert" className="mt-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">
                <p>Check these before approving: {warnings.map(flagLabel).join(", ")}.</p>
                <Button className="mt-2" variant="outline" disabled={busy} onClick={() => approve(true)}>
                  Approve anyway
                </Button>
              </div>
            )}
          </Card>

          <Card>
            <CardTitle>History</CardTitle>
            <p className="text-sm text-slate-500">
              {invoice.method === "handwriting"
                ? "Read with handwriting recognition. Check every field against the original"
                : invoice.method === "ocr"
                  ? "Read with OCR"
                : invoice.method === "pdf_text"
                  ? "Read from the PDF text layer"
                  : "Not read yet"}
              {invoice.processing_seconds !== null && ` in ${invoice.processing_seconds.toFixed(1)} s`}.
            </p>
            <ul className="mt-2 space-y-1 text-sm">
              {invoice.events.map((event, index) => (
                <li key={index}>
                  <span className="text-slate-500">{new Date(event.created_at + "Z").toLocaleString()}</span>{" "}
                  {flagLabel(event.field)}: {event.old_value ?? "empty"} → <strong>{event.new_value ?? "empty"}</strong>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
