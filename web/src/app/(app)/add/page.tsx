"use client";

import { useCallback, useState, type FormEvent } from "react";
import Link from "next/link";
import { Loader2, QrCode, ScanLine } from "lucide-react";
import QrScanner from "@/components/camera/QrScanner";
import { Alert, Card, Choice, Field, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi, type Currency, type Status } from "@/lib/api";
import { takeVoucher, usePerson, useSession } from "@/lib/session";
import { formatMoney, inFours } from "@/lib/utils";

type TopUp = { id: number; source: string; amount: string; currency: Currency; status: Status; reason: string | null };

export default function AddPage() {
  // Scanned with the phone's own camera, the QR code opens this page with the voucher in the address.
  const [scanned] = useState(takeVoucher);
  const [how, setHow] = useState<"TRANSFER" | "VOUCHER">(scanned ? "VOUCHER" : "TRANSFER");
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Add money" />
      <div className="mb-4"><Choice label="How?" value={how} onChange={setHow} options={[{ value: "TRANSFER", label: "Mobile money or bank" }, { value: "VOUCHER", label: "Cash, from an agent" }]} /></div>
      <Card className="p-5 sm:p-6">{how === "TRANSFER" ? <Transfer /> : <Voucher scanned={scanned} />}</Card>
    </div>
  );
}

function Voucher({ scanned }: { scanned: string }) {
  const action = useAction();
  const [scanning, setScanning] = useState(false);
  const [code, setCode] = useState(scanned);
  const [done, setDone] = useState<{ currency: Currency; amount: string } | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => setDone(await api("/v1/vouchers/redeem", { body: { code } })));
  }
  const found = useCallback((text: string) => {
    setScanning(false);
    const digits = text.match(/(?:#voucher=|^)(\d{12})$/)?.[1];
    if (digits) setCode(digits);
    else action.run(async () => { throw new Error("That is not a Wiremit voucher."); });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- action changes on every render; only its setters are used
  }, []);

  if (done) {
    return (
      <div className="space-y-4">
        <Alert tone="success">{formatMoney(done.amount, done.currency)} is in your wallet.</Alert>
        <div className="flex gap-3"><Link href="/" className="btn-brand flex-1">Home</Link><button type="button" onClick={() => { setDone(null); setCode(""); }} className="btn-glass">Another voucher</button></div>
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-5">
      <p className="text-[14px] text-secondary">Give cash to a Wiremit agent. They give you a paper with a QR code.</p>
      <button type="button" onClick={() => setScanning(true)} className="btn-glass w-full !py-4"><ScanLine className="size-5" /> Scan the QR code</button>
      <Field label="Or type the code under it"><input className="glass-input text-center font-mono text-[20px] tracking-[0.08em]" required inputMode="numeric" autoComplete="off" placeholder="0000 0000 0000" value={inFours(code)} onChange={(e) => { setCode(e.target.value.replace(/\D/g, "").slice(0, 12)); action.clear(); }} /></Field>
      {action.error && <Alert tone="error">{action.error}</Alert>}
      <Submit busy={action.busy} disabled={code.length !== 12} className="w-full"><QrCode className="size-4" /> Add the money</Submit>
      {scanning && <QrScanner title="Scan the QR code" tip="Hold it inside the frame" onFound={found} onClose={() => setScanning(false)} />}
    </form>
  );
}

function Transfer() {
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
    <>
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
    </>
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
