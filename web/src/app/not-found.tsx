import Link from "next/link";
import { StatePanel } from "@/components/ui";

export default function NotFound() {
  return (
    <div data-ui-state="not-found">
      <StatePanel title="Page not found" action={<Link href="/" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent">Back to the library</Link>}>
        This page does not exist.
      </StatePanel>
    </div>
  );
}
