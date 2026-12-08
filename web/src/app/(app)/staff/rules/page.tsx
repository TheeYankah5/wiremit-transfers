"use client";

import { useState, type FormEvent } from "react";
import { Alert, Card, Field, Load, PageHeader, Submit } from "@/components/ui";
import { api, useAction, useApi } from "@/lib/api";
import { CURRENCY_NAMES } from "@/lib/utils";

type Rules = {
  limits: { tier: "UNVERIFIED" | "VERIFIED"; perTransfer: string; perDay: string; perMonth: string }[];
  rates: { currency: string; perUsd: string; marginPercent: string }[];
  rules: { largeAmount: string; manyPerHour: number };
};

export default function RulesPage() {
  const all = useApi<Rules>("/v1/staff/rules");
  return (
    <>
      <PageHeader title="Limits and rates" subtitle="Changes take effect at once, and are recorded." />
      <Load from={all}>
        {({ limits, rates, rules }) => (
          <div className="space-y-6">
            <Section title="How much customers may send (USD)">
              {limits.map((l) => (
                <Row key={l.tier} title={l.tier === "VERIFIED" ? "ID checked" : "ID not checked"} path={`/v1/staff/limits/${l.tier}`}
                  fields={[{ key: "perTransfer", label: "Per transfer", value: l.perTransfer }, { key: "perDay", label: "Per day", value: l.perDay }, { key: "perMonth", label: "Per month", value: l.perMonth }]} />
              ))}
            </Section>
            <Section title="When to flag a transfer">
              <Row title="Flag" path="/v1/staff/risk-rules" toBody={(v) => ({ largeAmount: v.largeAmount, manyPerHour: Number(v.manyPerHour) })}
                fields={[{ key: "largeAmount", label: "From this much (USD)", value: rules.largeAmount }, { key: "manyPerHour", label: "Transfers in an hour", value: String(rules.manyPerHour) }]} />
            </Section>
            <Section title="Exchange rates">
              {rates.map((r) => (
                <Row key={r.currency} title={CURRENCY_NAMES[r.currency]} path={`/v1/staff/rates/${r.currency}`}
                  fields={[{ key: "perUsd", label: `${r.currency} for 1 USD`, value: String(Number(r.perUsd)) }, { key: "marginPercent", label: "Our margin (%)", value: r.marginPercent }]} />
              ))}
            </Section>
          </div>
        )}
      </Load>
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <Card className="p-5 sm:p-6"><h2 className="text-[17px] font-semibold">{title}</h2><div className="mt-4 space-y-5 divide-y [&>*+*]:pt-5">{children}</div></Card>;
}

function Row({ title, path, fields, toBody }: { title: string; path: string; fields: { key: string; label: string; value: string }[]; toBody?: (values: Record<string, string>) => unknown }) {
  const action = useAction();
  const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.key, f.value])));
  const [saved, setSaved] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(false);
    action.run(async () => {
      await api(path, { method: "PUT", body: toBody ? toBody(values) : values });
      setSaved(true);
    });
  }
  return (
    <form onSubmit={submit} aria-label={title}>
      <p className="mb-3 text-[14.5px] font-semibold text-primary">{title}</p>
      <div className="flex flex-wrap items-end gap-3">
        {fields.map((f) => <div key={f.key} className="min-w-28 flex-1"><Field label={f.label}><input className="glass-input tabular-nums" inputMode="decimal" required value={values[f.key]} onChange={(e) => { setValues((v) => ({ ...v, [f.key]: e.target.value })); setSaved(false); }} /></Field></div>)}
        <Submit busy={action.busy}>{saved ? "Saved" : "Save"}</Submit>
      </div>
      {action.error && <Alert tone="error" className="mt-3">{action.error}</Alert>}
    </form>
  );
}
