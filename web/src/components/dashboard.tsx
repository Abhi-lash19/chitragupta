"use client";
// Home: Browse by topic first (library map), then Review and the supporting shelves (Recently added,
// Continue). Shelves appear only when the server returns data for them; an empty shelf is never padded or
// shown. Every saved post is also listed under All posts (/library). The Knowledge card (D-78) shows at most three
// open discoveries and is the phone's way into Knowledge (the phone navigation has no room for it).
import Link from "next/link";
import { useResource } from "@/lib/api/provider";
import type { Dashboard, ItemSummary, Shelf } from "@/lib/api/types";
import { HomeIcon } from "./icons";
import { ItemRow, ItemRowSkeleton } from "./item-row";
import { Discoveries } from "./discoveries";
import { ErrorState } from "./states";
import { LibraryMapHome } from "./library-map";
import { Card, LiveStatus, PageHeader, SectionTitle, StatePanel } from "./ui";

const ACTION = "inline-flex min-h-11 items-center rounded-md px-4 font-medium";

function ItemShelf({ id, title, description, ids, items }: { id: string; title: string; description: string; ids: string[]; items: Map<string, ItemSummary> }) {
  const shown = ids.map((itemId) => items.get(itemId)).filter((item): item is ItemSummary => Boolean(item));
  if (!shown.length) return null;
  return (
    <section aria-labelledby={id} data-shelf={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="font-serif text-xl font-semibold text-ink">{title}</h2>
        <p className="text-base text-ink-2">{description}</p>
      </div>
      <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {shown.map((item) => <ItemRow key={item.id} item={item} />)}
      </ul>
    </section>
  );
}

/** Supporting shelves only: categories and topics are browsed through the topic map above them. */
function renderShelf(shelf: Shelf, items: Map<string, ItemSummary>) {
  switch (shelf.kind) {
    case "recent":
      return <ItemShelf key="recent" id="shelf-recent" title="Recently added" description="The newest posts you saved." ids={shelf.item_ids} items={items} />;
    case "resume":
      return <ItemShelf key="resume" id="shelf-resume" title="Continue" description="Posts you marked as in progress." ids={shelf.item_ids} items={items} />;
    default:
      return null;
  }
}

/** Knowledge on Home: up to three open discoveries (nothing when the graph cannot be read) and the way in. */
function KnowledgeCard() {
  return (
    <Card aria-labelledby="home-knowledge-heading" className="flex flex-col gap-3" data-testid="home-knowledge">
      <SectionTitle id="home-knowledge-heading">Knowledge</SectionTitle>
      <p className="text-base text-ink-2">Concepts in what you saved, how they connect, and what to learn next.</p>
      <Discoveries limit={3} quiet />
      <Link href="/knowledge" prefetch={false} className={`${ACTION} self-start border border-control bg-surface text-ink hover:bg-subtle`}>Open Knowledge</Link>
    </Card>
  );
}

export function HomeDashboard() {
  const [dashboard, reload] = useResource<Dashboard>((c) => c.getDashboard(), []);
  const uiState = dashboard.status === "loading" ? "loading" : dashboard.status === "error" ? "error"
    : dashboard.data.shelves.length ? "ready" : "empty";
  const items = new Map(dashboard.status === "ready" ? dashboard.data.items.map((item) => [item.id, item]) : []);
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-8">
      <PageHeader title="Home" description="Your saved posts, sorted into topics. Pick a topic to explore, or search by words or meaning." />
      {dashboard.status === "loading" ? (
        <>
          <LiveStatus>Loading your library…</LiveStatus>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
        </>
      ) : dashboard.status === "error" ? (
        <ErrorState error={dashboard.error} onRetry={reload} />
      ) : !dashboard.data.shelves.length ? (
        // No posts yet: starred GitHub repositories may still fill the topics.
        <LibraryMapHome empty={
          <StatePanel icon={<HomeIcon />} title="Nothing here yet"
            action={<Link href="/import" prefetch={false} className={`${ACTION} bg-accent text-on-accent hover:bg-accent-strong`}>Import your bookmarks</Link>}>
            Import your saved posts, or sync your GitHub Stars, and they are sorted into topics automatically.
          </StatePanel>} />
      ) : (
        <LibraryMapHome>
          <KnowledgeCard />
          {dashboard.data.shelves.map((shelf) => renderShelf(shelf, items))}
        </LibraryMapHome>
      )}
    </div>
  );
}
