"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { BadgeCheck, Camera, Check, IdCard, ScanFace, ShieldCheck, Store } from "lucide-react";
import DocumentShot, { type Shot } from "@/components/camera/DocumentShot";
import LivenessShot, { type LiveSelfie } from "@/components/camera/LivenessShot";
import { Alert, Card, EmptyState, Load, LoadingBlock, PageHeader } from "@/components/ui";
import { api, useAction, useApi } from "@/lib/api";
import { usePerson, useSession } from "@/lib/session";

type Check_ = { status: "NONE" | "CHECKING" | "VERIFIED" | "REVIEW" | "FAILED"; reason: string | null };

export default function VerifyPage() {
  const person = usePerson();
  const { refresh } = useSession();
  const check = useApi<Check_>("/v1/identity", 3000);
  const status = check.data?.status;

  // The rest of the app should know at once.
  useEffect(() => {
    if (status === "VERIFIED" && !person.verified) void refresh();
  }, [status, person.verified, refresh]);

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="My ID" subtitle="It keeps your money yours, and the law asks for it." />
      <Load from={check}>
        {(c) => {
          if (c.status === "VERIFIED") return <Card><EmptyState icon={<BadgeCheck className="size-7" />} title="Your ID has been checked" action={<Link href="/profile" className="btn-brand">See my details</Link>}>You can receive money, send up to your full limit, and have virtual cards.</EmptyState></Card>;
          if (c.status === "CHECKING") return <Card><LoadingBlock label="Checking your photos. This can take a minute." /></Card>;
          if (c.status === "REVIEW") return (
            <div className="space-y-4">
              <Alert tone="warning">We need a person to look at this: {c.reason}. We will text you. If you can&apos;t wait, bring your ID to a Wiremit agent.</Alert>
              <Photos onSent={check.reload} again />
            </div>
          );
          return (
            <div className="space-y-4">
              {c.status === "FAILED" && <Alert tone="error">That did not work: {c.reason ?? "please try again"}.</Alert>}
              <Photos onSent={check.reload} />
            </div>
          );
        }}
      </Load>
    </div>
  );
}

function Photos({ onSent, again = false }: { onSent: () => void; again?: boolean }) {
  const { options } = useSession();
  const action = useAction();
  const [open, setOpen] = useState<"id" | "selfie" | null>(null);
  const [front, setFront] = useState<Shot | null>(null);
  const [selfie, setSelfie] = useState<LiveSelfie | null>(null);

  function send(frontPhoto: Blob, selfiePhoto: Blob, liveness: unknown) {
    action.run(async () => {
      const form = new FormData();
      form.append("front", frontPhoto, "front.jpg");
      form.append("selfie", selfiePhoto, "selfie.jpg");
      if (liveness) form.append("liveness", JSON.stringify(liveness));
      await api("/v1/identity", { body: form });
      onSent();
    });
  }

  return (
    <>
      <Card className="p-5 sm:p-6">
        <h2 className="text-[16px] font-semibold">{again ? "Or try again" : "Do it here, with your camera"}</h2>
        <div className="mt-4 space-y-3">
          <StepButton icon={IdCard} title="Photo of your ID" text="The front, flat and in good light" done={Boolean(front)} onClick={() => setOpen("id")} />
          <StepButton icon={ScanFace} title="Selfie" text="You will be asked to turn your head" done={Boolean(selfie)} onClick={() => setOpen("selfie")} />
        </div>
        {action.error && <Alert tone="error" className="mt-4">{action.error}</Alert>}
        <button type="button" disabled={!front || !selfie || action.busy} onClick={() => front && selfie && send(front.blob, selfie.blob, selfie.liveness)} className="btn-brand mt-5 w-full"><ShieldCheck className="size-4" /> Check my ID</button>
        <p className="mt-3 text-[13px] text-secondary">Your photos go to Idswyft, our identity checker. Wiremit does not keep them.</p>
        {options?.sandbox && (
          <button type="button" disabled={action.busy} onClick={async () => send(await samplePhoto("SAMPLE ID"), await samplePhoto("SAMPLE FACE"), null)} className="btn-glass mt-4 w-full"><Camera className="size-4" /> No camera? Use sample photos</button>
        )}
      </Card>
      <Card className="flex gap-4 p-5">
        <Store className="mt-0.5 size-5 shrink-0 text-brand-600" aria-hidden />
        <p className="text-[14px] text-secondary"><b className="text-primary">Or bring your ID to a Wiremit agent.</b> They check it in a minute, and can also give you cash that is waiting for you.</p>
      </Card>
      {open === "id" && <DocumentShot shape="card" title="The front of your ID" tip="Fill the frame. Avoid glare." stepLabel="1 of 2" onClose={() => setOpen(null)} onDone={(s) => { setFront(s); setOpen(null); }} />}
      {open === "selfie" && <LivenessShot stepLabel="2 of 2" onClose={() => setOpen(null)} onDone={(s) => { setSelfie(s); setOpen(null); }} />}
    </>
  );
}

function StepButton({ icon: Icon, title, text, done, onClick }: { icon: typeof IdCard; title: string; text: string; done: boolean; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="flex w-full cursor-pointer items-center gap-4 rounded-2xl border p-4 text-left hover:bg-surface-alt">
      <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300" aria-hidden><Icon className="size-5" /></span>
      <span className="flex-1"><span className="block text-[15px] font-semibold text-primary">{title}</span><span className="text-[13px] text-secondary">{done ? "Done. Tap to take it again." : text}</span></span>
      {done && <Check className="size-5 text-brand-600" aria-hidden />}
    </button>
  );
}

function samplePhoto(text: string): Promise<Blob> {
  const canvas = Object.assign(document.createElement("canvas"), { width: 640, height: 400 });
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#dcfce7";
  ctx.fillRect(0, 0, 640, 400);
  ctx.fillStyle = "#14532d";
  ctx.font = "bold 48px sans-serif";
  ctx.fillText(text, 60, 215);
  return new Promise((resolve) => canvas.toBlob((blob) => resolve(blob!), "image/jpeg"));
}
