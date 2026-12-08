import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Africa/Harare" });
const NUMBER = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const SYMBOLS: Record<string, string> = { USD: "$", ZWG: "ZiG ", ZAR: "R", GBP: "£" };
export const CURRENCY_NAMES: Record<string, string> = { USD: "US dollar", ZWG: "Zimbabwe Gold", ZAR: "South African rand", GBP: "British pound" };

/** Harare time, wherever the browser is. */
export function formatDate(iso: string) {
  return DATE.format(new Date(iso));
}

/** For display only. The API does every calculation. */
export function formatMoney(amount: string | number, currency = "USD") {
  const n = Number(amount);
  return `${n < 0 ? "−" : ""}${SYMBOLS[currency] ?? `${currency} `}${NUMBER.format(Math.abs(n))}`;
}
