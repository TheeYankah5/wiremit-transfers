"use client";

import { useCallback, useEffect, useState } from "react";

export type Currency = "USD" | "ZWG" | "ZAR" | "GBP";
export type Status = "PENDING" | "PAID" | "FAILED" | "CANCELLED";
export type Stage = "AWAITING_PAYMENT" | "IN_REVIEW" | "WAITING_FOR_ACCOUNT" | "WAITING_FOR_ID" | "READY_TO_COLLECT" | "SENDING";
export type Person = { id: number; role: "CUSTOMER" | "TELLER" | "ADMIN"; customerId: number | null; fullName: string; phone: string; verified: boolean; frozen: boolean };
export type Method = { code: string; label: string; currencies: Currency[] };
export type Options = { sandbox: boolean; demoPassword: string | null; methods: Method[] };
export type Wallets = {
  wallets: { currency: Currency; balance: string }[];
  limits: { perTransfer: string; perDay: string; perMonth: string; today: string; month: string };
};
export type Send = {
  id: number; recipientName: string; recipientPhone: string; method: string | null; account: string | null;
  amount: string; fee: string; total: string; receiveCurrency: Currency; receiveAmount: string; rate: string;
  status: Status; stage: Stage | null; note: string | null; canCancel: boolean; createdAt: string;
};

export type IdDetails = { idKind: string; idNumber: string | null; fullName: string | null; dateOfBirth: string | null; placeOfBirth: string | null; villageOfOrigin: string | null; dateOfIssue: string | null };
export type Profile = {
  fullName: string; phone: string; messageChannel: "SMS" | "WHATSAPP"; customerSince: string; verifiedAt: string | null;
  checkedHow: "SELFIE" | "IN_PERSON" | null; checkedBy: string | null; details: IdDetails | null;
};

/** An error whose message is fit to show: the API writes them in plain words. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code = "error",
  ) {
    super(message);
  }
}

type Requested = { method?: "GET" | "POST" | "PATCH" | "PUT"; body?: unknown; idempotencyKey?: string; signal?: AbortSignal };

/** Called when the session has run out. Set by SessionProvider. */
let onSignedOut = () => {};
export function whenSignedOut(fn: () => void) {
  onSignedOut = fn;
}

export async function api<T = unknown>(path: string, { method, body, idempotencyKey, signal }: Requested = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;

  let response: Response;
  try {
    response = await fetch(path, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("We couldn't reach Wiremit. Check your connection and try again.", 0, "offline");
  }
  // A crashed proxy answers with an HTML page; treat that as an error without a message.
  const json = await response.json().catch(() => null);
  if (!response.ok || json === null) {
    if (response.status === 401 && json?.code === "signed_out") onSignedOut();
    throw new ApiError(readable(json?.message) ?? "Something went wrong on our side. Please try again.", response.status, json?.code);
  }
  return json as T;
}

/** "recipientPhone: is not a phone number" -> "Recipient phone is not a phone number" */
function readable(message?: string) {
  return message?.replace(/(^|; )([a-z][A-Za-z]+): /g, (_, start: string, field: string) => {
    const words = field.replace(/([A-Z])/g, " $1").toLowerCase();
    return (start ? ". " : "") + words[0].toUpperCase() + words.slice(1) + " ";
  });
}

type Loaded<T> = { path: string; data?: T; error?: ApiError };

/**
 * Load something when the page opens, and again whenever `path` changes, reload() is called, or every `everyMs`.
 * null = not yet.
 */
export function useApi<T>(path: string | null, everyMs?: number) {
  const [loaded, setLoaded] = useState<Loaded<T> | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const load = () =>
      api<T>(path, { signal: controller.signal }).then(
        (data) => setLoaded({ path, data }),
        (error) => {
          // When a repeat fails, keep showing what we have.
          if (!controller.signal.aborted) setLoaded((old) => (old?.path === path && old.data ? old : { path, error }));
        },
      );
    load();
    const timer = everyMs ? setInterval(load, everyMs) : undefined;
    return () => {
      controller.abort(); // a slow old answer must never replace a newer one
      clearInterval(timer);
    };
  }, [path, version, everyMs]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  // Never show what was loaded for another path.
  const current = loaded?.path === path ? loaded : null;
  return { data: current?.data, error: current?.error, reload };
}

/** For a button or form that does something: run(), whether it is busy, and what went wrong. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return { run, busy, error, clear: () => setError(null) };
}

export function useDebounced<T>(value: T, ms = 350) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
