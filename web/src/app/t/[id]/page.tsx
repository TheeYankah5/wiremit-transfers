"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import CancelButton from "@/components/CancelButton";
import { Alert, Card, LoadingBlock, StatusBadge } from "@/components/ui";
import { useApi, type Person, type Transfer } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/utils";

export default function TransferPage() {
  const { id } = useParams<{ id: string }>();
  const transfer = useApi<Transfer>(`/transfers/${id}`);
  const recipients = useApi<Person[]>(transfer.data ? `/customers/${transfer.data.customerId}/recipients` : null);
  const t = transfer.data;
  const recipient = recipients.data?.find((r) => r.id === t?.recipientId)?.fullName ?? (t ? `Recipient ${t.recipientId}` : "");

  return (
    <div className="mx-auto max-w-xl">
      <Link href="/" className="mb-4 inline-flex items-center gap-1.5 text-[14px] font-medium text-secondary hover:text-primary"><ArrowLeft className="size-4" /> All transfers</Link>
      {transfer.error ? <Alert tone="error">{transfer.error.message}</Alert> : !t ? <LoadingBlock /> : (
        <Card className="p-5 sm:p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-[13px] text-secondary">To {recipient}</p>
              <h1 className="mt-1 text-[32px] font-bold leading-tight tabular-nums">{formatMoney(t.amount)}</h1>
            </div>
            <StatusBadge status={t.status} />
          </div>
          <dl className="mt-6 divide-y text-[14px]">
            {[["Fee", formatMoney(t.fee)], ["Total to pay", formatMoney(t.total)], ["Created", formatDate(t.createdAt)], ["Transfer number", `#${t.id}`]].map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 py-2.5">
                <dt className="text-secondary">{label}</dt>
                <dd className="font-medium tabular-nums text-primary">{value}</dd>
              </div>
            ))}
          </dl>
          {t.status === "PENDING" && (
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
              <p className="text-[13px] text-secondary">You can cancel until it is paid.</p>
              <CancelButton transfer={t} recipient={recipient} onDone={transfer.reload} />
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
