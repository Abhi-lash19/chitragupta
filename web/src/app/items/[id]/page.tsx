"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { LabelsPanel } from "@/components/category-picker";
import { BackIcon } from "@/components/icons";
import { ItemBadges, Monogram } from "@/components/item-row";
import { CapturedDetails, ImageNotice, LinksAndMedia, ProvenancePanel, RemovalPanel, RevisionsPanel, SourceText, TriageForm } from "@/components/item-panels";
import { DetailImages } from "@/components/post-images";
import { TeachMe, suggestionLabel } from "@/components/source-selector";
import { ErrorState } from "@/components/states";
import { Button, LiveStatus, Skeleton } from "@/components/ui";
import { useApi, useResource } from "@/lib/api/provider";
import type { ItemDetail } from "@/lib/api/types";
import { formatDate, formatDateTime } from "@/lib/format";

// Large Phase 3 panels load in their own chunks after the item itself (plan section 9.2).
const KnowledgeCardPanel = dynamic(() => import("@/components/knowledge-card"), { ssr: false, loading: () => <Skeleton className="h-48" /> });
const LearnPanel = dynamic(() => import("@/components/learn-panel"), { ssr: false, loading: () => <Skeleton className="h-40" /> });
const RelatedItems = dynamic(() => import("@/components/related-items"), { ssr: false, loading: () => <Skeleton className="h-24" /> });
const ItemPlacementsPanel = dynamic(() => import("@/components/item-placements"), { ssr: false });

export default function ItemPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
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
          <div className="flex items-center gap-3"><Skeleton className="size-9 rounded-full" /><Skeleton className="h-6 w-48" /></div>
          <Skeleton className="h-9 w-2/3" />
          <div className="grid gap-8 xl:grid-cols-3">
            <div className="flex flex-col gap-3 xl:col-span-2"><Skeleton className="h-72" /><Skeleton className="h-40" /></div>
            <div className="flex flex-col gap-3"><Skeleton className="h-96" /></div>
          </div>
        </div>
      ) : (
        <div key="content" className="grid gap-8 xl:grid-cols-3">
          <article aria-labelledby="item-title" className="flex min-w-0 flex-col gap-6 xl:col-span-2">
            <header className="flex flex-col gap-3">
              <div className="flex items-center gap-3">
                <Monogram name={item.author_label} />
                <p className="min-w-0 text-base text-ink-2 wrap-anywhere">
                  <span className="font-semibold text-ink">{item.author_label ?? "Unknown author"}</span>
                  {item.author_handle ? <span> · @{item.author_handle}</span> : null}
                </p>
              </div>
              <h1 id="item-title" className="font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">
                {item.annotation.user_title ?? item.author_label ?? "Unknown author"}
              </h1>
              <p className="text-sm text-ink-3">
                Published {item.published_at ? formatDate(item.published_at) : "date unknown"} · imported {formatDateTime(item.imported_at)} · exported {formatDateTime(item.exported_at)}{item.language ? ` · language ${item.language}` : ""}
              </p>
              <ItemBadges item={{ ...item, ...item.quality, intent: item.annotation.intent, workflow_state: item.annotation.workflow_state }} />
              {!item.removed ? (
                <Button variant="primary" className="self-start" onClick={() => {
                  document.getElementById("learn")?.scrollIntoView({ behavior: "smooth", block: "start" });
                  document.getElementById("learn-question")?.focus({ preventScroll: true });
                }}>Learn</Button>
              ) : null}
            </header>
            <section aria-label="Source text" className="rounded-lg border border-line bg-surface p-5 shadow-sm sm:p-8">
              <SourceText item={item} />
            </section>
            {!item.removed ? <LearnPanel key={item.id} item={item} /> : null}
            <DetailImages media={item.media} />
            <ImageNotice media={item.media} />
            <KnowledgeCardPanel item={item} onLearning={(learning) => setItem({ ...item, learning })} />
            <LinksAndMedia item={item} />
            <CapturedDetails item={item} />
            <RelatedItems itemId={item.id} />
            <ProvenancePanel itemId={item.id} />
          </article>
          <aside aria-label="Your triage and actions" className="flex min-w-0 flex-col gap-6">
            <TriageForm key={item.id} item={item} onSaved={(annotation) => {
              setItem({ ...item, annotation });
              // Manual intent and topics change the effective labels: reread them from the server.
              api?.getItem(item.id).then((fresh) => setItem(fresh), () => undefined);
            }} />
            <LabelsPanel key={`labels-${item.id}`} item={item} onSaved={(state) => setItem({ ...item, labels: state.labels, category_override: state.category_override,
              annotation: { ...item.annotation, version: state.version } })} />
            {!item.removed ? <ItemPlacementsPanel key={`map-${item.id}`} itemId={item.id} /> : null}
            {!item.removed ? (
              <TeachMe key={`teach-${item.id}-${item.current_revision_id}`} defaultTitle={`Learn: ${item.annotation.user_title ?? item.author_label ?? "this item"}`}
                label="Teach me from this item…"
                suggestions={[{ id: item.id, label: suggestionLabel(item), metadataOnly: item.quality.body_state === "metadata_only", revisionId: item.current_revision_id }]} />
            ) : null}
            <RevisionsPanel item={item} onChanged={setItem} />
            <RemovalPanel item={item} onChanged={(removed) => setItem({ ...item, removed })} />
          </aside>
        </div>
      )}
    </div>
  );
}
