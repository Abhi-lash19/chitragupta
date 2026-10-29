"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { BackIcon, InboxIcon } from "@/components/icons";
import { ItemRow, ItemRowSkeleton } from "@/components/item-row";
import { TeachMe, suggestionLabel } from "@/components/source-selector";
import { ErrorState } from "@/components/states";
import { TopicEditor } from "@/components/topic-editor";
import { Button, LiveStatus, StatePanel } from "@/components/ui";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ItemSummary, Topic, TopicItemPage } from "@/lib/api/types";
import { plural } from "@/lib/format";

const RENDER_CAP = 200;

export default function TopicPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const router = useRouter();
  const [page, reload] = useResource<TopicItemPage>(id ? (c) => c.listTopicItems(id) : null, [id]);
  // Edits and further pages apply to the loaded topic only.
  const [renamed, setRenamed] = useState<Topic | null>(null);
  const [more, setMore] = useState<{ id: string; items: ItemSummary[]; cursor: string | null } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreFailed, setMoreFailed] = useState(false);
  const [deleted, setDeleted] = useState<number | null>(null);

  const data = page.status === "ready" ? page.data : null;
  const topic = renamed && renamed.id === data?.topic.id ? renamed : data?.topic ?? null;
  const extra = more && more.id === id ? more : null;
  const items = data ? [...data.items, ...(extra?.items ?? [])].slice(0, RENDER_CAP) : [];
  const cursor = extra ? extra.cursor : data?.next_cursor ?? null;

  async function loadMore() {
    if (!api || !id || !cursor || loadingMore) return;
    setLoadingMore(true);
    setMoreFailed(false);
    try {
      const next = await api.listTopicItems(id, cursor);
      setMore({ id, items: [...(extra?.items ?? []), ...next.items], cursor: next.next_cursor });
    } catch (failure) {
      setMoreFailed(asApiError(failure).code !== "not_found");
    } finally {
      setLoadingMore(false);
    }
  }

  const uiState = deleted !== null ? "deleted" : !id ? "not-found" : page.status === "error"
    ? (page.error.code === "not_found" ? "not-found" : "error") : !data ? "loading" : data.total ? "ready" : "empty";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/home" prefetch={false} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Home
      </Link>
      {deleted !== null ? (
        <StatePanel icon={<InboxIcon />} title="Topic removed"
          action={<Link href="/home" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Back to Home</Link>}>
          {plural(deleted, "item")} no longer {deleted === 1 ? "has" : "have"} this topic. The items themselves are kept.
        </StatePanel>
      ) : uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Topic not found">This topic does not exist, was merged or removed, or is not part of your library.</StatePanel>
      ) : page.status === "error" ? (
        <ErrorState error={page.error} onRetry={reload} />
      ) : !data || !topic ? (
        <>
          <LiveStatus>Loading topic…</LiveStatus>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
        </>
      ) : (
        <div className="grid gap-8 xl:grid-cols-3">
          <section aria-labelledby="topic-title" className="flex min-w-0 flex-col gap-4 xl:col-span-2">
            <header className="flex flex-col gap-2">
              <p className="text-sm text-ink-3">Topic</p>
              <h1 id="topic-title" className="font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{topic.name}</h1>
              <LiveStatus>{plural(data.total, "item")} in this topic, from your choices or AI suggestions.</LiveStatus>
            </header>
            {items.length ? (
              <>
                <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{items.map((item) => <ItemRow key={item.id} item={item} />)}</ul>
                {items.length >= RENDER_CAP && cursor ? <p className="text-base text-ink-2">Showing the first {RENDER_CAP} items.</p>
                  : cursor ? <Button onClick={loadMore} busy={loadingMore} className="self-center">{loadingMore ? "Loading…" : "Load more"}</Button> : null}
                {moreFailed ? <p role="alert" className="text-base text-danger">More items could not be loaded. Try again.</p> : null}
              </>
            ) : <p className="text-base text-ink-2">No items in your library currently have this topic.</p>}
          </section>
          <aside aria-label="Topic actions" className="flex min-w-0 flex-col gap-6">
            {items.length ? (
              <TeachMe defaultTitle={`Learn: ${topic.name}`} label="Teach me from this topic…"
                suggestions={items.filter((i) => !i.removed).map((i) => ({ id: i.id, label: suggestionLabel(i), metadataOnly: i.body_state === "metadata_only" }))} />
            ) : null}
            <TopicEditor key={topic.id} topic={topic} onRenamed={setRenamed}
              onMerged={(target) => router.replace(`/topics/${target.id}`)} onDeleted={setDeleted} />
          </aside>
        </div>
      )}
    </div>
  );
}
