"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { Check, Copy, CreditCard, Eye, Plus, ShoppingBag, Snowflake, Trash2 } from "lucide-react";
import { Alert, Card, Dialog, EmptyState, Field, Load, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi } from "@/lib/api";
import { usePerson, useSession } from "@/lib/session";
import { cn, formatDate, formatMoney } from "@/lib/utils";

type VirtualCard = { id: number; label: string; last4: string; expires: string; status: "ACTIVE" | "FROZEN" | "CLOSED"; monthlyLimit: string; spentThisMonth: string };
type Secrets = { number: string; cvv: string; expires: string; name: string };
type Spending = { id: string; merchant: string; amount: string; approved: boolean; reason: string | null; createdAt: string };

export default function CardsPage() {
  const person = usePerson();
  const cards = useApi<VirtualCard[]>("/v1/cards");
  const [adding, setAdding] = useState(false);

  if (!person.verified) {
    return <Card><EmptyState icon={<CreditCard className="size-6" />} title="Virtual cards" action={<Link href="/verify" className="btn-brand">Check my ID</Link>}>Pay online anywhere that takes Mastercard, from your dollar wallet. Check your ID first.</EmptyState></Card>;
  }
  return (
    <>
      <PageHeader title="Cards" subtitle="Virtual cards that spend from your dollar wallet." action={<button type="button" onClick={() => setAdding(true)} className="btn-brand"><Plus className="size-4" /> New card</button>} />
      <Load from={cards}>
        {(list) => list.length === 0
          ? <Card><EmptyState icon={<CreditCard className="size-6" />} title="No cards yet">Make one for subscriptions, another for shopping. You can freeze each whenever you like.</EmptyState></Card>
          : <div className="grid gap-6 md:grid-cols-2">{list.map((c) => <OneCard key={c.id} card={c} owner={person.fullName} onChange={cards.reload} />)}</div>}
      </Load>
      {adding && <NewCard onClose={() => { setAdding(false); cards.reload(); }} />}
    </>
  );
}

function OneCard({ card, owner, onChange }: { card: VirtualCard; owner: string; onChange: () => void }) {
  const { options } = useSession();
  const action = useAction();
  const [secrets, setSecrets] = useState<Secrets | null>(null);
  const [open, setOpen] = useState<"reveal" | "buy" | "close" | null>(null);
  const spending = useApi<Spending[]>(`/v1/cards/${card.id}/transactions`);
  const frozen = card.status === "FROZEN";
  const set = (status: VirtualCard["status"]) => action.run(async () => {
    await api(`/v1/cards/${card.id}`, { method: "PATCH", body: { status } });
    setSecrets(null);
    setOpen(null);
    onChange();
  });

  return (
    <Card className="p-5">
      <div className={cn("relative aspect-[1.586] overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 via-brand-950 to-brand-700 p-5 text-white", frozen && "grayscale")}>
        <div className="flex items-start justify-between"><span className="text-[15px] font-semibold">{card.label}</span><span className="rounded-full bg-white/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide">{frozen ? "Frozen" : "Sandbox"}</span></div>
        <p className="absolute inset-x-5 top-[46%] font-mono text-[clamp(15px,4.6vw,20px)] tracking-[0.08em] sm:text-[19px]" data-testid="pan">{secrets ? secrets.number.replace(/(.{4})/g, "$1 ").trim() : `•••• •••• •••• ${card.last4}`}</p>
        <div className="absolute inset-x-5 bottom-5 flex items-end justify-between">
          <span className="text-[13px]"><span className="block text-white/70">{owner}</span>{card.expires}{secrets && <span className="ml-3">CVV {secrets.cvv}</span>}</span>
          <span className="text-right text-[13px] font-semibold"><span className="mb-0.5 flex justify-end" aria-hidden><i className="size-6 rounded-full bg-[#eb001b]" /><i className="-ml-2.5 size-6 rounded-full bg-[#f79e1b] mix-blend-screen" /></span>mastercard</span>
        </div>
      </div>

      <p className="mt-4 text-[13px] text-secondary">Spent {formatMoney(card.spentThisMonth)} of {formatMoney(card.monthlyLimit)} this month</p>
      {action.error && <Alert tone="error" className="mt-3">{action.error}</Alert>}
      <div className="mt-3 flex flex-wrap gap-2">
        {!frozen && <button type="button" onClick={() => (secrets ? setSecrets(null) : setOpen("reveal"))} className="btn-glass !px-3 !py-2 text-[13px]"><Eye className="size-4" /> {secrets ? "Hide" : "Show number and CVV"}</button>}
        <button type="button" disabled={action.busy} onClick={() => set(frozen ? "ACTIVE" : "FROZEN")} className="btn-glass !px-3 !py-2 text-[13px]"><Snowflake className="size-4" /> {frozen ? "Unfreeze" : "Freeze"}</button>
        {options?.sandbox && <button type="button" onClick={() => setOpen("buy")} className="btn-glass !px-3 !py-2 text-[13px]"><ShoppingBag className="size-4" /> Try a purchase</button>}
        <button type="button" onClick={() => setOpen("close")} className="btn-danger !px-3 !py-2 text-[13px]" aria-label="Close this card"><Trash2 className="size-4" /></button>
      </div>

      {spending.data && spending.data.length > 0 && (
        <ul className="mt-4 divide-y border-t">
          {spending.data.slice(0, 5).map((s) => (
            <li key={s.id} className="flex justify-between gap-3 py-2.5 text-[14px]">
              <span className="min-w-0"><span className="block truncate font-medium text-primary">{s.merchant}</span><span className="text-[12.5px] text-secondary">{s.approved ? formatDate(s.createdAt) : `Refused: ${s.reason}`}</span></span>
              <span className={cn("tabular-nums", s.approved ? "font-semibold text-primary" : "text-tertiary line-through")}>{formatMoney(s.amount)}</span>
            </li>
          ))}
        </ul>
      )}

      {open === "reveal" && <Reveal card={card} onClose={() => setOpen(null)} onDone={(s) => { setSecrets(s); setOpen(null); }} />}
      {open === "buy" && <Buy card={card} onClose={() => { setOpen(null); spending.reload(); onChange(); }} />}
      {open === "close" && (
        <Dialog title="Close this card?" onClose={() => setOpen(null)}>
          <p className="text-[14px] text-secondary">It stops working for good. Your money stays in your wallet.</p>
          <div className="mt-6 flex justify-end gap-3"><button type="button" onClick={() => setOpen(null)} className="btn-glass">Keep it</button><button type="button" disabled={action.busy} onClick={() => set("CLOSED")} className="btn-danger">Close card</button></div>
        </Dialog>
      )}
    </Card>
  );
}

