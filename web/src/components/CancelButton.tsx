"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { api, type Transfer } from "@/lib/api";
import { formatMoney } from "@/lib/utils";
import { Alert } from "./ui";

/** Cancel a pending transfer, after asking. */
export default function CancelButton({ transfer, recipient, onDone }: { transfer: Transfer; recipient: string; onDone: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // <dialog> keeps the keyboard inside it and closes on Escape by itself.
  useEffect(() => {
    if (open) dialog.current?.showModal();
  }, [open]);

  async function cancel() {
    setBusy(true);
    setError(null);
    try {
      await api(`/transfers/${transfer.id}/cancel`, { method: "PATCH" });
      setOpen(false);
      onDone();
    } catch (e) {
      setError((e as Error).message); // e.g. it was paid a moment ago
    } finally {
      setBusy(false);
    }
  }

  function close() {
    setOpen(false);
    if (error) onDone(); // the list on screen is out of date
    setError(null);
  }

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="btn-danger h-9 text-[13px]">Cancel</button>
      {open && (
        <dialog ref={dialog} onClose={close} aria-labelledby="cancel-title" className="glass-card animate-arrive m-auto w-[calc(100%-2rem)] max-w-md p-6 backdrop:bg-black/50">
          <h2 id="cancel-title" className="text-[18px] font-semibold text-primary">Cancel this transfer?</h2>
          <p className="mt-2 text-[14px] text-secondary">{formatMoney(transfer.amount)} to {recipient}. This can&apos;t be undone.</p>
          {error && <Alert tone="error" className="mt-4">{error}</Alert>}
          <div className="mt-6 flex justify-end gap-3">
            <button type="button" onClick={() => dialog.current?.close()} className="btn-glass">{error ? "Close" : "Keep it"}</button>
            {!error && <button type="button" onClick={cancel} disabled={busy} className="btn-danger">{busy && <Loader2 className="size-4 animate-spin" />}Cancel transfer</button>}
          </div>
        </dialog>
      )}
    </>
  );
}
