"use client";

import Link from "next/link";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import ProfileRows from "@/components/ProfileRows";
import { Alert, Card, Choice, Load, PageHeader } from "@/components/ui";
import { api, useAction, useApi, type Profile } from "@/lib/api";

export default function ProfilePage() {
  const profile = useApi<Profile>("/v1/profile");
  const action = useAction();
  const setChannel = (messageChannel: "SMS" | "WHATSAPP") => action.run(async () => {
    await api("/v1/profile", { method: "PATCH", body: { messageChannel } });
    profile.reload();
  });
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="My details" />
      <Load from={profile}>
        {(p) => (
          <div className="space-y-5">
            {p.verifiedAt
              ? <Alert tone="success">Your ID has been checked.</Alert>
              : <Link href="/verify" className="btn-brand w-full"><ShieldAlert className="size-4" /> Check my ID</Link>}
            <Card className="px-5 py-2 sm:px-6"><ProfileRows profile={p} /></Card>
            <p className="flex gap-2 text-[13px] text-secondary"><ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden /> What your ID says is encrypted, and each time our staff look at it is recorded. If something is wrong, bring your ID to an agent.</p>
            <Card className="p-5 sm:p-6">
              <p className="mb-2 text-[15px] font-semibold text-primary">Send my codes by</p>
              <Choice label="Send my codes by" value={p.messageChannel} onChange={setChannel} options={[{ value: "SMS", label: "SMS" }, { value: "WHATSAPP", label: "WhatsApp" }]} />
              {action.error && <Alert tone="error" className="mt-3">{action.error}</Alert>}
            </Card>
          </div>
        )}
      </Load>
    </div>
  );
}
