"use client";

import { ChartSquareIcon } from "@solar-icons/react/linear/chart-square";
import { DocumentTextIcon } from "@solar-icons/react/linear/document-text";
import { WidgetIcon } from "@solar-icons/react/linear/widget";
import { ScannerIcon } from "@solar-icons/react/linear/scanner";
import { ShieldCheckIcon } from "@solar-icons/react/linear/shield-check";
import { UploadMinimalisticIcon } from "@solar-icons/react/linear/upload-minimalistic";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Dashboard", icon: WidgetIcon },
  { href: "/upload", label: "Upload", icon: UploadMinimalisticIcon },
  { href: "/invoices", label: "All invoices", icon: DocumentTextIcon },
  { href: "/analytics", label: "Customers & analytics", icon: ChartSquareIcon },
];

const hosted = process.env.NEXT_PUBLIC_HOSTED === "1";

/** Left sidebar on desktop; a compact top bar with the same links on small screens. */
export function Nav() {
  const path = usePathname();
  return (
    <aside className="bg-slate-950 text-slate-300 lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-64 lg:flex-col">
      <Link href="/" className="flex items-center gap-3 px-5 py-4 lg:h-16 lg:border-b lg:border-white/10">
        <span className="rounded-lg bg-teal-500 p-1.5 text-slate-950">
          <ScannerIcon className="size-5" aria-hidden />
        </span>
        <span className="text-base font-semibold text-white">InvoiceFlow AI</span>
      </Link>
      <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:py-4">
        {LINKS.map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? path === "/" : path.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-teal-400",
                active ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-white",
              )}
            >
              <Icon className={cn("size-4", active && "text-teal-400")} aria-hidden />
              {label}
            </Link>
          );
        })}
        {hosted && (
          <form method="post" action="/auth" className="lg:hidden">
            <input type="hidden" name="action" value="signout" />
            <button type="submit" className="whitespace-nowrap px-3 py-2 text-sm font-medium text-slate-400">
              Sign out
            </button>
          </form>
        )}
      </nav>
      <div className="mt-auto hidden border-t border-white/10 px-5 py-4 text-xs text-slate-400 lg:block">
        <p className="flex items-center gap-2 font-medium text-slate-200">
          <ShieldCheckIcon className="size-4 text-teal-400" aria-hidden />
          {hosted ? "Private server" : "Local processing"}
        </p>
        <p className="mt-1">
          {hosted ? "Documents are stored on your server." : "Documents stay on this computer."}
        </p>
        {hosted && (
          <form method="post" action="/auth" className="mt-3">
            <input type="hidden" name="action" value="signout" />
            <button type="submit" className="font-medium text-slate-200 underline">
              Sign out
            </button>
          </form>
        )}
      </div>
    </aside>
  );
}
