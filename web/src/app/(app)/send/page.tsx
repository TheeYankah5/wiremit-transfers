"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Send } from "lucide-react";
import { Alert, Card, Choice, Field, Load, PageHeader, Rows, Submit } from "@/components/ui";
import { api, useAction, useApi, useDebounced, type ApiError, type Currency, type Options, type Send as Sent, type Wallets } from "@/lib/api";
import { usePerson, useSession } from "@/lib/session";
import { formatMoney } from "@/lib/utils";

type Recipient = { id: number; fullName: string; phone: string };
type Found = { status: "FOUND" | "NO_ACCOUNT" | "UNKNOWN"; message: string };
type Quote = { amount: string; fee: string; total: string; receiveCurrency: Currency; receiveAmount: string; rate: string };
type Draft = { name: string; phone: string; method: string; account: string; amount: string; currency: Currency; payFrom: string; payAccount: string };

const WHAT_THEY_DO: Record<string, string> = {
  WALLET: "It goes to their Wiremit wallet. If they don't have Wiremit yet, we text them how to open an account, or collect it as cash with their ID.",
  CASH: "We text them a code. They take it and their ID to a Wiremit agent.",
  BANK: "It goes to their bank account.",
};

export default function SendPage() {
  const { options } = useSession();
  return <Load from={{ data: options }}>{(o) => <SendForm options={o} />}</Load>;
}

function SendForm({ options }: { options: Options }) {
  const person = usePerson();
  const router = useRouter();
  const action = useAction();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [draft, setDraft] = useState<Draft>({ name: "", phone: "", method: "WALLET", account: "", amount: "", currency: "USD", payFrom: "WALLET", payAccount: person.phone });
  // One key per transfer the person means to make. Pressing Send again after a lost connection reuses it, so they pay
  // once; changing anything makes it a different transfer, with a new key.
  const key = useRef<string | null>(null);

  const methods = options.methods;
  const method = methods.find((m) => m.code === draft.method)!;
  const sources = [{ value: "WALLET", label: "Wiremit wallet" }, ...methods.filter((m) => m.code !== "WALLET" && m.code !== "CASH").map((m) => ({ value: m.code, label: m.label }))];
  const labelOf = (code: string) => methods.find((m) => m.code === code)?.label ?? code;

  function change(changes: Partial<Draft>) {
    key.current = null;
    action.clear();
    setDraft((d) => {
      const next = { ...d, ...changes };
      const allowed = methods.find((m) => m.code === next.method)!.currencies;
      return { ...next, currency: allowed.includes(next.currency) ? next.currency : "USD" };
    });
  }

  const quote = useQuote(draft.amount.trim(), draft.currency);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (step === 1) return setStep(2);
    if (step === 2) return setStep(3);
    action.run(async () => {
      key.current ??= crypto.randomUUID();
      const sent = await api<Sent>("/v1/sends", {
        idempotencyKey: key.current,
        body: {
          recipientName: draft.name, recipientPhone: draft.phone, method: draft.method, amount: draft.amount.trim(), receiveCurrency: draft.currency,
          payFrom: draft.payFrom, expected: quote.data?.receiveAmount,
          ...(draft.method !== "WALLET" && draft.method !== "CASH" && draft.account ? { account: draft.account } : {}),
          ...(draft.payFrom !== "WALLET" ? { payAccount: draft.payAccount } : {}),
        },
      });
      router.push(`/t/${sent.id}`);
    });
  }

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Send money" subtitle={`Step ${step} of 3: ${["who to", "how much", "check and send"][step - 1]}`} />
      <div className="mb-5 grid grid-cols-3 gap-2" aria-hidden>{[1, 2, 3].map((n) => <span key={n} className={`h-1.5 rounded-full ${n <= step ? "bg-brand-600" : "bg-slate-200 dark:bg-slate-700"}`} />)}</div>
      <Card className="p-5 sm:p-6">
        <form onSubmit={submit} className="space-y-5">
          {step === 1 && (
            <>
              <SavedPeople onPick={(r) => change({ name: r.fullName, phone: r.phone })} />
              <Field label="Their full name" hint="As it is on their ID."><input className="glass-input" required minLength={3} value={draft.name} onChange={(e) => change({ name: e.target.value })} /></Field>
              <Field label="Their phone number" hint="For calls and SMS."><input className="glass-input" type="tel" required value={draft.phone} onChange={(e) => change({ phone: e.target.value })} placeholder="077 123 4567" /></Field>
              <div>
                <p className="mb-1.5 text-[14px] font-medium text-primary">How do they get it?</p>
                <Choice label="How do they get it?" value={draft.method} onChange={(m) => change({ method: m, account: "" })} options={methods.map((m) => ({ value: m.code, label: m.label }))} />
                <p className="mt-2 text-[13px] text-secondary">{WHAT_THEY_DO[draft.method] ?? `It goes to their ${method.label} account.`}</p>
              </div>
              {draft.method === "BANK" && <Field label="Their bank account number"><input className="glass-input" inputMode="numeric" required minLength={4} value={draft.account} onChange={(e) => change({ account: e.target.value })} /></Field>}
              <WhoIsThis method={draft.method} phone={draft.phone} account={draft.account} />
            </>
          )}

          {step === 2 && (
            <>
              <Field label="Amount (USD)"><input className="glass-input text-[22px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" autoFocus placeholder="100.00" value={draft.amount} onChange={(e) => change({ amount: e.target.value })} /></Field>
              <div>
                <p className="mb-1.5 text-[14px] font-medium text-primary">They get it in</p>
                <Choice label="They get it in" value={draft.currency} onChange={(c) => change({ currency: c })} options={method.currencies.map((c) => ({ value: c, label: c }))} />
              </div>
              <div>
                <p className="mb-1.5 text-[14px] font-medium text-primary">You pay from</p>
                <Choice label="You pay from" value={draft.payFrom} onChange={(p) => change({ payFrom: p })} options={sources} />
                {draft.payFrom === "WALLET" ? <Balance /> : <div className="mt-3"><Field label={`Your ${labelOf(draft.payFrom)} number`} hint="You will be asked to approve the payment."><input className="glass-input" required value={draft.payAccount} onChange={(e) => change({ payAccount: e.target.value })} /></Field></div>}
              </div>
              {quote.error && <Alert tone="error">{quote.error.message}</Alert>}
              {quote.data && <QuoteLines quote={quote.data} />}
            </>
          )}

          {step === 3 && quote.data && (
            <>
              <Rows rows={[["To", draft.name], ["Phone", draft.phone], ["They get it", `${method.label}${draft.account ? ` ${draft.account}` : ""}`], ["You pay from", draft.payFrom === "WALLET" ? "Wiremit wallet" : `${labelOf(draft.payFrom)} ${draft.payAccount}`]]} />
              <QuoteLines quote={quote.data} />
              <Alert tone="warning">Only send money to people you know. Nobody from Wiremit will ever ask you to.</Alert>
            </>
          )}

          {action.error && <Alert tone="error">{action.error}</Alert>}
          <div className="flex gap-3">
            {step > 1 && <button type="button" onClick={() => { setStep((s) => (s - 1) as 1 | 2); action.clear(); }} className="btn-glass"><ArrowLeft className="size-4" /> Back</button>}
            <Submit busy={action.busy} disabled={step > 1 && !quote.data} className="flex-1">{step < 3 ? "Continue" : <><Send className="size-4" /> Send {quote.data && formatMoney(quote.data.amount)}</>}</Submit>
          </div>
        </form>
      </Card>
    </div>
  );
}

