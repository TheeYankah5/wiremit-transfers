"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";
import { Alert, Card, Choice, Field, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi, type Currency, type Status } from "@/lib/api";
import { usePerson, useSession } from "@/lib/session";
import { formatMoney } from "@/lib/utils";

type TopUp = { id: number; source: string; amount: string; currency: Currency; status: Status; reason: string | null };

export default function AddPage() {
  const person = usePerson();
  const { options } = useSession();
  const action = useAction();
  const [source, setSource] = useState("ECOCASH");
  const [account, setAccount] = useState(person.phone);
  const [currency, setCurrency] = useState<"USD" | "ZWG">("USD");
  const [amount, setAmount] = useState("");
  const [started, setStarted] = useState<TopUp | null>(null);
  const sources = options?.methods.filter((m) => m.code !== "WALLET" && m.code !== "CASH") ?? [];

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => setStarted(await api<TopUp>("/v1/top-ups", { body: { source, account, currency, amount: amount.trim() } })));
  }

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Add money" subtitle="From mobile money or a bank. You can also give cash to a Wiremit agent." />
      <Card className="p-5 sm:p-6">
        {started ? <Progress topUp={started} onAgain={() => { setStarted(null); setAmount(""); }} /> : (
          <form onSubmit={submit} className="space-y-5">
            <div><p className="mb-1.5 text-[14px] font-medium text-primary">From</p><Choice label="From" value={source} onChange={setSource} options={sources.map((m) => ({ value: m.code, label: m.label }))} /></div>
            <Field label={source === "BANK" ? "Your account number" : "Your number"}><input className="glass-input" required value={account} onChange={(e) => setAccount(e.target.value)} /></Field>
            <div><p className="mb-1.5 text-[14px] font-medium text-primary">Currency</p><Choice label="Currency" value={currency} onChange={setCurrency} options={[{ value: "USD", label: "USD" }, { value: "ZWG", label: "ZiG" }]} /></div>
            <Field label="Amount"><input className="glass-input text-[22px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" placeholder="50.00" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
            {action.error && <Alert tone="error">{action.error}</Alert>}
            <Submit busy={action.busy} className="w-full">Add money</Submit>
            {options?.sandbox && <p className="text-[13px] text-secondary">Sandbox: a number ending in 00 is refused, and one ending in 99 never answers.</p>}
          </form>
        )}
      </Card>
    </div>
  );
}

function Progress({ topUp, onAgain }: { topUp: TopUp; onAgain: () => void }) {
  const { data = topUp } = useApi<TopUp>(`/v1/top-ups/${topUp.id}`, 1000);
  const money = formatMoney(data.amount, data.currency);
  if (data.status === "PENDING") {
    return (
      <div className="flex flex-col items-center gap-3 py-8 text-center" role="status">
        <Loader2 className="size-8 animate-spin text-brand-600" aria-hidden />
        <p className="text-[17px] font-semibold text-primary">Approve {money} on your phone</p>
        <p className="text-[14px] text-secondary">We are waiting for your PIN. (In the sandbox, we pretend you typed it.)</p>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {data.status === "PAID" ? <Alert tone="success">{money} is in your wallet.</Alert> : <Alert tone="error">It did not work: {data.reason}.</Alert>}
      <div className="flex gap-3"><Link href="/" className="btn-brand flex-1">Home</Link><button type="button" onClick={onAgain} className="btn-glass">Add more</button></div>
    </div>
  );
}