function NewCard({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [label, setLabel] = useState("");
  const [limit, setLimit] = useState("500");
  const [made, setMade] = useState<Secrets | null>(null);
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => setMade((await api<VirtualCard & { secrets: Secrets }>("/v1/cards", { body: { label, monthlyLimit: limit } })).secrets));
  }
  if (made) {
    return (
      <Dialog title="Your card is ready" onClose={onClose}>
        <div className="space-y-2">
          <Copyable label="Card number" value={made.number} shown={made.number.replace(/(.{4})/g, "$1 ").trim()} />
          <div className="grid grid-cols-2 gap-2"><Copyable label="Expires" value={made.expires} /><Copyable label="CVV" value={made.cvv} /></div>
          <Copyable label="Name on card" value={made.name} />
        </div>
        <p className="mt-4 text-[13px] text-secondary">Keep these to yourself. You can see them again with &ldquo;Show number and CVV&rdquo; and your password.</p>
        <button type="button" onClick={onClose} className="btn-brand mt-4 w-full">Done</button>
      </Dialog>
    );
  }
  return (
    <Dialog title="New virtual card" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="What is it for?"><input className="glass-input" required maxLength={30} autoFocus value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Subscriptions" /></Field>
        <Field label="Monthly limit (USD)"><input className="glass-input" required inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Make the card</Submit>
      </form>
    </Dialog>
  );
}

function Copyable({ label, value, shown = value }: { label: string; value: string; shown?: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }
  return (
    <button type="button" onClick={copy} aria-label={`Copy ${label.toLowerCase()}`} className="flex w-full cursor-pointer items-center justify-between gap-3 rounded-xl border bg-surface-alt px-4 py-3 text-left">
      <span><span className="block text-[12px] text-secondary">{label}</span><span className="font-mono text-[16px] font-semibold text-primary">{shown}</span></span>
      {copied ? <Check className="size-4 text-brand-600" aria-hidden /> : <Copy className="size-4 text-slate-400" aria-hidden />}
    </button>
  );
}

function Reveal({ card, onClose, onDone }: { card: VirtualCard; onClose: () => void; onDone: (s: Secrets) => void }) {
  const action = useAction();
  const [password, setPassword] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => onDone(await api<Secrets>(`/v1/cards/${card.id}/reveal`, { body: { password } })));
  }
  return (
    <Dialog title="Show the card number" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Your password"><input className="glass-input" type="password" autoComplete="current-password" required autoFocus value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Show</Submit>
      </form>
    </Dialog>
  );
}

function Buy({ card, onClose }: { card: VirtualCard; onClose: () => void }) {
  const action = useAction();
  const [merchant, setMerchant] = useState("Netflix");
  const [amount, setAmount] = useState("9.99");
  const [answer, setAnswer] = useState<{ approved: boolean; reason: string | null } | null>(null);
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => setAnswer(await api(`/v1/cards/${card.id}/test-purchase`, { body: { merchant, amount } })));
  }
  return (
    <Dialog title="Pretend to buy something" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Shop"><input className="glass-input" required value={merchant} onChange={(e) => setMerchant(e.target.value)} /></Field>
        <Field label="Amount (USD)"><input className="glass-input" required inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        {answer && <Alert tone={answer.approved ? "success" : "error"}>{answer.approved ? "Approved" : `Refused: ${answer.reason}`}</Alert>}
        <Submit busy={action.busy} className="w-full">Pay</Submit>
      </form>
    </Dialog>
  );
}
