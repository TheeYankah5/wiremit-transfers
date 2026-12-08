"use client";

import { CircleCheck, Flag as FlagIcon, ShieldAlert } from "lucide-react";
import { Alert, Card, EmptyState, Load, PageHeader } from "@/components/ui";
import { api, useAction, useApi } from "@/lib/api";
import { useSession } from "@/lib/session";
import { formatDate, formatMoney } from "@/lib/utils";

type Overview = { customers: number; unverified: number; openFlags: number; openReviews: number; waiting: number; sentToday: string; feesThisMonth: string; booksBalance: boolean };
type Flag = { transferId: number; reasons: string[]; sender: string; senderPhone: string; recipient: string; recipientPhone: string; method: string; amount: string; createdAt: string };
type Review = { id: number; fullName: string; phone: string; identityReason: string | null };

export default function OverviewPage() {
  const overview = useApi<Overview>("/v1/staff/overview", 5000);
  return (
    <div className="space-y-6">
      <PageHeader title="Overview" />
      <Load from={overview}>
        {(o) => (
          <>
            {!o.booksBalance && <Alert tone="error">The books do not balance. Stop payouts and call engineering now.</Alert>}
            <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {([["Sent today", formatMoney(o.sentToday)], ["Fees this month", formatMoney(o.feesThisMonth)], ["Transfers waiting", o.waiting], ["Customers", o.customers]] as const).map(([label, value]) => (
                <div key={label} className="glass-card p-4"><dt className="text-[12.5px] font-medium text-secondary">{label}</dt><dd className="mt-1 text-[24px] font-bold leading-tight tabular-nums text-primary">{value}</dd></div>
              ))}
            </dl>
            {o.booksBalance && <p className="flex items-center gap-2 text-[14px] text-secondary"><CircleCheck className="size-4 text-brand-600" aria-hidden /> The books balance in every currency.</p>}
          </>
        )}
      </Load>
      <Flags onChange={overview.reload} />
      <Reviews onChange={overview.reload} />
    </div>
  );
}

function Flags({ onChange }: { onChange: () => void }) {
  const { options } = useSession();
  const flags = useApi<Flag[]>("/v1/staff/flags", 5000);
  const action = useAction();
  const decide = (f: Flag, decision: "CLEAR" | "REJECT") => action.run(async () => {
    await api(`/v1/staff/flags/${f.transferId}`, { body: { decision } });
    flags.reload();
    onChange();
  });
  return (
    <Card className="overflow-hidden">
      <h2 className="border-b px-5 py-4 text-[16px] font-semibold">Flagged transfers</h2>
      {action.error && <Alert tone="error" className="m-4">{action.error}</Alert>}
      <Load from={flags}>
        {(list) => list.length === 0 ? <EmptyState icon={<FlagIcon className="size-6" />} title="Nothing flagged" /> : (
          <ul className="divide-y">
            {list.map((f) => (
              <li key={f.transferId} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <div className="min-w-0 flex-1 basis-72 text-[14px]">
                  <p className="font-semibold text-primary">{formatMoney(f.amount)} from {f.sender} to {f.recipient}</p>
                  <p className="text-[12.5px] text-secondary">{f.senderPhone} to {f.recipientPhone}, {options?.methods.find((m) => m.code === f.method)?.label ?? f.method}, {formatDate(f.createdAt)}</p>
                  <ul className="mt-1.5 list-inside list-disc text-[13px] text-amber-700 dark:text-amber-300">{f.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                </div>
                <span className="flex gap-2">
                  <button type="button" disabled={action.busy} onClick={() => decide(f, "CLEAR")} className="btn-brand !px-3.5 !py-2 text-[13px]">Let it go</button>
                  <button type="button" disabled={action.busy} onClick={() => decide(f, "REJECT")} className="btn-danger !px-3.5 !py-2 text-[13px]">Stop and refund</button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}

function Reviews({ onChange }: { onChange: () => void }) {
  const reviews = useApi<Review[]>("/v1/staff/reviews", 5000);
  const action = useAction();
  const decide = (r: Review, decision: "APPROVE" | "REJECT") => action.run(async () => {
    await api(`/v1/staff/reviews/${r.id}`, { body: { decision } });
    reviews.reload();
    onChange();
  });
  return (
    <Card className="overflow-hidden">
      <h2 className="border-b px-5 py-4 text-[16px] font-semibold">ID checks to review</h2>
      {action.error && <Alert tone="error" className="m-4">{action.error}</Alert>}
      <Load from={reviews}>
        {(list) => list.length === 0 ? <EmptyState icon={<ShieldAlert className="size-6" />} title="Nothing to review" /> : (
          <ul className="divide-y">
            {list.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <div className="min-w-0 flex-1 basis-72 text-[14px]"><p className="font-semibold text-primary">{r.fullName}</p><p className="text-[12.5px] text-secondary">{r.phone}</p><p className="mt-1 text-[13px] text-amber-700 dark:text-amber-300">{r.identityReason}</p></div>
                <span className="flex gap-2">
                  <button type="button" disabled={action.busy} onClick={() => decide(r, "APPROVE")} className="btn-brand !px-3.5 !py-2 text-[13px]">Approve</button>
                  <button type="button" disabled={action.busy} onClick={() => decide(r, "REJECT")} className="btn-danger !px-3.5 !py-2 text-[13px]">Reject</button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}
