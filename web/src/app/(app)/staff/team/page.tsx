"use client";

import { useState, type FormEvent } from "react";
import { UserPlus } from "lucide-react";
import { Alert, Card, Choice, Dialog, Field, Load, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi } from "@/lib/api";
import { usePerson } from "@/lib/session";
import { formatDate } from "@/lib/utils";

type Colleague = { id: number; role: "TELLER" | "ADMIN"; fullName: string; phone: string; frozen: boolean };
type Entry = { id: number; who: string; action: string; detail: string; createdAt: string };

export default function TeamPage() {
  const me = usePerson();
  const team = useApi<Colleague[]>("/v1/staff/team");
  const audit = useApi<Entry[]>("/v1/staff/audit");
  const action = useAction();
  const [adding, setAdding] = useState(false);
  const reload = () => { team.reload(); audit.reload(); };

  return (
    <div className="space-y-6">
      <PageHeader title="Team and log" action={<button type="button" onClick={() => setAdding(true)} className="btn-brand"><UserPlus className="size-4" /> Add a colleague</button>} />
      {action.error && <Alert tone="error">{action.error}</Alert>}
      <Load from={team}>
        {(list) => (
          <Card className="overflow-hidden">
            <ul className="divide-y">
              {list.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                  <span className="min-w-0 flex-1"><span className="block text-[14.5px] font-semibold text-primary">{c.fullName}</span><span className="font-mono text-[12.5px] text-secondary">{c.phone}</span></span>
                  {c.frozen && <span className="badge badge-error">Frozen</span>}
                  <span className="badge badge-neutral">{c.role}</span>
                  {c.id !== me.id && <button type="button" disabled={action.busy} onClick={() => action.run(async () => { await api(`/v1/staff/team/${c.id}/freeze`, { body: { frozen: !c.frozen } }); reload(); })} className="btn-danger !px-3 !py-1.5 text-[13px]">{c.frozen ? "Unfreeze" : "Freeze"}</button>}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </Load>
      <Card className="overflow-hidden">
        <h2 className="border-b px-5 py-4 text-[16px] font-semibold">What staff did</h2>
        <Load from={audit}>
          {(list) => list.length === 0 ? <p className="px-5 py-8 text-center text-[14px] text-secondary">Nothing yet</p> : (
            <ul className="divide-y">
              {list.map((e) => <li key={e.id} className="px-5 py-3 text-[14px]"><span className="text-primary">{e.detail}</span><span className="block text-[12.5px] text-secondary">{e.who}, {formatDate(e.createdAt)}</span></li>)}
            </ul>
          )}
        </Load>
      </Card>
      {adding && <Add onClose={() => setAdding(false)} onDone={() => { setAdding(false); reload(); }} />}
    </div>
  );
}

function Add({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const action = useAction();
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"TELLER" | "ADMIN">("TELLER");
  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      await api("/v1/staff/team", { body: { fullName, phone, password, role } });
      onDone();
    });
  }
  return (
    <Dialog title="Add a colleague" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Choice label="Role" value={role} onChange={setRole} options={[{ value: "TELLER", label: "Teller" }, { value: "ADMIN", label: "Admin" }]} />
        <Field label="Full name"><input className="glass-input" required minLength={3} value={fullName} onChange={(e) => setFullName(e.target.value)} /></Field>
        <Field label="Phone number"><input className="glass-input" type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
        <Field label="First password" hint="At least 12 characters."><input className="glass-input" type="password" autoComplete="new-password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Add</Submit>
      </form>
    </Dialog>
  );
}
