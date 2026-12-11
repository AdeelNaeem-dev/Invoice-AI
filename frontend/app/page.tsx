"use client";

import { ArrowRightIcon } from "@solar-icons/react/linear/arrow-right";
import { DownloadMinimalisticIcon } from "@solar-icons/react/linear/download-minimalistic";
import { UploadMinimalisticIcon } from "@solar-icons/react/linear/upload-minimalistic";
import Link from "next/link";
import { useState } from "react";
import { DateRangePicker } from "@/components/date-range-picker";
import { ErrorNote } from "@/components/error-note";
import { PageHeader } from "@/components/page-header";
import { SpendChart } from "@/components/spend-chart";
import { Flags } from "@/components/status-badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Table, Td, Th } from "@/components/ui/table";
import { ALL_TIME, rangeQuery } from "@/lib/date-range";
import { STATUS_LABELS, formatMoney } from "@/lib/format";
import { API_URL } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import type { Analytics, InvoiceSummary, Status } from "@/types";

const busy = (a: Analytics) => a.counts.queued + a.counts.processing > 0;

const STATUS_COLORS: Record<Status, string> = {
  approved: "bg-green-600",
  needs_review: "bg-amber-500",
  processing: "bg-blue-500",
  queued: "bg-slate-400",
  failed: "bg-red-600",
};

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <Card className="text-center">
      <p className="text-sm font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tracking-tight">{value}</p>
    </Card>
  );
}

function SectionHeader({ title, href, link }: { title: string; href: string; link: string }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <CardTitle className="mb-0">{title}</CardTitle>
      <Link href={href} className="flex items-center gap-1 text-sm font-medium text-teal-700 hover:underline">
        {link}
        <ArrowRightIcon className="size-3.5" aria-hidden />
      </Link>
    </div>
  );
}

const Empty = ({ children }: { children: React.ReactNode }) => (
  <p className="py-10 text-center text-sm text-slate-500">{children}</p>
);

