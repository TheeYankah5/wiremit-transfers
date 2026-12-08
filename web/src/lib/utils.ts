import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Africa/Harare" });
const MONEY = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

/** Harare time, wherever the browser is. */
export function formatDate(iso: string) {
  return DATE.format(new Date(iso));
}

/** For display only. The API does every calculation. */
export function formatMoney(amount: string) {
  return MONEY.format(Number(amount));
}
