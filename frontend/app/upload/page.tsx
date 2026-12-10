"use client";

import Link from "next/link";
import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import type { InvoiceDetail } from "@/types";

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPTED = ["application/pdf", "image/png", "image/jpeg"];

interface Item {
  key: string;
  name: string;
  id?: number;
  error?: string;
}

const pending = (i: InvoiceDetail) => i.status === "queued" || i.status === "processing";

function Progress({ id }: { id: number }) {
  const { data, error } = useApi<InvoiceDetail>(`/api/invoices/${id}`, pending);
  if (error) return <span className="text-sm text-red-700">{error}</span>;
  if (!data) return <span className="text-sm text-slate-500">Uploaded</span>;
  return (
    <span className="flex flex-wrap items-center gap-3 text-sm">
      {pending(data) && <progress className="h-2 w-24" aria-label="Processing" />}
      <StatusBadge status={data.status} />
      {data.error && <span className="text-red-700">{data.error}</span>}
      {data.duplicate_kind && (
        <span className="text-red-700">
          {data.duplicate_kind} duplicate of #{data.duplicate_of_id}
        </span>
      )}
      <Link href={`/invoices/${id}`} className="font-medium text-teal-700 hover:underline">
        Open
      </Link>
    </span>
  );
}

export default function UploadPage() {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);

  async function upload(files: File[]) {
    for (const file of files) {
      const key = crypto.randomUUID();
      const update = (patch: Partial<Item>) =>
        setItems((list) => list.map((i) => (i.key === key ? { ...i, ...patch } : i)));
      setItems((list) => [{ key, name: file.name }, ...list]);
      if (!ACCEPTED.includes(file.type)) update({ error: "Only PDF, JPG and PNG files are supported." });
      else if (file.size > MAX_BYTES) update({ error: "File is larger than 10 MB." });
      else {
        const body = new FormData();
        body.append("file", file);
        try {
          const result = await api<{ id: number }>("/api/invoices/upload", { method: "POST", body });
          update({ id: result.id });
        } catch (e) {
          update({ error: (e as Error).message });
        }
      }
    }
  }

  return (
    <>
      <PageHeader title="Upload" description="Add invoices and receipts for processing." />
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          upload(Array.from(e.dataTransfer.files));
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center rounded-lg border-2 border-dashed p-12 text-center focus-within:border-teal-600",
          over ? "border-teal-600 bg-teal-50" : "border-slate-300 bg-white",
        )}
      >
        <span className="font-medium">Drop invoices or receipts here, or click to choose</span>
        <span className="mt-1 text-sm text-slate-500">
          PDF, JPG or PNG, up to 10 MB. Only page 1 of a PDF is read.
          {process.env.NEXT_PUBLIC_HOSTED === "1" ? "" : " Files stay on this computer."}
        </span>
        <input
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg"
          className="sr-only"
          onChange={(e) => {
            upload(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </label>
      {items.length > 0 && (
        <Card className="mt-6">
          <ul className="divide-y divide-slate-100">
            {items.map((item) => (
              <li key={item.key} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <span className="text-sm font-medium">{item.name}</span>
                {item.error ? (
                  <span role="alert" className="text-sm text-red-700">{item.error}</span>
                ) : item.id ? (
                  <Progress id={item.id} />
                ) : (
                  <span className="text-sm text-slate-500">Uploading…</span>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
