"use client";

import { useState, type FormEvent } from "react";
import { Alert, Card, Field, PageHeader, Rows, Submit } from "@/components/ui";
import IdFields, { idBody, NO_ID } from "@/components/IdFields";
import Vouchers from "@/components/Vouchers";
import Link from "next/link";
import { api, useAction, type Currency } from "@/lib/api";
import { formatMoney } from "@/lib/utils";

type Claim = { transferId: number; recipient: string; sender: string; currency: Currency; amount: string };

export default function CounterPage() {
  return (
    <>
      <PageHeader title="Counter" subtitle="For people who come to you." />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Vouchers />
          <WalkIn />
        </div>
        <div className="space-y-6">
          <Card className="p-5 sm:p-6">
            <h2 className="text-[17px] font-semibold">Cash out: withdraw</h2>
            <p className="mt-1 text-[14px] text-secondary">A customer wants cash from their own wallet. Find them, then choose Withdraw.</p>
            <Link href="/staff/customers" className="btn-brand mt-4 w-full">Find the customer</Link>
          </Card>
          <PayOut />
        </div>
      </div>
    </>
  );
}

function PayOut() {
  const action = useAction();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [claim, setClaim] = useState<Claim | null>(null);
  const [shown, setShown] = useState(NO_ID);
  const [paid, setPaid] = useState<Claim | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      if (!claim) {
        setPaid(null);
        setClaim(await api<Claim>("/v1/staff/claims/look-up", { body: { phone, code } }));
        return;
      }
      setPaid(await api<Claim>("/v1/staff/claims/pay", { body: { phone, code, ...idBody(shown, false) } }));
      reset();
    });
  }
  function reset() {
    setClaim(null);
    setPhone("");
    setCode("");
    setShown(NO_ID);
    action.clear();
  }

  return (
    <Card className="p-5 sm:p-6">
      <h2 className="text-[17px] font-semibold">Pay out cash that was sent to them</h2>
      <p className="mt-1 text-[14px] text-secondary">They need their ID and the code from their SMS.</p>
      <form onSubmit={submit} className="mt-5 space-y-4">
        {!claim ? (
          <>
            <Field label="Their phone number"><input className="glass-input" type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
            <Field label="Code"><input className="glass-input tracking-[0.2em]" inputMode="numeric" autoComplete="off" required maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          </>
        ) : (
          <>
            <div className="rounded-xl bg-surface-alt px-4 py-1"><Rows rows={[["Pay", <b key="a" className="text-[18px]">{formatMoney(claim.amount, claim.currency)}</b>], ["To", claim.recipient], ["From", claim.sender]]} /></div>
            <IdFields value={shown} onChange={setShown} />
          </>
        )}
        {action.error && <Alert tone="error">{action.error}</Alert>}
        {paid && <Alert tone="success">Give {paid.recipient} {formatMoney(paid.amount, paid.currency)}. It has been recorded.</Alert>}
        <div className="flex gap-3">
          {claim && <button type="button" onClick={reset} className="btn-glass">Back</button>}
          <Submit busy={action.busy} className="flex-1">{claim ? `Pay ${formatMoney(claim.amount, claim.currency)}` : "Find the money"}</Submit>
        </div>
      </form>
    </Card>
  );
}

function WalkIn() {
  const action = useAction();
  const [phone, setPhone] = useState("");
  const [shown, setShown] = useState(NO_ID);
  const [done, setDone] = useState<string | null>(null);
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      setDone(null);
      const customer = await api<{ fullName: string }>("/v1/staff/customers", { body: { phone, ...idBody(shown, true) } });
      setDone(customer.fullName);
      setPhone("");
      setShown(NO_ID);
    });
  }
  return (
    <Card className="p-5 sm:p-6">
      <h2 className="text-[17px] font-semibold">Open an account</h2>
      <p className="mt-1 text-[14px] text-secondary">For somebody with their ID. Money that is waiting for them arrives at once.</p>
      <form onSubmit={submit} className="mt-5 space-y-4">
        <Field label="Their phone number"><input className="glass-input" type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
        <IdFields value={shown} onChange={setShown} full />
        {action.error && <Alert tone="error">{action.error}</Alert>}
        {done && <Alert tone="success">{done} has an account. We texted them how to choose a password.</Alert>}
        <Submit busy={action.busy} className="w-full">Open account</Submit>
      </form>
    </Card>
  );
}
