"use client";

import type { ReactNode } from "react";
import { useSession } from "@/lib/session";
import { LoadingBlock } from "./ui";

/**
 * Shows a form only once the page can take typing. Before that, React would wipe whatever somebody (or their password
 * manager) had already filled in.
 */
export default function Ready({ children }: { children: ReactNode }) {
  return useSession().person === undefined ? <LoadingBlock /> : children;
}
