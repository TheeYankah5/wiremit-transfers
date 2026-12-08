"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Inbox, Send } from "lucide-react";
import CancelButton from "@/components/CancelButton";
import { Alert, Card, EmptyState, LoadingBlock, PageHeader, StatusBadge } from "@/components/ui";
import { useApi, type Person, type Status, type Transfer } from "@/lib/api";
import { useCustomer } from "@/lib/customer";
import { cn, formatDate, formatMoney } from "@/lib/utils";

const TABS: { label: string; status: Status | null }[] = [
  { label: "All", status: null },
  { label: "Pending", status: "PENDING" },
  { label: "Paid", status: "PAID" },
  { label: "Failed", status: "FAILED" },
  { label: "Cancelled", status: "CANCELLED" },
];

export default function TransfersPage() {
  const { customer } = useCustomer();
  // key: start afresh (first tab, first page) when the customer changes.
  return <Transfers key={customer.id} customer={customer} />;
}

function Transfers({ customer }: { customer: Person }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [limit, setLimit] = useState(20);
  const transfers = useApi<Transfer[]>(`/customers/${customer.id}/transfers?limit=${limit}${status ? `&status=${status}` : ""}`);
  const recipients = useApi<Person[]>(`/customers/${customer.id}/recipients`);
  const nameOf = (id: number) => recipients.data?.find((r) => r.id === id)?.fullName ?? `Recipient ${id}`;

  const total = transfers.total ?? 0;
  return (
    <>
      <PageHeader title="Transfers" subtitle="Money sent to saved recipients, newest first." action={<Link href="/send" className="btn-brand"><Send className="size-4" /> Send money</Link>} />

      <div className="no-scrollbar mb-4 flex gap-1 overflow-x-auto rounded-xl border bg-surface p-1">
        {TABS.map((tab) => (
          <button key={tab.label} type="button" aria-pressed={status === tab.status} onClick={() => { setStatus(tab.status); setLimit(20); }} className={cn("whitespace-nowrap rounded-lg px-3.5 py-2 text-[13.5px] font-medium", status === tab.status ? "bg-brand-600 text-white shadow" : "text-secondary hover:text-primary")}>{tab.label}</button>
        ))}
      </div>

      {transfers.error ? <Alert tone="error">{transfers.error.message}</Alert> : !transfers.data ? <LoadingBlock /> : (
        <Card className="overflow-hidden">
          {transfers.data.length === 0 ? (
            <EmptyState icon={<Inbox className="size-6" />} title={status ? `No ${status.toLowerCase()} transfers` : "No transfers yet"}>{!status && `${customer.fullName} hasn't sent any money.`}</EmptyState>
          ) : (
            <ul className="divide-y">
              {transfers.data.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 sm:px-5">
                  <span className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-25 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300" aria-hidden><ArrowUpRight className="size-5" /></span>
                  <Link href={`/t/${t.id}`} className="min-w-0 flex-1">
                    <span className="block truncate text-[14.5px] font-semibold text-primary">{nameOf(t.recipientId)}</span>
                    <span className="block text-[12.5px] text-secondary">{formatDate(t.createdAt)} · #{t.id}</span>
                  </Link>
                  <span className="text-right">
                    <span className="block text-[14.5px] font-semibold tabular-nums text-primary">{formatMoney(t.amount)}</span>
                    <span className="block text-[12.5px] tabular-nums text-secondary">+ {formatMoney(t.fee)} fee</span>
                  </span>
                  <span className="flex w-full items-center justify-end gap-3 sm:w-48">
                    {t.status === "PENDING" && <CancelButton transfer={t} recipient={nameOf(t.recipientId)} onDone={transfers.reload} />}
                    <StatusBadge status={t.status} />
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {transfers.data && total > transfers.data.length && limit < 200 && (
        <div className="mt-4 text-center"><button type="button" className="btn-glass" onClick={() => setLimit((n) => Math.min(n + 20, 200))}>Show more ({total - transfers.data.length} left)</button></div>
      )}
    </>
  );
}
