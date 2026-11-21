"use client";
import { SaveBrief } from "@/components/save-brief";
// A saved post (v2): Source, Learn, Connections and Concepts as views (the address hash names the view, so /items/<id>#learn
// opens Learn), with Organize (triage, labels, topics, revisions, removal) beside them from 1280 px and as a fifth view below.
import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { LabelsPanel } from "@/components/category-picker";
import { BackIcon } from "@/components/icons";
import { ItemBadges, Monogram } from "@/components/item-row";
import { CapturedDetails, ImageNotice, LinksAndMedia, ProvenancePanel, RemovalPanel, RevisionsPanel, SourceText, TriageForm } from "@/components/item-panels";
import { DetailImages } from "@/components/post-images";
import { StartResearch } from "@/components/research-assist";
import { ErrorState } from "@/components/states";
import { Button, LiveStatus, Skeleton, Tabs, tabPanelProps } from "@/components/ui";
import { useApi, useResource } from "@/lib/api/provider";
import type { ItemDetail } from "@/lib/api/types";
import { formatDate, formatDateTime } from "@/lib/format";

// Large Phase 3 panels load in their own chunks after the item itself (plan section 9.2).
const KnowledgeCardPanel = dynamic(() => import("@/components/knowledge-card"), { ssr: false, loading: () => <Skeleton className="h-48" /> });
// The placeholder matches the panel's own loading state (about 380 px; loaded it is about 480 px at 768 px and wider),
// so loading Learn does not push the cards below it far (V9).
const LearnPanel = dynamic(() => import("@/components/learn-panel"), { ssr: false, loading: () => <Skeleton className="h-96" /> });
const RelatedItems = dynamic(() => import("@/components/related-items"), { ssr: false, loading: () => <Skeleton className="h-24" /> });
const ItemPlacementsPanel = dynamic(() => import("@/components/item-placements"), { ssr: false });
const ItemConnections = dynamic(() => import("@/components/item-connections"), { ssr: false, loading: () => <Skeleton className="h-24" /> });
const ItemConcepts = dynamic(() => import("@/components/item-concepts"), { ssr: false, loading: () => <Skeleton className="h-24" /> });

type View = "source" | "learn" | "connections" | "concepts" | "organize";
const VIEWS: View[] = ["source", "learn", "connections", "concepts", "organize"];
const WIDE = "(min-width: 80rem)";

function subscribe(onChange: () => void) {
  const query = window.matchMedia(WIDE);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/**
 * The view named by the address hash (#learn) when the page opens or the hash changes. Switching views does not
 * rewrite the address: Next.js treats history writes as navigations, which would replace the focused tab (V6).
 */
function useHashView(): [View, (next: View) => void] {
  const [view, setView] = useState<View>("source");
  useEffect(() => {
    const read = () => { const asked = window.location.hash.slice(1) as View; setView(VIEWS.includes(asked) ? asked : "source"); };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  return [view, setView];
}

export default function ItemPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const router = useRouter();
  const [resource, reload] = useResource<ItemDetail>(id ? (c) => c.getItem(id) : null, [id]);
  // Local edits (triage, revision choice, removal) override the loaded copy for this item only.
  const [override, setOverride] = useState<ItemDetail | null>(null);
  const loaded = resource.status === "ready" ? resource.data : null;
  const item = override && override.id === loaded?.id ? override : loaded;
  const setItem = (next: ItemDetail) => setOverride(next);
  const wide = useSyncExternalStore(subscribe, () => window.matchMedia(WIDE).matches, () => false);
  const [asked, setView] = useHashView();
  // A removed item offers only its source and Organize (where it is restored); the layout never jumps on removal,
  // so the removal panel and its confirmation stay in place.
  const view: View = (wide && asked === "organize") || (item?.removed && ["learn", "connections", "concepts"].includes(asked)) ? "source" : asked;

  const organize = item ? (
    <div className="flex min-w-0 flex-col gap-6" data-testid="organize">
      <TriageForm key={item.id} item={item} onSaved={(annotation) => {
        setItem({ ...item, annotation });
        // Manual intent and topics change the effective labels: reread them from the server.
        api?.getItem(item.id).then((fresh) => setItem(fresh), () => undefined);
      }} />
      <LabelsPanel key={`labels-${item.id}`} item={item} onSaved={(state) => setItem({ ...item, labels: state.labels, category_override: state.category_override,
        annotation: { ...item.annotation, version: state.version } })} />
      {!item.removed ? <ItemPlacementsPanel key={`map-${item.id}`} itemId={item.id} /> : null}
      <RevisionsPanel item={item} onChanged={setItem} />
      <RemovalPanel item={item} onChanged={(removed) => setItem({ ...item, removed })} />
    </div>
  ) : null;

  const uiState = !id ? "not-found" : resource.status === "error" ? (resource.error.code === "not_found" ? "not-found" : "error") : item ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/" prefetch={false} onClick={(event) => {
        // Back to wherever the post was opened from (a topic, All posts, Review), else Home.
        if (window.history.length > 1) { event.preventDefault(); router.back(); }
      }} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Back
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
          <article aria-labelledby="item-title" className="flex min-w-0 flex-col gap-5 xl:col-span-2">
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
                  setView("learn");
                  requestAnimationFrame(() => requestAnimationFrame(() => document.getElementById("learn-question")?.focus({ preventScroll: true })));
                }}>Learn from this</Button>
              ) : null}
            </header>
            {!item.removed ? <SaveBrief id={item.id} fallback={item.text ?? undefined} /> : null}
            {item.removed && wide ? null : (
              <Tabs label="Item views" idPrefix="item" value={view} onChange={setView}
                items={[{ key: "source", label: "Source" },
                  ...(item.removed ? [] : [{ key: "learn" as const, label: "Learn" }, { key: "connections" as const, label: "Connections" }, { key: "concepts" as const, label: "Concepts" }]),
                  ...(wide ? [] : [{ key: "organize" as const, label: "Organize" }])]} />
            )}
            <div {...tabPanelProps("item", view)} className="flex min-w-0 flex-col gap-6 outline-none">
              {view === "source" ? (
                <>
                  <section aria-label="Source text" className="rounded-lg border-2 border-edge bg-surface p-5 shadow-md sm:p-8">
                    <SourceText item={item} />
                  </section>
                  <DetailImages media={item.media} />
                  <ImageNotice media={item.media} />
                  {/* Cards from the retired offline card workflow stay readable; no new ones are offered. */}
                  {item.learning.card_id ? <KnowledgeCardPanel item={item} onLearning={(learning) => setItem({ ...item, learning })} /> : null}
                  <LinksAndMedia item={item} />
                  <CapturedDetails item={item} />
                  <ProvenancePanel itemId={item.id} />
                </>
              ) : view === "learn" ? (
                <>
                  <LearnPanel key={item.id} item={item} />
                  <StartResearch key={`research-${item.id}`} itemId={item.id} subject="post" />
                </>
              ) : view === "connections" ? (
                <>
                  <ItemConnections key={`connections-${item.id}`} itemId={item.id} />
                  <RelatedItems itemId={item.id} />
                </>
              ) : view === "concepts" ? <ItemConcepts key={`concepts-${item.id}`} itemId={item.id} />
              : organize}
            </div>
          </article>
          {wide ? <aside aria-label="Your triage and actions" className="flex min-w-0 flex-col gap-6">{organize}</aside> : null}
        </div>
      )}
    </div>
  );
}
