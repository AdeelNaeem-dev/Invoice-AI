"use client";

import { useParams } from "next/navigation";
import { ReviewScreen } from "@/components/review-screen";

export default function InvoicePage() {
  const { id } = useParams<{ id: string }>();
  // The key resets the form when navigating between records.
  return <ReviewScreen key={id} id={id} />;
}
