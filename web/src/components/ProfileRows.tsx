import type { Profile } from "@/lib/api";
import { formatDate, formatDay } from "@/lib/utils";
import { Rows } from "./ui";

const KINDS: Record<string, string> = { NATIONAL_ID: "National ID", PASSPORT: "Passport", DRIVERS_LICENCE: "Driver's licence" };
const HOW = { SELFIE: "With a photo and a selfie", IN_PERSON: "In person" };

/** Who somebody is. The customer sees this, and so do the staff. */
export default function ProfileRows({ profile: p }: { profile: Profile }) {
  const d = p.details;
  const none = <span className="font-normal text-tertiary">{p.verifiedAt ? "Not on record" : "After the ID check"}</span>;
  const day = (iso?: string | null) => (iso ? formatDay(iso) : none);
  return (
    <Rows
      rows={[
        ["Full name", p.fullName],
        ...(d?.fullName ? ([["Name on the ID", d.fullName]] as [string, string][]) : []),
        [d ? `${KINDS[d.idKind]} number` : "ID number", d?.idNumber ? <span key="n" className="font-mono">{d.idNumber}</span> : none],
        ["Date of birth", day(d?.dateOfBirth)],
        ["Place of birth", d?.placeOfBirth ?? none],
        ["Village of origin", d?.villageOfOrigin ?? none],
        ["ID issued on", day(d?.dateOfIssue)],
        ["Phone number", p.phone],
        ["ID checked", p.verifiedAt ? `${formatDate(p.verifiedAt)}${p.checkedHow ? `. ${HOW[p.checkedHow]}${p.checkedBy ? ` by ${p.checkedBy}` : ""}` : ""}` : "Not yet"],
        ["Customer since", formatDate(p.customerSince)],
      ]}
    />
  );
}
