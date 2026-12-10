"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ErrorNote } from "@/components/error-note";
import { InvoiceTable } from "@/components/invoice-table";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { STATUS_LABELS } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { InvoiceSummary } from "@/types";

const PAGE = 25;

function Invoices() {
  const vendorId = useSearchParams().get("vendor_id");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [flagged, setFlagged] = useState("");
  const [sort, setSort] = useState("created_at:desc");
  const [page, setPage] = useState(0);

  const [column, order] = sort.split(":");
  const params = new URLSearchParams({ sort: column, order, limit: String(PAGE), offset: String(page * PAGE) });
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  if (flagged) params.set("flagged", flagged);
  if (vendorId) params.set("vendor_id", vendorId);

  const { data, error } = useApi<{ items: InvoiceSummary[]; total: number }>(`/api/invoices?${params}`, (d) =>
    d.items.some((i) => i.status === "queued" || i.status === "processing"),
  );
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE));
  const filter = (set: (v: string) => void) => (e: { target: { value: string } }) => {
    set(e.target.value);
    setPage(0);
  };

  return (
    <>
      <PageHeader title="All invoices" description="Search, filter and inspect every record." />
      <ErrorNote message={error} />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input
          type="search"
          aria-label="Search"
          placeholder="Search customer, description, number or file"
          value={q}
          onChange={filter(setQ)}
          className="w-72"
        />
        <Select aria-label="Status" value={status} onChange={filter(setStatus)}>
          <option value="">All statuses</option>
          {Object.entries(STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Select aria-label="Flags" value={flagged} onChange={filter(setFlagged)}>
          <option value="">Any flags</option>
          <option value="true">Flagged only</option>
          <option value="false">No flags</option>
        </Select>
        <Select aria-label="Sort" value={sort} onChange={filter(setSort)}>
          <option value="created_at:desc">Newest upload</option>
          <option value="created_at:asc">Oldest upload</option>
          <option value="issue_date:desc">Latest issue date</option>
          <option value="total:desc">Highest total</option>
          <option value="vendor:asc">Vendor A–Z</option>
        </Select>
      </div>
      <Card>
        <InvoiceTable invoices={data?.items ?? []} empty={data ? "No invoices match." : "Loading…"} />
        <div className="mt-4 flex items-center justify-between text-sm text-slate-500">
          <span>{data?.total ?? 0} records</span>
          <span className="flex items-center gap-3">
            <Button variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            Page {page + 1} of {pages}
            <Button variant="outline" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
              Next
            </Button>
          </span>
        </div>
      </Card>
    </>
  );
}

export default function InvoicesPage() {
  return (
    <Suspense>
      <Invoices />
    </Suspense>
  );
}