export default function Dashboard() {
  const [range, setRange] = useState(ALL_TIME);
  const dates = rangeQuery(range);
  const stats = useApi<Analytics>(`/api/analytics?${dates}`, busy);
  const pending = stats.data ? stats.data.counts.queued + stats.data.counts.processing : 0;
  // The pending count is in the URL so the queue refreshes as processing finishes.
  const queue = useApi<{ items: InvoiceSummary[]; total: number }>(
    `/api/invoices?status=needs_review&sort=created_at&order=asc&limit=6&${dates}&_=${pending}`,
  );
  const [chosen, setChosen] = useState("");

  const data = stats.data;
  const counts = data?.counts;
  const total = counts ? Object.values(counts).reduce((a, b) => a + b, 0) : 0;
  const currencies = data?.totals.map((t) => t.currency) ?? [];
  // Default to the currency with the most approved invoices.
  const busiest = [...(data?.totals ?? [])].sort((a, b) => b.count - a.count)[0]?.currency;
  // A chosen currency may have nothing in the selected period.
  const currency = currencies.includes(chosen) ? chosen : (busiest ?? "");
  const spend = data?.totals.find((t) => t.currency === currency);
  const monthly = data?.monthly.filter((m) => m.currency === currency).slice(-12) ?? [];
  const customers = data?.customers.filter((c) => c.currency === currency).slice(0, 5) ?? [];

  return (
    <div className="bold-text">
      <PageHeader title="Dashboard">
        {currencies.length > 1 && (
          <Select aria-label="Currency" value={currency} onChange={(e) => setChosen(e.target.value)}>
            {currencies.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
        )}
        <DateRangePicker value={range} onChange={setRange} />
        {counts?.approved ? (
          <a
            href={`${API_URL}/api/export?format=xlsx&${dates}`}
            title="Download the approved invoices in the selected dates"
            className={buttonVariants({ variant: "outline" })}
          >
            <DownloadMinimalisticIcon className="size-4" aria-hidden />
            Export Excel
          </a>
        ) : (
          <Button variant="outline" disabled title="No approved invoices in the selected dates">
            <DownloadMinimalisticIcon className="size-4" aria-hidden />
            Export Excel
          </Button>
        )}
        <Link href="/upload" className={buttonVariants()}>
          <UploadMinimalisticIcon className="size-4" aria-hidden />
          Upload invoice
        </Link>
      </PageHeader>
      <ErrorNote message={stats.error ?? queue.error} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Money received"
          value={spend ? formatMoney(spend.total, spend.currency) : "—"}
        />
        <Stat
          label="Total invoices"
          value={counts ? total : "—"}
        />
        <Stat
          label="Awaiting review"
          value={counts?.needs_review ?? "—"}
        />
        <Stat
          label="Failed"
          value={counts?.failed ?? "—"}
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="min-w-0 xl:col-span-2">
          <SectionHeader title={`Money received by month${currency ? ` (${currency})` : ""}`} href="/analytics" link="Analytics" />
          {monthly.length ? (
            <SpendChart
              name="Month"
              currency={currency}
              data={monthly.map((m) => ({ label: m.month, total: m.total }))}
            />
          ) : (
            <Empty>{dates ? "Nothing approved in this period." : "Approve an invoice to see money received by month."}</Empty>
          )}
        </Card>
        <Card>
          <CardTitle>Invoices by status</CardTitle>
          <ul className="mt-4 space-y-4">
            {(Object.keys(STATUS_COLORS) as Status[]).map((status) => {
              const count = counts?.[status] ?? 0;
              return (
                <li key={status}>
                  <div className="flex justify-between text-sm">
                    <span className="flex items-center gap-2 text-slate-600">
                      <span className={cn("size-2 rounded-full", STATUS_COLORS[status])} aria-hidden />
                      {STATUS_LABELS[status]}
                    </span>
                    <span className="font-medium tabular-nums">{count}</span>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-slate-100" aria-hidden>
                    <div
                      className={cn("h-full rounded-full", STATUS_COLORS[status])}
                      style={{ width: `${total ? (count / total) * 100 : 0}%` }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>

        <Card className="min-w-0 xl:col-span-2">
          <SectionHeader
            title={`Review queue${queue.data ? ` (${queue.data.total})` : ""}`}
            href="/invoices"
            link="View all"
          />
          {queue.data?.items.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Customer</Th>
                  <Th>Issue date</Th>
                  <Th className="text-right">Total</Th>
                  <Th>Flags</Th>
                  <Th>
                    <span className="sr-only">Action</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {queue.data.items.map((invoice) => (
                  <tr key={invoice.id} className="hover:bg-slate-50">
                    <Td>
                      <p className="font-medium">{invoice.customer ?? "Unknown customer"}</p>
                      <p className="max-w-52 truncate text-xs text-slate-500">
                        #{invoice.id} · {invoice.original_name}
                      </p>
                    </Td>
                    <Td className="whitespace-nowrap text-slate-600">{invoice.issue_date ?? "—"}</Td>
                    <Td className="whitespace-nowrap text-right font-medium tabular-nums">
                      {formatMoney(invoice.total, invoice.currency)}
                    </Td>
                    <Td>
                      <Flags invoice={invoice} />
                    </Td>
                    <Td className="text-right">
                      <Link
                        href={`/invoices/${invoice.id}`}
                        className={buttonVariants({ variant: "outline", className: "px-3 py-1.5" })}
                      >
                        Review<span className="sr-only"> invoice {invoice.id}</span>
                      </Link>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <Empty>{queue.data ? "You're all caught up. Nothing is waiting for review." : "Loading…"}</Empty>
          )}
        </Card>
        <Card>
          <SectionHeader title={`Top customers${currency ? ` (${currency})` : ""}`} href="/analytics" link="All" />
          {customers.length ? (
            <ul className="divide-y divide-slate-100">
              {customers.map((v) => (
                <li key={v.customer} className="flex items-center gap-3 py-3">
                  <span
                    aria-hidden
                    className="flex size-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-slate-600"
                  >
                    {v.customer.charAt(0).toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{v.customer}</p>
                    <p className="text-xs text-slate-500">
                      {v.count} {v.count === 1 ? "invoice" : "invoices"}
                    </p>
                  </div>
                  <p className="whitespace-nowrap text-sm font-medium tabular-nums">
                    {formatMoney(v.total, v.currency)}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>No approved customers yet.</Empty>
          )}
        </Card>
      </div>
    </div>
  );
}
