"use client";
// One action plan. Changes return the new plan; a refused stale change re-reads it. Reads never change anything.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { BackIcon, InboxIcon } from "@/components/icons";
import { PlanWorkspace } from "@/components/plan-view";
import { ErrorState } from "@/components/states";
import { LiveStatus, Skeleton, StatePanel } from "@/components/ui";
import { useApi, useResource } from "@/lib/api/provider";
import type { Plan } from "@/lib/api/types";

const BACK = "inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink";

export default function PlanPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const [resource, reload] = useResource<Plan>(id ? (c) => c.getPlan(id) : null, [id]);
  const [override, setOverride] = useState<Plan | null>(null);
  const [deleted, setDeleted] = useState(false);
  const loaded = resource.status === "ready" ? resource.data : null;
  const plan = override && override.id === loaded?.id ? override : loaded;
  const refresh = useCallback(async () => {
    if (!api || !id) return;
    try {
      setOverride(await api.getPlan(id));
    } catch {
      reload();
    }
  }, [api, id, reload]);

  const uiState = deleted ? "deleted" : !id ? "not-found" : resource.status === "error"
    ? (resource.error.code === "not_found" ? "not-found" : "error") : plan ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} data-plan-version={plan?.version} className="flex flex-col gap-5">
      <Link href="/plans" prefetch={false} className={BACK}><BackIcon /> Plans</Link>
      {deleted ? (
        <StatePanel icon={<InboxIcon />} title="Plan deleted"
          action={<Link href="/plans" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Back to plans</Link>}>
          Its versions and drafts were deleted. Your saved items are kept.
        </StatePanel>
      ) : uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Plan not found">This plan does not exist, was deleted, or is not yours.</StatePanel>
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !plan ? (
        <>
          <LiveStatus>Loading plan…</LiveStatus>
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-72" />
        </>
      ) : <PlanWorkspace plan={plan} refresh={refresh} onChange={setOverride} onDeleted={() => setDeleted(true)} />}
    </div>
  );
}
