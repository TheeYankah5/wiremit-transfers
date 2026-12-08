"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Check, Clock, Loader2, X } from "lucide-react";
import { Alert, Card, Dialog, Load, Rows, StatusBadge } from "@/components/ui";
import { api, useAction, useApi, type Send } from "@/lib/api";
import { useSession } from "@/lib/session";
import { cn, formatDate, formatMoney } from "@/lib/utils";

/** What is happening now, in words the sender can pass on. */
function explain(s: Send): string {
  const first = s.recipientName.split(" ")[0];
  switch (s.stage) {
    case "AWAITING_PAYMENT": return "Approve the payment on your phone.";
    case "IN_REVIEW": return "We are checking this transfer. It usually takes a few minutes.";
    case "WAITING_FOR_ACCOUNT": return `We texted ${first} at ${s.recipientPhone}. They can open a Wiremit account with that number, or take their ID and the code in the SMS to a Wiremit agent and collect cash.`;
    case "WAITING_FOR_ID": return `${first} has Wiremit, but has not checked their ID yet. They can do it in the app, or bring their ID to a Wiremit agent. The money arrives as soon as they have.`;
    case "READY_TO_COLLECT": return `${first} can collect the cash. They need their ID and the code we texted to ${s.recipientPhone}.`;
    case "SENDING": return "It is on its way. We are waiting for an answer.";
  }
  switch (s.status) {
    case "PAID": return `${first} has ${formatMoney(s.receiveAmount, s.receiveCurrency)}.`;
    case "FAILED": return `${s.note ?? "It did not work"}. You have not been charged; anything you paid is in your wallet.`;
    case "CANCELLED": return "You cancelled this transfer. Anything you paid is back in your wallet.";
    default: return "It is waiting to be paid out.";
  }
}

export default function TransferPage() {
  const { id } = useParams<{ id: string }>();
  const { options } = useSession();
  const send = useApi<Send>(`/v1/sends/${id}`, 3000);
  const [asking, setAsking] = useState(false);

  return (
    <div className="mx-auto max-w-xl">
      <Link href="/" className="mb-4 inline-flex items-center gap-1.5 text-[14px] font-medium text-secondary hover:text-primary"><ArrowLeft className="size-4" /> Home</Link>
      <Load from={send}>
        {(s) => (
          <Card className="p-5 sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <p className="text-[13px] text-secondary">To {s.recipientName}</p>
                <h1 className="mt-1 text-[32px] font-bold leading-tight tabular-nums">{formatMoney(s.receiveAmount, s.receiveCurrency)}</h1>
              </div>
              <StatusBadge status={s.status} stage={s.stage} />
            </div>

            <Steps send={s} />
            <Alert className="mt-5" tone={s.status === "PAID" ? "success" : s.status === "FAILED" ? "error" : "info"}>{explain(s)}</Alert>

            <div className="mt-5">
              <Rows
                rows={[
                  ["You sent", formatMoney(s.amount)], ["Fee", formatMoney(s.fee)], ["Total", formatMoney(s.total)],
                  ...(s.receiveCurrency !== "USD" ? ([["Rate", `$1 = ${formatMoney(s.rate, s.receiveCurrency)}`]] as [string, string][]) : []),
                  ...(s.method ? ([["They get it", `${options?.methods.find((m) => m.code === s.method)?.label ?? s.method}${s.account ? ` ${s.account}` : ""}`]] as [string, string][]) : []),
                  ["Their phone", s.recipientPhone], ["Sent", formatDate(s.createdAt)], ["Transfer number", `#${s.id}`],
                ]}
              />
            </div>
            {s.canCancel && <button type="button" onClick={() => setAsking(true)} className="btn-danger mt-5 w-full">Cancel transfer</button>}
            {asking && <Cancel send={s} onClose={() => setAsking(false)} onDone={send.reload} />}
          </Card>
        )}
      </Load>
    </div>
  );
}

function Steps({ send: s }: { send: Send }) {
  const waitingForPayment = s.stage === "AWAITING_PAYMENT";
  const over = s.status === "FAILED" || s.status === "CANCELLED";
  const steps = [
    { label: waitingForPayment ? "Payment" : "Paid for", state: waitingForPayment ? "now" : "done" },
    { label: "On its way", state: s.status === "PAID" ? "done" : over ? "stop" : waitingForPayment ? "later" : "now" },
    { label: over ? (s.status === "FAILED" ? "Failed" : "Cancelled") : "Received", state: s.status === "PAID" ? "done" : over ? "stop" : "later" },
  ];
  return (
    <ol className="mt-6 grid grid-cols-3 gap-2">
      {steps.map(({ label, state }) => (
        <li key={label} className="text-center">
          <span className={cn("mx-auto grid size-9 place-items-center rounded-full", state === "done" ? "bg-brand-600 text-white" : state === "now" ? "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300" : state === "stop" ? "bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300" : "bg-slate-100 text-slate-400 dark:bg-slate-700")} aria-hidden>
            {state === "done" ? <Check className="size-4" /> : state === "now" ? <Loader2 className="size-4 animate-spin" /> : state === "stop" ? <X className="size-4" /> : <Clock className="size-4" />}
          </span>
          <span className="mt-1.5 block text-[12.5px] font-medium text-secondary">{label}</span>
        </li>
      ))}
    </ol>
  );
}

function Cancel({ send, onClose, onDone }: { send: Send; onClose: () => void; onDone: () => void }) {
  const action = useAction();
  const close = () => {
    onClose();
    onDone();
  };
  return (
    <Dialog title="Cancel this transfer?" onClose={close}>
      <p className="text-[14px] text-secondary">{send.recipientName} will not get the money. Anything you paid, fee included, goes to your wallet.</p>
      {action.error && <Alert tone="error" className="mt-4">{action.error}</Alert>}
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" onClick={close} className="btn-glass">Keep it</button>
        <button type="button" disabled={action.busy} onClick={() => action.run(async () => { await api(`/v1/sends/${send.id}/cancel`, { method: "POST" }); close(); })} className="btn-danger">Cancel transfer</button>
      </div>
    </Dialog>
  );
}
