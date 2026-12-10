import { STATUS_LABELS, flagLabel } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { InvoiceSummary, Status } from "@/types";

const STYLES: Record<Status, string> = {
  queued: "bg-slate-100 text-slate-700",
  processing: "bg-blue-100 text-blue-800",
  needs_review: "bg-amber-100 text-amber-900",
  approved: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

const badge = "inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium";

export function StatusBadge({ status }: { status: Status }) {
  return <span className={cn(badge, STYLES[status])}>{STATUS_LABELS[status]}</span>;
}

export function Flags({ invoice }: { invoice: InvoiceSummary }) {
  return (
    <span className="flex flex-wrap gap-1">
      {invoice.duplicate_kind && (
        <span className={cn(badge, "bg-red-100 text-red-800")}>
          {invoice.duplicate_kind} duplicate of #{invoice.duplicate_of_id}
        </span>
      )}
      {invoice.validation_flags.map((flag) => (
        <span key={flag} className={cn(badge, "bg-orange-100 text-orange-900")}>
          {flagLabel(flag)}
        </span>
      ))}
    </span>
  );
}
