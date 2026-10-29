"use client";
// One research session with its assessments and report. Every change re-reads all three, so what is shown is
// always what the server holds now; reads never change anything.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { BackIcon, InboxIcon } from "@/components/icons";
import { ResearchWorkspace, type ResearchBundle } from "@/components/research-session";
import { ErrorState } from "@/components/states";
import { LiveStatus, Skeleton, StatePanel } from "@/components/ui";
import type { ApiClient } from "@/lib/api/client";
import { useApi, useResource } from "@/lib/api/provider";

const BACK = "inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink";

async function load(client: ApiClient, id: string): Promise<ResearchBundle> {
  const [session, assessments, report] = await Promise.all([client.getResearch(id), client.listResearchAssessments(id), client.getResearchReport(id)]);
  return { session, assessments, report };
}

export default function ResearchSessionPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const [resource, reload] = useResource<ResearchBundle>(id ? (c) => load(c, id) : null, [id]);
  const [override, setOverride] = useState<ResearchBundle | null>(null);
  const [deleted, setDeleted] = useState(false);
  const loaded = resource.status === "ready" ? resource.data : null;
  const data = override && override.session.id === loaded?.session.id ? override : loaded;
  const refresh = useCallback(async () => {
    if (!api || !id) return;
    try {
      setOverride(await load(api, id));
    } catch {
      reload();
    }
  }, [api, id, reload]);

  const uiState = deleted ? "deleted" : !id ? "not-found" : resource.status === "error"
    ? (resource.error.code === "not_found" ? "not-found" : "error") : data ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/research" prefetch={false} className={BACK}><BackIcon /> Research</Link>
      {deleted ? (
        <StatePanel icon={<InboxIcon />} title="Research deleted"
          action={<Link href="/research" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Back to research</Link>}>
          Its addresses, permissions, evidence, assessments, reports and drafts were deleted. Your saved items are kept.
        </StatePanel>
      ) : uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Research not found">This research does not exist, was deleted, or is not yours.</StatePanel>
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !data ? (
        <>
          <LiveStatus>Loading research…</LiveStatus>
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-72" />
        </>
      ) : <ResearchWorkspace data={data} refresh={refresh} onDeleted={() => setDeleted(true)} />}
    </div>
  );
}
