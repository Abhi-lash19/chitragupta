"use client";
import Link from "next/link";
import type { ApiError } from "@/lib/api/client";
import { AlertIcon, LockIcon } from "./icons";
import { Button, StatePanel } from "./ui";

/** Designed recoverable, permission and unavailable-service states (plan section 9). */
export function ErrorState({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  const retry = onRetry ? <Button variant="primary" onClick={onRetry}>Try again</Button> : null;
  if (error.code === "unauthenticated" || error.code === "csrf_failed" || error.code === "origin_rejected") {
    return (
      <StatePanel tone="warn" icon={<LockIcon />} title="Your session has ended"
        action={<Link href="/unlock" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Unlock</Link>}>
        Unlock with the one-time launch token from the terminal that started Chitragupta.
      </StatePanel>
    );
  }
  if (error.code === "database_unavailable" || error.code === "migration_required") {
    return (
      <StatePanel tone="danger" icon={<AlertIcon />} title="Library unavailable" action={retry}>
        {error.code === "migration_required"
          ? "The local library needs a migration. Run the migrate command, then try again."
          : "The local service is not responding. Check that it is running, then try again."}
      </StatePanel>
    );
  }
  if (error.code === "rate_limited") {
    return <StatePanel tone="warn" icon={<AlertIcon />} title="Too many requests" action={retry}>Wait a moment, then try again.</StatePanel>;
  }
  if (error.code === "not_found") {
    return <StatePanel icon={<AlertIcon />} title="Not found">This item does not exist or is not part of your library.</StatePanel>;
  }
  return <StatePanel tone="danger" icon={<AlertIcon />} title="Something went wrong" action={retry}>No changes were made.</StatePanel>;
}
