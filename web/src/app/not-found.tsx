import Link from "next/link";
import { SearchX } from "lucide-react";
import { Card, EmptyState } from "@/components/ui";

export default function NotFound() {
  return (
    <Card>
      <EmptyState icon={<SearchX className="size-6" />} title="This page isn't here" action={<Link href="/" className="btn-brand">Back to transfers</Link>}>
        The link may be old, or mistyped.
      </EmptyState>
    </Card>
  );
}
