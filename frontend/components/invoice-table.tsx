import Link from "next/link";
import { Flags, StatusBadge } from "@/components/status-badge";
import { Table, Td, Th } from "@/components/ui/table";
import { formatMoney } from "@/lib/format";
import type { InvoiceSummary } from "@/types";

export function InvoiceTable({ invoices, empty }: { invoices: InvoiceSummary[]; empty: string }) {
  if (!invoices.length) return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>;
  return (
    <Table>
      <thead>
        <tr>
          <Th>Document</Th>
          <Th>Vendor</Th>
          <Th>Customer</Th>
          <Th>Number</Th>
          <Th>Date</Th>
          <Th className="text-right">Total</Th>
          <Th>Status</Th>
          <Th>Flags</Th>
        </tr>
      </thead>
      <tbody>
        {invoices.map((invoice) => (
          <tr key={invoice.id} className="hover:bg-slate-50">
            <Td>
              <Link href={`/invoices/${invoice.id}`} className="font-medium text-teal-700 hover:underline">
                #{invoice.id} {invoice.original_name}
              </Link>
            </Td>
            <Td>{invoice.vendor ?? "—"}</Td>
            <Td>
              {invoice.customer ?? "—"}
              {invoice.description && (
                <p className="max-w-56 truncate text-xs text-slate-500">{invoice.description}</p>
              )}
            </Td>
            <Td>{invoice.invoice_number ?? "—"}</Td>
            <Td className="whitespace-nowrap">{invoice.issue_date ?? "—"}</Td>
            <Td className="whitespace-nowrap text-right tabular-nums">
              {formatMoney(invoice.total, invoice.currency)}
            </Td>
            <Td>
              <StatusBadge status={invoice.status} />
            </Td>
            <Td>
              <Flags invoice={invoice} />
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
