"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Printer } from "lucide-react";
import QRCode from "qrcode";
import { api, useAction, useApi, type Currency } from "@/lib/api";
import { formatDate, formatMoney, inFours } from "@/lib/utils";
import { Alert, Card, Choice, Dialog, Field, Submit } from "./ui";

type Sold = { id: number; code: string; currency: Currency; amount: string; expiresAt: string };
type Voucher = { id: number; currency: Currency; amount: string; status: "UNUSED" | "USED" | "VOID"; soldBy: string; createdAt: string };
const BADGES = { UNUSED: "badge-warning", USED: "badge-success", VOID: "badge-neutral" };

/** Cash in: take cash, hand over a QR code. */
export default function Vouchers() {
  const action = useAction();
  const list = useApi<Voucher[]>("/v1/staff/vouchers", 10000);
  const [currency, setCurrency] = useState<"USD" | "ZWG" | "ZAR">("USD");
  const [amount, setAmount] = useState("");
  const [sold, setSold] = useState<Sold | null>(null);
  const [note, setNote] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    setNote(null);
    action.run(async () => {
      setSold(await api<Sold>("/v1/staff/vouchers", { body: { currency, amount: amount.trim() } }));
      setAmount("");
    });
  }
  const takeBack = (v: Voucher) => action.run(async () => {
    setNote((await api<{ message: string }>(`/v1/staff/vouchers/${v.id}/void`, { method: "POST" })).message);
    list.reload();
  });

  return (
    <Card className="p-5 sm:p-6">
      <h2 className="text-[17px] font-semibold">Cash in: sell a voucher</h2>
      <p className="mt-1 text-[14px] text-secondary">Take the cash and give them a QR code. They scan it in the app.</p>
      <form onSubmit={submit} className="mt-5 space-y-4">
        <Choice label="Currency" value={currency} onChange={setCurrency} options={[{ value: "USD", label: "USD" }, { value: "ZWG", label: "ZiG" }, { value: "ZAR", label: "ZAR" }]} />
        <Field label="Cash received"><input className="glass-input text-[20px] font-semibold tabular-nums" required inputMode="decimal" autoComplete="off" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        {note && <Alert tone="success">{note}</Alert>}
        <Submit busy={action.busy} className="w-full">Make the voucher</Submit>
      </form>
      {list.data && list.data.length > 0 && (
        <ul className="mt-5 divide-y border-t">
          {list.data.slice(0, 5).map((v) => (
            <li key={v.id} className="flex items-center gap-3 py-2.5 text-[14px]">
              <span className="min-w-0 flex-1"><span className="block font-medium tabular-nums text-primary">{formatMoney(v.amount, v.currency)}</span><span className="text-[12.5px] text-secondary">#{v.id}, {v.soldBy}, {formatDate(v.createdAt)}</span></span>
              {v.status === "UNUSED" && <button type="button" disabled={action.busy} onClick={() => takeBack(v)} className="btn-danger !px-3 !py-1.5 text-[13px]">Take back</button>}
              <span className={`badge ${BADGES[v.status]}`}>{v.status}</span>
            </li>
          ))}
        </ul>
      )}
      {sold && <Paper voucher={sold} onClose={() => { setSold(null); list.reload(); }} />}
    </Card>
  );
}

function Paper({ voucher, onClose }: { voucher: Sold; onClose: () => void }) {
  const [image, setImage] = useState<string | null>(null);
  useEffect(() => {
    // After the # so that the code never reaches a server's log: browsers keep that part to themselves.
    QRCode.toDataURL(`${window.location.origin}/add#voucher=${voucher.code}`, { width: 440, margin: 2 }).then(setImage);
  }, [voucher.code]);
  return (
    <Dialog title={`Voucher for ${formatMoney(voucher.amount, voucher.currency)}`} onClose={onClose}>
      <div className="print-me rounded-2xl border bg-white p-5 text-center text-slate-900">
        <p className="text-[15px] font-semibold">wiremit cash voucher</p>
        <p className="mt-1 text-[30px] font-bold tabular-nums">{formatMoney(voucher.amount, voucher.currency)}</p>
        {/* eslint-disable-next-line @next/next/no-img-element -- made on the spot: there is nothing to optimise */}
        {image && <img src={image} alt="QR code of the voucher" className="mx-auto size-52" />}
        <p className="font-mono text-[20px] font-semibold tracking-[0.06em]" data-testid="voucher-code">{inFours(voucher.code)}</p>
        <p className="mt-2 text-[13px] text-slate-600">In the app: Add money, Cash from an agent. Whoever uses it first has the money. Valid until {formatDate(voucher.expiresAt)}.</p>
      </div>
      <p className="mt-3 text-[13px] text-secondary">Print it now: it cannot be shown again.</p>
      <div className="mt-4 flex gap-3"><button type="button" onClick={() => window.print()} className="btn-brand flex-1"><Printer className="size-4" /> Print</button><button type="button" onClick={onClose} className="btn-glass">Done</button></div>
    </Dialog>
  );
}
