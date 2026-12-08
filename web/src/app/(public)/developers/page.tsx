import type { Metadata } from "next";
import Link from "next/link";
import { Download, ExternalLink } from "lucide-react";

export const metadata: Metadata = { title: "API docs" };

const DOCS = [
  { href: "/docs", name: "Transfers API", what: "Create, see, list and cancel transfers. No sign-in needed." },
  { href: "/v1/docs", name: "Wallet API", what: "Accounts, identity checks, sending, currencies, cards, tellers and admins." },
  { href: "/sandbox/docs", name: "Sandbox", what: "Pretend EcoCash, OneMoney, InnBucks, O'mari, banks, SMS, cards and Idswyft." },
];

export default function DevelopersPage() {
  return (
    <>
      <h1 className="text-[28px] font-bold tracking-[-0.03em]">API docs</h1>
      <p className="mt-2 text-[15px] text-secondary">Open one in Swagger and try it in the browser.</p>
      <ul className="mt-6 space-y-3">
        {DOCS.map((d) => (
          <li key={d.href}>
            <a href={d.href} className="glass-card glass-card-hover flex items-start justify-between gap-4 p-4">
              <span><span className="block font-semibold text-primary">{d.name}</span><span className="text-[14px] text-secondary">{d.what}</span></span>
              <ExternalLink className="mt-1 size-4 shrink-0 text-slate-400" aria-hidden />
            </a>
          </li>
        ))}
      </ul>
      <h2 className="mt-8 text-[18px] font-semibold">Postman</h2>
      <p className="mt-1 text-[14px] text-secondary">Import this file into Postman, set <code className="font-mono">password</code> to your <code className="font-mono">DEMO_PASSWORD</code>, and run the folders from top to bottom.</p>
      <a href="/wiremit.postman_collection.json" download className="btn-brand mt-4"><Download className="size-4" /> Postman collection</a>
      <p className="mt-8 text-[14px]"><Link href="/" className="text-secondary hover:underline">Back to the app</Link></p>
    </>
  );
}
