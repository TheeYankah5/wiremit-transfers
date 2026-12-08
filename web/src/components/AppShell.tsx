"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowLeftRight, Banknote, BookOpen, CreditCard, Gauge, HandCoins, House, IdCard, LogOut, Menu, Moon, Plus, Send, ShieldCheck, SlidersHorizontal, Sun, Users, UsersRound, X } from "lucide-react";
import { homeOf, rememberVoucher, usePerson, useSession } from "@/lib/session";
import { cn } from "@/lib/utils";
import Logo from "./Logo";
import { LoadingBlock } from "./ui";

const CUSTOMER = [
  { href: "/", label: "Home", icon: House },
  { href: "/send", label: "Send money", icon: Send },
  { href: "/add", label: "Add money", icon: Plus },
  { href: "/withdraw", label: "Withdraw", icon: Banknote },
  { href: "/change", label: "Change money", icon: ArrowLeftRight },
  { href: "/cards", label: "Cards", icon: CreditCard },
  { href: "/profile", label: "My details", icon: IdCard },
];
const TELLER = [
  { href: "/staff", label: "Counter", icon: HandCoins },
  { href: "/staff/customers", label: "Customers", icon: Users },
];
const ADMIN = [
  { href: "/staff/overview", label: "Overview", icon: Gauge },
  ...TELLER,
  { href: "/staff/rules", label: "Limits and rates", icon: SlidersHorizontal },
  { href: "/staff/team", label: "Team and log", icon: UsersRound },
];
const NAV = { CUSTOMER, TELLER, ADMIN };
const THEME_KEY = "wiremit.theme";

/** The frame around every page for people who are signed in. */
export default function AppShell({ children }: { children: ReactNode }) {
  const { person } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  // Staff have no wallet and customers have no staff pages. (The API refuses too; this only saves them a dead end.)
  const wrongPlace = person && (person.role === "CUSTOMER") === pathname.startsWith("/staff");

  useEffect(() => {
    if (person === null) {
      rememberVoucher();
      router.replace("/sign-in");
    }
    else if (person && wrongPlace) router.replace(homeOf(person));
  }, [person, wrongPlace, router]);

  useEffect(() => {
    try {
      document.documentElement.classList.toggle("dark", localStorage.getItem(THEME_KEY) === "dark");
    } catch {}
  }, []);

  if (!person || wrongPlace) return <div className="app-canvas grid place-items-center"><LoadingBlock /></div>;
  return <Frame>{children}</Frame>;
}

function Frame({ children }: { children: ReactNode }) {
  const person = usePerson();
  const { signOut } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false); // the sidebar, on phones
  const nav = NAV[person.role];
  // The most exact match: on /staff/customers that is Customers, not Counter.
  const active = nav.filter((n) => pathname === n.href || (n.href !== "/" && pathname.startsWith(n.href + "/"))).sort((a, b) => b.href.length - a.href.length)[0]?.href ?? (pathname.startsWith("/t/") ? "/" : pathname === "/verify" ? "/profile" : "");

  return (
    <div className="app-canvas flex">
      <aside className={cn("fixed inset-y-0 left-0 z-50 flex w-[264px] flex-col border-r bg-white px-4 pb-6 pt-5 transition-transform duration-300 dark:bg-slate-900 lg:visible lg:translate-x-0", open ? "translate-x-0" : "invisible -translate-x-full")}>
        <div className="flex items-center justify-between px-2">
          <Logo />
          <button type="button" onClick={() => setOpen(false)} className="grid size-9 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" aria-label="Close menu"><X className="size-5" /></button>
        </div>
        <nav className="mt-7 space-y-1" aria-label="Main">
          {nav.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={active === href ? "page" : undefined} className={cn("menu-item", active === href ? "menu-item-active" : "menu-item-inactive")}>
              <Icon className={cn("size-5", active === href ? "text-brand-600 dark:text-brand-300" : "text-slate-400")} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto space-y-1 border-t pt-4">
          {person.role === "ADMIN" && <a href="/backoffice/" className="menu-item menu-item-inactive"><ShieldCheck className="size-5 text-slate-400" />Back office</a>}
          <Link href="/developers" className="menu-item menu-item-inactive"><BookOpen className="size-5 text-slate-400" />API docs</Link>
          <button type="button" onClick={signOut} className="menu-item menu-item-inactive cursor-pointer"><LogOut className="size-5 text-slate-400" />Sign out</button>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col lg:ml-[264px]">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b bg-white/85 px-4 backdrop-blur-xl dark:bg-slate-900/85 md:px-6">
          <button type="button" onClick={() => setOpen(true)} className="grid size-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" aria-label="Open menu"><Menu className="size-5" /></button>
          <div className="min-w-0 flex-1" />
          <ThemeButton />
          <span className="grid size-9 place-items-center rounded-full bg-gradient-to-br from-brand-600 to-brand-800 text-[13px] font-bold text-white" aria-hidden>{person.fullName.split(" ").map((w) => w[0]).join("").slice(0, 2)}</span>
          <span className="hidden sm:block">
            <span className="block text-[13.5px] font-semibold leading-tight text-primary">{person.fullName}</span>
            <span className="block text-[12px] leading-tight text-secondary">{person.role === "CUSTOMER" ? person.phone : person.role === "ADMIN" ? "Admin" : "Teller"}</span>
          </span>
        </header>
        <main className="flex-1 px-4 pb-24 pt-5 md:px-6 md:pt-7">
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
