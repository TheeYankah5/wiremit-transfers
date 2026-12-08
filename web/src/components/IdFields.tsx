import { Choice, Field } from "./ui";

export type IdShown = {
  idKind: "NATIONAL_ID" | "PASSPORT" | "DRIVERS_LICENCE"; idNumber: string; nameOnId: string;
  dateOfBirth: string; placeOfBirth: string; villageOfOrigin: string; dateOfIssue: string;
};
export const NO_ID: IdShown = { idKind: "NATIONAL_ID", idNumber: "", nameOnId: "", dateOfBirth: "", placeOfBirth: "", villageOfOrigin: "", dateOfIssue: "" };

/** For the API: only what was filled in. `full` = all of the ID, not just who it belongs to. */
export function idBody(v: IdShown, full: boolean) {
  const all = full ? v : { idKind: v.idKind, idNumber: v.idNumber, nameOnId: v.nameOnId };
  return Object.fromEntries(Object.entries(all).filter(([, value]) => value));
}

/** The ID somebody puts on the counter. */
export default function IdFields({ value, onChange, full = false }: { value: IdShown; onChange: (v: IdShown) => void; full?: boolean }) {
  const set = (key: keyof IdShown) => (e: { target: { value: string } }) => onChange({ ...value, [key]: e.target.value });
  return (
    <>
      <Choice label="Kind of ID" value={value.idKind} onChange={(idKind) => onChange({ ...value, idKind })} options={[{ value: "NATIONAL_ID", label: "National ID" }, { value: "PASSPORT", label: "Passport" }, { value: "DRIVERS_LICENCE", label: "Driver's licence" }]} />
      <Field label="Name on the ID"><input className="glass-input" required minLength={3} value={value.nameOnId} onChange={set("nameOnId")} /></Field>
      <Field label="ID number"><input className="glass-input" required value={value.idNumber} onChange={set("idNumber")} placeholder={value.idKind === "NATIONAL_ID" ? "63-123456 B 42" : ""} /></Field>
      {full && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Date of birth"><input className="glass-input" type="date" required value={value.dateOfBirth} onChange={set("dateOfBirth")} /></Field>
          <Field label="Date of issue"><input className="glass-input" type="date" value={value.dateOfIssue} onChange={set("dateOfIssue")} /></Field>
          <Field label="Place of birth"><input className="glass-input" value={value.placeOfBirth} onChange={set("placeOfBirth")} /></Field>
          <Field label="Village of origin"><input className="glass-input" value={value.villageOfOrigin} onChange={set("villageOfOrigin")} /></Field>
        </div>
      )}
    </>
  );
}
