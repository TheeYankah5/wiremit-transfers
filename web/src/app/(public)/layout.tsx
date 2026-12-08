import type { ReactNode } from "react";
import { Banknote, CreditCard, Smartphone } from "lucide-react";
import Logo from "@/components/Logo";
import Ready from "@/components/Ready";

const POINTS = [
  { icon: Smartphone, text: "Send to any phone number, whether or not they have Wiremit" },
  { icon: Banknote, text: "They get it in their wallet, on EcoCash, at a bank, or in cash" },
  { icon: CreditCard, text: "Keep dollars, rand, pounds and ZiG, and spend with a virtual card" },
];

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="app-canvas grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-brand-800 via-brand-900 to-brand-950 p-12 lg:flex">
        <Logo light />
        <div>
          <p className="max-w-md text-[40px] font-semibold leading-[1.1] tracking-[-0.03em] text-white">Money home, in minutes.</p>
          <ul className="mt-8 space-y-4">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-[15px] text-white/85">
                <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white/10"><Icon className="size-[18px] text-brand-200" aria-hidden /></span>
                {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-[13px] text-white/60">A demonstration. No real money moves.</p>
      </aside>
      <main className="flex flex-col justify-center px-5 py-10 sm:px-10">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 lg:hidden"><Logo /></div>
          <Ready>{children}</Ready>
        </div>
      </main>
    </div>
  );
}
