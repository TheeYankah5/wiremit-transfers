"use client";

import { useState, type FormEvent } from "react";
import { Search, Users } from "lucide-react";
import IdFields, { NO_ID } from "@/components/IdFields";
import { Alert, Card, Choice, Dialog, EmptyState, Field, Load, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi, useDebounced } from "@/lib/api";
import { usePerson } from "@/lib/session";

type Customer = { id: number; fullName: string; phone: string; verified: boolean; frozen: boolean; identity: string | null };

export default function CustomersPage() {
  const me = usePerson();
  const action = useAction();
  const [q, setQ] = useState("");
  const customers = useApi<Customer[]>(`/v1/staff/customers?q=${encodeURIComponent(useDebounced(q.trim()))}`);
  const [doing, setDoing] = useState<{ what: "verify" | "deposit"; customer: Customer } | null>(null);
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
                    <span className="min-w-0 flex-1 basis-48"><span className="block truncate text-[14.5px] font-semibold text-primary">{c.fullName}</span><span className="font-mono text-[12.5px] text-secondary">{c.phone}</span></span>
                    {c.frozen && <span className="badge badge-error">Frozen</span>}
                    <span className={`badge ${c.verified ? "badge-success" : "badge-warning"}`}>{c.verified ? "ID checked" : "ID not checked"}</span>
                    <span className="flex gap-2">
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
      await api(`/v1/staff/customers/${customer.id}/verify`, { body: shown });
      onClose();
    });
  }
  return (
    <Dialog title={`Check the ID of ${customer.fullName}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-[14px] text-secondary">Hold the ID. Is it real, and is the photo of the person in front of you?</p>
        <IdFields value={shown} onChange={setShown} />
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
