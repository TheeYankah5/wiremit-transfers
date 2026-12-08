"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, List, Menu, Moon, Send, ShieldCheck, Sun, X } from "lucide-react";
import { CustomerProvider, useCustomer } from "@/lib/customer";
import { cn } from "@/lib/utils";
import Logo from "./Logo";

const NAV = [
  { href: "/", label: "Transfers", icon: List },
  { href: "/send", label: "Send money", icon: Send },
];
const THEME_KEY = "wiremit.theme";

/** The frame around every page: sidebar, header, and the customer we are looking at. */
export default function AppShell({ children }: { children: ReactNode }) {
  useEffect(() => {
    try {
      document.documentElement.classList.toggle("dark", localStorage.getItem(THEME_KEY) === "dark");
    } catch {}
  }, []);
  return (
    <CustomerProvider>
      <Frame>{children}</Frame>
    </CustomerProvider>
  );
}

function Frame({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { customers, customer, choose } = useCustomer();
  const [open, setOpen] = useState(false); // the sidebar, on phones
  const active = (href: string) => (href === "/" ? pathname === "/" || pathname.startsWith("/t/") : pathname.startsWith(href));

  return (
    <div className="app-canvas flex">
      <aside className={cn("fixed inset-y-0 left-0 z-50 flex w-[264px] flex-col border-r bg-white px-4 pb-6 pt-5 transition-transform duration-300 dark:bg-slate-900 lg:visible lg:translate-x-0", open ? "translate-x-0" : "invisible -translate-x-full")}>
        <div className="flex items-center justify-between px-2">
          <Logo />
          <button type="button" onClick={() => setOpen(false)} className="grid size-9 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" aria-label="Close menu"><X className="size-5" /></button>
        </div>

        <label className="mt-6 block rounded-xl border bg-surface-alt p-3">
          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-secondary">Customer</span>
          <select className="mt-1 w-full cursor-pointer bg-transparent text-[14px] font-semibold text-primary" value={customer.id} onChange={(e) => choose(Number(e.target.value))}>
            {customers.map((c) => <option key={c.id} value={c.id} className="text-slate-900">{c.fullName}</option>)}
          </select>
        </label>

        <nav className="mt-6 space-y-1" aria-label="Main">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={active(href) ? "page" : undefined} className={cn("menu-item", active(href) ? "menu-item-active" : "menu-item-inactive")}>
              <Icon className={cn("size-5", active(href) ? "text-brand-600 dark:text-brand-300" : "text-slate-400")} />
              {label}
            </Link>
          ))}
        </nav>

        {/* Plain links: other services answer these, not this app. */}
        <div className="mt-auto space-y-1 border-t pt-4">
          <a href="/backoffice/" className="menu-item menu-item-inactive"><ShieldCheck className="size-5 text-slate-400" />Back office</a>
          <a href="/docs" className="menu-item menu-item-inactive"><BookOpen className="size-5 text-slate-400" />API docs</a>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col lg:ml-[264px]">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b bg-white/85 px-4 backdrop-blur-xl dark:bg-slate-900/85 md:px-6">
          <button type="button" onClick={() => setOpen(true)} className="grid size-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" aria-label="Open menu"><Menu className="size-5" /></button>
          <p className="flex-1 truncate text-[14px] font-medium text-secondary">{customer.fullName}</p>
          <ThemeButton />
        </header>
        <main className="flex-1 px-4 pb-12 pt-5 md:px-6 md:pt-7">
          <div className="mx-auto max-w-4xl">{children}</div>
        </main>
      </div>
    </div>
  );
}

function ThemeButton() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  function toggle() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem(THEME_KEY, next ? "dark" : "light");
    } catch {}
  }
  return (
    <button type="button" onClick={toggle} className="grid size-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label={dark ? "Light mode" : "Dark mode"}>
      {dark ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
    </button>
  );
}
