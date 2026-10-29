"use client";
// One speculative brainstorm. Reads never change anything; a refused stale change re-reads it.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { BrainstormWorkspace } from "@/components/brainstorm-view";
import { BackIcon, InboxIcon } from "@/components/icons";
import { ErrorState } from "@/components/states";
import { LiveStatus, Skeleton, StatePanel } from "@/components/ui";
import { useApi, useResource } from "@/lib/api/provider";
import type { Brainstorm } from "@/lib/api/types";

const BACK = "inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink";

export default function BrainstormPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const [resource, reload] = useResource<Brainstorm>(id ? (c) => c.getBrainstorm(id) : null, [id]);
  const [override, setOverride] = useState<Brainstorm | null>(null);
  const [deleted, setDeleted] = useState(false);
  const loaded = resource.status === "ready" ? resource.data : null;
  const brainstorm = override && override.id === loaded?.id ? override : loaded;
  const refresh = useCallback(async () => {
    if (!api || !id) return;
    try {
      setOverride(await api.getBrainstorm(id));
    } catch {
      reload();
    }
  }, [api, id, reload]);

  const uiState = deleted ? "deleted" : !id ? "not-found" : resource.status === "error"
    ? (resource.error.code === "not_found" ? "not-found" : "error") : brainstorm ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/plans" prefetch={false} className={BACK}><BackIcon /> Plans</Link>
      {deleted ? (
        <StatePanel icon={<InboxIcon />} title="Brainstorm deleted"
          action={<Link href="/plans" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Back to plans</Link>}>
          Its versions and drafts were deleted. Plans made from it are kept.
        </StatePanel>
      ) : uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Brainstorm not found">This brainstorm does not exist, was deleted, or is not yours.</StatePanel>
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !brainstorm ? (
        <>
          <LiveStatus>Loading brainstorm…</LiveStatus>
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-72" />
        </>
      ) : <BrainstormWorkspace brainstorm={brainstorm} refresh={refresh} onChange={setOverride} onDeleted={() => setDeleted(true)} />}
    </div>
  );
}
