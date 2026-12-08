import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";

export default function Logo() {
  return (
    <Link href="/" className="group inline-flex items-center gap-2.5" aria-label="Wiremit transfers, home">
      <span className="grid size-[34px] place-items-center rounded-[9px] bg-gradient-to-br from-[#22c55e] to-[#15803d] text-white transition-transform duration-500 group-hover:-rotate-6" aria-hidden>
        <ArrowLeftRight className="size-5" />
      </span>
      <span className="text-[19px] font-semibold tracking-[-0.03em] text-primary">wiremit</span>
    </Link>
  );
}
