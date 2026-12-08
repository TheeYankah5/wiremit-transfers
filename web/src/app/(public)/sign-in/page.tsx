"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Alert, Field, Submit } from "@/components/ui";
import { api, useAction, type Person } from "@/lib/api";
import { homeOf, useSession } from "@/lib/session";

const DEMO = [
  { who: "Customer", phone: "0770000001" },
  { who: "New customer", phone: "0770000005" },
  { who: "Teller", phone: "0770000010" },
  { who: "Admin", phone: "0770000011" },
];

export default function SignInPage() {
  const { person, options, signedIn } = useSession();
  const router = useRouter();
  const action = useAction();
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    if (person) router.replace(homeOf(person));
  }, [person, router]);

  function submit(event: FormEvent) {
    event.preventDefault();
    signIn(phone, password);
  }

  function signIn(phone: string, password: string) {
    action.run(async () => signedIn(await api<Person>("/v1/auth/sign-in", { body: { phone, password } })));
  }

  return (
    <>
      <h1 className="text-[28px] font-bold tracking-[-0.03em]">Sign in</h1>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label="Phone number"><input className="glass-input" type="tel" autoComplete="username" required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="077 123 4567" /></Field>
        <Field label="Password"><input className="glass-input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Sign in</Submit>
      </form>
      <p className="mt-5 flex justify-between text-[14px]">
        <Link href="/register" className="font-semibold text-brand-700 hover:underline">Open an account</Link>
        <Link href="/forgot" className="text-secondary hover:underline">Forgot password</Link>
      </p>
      {options?.demoPassword && (
        <div className="mt-10 rounded-2xl border p-4">
          <p className="text-[13px] text-secondary">Try a demo account: click one to sign in.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {DEMO.map((d) => <button key={d.phone} type="button" disabled={action.busy} onClick={() => signIn(d.phone, options.demoPassword!)} className="btn-glass !px-3 !py-1.5 text-[13px]">{d.who}</button>)}
          </div>
          <p className="mt-3 text-[13px] text-secondary">To type it yourself, the password is <code className="select-all font-mono font-semibold text-primary">{options.demoPassword}</code></p>
        </div>
      )}
    </>
  );
}
