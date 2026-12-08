"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Alert, Choice, Field, Submit } from "@/components/ui";
import { api, useAction, type Person } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function RegisterPage() {
  const { signedIn } = useSession();
  const router = useRouter();
  const action = useAction();
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [channel, setChannel] = useState<"SMS" | "WHATSAPP">("SMS");
  const [code, setCode] = useState<string | null>(null); // null until we have sent one

  function ask(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      await api("/v1/auth/register", { body: { fullName, phone, password, channel } });
      setCode("");
    });
  }

  function confirm(event: FormEvent) {
    event.preventDefault();
    action.run(async () => {
      signedIn(await api<Person>("/v1/auth/register/confirm", { body: { phone, code } }));
      router.push("/verify");
    });
  }

  if (code !== null) {
    return (
      <>
        <h1 className="text-[28px] font-bold tracking-[-0.03em]">Enter the code</h1>
        <p className="mt-2 text-[15px] text-secondary">We sent it by {channel === "SMS" ? "SMS" : "WhatsApp"} to {phone}.</p>
        <form onSubmit={confirm} className="mt-6 space-y-4">
          <Field label="6-digit code"><input className="glass-input text-center text-[24px] tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" maxLength={6} autoFocus required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          {action.error && <Alert tone="error">{action.error}</Alert>}
          <Submit busy={action.busy} className="w-full">Open my account</Submit>
          <button type="button" onClick={() => { setCode(null); action.clear(); }} className="btn-glass w-full">Go back</button>
        </form>
      </>
    );
  }
  return (
    <>
      <h1 className="text-[28px] font-bold tracking-[-0.03em]">Open an account</h1>
      <p className="mt-2 text-[15px] text-secondary">If somebody sent you money, use the phone number they sent it to.</p>
      <form onSubmit={ask} className="mt-6 space-y-4">
        <Field label="Full name" hint="As it is on your ID."><input className="glass-input" autoComplete="name" required minLength={3} value={fullName} onChange={(e) => setFullName(e.target.value)} /></Field>
        <Field label="Phone number"><input className="glass-input" type="tel" autoComplete="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="077 123 4567" /></Field>
        <Field label="Password" hint="At least 8 characters."><input className="glass-input" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <div><p className="mb-1.5 text-[14px] font-medium text-primary">Send my codes by</p><Choice label="Send my codes by" value={channel} onChange={setChannel} options={[{ value: "SMS", label: "SMS" }, { value: "WHATSAPP", label: "WhatsApp" }]} /></div>
        {action.error && <Alert tone="error">{action.error}</Alert>}
        <Submit busy={action.busy} className="w-full">Continue</Submit>
      </form>
      <p className="mt-5 text-[14px] text-secondary">Have an account? <Link href="/sign-in" className="font-semibold text-brand-700 hover:underline">Sign in</Link></p>
    </>
  );
}
