"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, useApi, whenSignedOut, type Options, type Person } from "./api";

type Session = {
  /** undefined = still finding out, null = nobody is signed in */
  person: Person | null | undefined;
  options: Options | undefined;
  signedIn: (person: Person) => void;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
};
const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [person, setPerson] = useState<Person | null | undefined>(undefined);
  const { data: options } = useApi<Options>("/v1/options");

  const refresh = useCallback(async () => {
    for (;;) {
      try {
        return setPerson(await api<Person>("/v1/auth/me"));
      } catch (e) {
        if ((e as ApiError).status === 401) return setPerson(null);
        // A hiccup does not mean that they are signed out. Ask again.
        await new Promise((resolve) => setTimeout(resolve, 2000));
      }
    }
  }, []);

  useEffect(() => {
    whenSignedOut(() => setPerson(null));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- it only starts the request
    void refresh();
  }, [refresh]);

  const value = useMemo(
    () => ({
      person,
      options,
      signedIn: setPerson,
      refresh,
      signOut: async () => {
        await api("/v1/auth/sign-out", { method: "POST" }).catch(() => {});
        setPerson(null);
      },
    }),
    [person, options, refresh],
  );
  return <SessionContext value={value}>{children}</SessionContext>;
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession needs a SessionProvider above it");
  return value;
}

/** For pages that only open when somebody is signed in. */
export function usePerson() {
  return useSession().person as Person;
}

const VOUCHER_KEY = "wiremit.voucher";

/** Somebody scanned a voucher with their phone's own camera, but has to sign in first: do not lose it. */
export function rememberVoucher() {
  const code = window.location.hash.match(/^#voucher=(\d{12})$/)?.[1];
  if (code) sessionStorage.setItem(VOUCHER_KEY, code);
}

/** The voucher in the address or the one remembered, once. */
export function takeVoucher() {
  rememberVoucher();
  const code = sessionStorage.getItem(VOUCHER_KEY) ?? "";
  sessionStorage.removeItem(VOUCHER_KEY);
  return code;
}

export function homeOf(person: Person) {
  if (person.role === "CUSTOMER" && typeof window !== "undefined" && sessionStorage.getItem(VOUCHER_KEY)) return "/add";
  return { CUSTOMER: "/", TELLER: "/staff", ADMIN: "/staff/overview" }[person.role];
}
