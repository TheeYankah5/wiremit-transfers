"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Alert, Field, Submit } from "@/components/ui";
import { api, useAction, type Person } from "@/lib/api";
import { homeOf, useSession } from "@/lib/session";

export default function ForgotPage() {
  const { signedIn } = useSession();
  const router = useRouter();
  const action = useAction();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [sent, setSent] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      if (!sent) {
        await api("/v1/auth/reset", { body: { phone } });
        setSent(true);
        return;
      }
      const person = await api<Person>("/v1/auth/reset/confirm", { body: { phone, code, password } });
      signedIn(person);
      router.push(homeOf(person));
    });
  }

  return (
    <>
      <h1 className="text-[28px] font-bold tracking-[-0.03em]">Choose a new password</h1>
      <p className="mt-2 text-[15px] text-secondary">{sent ? "If this number has an account, we sent it a code by SMS." : "Also for you if an agent opened your account."}</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label="Phone number"><input className="glass-input" type="tel" autoComplete="username" required readOnly={sent} value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
        {sent && (
          <>
            <Field label="6-digit code"><input className="glass-input" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
            <Field label="New password" hint="At least 8 characters."><input className="glass-input" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          </>
        )}
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">{sent ? "Save and sign in" : "Send me a code"}</Submit>
      </form>
      <p className="mt-5 text-[14px]"><Link href="/sign-in" className="text-secondary hover:underline">Back to sign in</Link></p>
    </>
  );
}
