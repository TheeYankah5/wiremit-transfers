"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { IdCard, MessageSquareText, Store } from "lucide-react";
import { Alert, Card, Choice, EmptyState, Field, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi, type Send, type Wallets } from "@/lib/api";
import { usePerson, useSession } from "@/lib/session";
import { formatMoney } from "@/lib/utils";

const STEPS = [
  { icon: Store, title: "Go to a Wiremit agent", text: "Tell the teller how much you want, and your phone number." },
  { icon: IdCard, title: "Show your ID", text: "They compare it with your account." },
  { icon: MessageSquareText, title: "Tell them the code", text: "We send it to your phone when they ask. Check that the amount in the message is right." },
];

export default function WithdrawPage() {
  const person = usePerson();
  const { options } = useSession();
  const [where, setWhere] = useState("CASH");
  const places = options?.methods.filter((m) => m.code !== "WALLET") ?? [];

  if (!person.verified) {
    return <Card><EmptyState icon={<IdCard className="size-6" />} title="Withdraw" action={<Link href="/verify" className="btn-brand">Check my ID</Link>}>Check your ID first, so that only you can take your money out.</EmptyState></Card>;
  }
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Withdraw" subtitle="Take money out of your wallet. We always ask for a code." />
      <Card className="space-y-6 p-5 sm:p-6">
        <div><p className="mb-1.5 text-[14px] font-medium text-primary">Where to?</p><Choice label="Where to?" value={where} onChange={setWhere} options={places.map((m) => ({ value: m.code, label: m.label }))} /></div>
        {where === "CASH" ? (
          <ol className="space-y-4">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="flex gap-4">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300" aria-hidden><Icon className="size-5" /></span>
                <span><span className="block text-[15px] font-semibold text-primary">{i + 1}. {title}</span><span className="text-[14px] text-secondary">{text}</span></span>
              </li>
            ))}
            <li className="list-none"><Alert>Cash withdrawals are free.</Alert></li>
          </ol>
        ) : <ToAccount key={where} method={where} label={places.find((m) => m.code === where)?.label ?? where} />}
      </Card>
    </div>
  );
}

function ToAccount({ method, label }: { method: string; label: string }) {
  const person = usePerson();
  const router = useRouter();
  const action = useAction();
  const wallets = useApi<Wallets>("/v1/wallets");
  const [account, setAccount] = useState(method === "BANK" ? "" : person.phone);
  const [amount, setAmount] = useState("");
  const [sent, setSent] = useState<string | null>(null); // how we sent the code
  const [code, setCode] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      if (!sent) {
        setSent((await api<{ channel: string }>("/v1/withdrawals", { body: { method, account, amount: amount.trim() } })).channel);
        return;
      }
      const done = await api<Send>("/v1/withdrawals/confirm", { body: { code } });
      router.push(`/t/${done.id}`);
    });
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {!sent ? (
        <>
          <Field label={`Your ${label} number`}><input className="glass-input" required value={account} onChange={(e) => setAccount(e.target.value)} /></Field>
          <Field label="Amount (USD)" hint={`${wallets.data ? `You have ${formatMoney(wallets.data.wallets[0].balance)}. ` : ""}The fee is 3%, and at least $2.`}><input className="glass-input text-[22px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        </>
      ) : (
        <>
          <Alert>We sent a code by {sent === "WHATSAPP" ? "WhatsApp" : "SMS"} to {person.phone}.</Alert>
          <Field label="6-digit code"><input className="glass-input text-center text-[24px] tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" maxLength={6} autoFocus required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
        </>
      )}
      {action.error && <Alert tone="error">{action.error}</Alert>}
      <div className="flex gap-3">
        {sent && <button type="button" onClick={() => { setSent(null); setCode(""); action.clear(); }} className="btn-glass">Back</button>}
        <Submit busy={action.busy} className="flex-1">{sent ? "Confirm" : "Send me a code"}</Submit>
      </div>
    </form>
  );
}
