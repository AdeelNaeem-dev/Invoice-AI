"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/error-note";
import { PageHeader } from "@/components/page-header";
import { SpendChart } from "@/components/spend-chart";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Table, Td, Th } from "@/components/ui/table";
import { API_URL } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Analytics } from "@/types";

export default function AnalyticsPage() {
  const { data, error } = useApi<Analytics>("/api/analytics");
  const [chosen, setChosen] = useState("");
  const currencies = data?.totals.map((t) => t.currency) ?? [];
  const currency = chosen || currencies[0] || "";
  const customers = data?.customers.filter((v) => v.currency === currency) ?? [];
  const monthly = data?.monthly.filter((m) => m.currency === currency) ?? [];

  return (
    <>
      <PageHeader title="Customers & analytics" description="Approved money received by month and customer.">
        {(["csv", "xlsx"] as const).map((format) => (
          <a
            key={format}
            href={`${API_URL}/api/export?format=${format}`}
            className={buttonVariants({ variant: "outline" })}
          >
            Export {format.toUpperCase()}
          </a>
        ))}
      </PageHeader>
      <ErrorNote message={error} />
      {data && !currencies.length && (
        <Card>
          <p className="text-sm text-slate-500">Approve an invoice to see money received here.</p>
        </Card>
      )}
      {currency && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2">
              Currency
              <Select value={currency} onChange={(e) => setChosen(e.target.value)}>
                {currencies.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            </label>
            <span className="text-slate-500">Currencies are reported separately, never added together.</span>
          </div>
          <div className="space-y-6">
            <Card>
              <CardTitle>Money received by month ({currency}, by issue date)</CardTitle>
              <SpendChart
                name="Month"
                currency={currency}
                data={monthly.map((m) => ({ label: m.month, total: m.total }))}
              />
            </Card>
            <Card>
              <CardTitle>Top customers ({currency})</CardTitle>
              <SpendChart
                name="Customer"
                currency={currency}
                horizontal
                data={customers.slice(0, 10).map((v) => ({ label: v.customer, total: v.total }))}
              />
            </Card>
            <Card>
              <CardTitle>All customers ({currency})</CardTitle>
              <Table>
                <thead>
                  <tr>
                    <Th>Customer</Th>
                    <Th className="text-right">Invoices</Th>
                    <Th className="text-right">Received</Th>
                  </tr>
                </thead>
                <tbody>
                  {customers.map((v) => (
                    <tr key={v.customer}>
                      <Td>
                        {v.customer}
                      </Td>
                      <Td className="text-right">{v.count}</Td>
                      <Td className="text-right tabular-nums">{formatMoney(v.total, v.currency)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Card>
          </div>
        </>
      )}
    </>
  );
}