/** What it would cost, a moment after the person stops typing. The API works it out, so the fee rule lives in one place. */
function useQuote(amount: string, currency: Currency) {
  const wanted = useDebounced(`${amount}|${currency}`);
  const [answer, setAnswer] = useState<{ for: string; data?: Quote; error?: ApiError } | null>(null);
  useEffect(() => {
    const [a, c] = wanted.split("|");
    if (!a) return;
    const controller = new AbortController();
    api<Quote>("/v1/sends/quote", { body: { amount: a, receiveCurrency: c }, signal: controller.signal }).then(
      (data) => setAnswer({ for: wanted, data }),
      (error) => !controller.signal.aborted && setAnswer({ for: wanted, error }),
    );
    return () => controller.abort();
  }, [wanted]);
  return answer?.for === `${amount}|${currency}` ? { data: answer.data, error: answer.error } : { data: undefined, error: undefined };
}

function QuoteLines({ quote }: { quote: Quote }) {
  return (
    <div className="rounded-xl bg-surface-alt px-4 py-1" aria-live="polite">
      <Rows
        rows={[
          ["You send", formatMoney(quote.amount)],
          ["Fee", formatMoney(quote.fee)],
          ["You pay", <b key="t">{formatMoney(quote.total)}</b>],
          ...(quote.receiveCurrency !== "USD" ? ([["Rate", `$1 = ${formatMoney(quote.rate, quote.receiveCurrency)}`]] as [string, string][]) : []),
          ["They get", <b key="r" className="text-brand-700 dark:text-brand-300">{formatMoney(quote.receiveAmount, quote.receiveCurrency)}</b>],
        ]}
      />
    </div>
  );
}

function Balance() {
  const { data } = useApi<Wallets>("/v1/wallets");
  return data ? <p className="mt-2 text-[13px] text-secondary">You have {formatMoney(data.wallets[0].balance)}</p> : null;
}

function SavedPeople({ onPick }: { onPick: (r: Recipient) => void }) {
  const { data } = useApi<Recipient[]>("/v1/recipients");
  if (!data?.length) return null;
  return (
    <div>
      <p className="mb-1.5 text-[14px] font-medium text-primary">Saved people</p>
      <div className="flex flex-wrap gap-2">
        {data.slice(0, 8).map((r) => <button key={r.id} type="button" onClick={() => onPick(r)} className="rounded-full border bg-surface px-3 py-1.5 text-[13px] text-secondary hover:text-primary">{r.fullName}</button>)}
      </div>
    </div>
  );
}

/** Looks up whose number it is, so that people notice a wrong one before the money is gone. */
function WhoIsThis({ method, phone, account }: { method: string; phone: string; account: string }) {
  const wanted = useDebounced([method, phone.trim(), account.trim()].join("|"), 600);
  const [found, setFound] = useState<{ for: string; data: Found } | null>(null);
  useEffect(() => {
    const [m, p, a] = wanted.split("|");
    if (p.replace(/\D/g, "").length < 9 || (m === "BANK" && a.length < 4)) return;
    const controller = new AbortController();
    api<Found>("/v1/recipients/look-up", { body: { method: m, phone: p, ...(m === "BANK" ? { account: a } : {}) }, signal: controller.signal }).then(
      (data) => setFound({ for: wanted, data }),
      () => {}, // only a help: if it fails, sending checks again
    );
    return () => controller.abort();
  }, [wanted]);
  if (found?.for !== [method, phone.trim(), account.trim()].join("|")) return null;
  return <Alert tone={found.data.status === "FOUND" ? "success" : found.data.status === "NO_ACCOUNT" && method !== "WALLET" ? "warning" : "info"}>{found.data.message}</Alert>;
}
