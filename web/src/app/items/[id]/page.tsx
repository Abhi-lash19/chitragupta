"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { BackIcon } from "@/components/icons";
import { ItemBadges } from "@/components/item-row";
import { CapturedDetails, LearningCard, LinksAndMedia, ProvenancePanel, RemovalPanel, RevisionsPanel, SourceText, TriageForm } from "@/components/item-panels";
import { ErrorState } from "@/components/states";
import { Card, LiveStatus, Skeleton } from "@/components/ui";
import { useResource } from "@/lib/api/provider";
import type { ItemDetail } from "@/lib/api/types";
import { formatDate, formatDateTime } from "@/lib/format";

export default function ItemPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const [resource, reload] = useResource<ItemDetail>(id ? (c) => c.getItem(id) : null, [id]);
  // Local edits (triage, revision choice, removal) override the loaded copy for this item only.
  const [override, setOverride] = useState<ItemDetail | null>(null);
  const loaded = resource.status === "ready" ? resource.data : null;
  const item = override && override.id === loaded?.id ? override : loaded;
  const setItem = (next: ItemDetail) => setOverride(next);

  const uiState = !id ? "not-found" : resource.status === "error" ? (resource.error.code === "not_found" ? "not-found" : "error") : item ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Library
      </Link>
      {uiState === "not-found" ? (
        <ErrorState error={{ code: "not_found", status: 404, name: "ApiError", message: "not_found" }} />
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !item ? (
        <div key="skeleton" className="flex flex-col gap-5">
          <LiveStatus>Loading item…</LiveStatus>
          <div className="flex flex-col gap-2">
            <Skeleton className="h-9 w-2/3" /><Skeleton className="h-6 w-1/2" /><Skeleton className="h-5 w-5/6" />
            <div className="flex gap-1.5"><Skeleton className="h-6 w-20" /><Skeleton className="h-6 w-24" /></div>
          </div>
          <div className="grid gap-6 md:grid-cols-5">
            <div className="flex flex-col gap-3 md:col-span-3"><Skeleton className="h-64" /><Skeleton className="h-40" /></div>
            <div className="flex flex-col gap-3 md:col-span-2"><Skeleton className="h-96" /></div>
          </div>
        </div>
      ) : (
        <div key="content" className="flex flex-col gap-5">
          <header className="flex flex-col gap-2">
            <h1 className="text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{item.annotation.user_title ?? item.author_label ?? "Unknown author"}</h1>
            <p className="text-base text-ink-2 wrap-anywhere">
              {item.author_handle ? <span>@{item.author_handle}</span> : null}
              {item.annotation.user_title && item.author_label ? <span> · {item.author_label}</span> : null}
              <span> · Published {item.published_at ? formatDate(item.published_at) : "date unknown"}</span>
            </p>
            <p className="text-sm text-ink-3">Imported {formatDateTime(item.imported_at)} · exported {formatDateTime(item.exported_at)}{item.language ? ` · language ${item.language}` : ""}</p>
            <ItemBadges item={{ ...item, ...item.quality, intent: item.annotation.intent, workflow_state: item.annotation.workflow_state }} />
          </header>
          <div className="grid gap-6 md:grid-cols-5">
            <div className="flex min-w-0 flex-col gap-6 md:col-span-3">
              <Card aria-labelledby="source-heading" className="flex flex-col gap-3">
                <h2 id="source-heading" className="text-lg font-semibold">Source text</h2>
                <SourceText item={item} />
              </Card>
              <LinksAndMedia item={item} />
              <CapturedDetails item={item} />
              <ProvenancePanel itemId={item.id} />
            </div>
            <div className="flex min-w-0 flex-col gap-6 md:col-span-2">
              <LearningCard />
              <TriageForm key={item.id} item={item} onSaved={(annotation) => setItem({ ...item, annotation })} />
              <RevisionsPanel item={item} onChanged={setItem} />
              <RemovalPanel item={item} onChanged={(removed) => setItem({ ...item, removed })} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
