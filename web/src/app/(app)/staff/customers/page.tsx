"use client";

import { useState, type FormEvent } from "react";
import { Search, Users } from "lucide-react";
import IdFields, { idBody, NO_ID } from "@/components/IdFields";
import ProfileRows from "@/components/ProfileRows";
import { Alert, Card, Choice, Dialog, EmptyState, Field, Load, PageHeader, Rows, Submit } from "@/components/ui";
import { api, useAction, useApi, useDebounced, type Profile } from "@/lib/api";
import { usePerson } from "@/lib/session";
import { CURRENCY_NAMES, formatDay, formatMoney } from "@/lib/utils";

type Customer = { id: number; fullName: string; phone: string; verified: boolean; frozen: boolean; identity: string | null };

export default function CustomersPage() {
  const me = usePerson();
  const action = useAction();
  const [q, setQ] = useState("");
  const customers = useApi<Customer[]>(`/v1/staff/customers?q=${encodeURIComponent(useDebounced(q.trim()))}`);
  const [doing, setDoing] = useState<{ what: "details" | "verify" | "deposit" | "withdraw"; customer: Customer } | null>(null);
  const close = () => { setDoing(null); customers.reload(); };

  return (
    <>
      <PageHeader title="Customers" />
      <label className="relative mb-4 block">
        <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <input className="glass-input !pl-10" aria-label="Search by name or phone number" placeholder="Name or phone number" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {action.error && <Alert tone="error" className="mb-4">{action.error}</Alert>}
      <Load from={customers}>
        {(list) => (
          <Card className="overflow-hidden">
            {list.length === 0 ? <EmptyState icon={<Users className="size-6" />} title="Nobody found" /> : (
              <ul className="divide-y">
                {list.map((c) => (
                  <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                    <button type="button" onClick={() => setDoing({ what: "details", customer: c })} className="min-w-0 flex-1 basis-48 cursor-pointer text-left hover:underline"><span className="block truncate text-[14.5px] font-semibold text-primary">{c.fullName}</span><span className="font-mono text-[12.5px] text-secondary">{c.phone}</span></button>
                    {c.frozen && <span className="badge badge-error">Frozen</span>}
                    <span className={`badge ${c.verified ? "badge-success" : "badge-warning"}`}>{c.verified ? "ID checked" : "ID not checked"}</span>
                    <span className="flex flex-wrap gap-2">
                      <button type="button" onClick={() => setDoing({ what: "details", customer: c })} className="btn-glass !px-3 !py-1.5 text-[13px]">Details</button>
                      {c.verified && <button type="button" onClick={() => setDoing({ what: "withdraw", customer: c })} className="btn-glass !px-3 !py-1.5 text-[13px]">Withdraw</button>}
                      {!c.verified && <button type="button" onClick={() => setDoing({ what: "verify", customer: c })} className="btn-glass !px-3 !py-1.5 text-[13px]">Check ID</button>}
                      <button type="button" onClick={() => setDoing({ what: "deposit", customer: c })} className="btn-glass !px-3 !py-1.5 text-[13px]">Deposit</button>
                      {me.role === "ADMIN" && <button type="button" disabled={action.busy} onClick={() => action.run(async () => { await api(`/v1/staff/customers/${c.id}/freeze`, { body: { frozen: !c.frozen } }); customers.reload(); })} className="btn-danger !px-3 !py-1.5 text-[13px]">{c.frozen ? "Unfreeze" : "Freeze"}</button>}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}
      </Load>
      {doing?.what === "details" && <Details customer={doing.customer} onClose={close} onCheck={() => setDoing({ what: "verify", customer: doing.customer })} />}
      {doing?.what === "withdraw" && <Withdraw customer={doing.customer} onClose={close} />}
      {doing?.what === "verify" && <CheckId customer={doing.customer} onClose={close} />}
      {doing?.what === "deposit" && <Deposit customer={doing.customer} onClose={close} />}
    </>
  );
}

function CheckId({ customer, onClose }: { customer: Customer; onClose: () => void }) {
  const action = useAction();
  const [shown, setShown] = useState(NO_ID);
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      await api(`/v1/staff/customers/${customer.id}/verify`, { body: idBody(shown, true) });
      onClose();
    });
  }
  return (
    <Dialog title={`Check the ID of ${customer.fullName}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-[14px] text-secondary">Hold the ID. Is it real, and is the photo of the person in front of you?</p>
        <IdFields value={shown} onChange={setShown} full />
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Yes, it is them</Submit>
      </form>
    </Dialog>
  );
}

function Deposit({ customer, onClose }: { customer: Customer; onClose: () => void }) {
  const action = useAction();
  const [currency, setCurrency] = useState<"USD" | "ZWG" | "ZAR">("USD");
  const [amount, setAmount] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      await api(`/v1/staff/customers/${customer.id}/deposit`, { body: { currency, amount } });
      onClose();
    });
  }
  return (
    <Dialog title={`Cash from ${customer.fullName}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Choice label="Currency" value={currency} onChange={setCurrency} options={[{ value: "USD", label: "USD" }, { value: "ZWG", label: "ZiG" }, { value: "ZAR", label: "ZAR" }]} />
        <Field label="Amount"><input className="glass-input text-[20px] font-semibold tabular-nums" required inputMode="decimal" autoFocus value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">I have counted it: deposit</Submit>
      </form>
    </Dialog>
  );
}

type Detail = Profile & { frozen: boolean; wallets: Record<string, string> };

function Details({ customer, onClose, onCheck }: { customer: Customer; onClose: () => void; onCheck: () => void }) {
  const detail = useApi<Detail>(`/v1/staff/customers/${customer.id}`);
  return (
    <Dialog title={customer.fullName} onClose={onClose}>
      <Load from={detail}>
        {(d) => (
          <>
            <ProfileRows profile={d} />
            <p className="mb-1 mt-5 text-[14px] font-semibold text-primary">Wallets</p>
            <Rows rows={Object.entries(d.wallets).map(([c, balance]) => [CURRENCY_NAMES[c], formatMoney(balance, c)])} />
            <p className="mt-4 text-[13px] text-secondary">That you looked at this has been recorded.</p>
            <button type="button" onClick={onCheck} className="btn-glass mt-4 w-full">{d.verifiedAt ? "Correct the ID details" : "Check their ID"}</button>
          </>
        )}
      </Load>
    </Dialog>
  );
}

/** Cash out: the teller types how much, the customer tells them the code. */
function Withdraw({ customer, onClose }: { customer: Customer; onClose: () => void }) {
  const action = useAction();
  const detail = useApi<Detail>(`/v1/staff/customers/${customer.id}`);
  const [currency, setCurrency] = useState<"USD" | "ZWG" | "ZAR">("USD");
  const [amount, setAmount] = useState("");
  const [channel, setChannel] = useState<"" | "SMS" | "WHATSAPP">("");
  const [asked, setAsked] = useState<{ id: number; channel: string } | null>(null);
  const [code, setCode] = useState("");
  const [done, setDone] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      if (!asked) {
        setAsked(await api(`/v1/staff/customers/${customer.id}/withdrawals`, { body: { currency, amount: amount.trim(), ...(channel ? { channel } : {}) } }));
        return;
      }
      setDone((await api<{ message: string }>(`/v1/staff/withdrawals/${asked.id}/confirm`, { body: { code } })).message);
    });
  }

  if (done) {
    return <Dialog title="Cash out" onClose={onClose}><Alert tone="success">{done}.</Alert><button type="button" onClick={onClose} className="btn-brand mt-4 w-full">Done</button></Dialog>;
  }
  return (
    <Dialog title={`Cash for ${customer.fullName}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {!asked ? (
          <>
            <Load from={detail}>
              {(d) => (
                <div className="rounded-xl bg-surface-alt px-4 py-2 text-[13px]">
                  <p className="font-semibold text-primary">Compare with their ID</p>
                  <Rows rows={[["Name", d.details?.fullName ?? d.fullName], ["ID number", d.details?.idNumber ?? "Not on record"], ["Date of birth", d.details?.dateOfBirth ? formatDay(d.details.dateOfBirth) : "Not on record"]]} />
                </div>
              )}
            </Load>
            <Choice label="Currency" value={currency} onChange={setCurrency} options={[{ value: "USD", label: "USD" }, { value: "ZWG", label: "ZiG" }, { value: "ZAR", label: "ZAR" }]} />
            <Field label="How much do they want?"><input className="glass-input text-[20px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
            <div><p className="mb-1.5 text-[14px] font-medium text-primary">Send them the code by</p><Choice label="Send them the code by" value={channel} onChange={setChannel} options={[{ value: "", label: "What they prefer" }, { value: "SMS", label: "SMS" }, { value: "WHATSAPP", label: "WhatsApp" }]} /></div>
          </>
        ) : (
          <>
            <Alert>We sent {customer.fullName} a code by {asked.channel === "WHATSAPP" ? "WhatsApp" : "SMS"}. Ask them for it.</Alert>
            <Field label="Their code"><input className="glass-input text-center text-[24px] tracking-[0.4em]" inputMode="numeric" autoComplete="off" maxLength={6} autoFocus required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          </>
        )}
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">{asked ? `Pay ${formatMoney(amount, currency)}` : "Send the code"}</Submit>
      </form>
    </Dialog>
  );
}
