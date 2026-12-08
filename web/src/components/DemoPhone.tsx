"use client";

import { useState } from "react";
import { MessageSquareText, X } from "lucide-react";
import { useApi } from "@/lib/api";
import { useSession } from "@/lib/session";

type Sms = { to: string; text: string; channel: "SMS" | "WHATSAPP"; at: number };

/** Sandbox only: the text messages that people would have received on their phones. */
export default function DemoPhone() {
  const { options } = useSession();
  const [open, setOpen] = useState(false);
  if (!options?.sandbox) return null;
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex flex-col items-end gap-3 print:hidden">
      {open && <Messages />}
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex items-center gap-2 rounded-full bg-slate-900 px-4 py-3 text-[14px] font-semibold text-white shadow-lg hover:bg-slate-700 dark:bg-slate-700 dark:hover:bg-slate-600">
        {open ? <X className="size-4" /> : <MessageSquareText className="size-4" />} Demo messages
      </button>
    </div>
  );
}

function Messages() {
  const { data } = useApi<Sms[]>("/sandbox/sms", 2000);
  return (
    <section aria-label="Demo messages" className="animate-arrive max-h-[60vh] w-[min(340px,calc(100vw-2rem))] overflow-y-auto rounded-[24px] border-[6px] border-slate-900 bg-slate-100 p-3 text-slate-900 shadow-2xl">
      <p className="px-1 pb-2 text-[12px] text-slate-600">Nothing is really sent. This shows what would be.</p>
      {data?.length === 0 && <p className="px-1 py-6 text-center text-[13px] text-slate-600">No messages yet</p>}
      <ul className="space-y-2">
        {data?.slice(0, 30).map((sms, i) => (
          <li key={`${sms.at}-${i}`} className="rounded-2xl rounded-tl-sm bg-white p-3 text-[13.5px] leading-snug shadow-sm">
            <span className="mb-1 block font-mono text-[11px] text-slate-500">{sms.channel === "WHATSAPP" ? <b className="text-[#128c7e]">WhatsApp</b> : "SMS"} to {sms.to}</span>
            {sms.text}
          </li>
        ))}
      </ul>
    </section>
  );
}
