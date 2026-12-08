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

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

/** "1994-06-14" -> "14 June 1994" */
export function formatDay(iso: string) {
  return DAY.format(new Date(`${iso}T00:00:00Z`));
}

/** "123456789012" -> "1234 5678 9012" */
export function inFours(code: string) {
  return code.replace(/(.{4})(?=.)/g, "$1 ");
}
