import { Choice, Field } from "./ui";

export type IdShown = { idKind: "NATIONAL_ID" | "PASSPORT" | "DRIVERS_LICENCE"; idNumber: string; nameOnId: string };
export const NO_ID: IdShown = { idKind: "NATIONAL_ID", idNumber: "", nameOnId: "" };

/** The ID somebody puts on the counter. */
export default function IdFields({ value, onChange }: { value: IdShown; onChange: (v: IdShown) => void }) {
  return (
    <>
      <Choice label="Kind of ID" value={value.idKind} onChange={(idKind) => onChange({ ...value, idKind })} options={[{ value: "NATIONAL_ID", label: "National ID" }, { value: "PASSPORT", label: "Passport" }, { value: "DRIVERS_LICENCE", label: "Driver's licence" }]} />
      <Field label="Name on the ID"><input className="glass-input" required minLength={3} value={value.nameOnId} onChange={(e) => onChange({ ...value, nameOnId: e.target.value })} /></Field>
      <Field label="ID number"><input className="glass-input" required value={value.idNumber} onChange={(e) => onChange({ ...value, idNumber: e.target.value })} placeholder={value.idKind === "NATIONAL_ID" ? "63-123456 B 42" : ""} /></Field>
    </>
  );
}
