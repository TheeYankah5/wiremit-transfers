"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import { LoadingBlock, Alert } from "@/components/ui";
import { useApi, type Person } from "./api";

/**
 * Who we are looking at. The brief has no sign-in, so the sidebar offers a list of customers instead. With sign-in, this
 * file is the one that changes.
 */
type Value = { customers: Person[]; customer: Person; choose: (id: number) => void };
const CustomerContext = createContext<Value | null>(null);
const KEY = "wiremit.customer";

function remembered() {
  try {
    return Number(localStorage.getItem(KEY));
  } catch {
    return 0; // storage is blocked: start with the first customer
  }
}

export function CustomerProvider({ children }: { children: ReactNode }) {
  const { data: customers, error } = useApi<Person[]>("/customers");
  const [chosen, setChosen] = useState<number | null>(null);

  if (error) return <Frame><Alert tone="error">{error.message}</Alert></Frame>;
  if (!customers) return <Frame><LoadingBlock /></Frame>;
  if (customers.length === 0) return <Frame><Alert>There are no customers yet.</Alert></Frame>;

  const id = chosen ?? remembered();
  const customer = customers.find((c) => c.id === id) ?? customers[0];
  function choose(next: number) {
    setChosen(next);
    try {
      localStorage.setItem(KEY, String(next));
    } catch {}
  }
  return <CustomerContext value={{ customers, customer, choose }}>{children}</CustomerContext>;
}

function Frame({ children }: { children: ReactNode }) {
  return <div className="app-canvas grid place-items-center p-6">{children}</div>;
}

export function useCustomer() {
  const value = useContext(CustomerContext);
  if (!value) throw new Error("useCustomer needs a CustomerProvider above it");
  return value;
}
