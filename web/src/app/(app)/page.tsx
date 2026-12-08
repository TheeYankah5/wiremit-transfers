"use client";

import Link from "next/link";
import { ArrowDownLeft, ArrowUpRight, Banknote, CreditCard, Inbox, Plus, Send, ShieldAlert } from "lucide-react";
import { Alert, Card, EmptyState, Load, StatusBadge } from "@/components/ui";
import { useApi, type Currency, type Send as Sent, type Wallets } from "@/lib/api";
import { usePerson } from "@/lib/session";
import { cn, CURRENCY_NAMES, formatDate, formatMoney } from "@/lib/utils";

type Activity = { id: number; kind: string; currency: Currency; amount: string; createdAt: string };

const ACTIONS = [
  { href: "/send", label: "Send", icon: Send },
  { href: "/add", label: "Add", icon: Plus },
  { href: "/withdraw", label: "Withdraw", icon: Banknote },
  { href: "/cards", label: "Cards", icon: CreditCard },
];
const KINDS: Record<string, string> = {
  TOP_UP: "Money added", HOLD: "Sent", PAID: "Received", CANCELLED: "Cancelled transfer returned", FAILED: "Failed transfer returned",
  CONVERT: "Changed currency", CASH_IN: "Cash deposit", CASH_OUT: "Cash withdrawal", VOUCHER_IN: "Cash voucher", CARD: "Card purchase",
};

export default function HomePage() {
  const person = usePerson();
  const wallets = useApi<Wallets>("/v1/wallets", 5000);
  const sends = useApi<Sent[]>("/v1/sends", 5000);
  const activity = useApi<Activity[]>("/v1/activity", 5000);

  return (
    <div className="space-y-6">
      {person.frozen && <Alert tone="error">Your account is frozen. Please contact Wiremit.</Alert>}
      {!person.verified && (
        <Link href="/verify" className="flex items-center gap-4 rounded-2xl border !border-amber-200 bg-amber-50 p-4 hover:bg-amber-100 dark:!border-amber-500/30 dark:bg-amber-500/10">
          <ShieldAlert className="size-6 shrink-0 text-amber-600" aria-hidden />
          <span className="text-[14px] text-amber-900 dark:text-amber-200"><b>Check your ID</b> to receive money, send more and get a card. It takes two minutes.</span>
        </Link>
      )}

      <Load from={wallets}>
        {({ wallets: all, limits }) => {
          const [usd, ...others] = all;
          const used = Math.min(1, Number(limits.today) / Math.max(1, Number(limits.perDay)));
          return (
            <>
              <section className="overflow-hidden rounded-3xl bg-gradient-to-br from-brand-700 via-brand-800 to-brand-950 p-6 text-white shadow-lg sm:p-8">
                <p className="text-[14px] text-white/75">US dollars</p>
                <p className="mt-1 text-[44px] font-semibold leading-none tracking-[-0.03em] tabular-nums" data-testid="usd">{formatMoney(usd.balance)}</p>
                <div className="mt-7 grid grid-cols-4 gap-2 sm:max-w-md">
                  {ACTIONS.map(({ href, label, icon: Icon }) => (
                    <Link key={href} href={href} className="flex flex-col items-center gap-2 rounded-2xl bg-white/10 py-3.5 text-[13px] font-medium transition-colors hover:bg-white/20"><Icon className="size-5" aria-hidden />{label}</Link>
                  ))}
                </div>
              </section>
              {others.length > 0 && (
                <div className="grid gap-4 sm:grid-cols-3">
                  {others.map((w) => (
                    <Card key={w.currency} className="p-5">
                      <p className="text-[13px] text-secondary">{CURRENCY_NAMES[w.currency]}</p>
                      <p className="mt-1 text-[22px] font-semibold tracking-[-0.02em] tabular-nums text-primary">{formatMoney(w.balance, w.currency)}</p>
                    </Card>
                  ))}
                </div>
              )}
              <div>
                <div className="flex justify-between text-[13px] text-secondary"><span>Sent today</span><span className="tabular-nums">{formatMoney(limits.today)} of {formatMoney(limits.perDay)}</span></div>
                <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" aria-hidden><div className={cn("h-full rounded-full", used > 0.9 ? "bg-amber-500" : "bg-brand-600")} style={{ width: `${used * 100}%` }} /></div>
              </div>
            </>
          );
        }}
      </Load>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <h2 className="border-b px-5 py-4 text-[16px] font-semibold">Transfers</h2>
          <Load from={sends}>
            {(list) => list.length === 0 ? (
              <EmptyState icon={<Inbox className="size-6" />} title="No transfers yet" action={<Link href="/send" className="btn-brand">Send money</Link>} />
            ) : (
              <ul className="divide-y">
                {list.slice(0, 8).map((s) => (
                  <li key={s.id}>
                    <Link href={`/t/${s.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-surface-alt">
                      <span className="min-w-0 flex-1"><span className="block truncate text-[14.5px] font-semibold text-primary">{s.recipientName}</span><span className="block text-[12.5px] text-secondary">{formatDate(s.createdAt)}</span></span>
                      <span className="text-right"><span className="block text-[14.5px] font-semibold tabular-nums text-primary">{formatMoney(s.amount)}</span><StatusBadge status={s.status} stage={s.stage} /></span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Load>
        </Card>
        <Card className="overflow-hidden">
          <h2 className="border-b px-5 py-4 text-[16px] font-semibold">Wallet activity</h2>
          <Load from={activity}>
            {(list) => list.length === 0 ? (
              <EmptyState icon={<Inbox className="size-6" />} title="Nothing yet" action={<Link href="/add" className="btn-brand">Add money</Link>} />
            ) : (
              <ul className="divide-y">
                {list.slice(0, 8).map((a) => {
                  const incoming = Number(a.amount) > 0;
                  const Icon = incoming ? ArrowDownLeft : ArrowUpRight;
                  return (
                    <li key={a.id} className="flex items-center gap-3 px-5 py-3">
                      <span className={cn("grid size-9 shrink-0 place-items-center rounded-full", incoming ? "bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300" : "bg-slate-100 text-slate-500 dark:bg-slate-700 dark:text-slate-300")} aria-hidden><Icon className="size-4" /></span>
                      <span className="min-w-0 flex-1"><span className="block truncate text-[14px] font-medium text-primary">{KINDS[a.kind] ?? a.kind}</span><span className="block text-[12.5px] text-secondary">{formatDate(a.createdAt)}</span></span>
                      <span className={cn("text-[14.5px] font-semibold tabular-nums", incoming ? "text-brand-700 dark:text-brand-300" : "text-primary")}>{incoming && "+"}{formatMoney(a.amount, a.currency)}</span>
                    </li>
                  );
                })}
              </ul>
            )}
          </Load>
        </Card>
      </div>
    </div>
  );
}
