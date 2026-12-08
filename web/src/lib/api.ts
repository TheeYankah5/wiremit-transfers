"use client";

import { useCallback, useEffect, useState } from "react";

export type Status = "PENDING" | "PAID" | "FAILED" | "CANCELLED";
export type Person = { id: number; fullName: string };
export type Quote = { amount: string; fee: string; total: string };
export type Transfer = Quote & { id: number; customerId: number; recipientId: number; status: Status; createdAt: string };

/** An error whose message is fit to show: the API writes them in plain words. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    /** Messages for single fields, e.g. { amount: "must be between…" } */
    public errors: Record<string, string> = {},
  ) {
    super(message);
  }
}

type Options = { method?: "GET" | "POST" | "PATCH"; body?: unknown; idempotencyKey?: string; signal?: AbortSignal };

async function request<T>(path: string, { method = "GET", body, idempotencyKey, signal }: Options = {}) {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;

  let response: Response;
  try {
    response = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("We couldn't reach Wiremit. Check your connection and try again.", 0);
  }
  // A crashed proxy answers with an HTML page; treat that as an error without a message.
  const json = await response.json().catch(() => null);
  if (!response.ok || json === null) {
    throw new ApiError(json?.message ?? "Something went wrong on our side. Please try again.", response.status, json?.errors);
  }
  return { data: json as T, total: Number(response.headers.get("X-Total-Count") ?? 0) };
}

export async function api<T>(path: string, options?: Options) {
  return (await request<T>(path, options)).data;
}

type Loaded<T> = { path: string; data?: T; total?: number; error?: ApiError };

/** Load something when the page opens, and again whenever `path` changes or reload() is called. null = not yet. */
export function useApi<T>(path: string | null) {
  const [loaded, setLoaded] = useState<Loaded<T> | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal }).then(
      ({ data, total }) => setLoaded({ path, data, total }),
      (error) => {
        if (!controller.signal.aborted) setLoaded({ path, error });
      },
    );
    return () => controller.abort(); // a slow old answer must never replace a newer one
  }, [path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  // Never show what was loaded for another path, such as the previous customer's transfers.
  const current = loaded?.path === path ? loaded : null;
  return { data: current?.data, total: current?.total, error: current?.error, reload };
}
