import Link from "next/link";
import { SearchX } from "lucide-react";
import { Card, EmptyState } from "@/components/ui";

export default function NotFound() {
  return (
    <main className="app-canvas grid place-items-center p-6">
      <Card>
        <EmptyState icon={<SearchX className="size-6" />} title="This page isn't here" action={<Link href="/" className="btn-brand">Go home</Link>}>
          The link may be old, or mistyped.
        </EmptyState>
      </Card>
    </main>
  );
}
