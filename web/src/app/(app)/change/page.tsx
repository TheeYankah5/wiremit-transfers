"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ArrowDown } from "lucide-react";
import { Alert, Card, Choice, Field, Load, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi, useDebounced, type ApiError, type Currency, type Wallets } from "@/lib/api";
import { formatMoney } from "@/lib/utils";

type Quote = { source: Currency; target: Currency; amount: string; receive: string; rate: string };
const ALL: Currency[] = ["USD", "ZWG", "ZAR", "GBP"];

export default function ChangePage() {
  const wallets = useApi<Wallets>("/v1/wallets");
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Change money" subtitle="From one of your currencies to another, at once." />
      <Load from={wallets}>{(w) => <Form wallets={w} reload={wallets.reload} />}</Load>
    </div>
  );
}

function Form({ wallets, reload }: { wallets: Wallets; reload: () => void }) {
  const action = useAction();
  const [source, setSource] = useState<Currency>("USD");
  const [target, setTarget] = useState<Currency>("ZAR");
  const [amount, setAmount] = useState("");
  const [done, setDone] = useState<Quote | null>(null);
  const [quote, setQuote] = useState<{ for: string; data?: Quote; error?: ApiError } | null>(null);
  const balance = wallets.wallets.find((w) => w.currency === source)?.balance ?? "0";

  const now = [source, target, amount.trim()].join("|");
  const wanted = useDebounced(now);
  useEffect(() => {
    const [s, t, a] = wanted.split("|");
    if (!a || s === t) return;
    const controller = new AbortController();
    api<Quote>("/v1/conversions/quote", { body: { source: s, target: t, amount: a }, signal: controller.signal }).then(
      (data) => setQuote({ for: wanted, data }),
      (error) => !controller.signal.aborted && setQuote({ for: wanted, error }),
    );
    return () => controller.abort();
  }, [wanted]);
  const current = quote?.for === now ? quote : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      // The answer tells us what we would get: if the rate has moved since, the API says so instead of changing it.
      setDone(await api<Quote>("/v1/conversions", { body: { source, target, amount: amount.trim(), expected: current?.data?.receive }, idempotencyKey: crypto.randomUUID() }));
      setAmount("");
      reload();
    });
  }
  const edit = (fn: () => void) => { fn(); setDone(null); action.clear(); };

  return (
    <Card className="p-5 sm:p-6">
      <form onSubmit={submit} className="space-y-5">
        <div><p className="mb-1.5 text-[14px] font-medium text-primary">From</p><Choice label="From" value={source} onChange={(c) => edit(() => { setSource(c); if (c === target) setTarget(source); })} options={ALL.map((c) => ({ value: c, label: c }))} /></div>
        <Field label="Amount" hint={`You have ${formatMoney(balance, source)}`}><input className="glass-input text-[22px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" value={amount} onChange={(e) => edit(() => setAmount(e.target.value))} /></Field>
        <ArrowDown className="mx-auto size-5 text-slate-400" aria-hidden />
        <div><p className="mb-1.5 text-[14px] font-medium text-primary">To</p><Choice label="To" value={target} onChange={(c) => edit(() => { setTarget(c); if (c === source) setSource(target); })} options={ALL.map((c) => ({ value: c, label: c }))} /></div>
        <div className="rounded-xl bg-surface-alt p-4" aria-live="polite">
          <p className="text-[13px] text-secondary">You get</p>
          <p className="text-[26px] font-semibold tabular-nums text-primary">{current?.data ? formatMoney(current.data.receive, target) : "–"}</p>
          {current?.data && <p className="text-[13px] text-secondary">1 {source} = {Number(current.data.rate)} {target}</p>}
        </div>
        {(current?.error || action.error) && <Alert tone="error">{action.error ?? current?.error?.message}</Alert>}
        {done && <Alert tone="success">You changed {formatMoney(done.amount, done.source)} into {formatMoney(done.receive, done.target)}.</Alert>}
        <Submit busy={action.busy} disabled={!current?.data} className="w-full">Change money</Submit>
      </form>
    </Card>
  );
}
