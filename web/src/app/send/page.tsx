"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Send, UserPlus } from "lucide-react";
import { Alert, Card, EmptyState, Field, LoadingBlock, PageHeader } from "@/components/ui";
import { api, ApiError, useApi, type Person, type Quote, type Transfer } from "@/lib/api";
import { useCustomer } from "@/lib/customer";
import { formatMoney } from "@/lib/utils";

export default function SendPage() {
  const { customer } = useCustomer();
  return <SendForm key={customer.id} customer={customer} />;
}

function SendForm({ customer }: { customer: Person }) {
  const router = useRouter();
  const recipients = useApi<Person[]>(`/customers/${customer.id}/recipients`);
  const [recipientId, setRecipientId] = useState("");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  // One key per transfer the person means to make. Pressing Send again after a lost connection reuses it, so they pay
  // once; changing the form makes it a different transfer, with a new key.
  const key = useRef<string | null>(null);

  // Ask for the price once the person has stopped typing. The API works it out, so the fee rule lives in one place.
  const settled = useDebounced(amount.trim(), 300);
  const quote = useApi<Quote>(settled ? `/quotes?amount=${encodeURIComponent(settled)}` : null);
  const upToDate = settled === amount.trim();

  function edit(change: () => void) {
    change();
    setError(null);
    key.current = null;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    key.current ??= crypto.randomUUID();
    try {
      const transfer = await api<Transfer>("/transfers", {
        method: "POST",
        body: { customerId: customer.id, recipientId: Number(recipientId), amount: amount.trim() },
        idempotencyKey: key.current,
      });
      router.push(`/t/${transfer.id}`);
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  if (recipients.error) return <Alert tone="error">{recipients.error.message}</Alert>;
  if (!recipients.data) return <LoadingBlock />;

  const amountError = error?.errors.amount ?? (upToDate ? quote.error?.errors.amount ?? quote.error?.message : undefined);
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Send money" subtitle="Between $10 and $1,000. The fee is 3%, and at least $2." />
      <Card className="p-5 sm:p-6">
        {recipients.data.length === 0 ? (
          <EmptyState icon={<UserPlus className="size-6" />} title="No saved recipients">{customer.fullName} needs to save a recipient before sending money.</EmptyState>
        ) : (
          <form onSubmit={submit} className="space-y-5">
            <Field label="Who to">
              <select className="glass-input" required value={recipientId} onChange={(e) => edit(() => setRecipientId(e.target.value))}>
                <option value="" disabled>Choose a recipient</option>
                {recipients.data.map((r) => <option key={r.id} value={r.id}>{r.fullName}</option>)}
              </select>
            </Field>
            <Field label="Amount (USD)" error={amountError && `The amount ${amountError}.`}>
              <input className="glass-input text-[17px] tabular-nums" required inputMode="decimal" autoComplete="off" placeholder="100.00" value={amount} onChange={(e) => edit(() => setAmount(e.target.value))} aria-invalid={Boolean(amountError)} />
            </Field>

            <dl className="rounded-xl bg-surface-alt p-4 text-[14px]" aria-live="polite">
              <Line label="They get" value={quote.data?.amount} />
              <Line label="Fee" value={quote.data?.fee} />
              <div className="mt-2 border-t pt-2"><Line label="You pay" value={quote.data?.total} strong /></div>
            </dl>

            {error && !error.errors.amount && <Alert tone="error">{error.message}</Alert>}
            <button type="submit" disabled={busy || !upToDate || !quote.data} className="btn-brand w-full">
              {busy ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />} {quote.data ? `Send ${formatMoney(quote.data.amount)}` : "Send"}
            </button>
          </form>
        )}
      </Card>
    </div>
  );
}

function Line({ label, value, strong }: { label: string; value?: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between py-0.5 ${strong ? "text-[16px] font-semibold text-primary" : "text-secondary"}`}>
      <dt>{label}</dt>
      <dd className="tabular-nums">{value ? formatMoney(value) : "–"}</dd>
    </div>
  );
}

function useDebounced(value: string, ms: number) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
