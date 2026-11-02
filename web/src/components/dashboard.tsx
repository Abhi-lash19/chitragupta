"use client";
// Knowledge dashboard (plan M2 "UI"): shelves appear only when the server returns data for them; an empty
// shelf is never padded or shown. Library ("/") stays the full list; Home is for picking up and exploring.
import Link from "next/link";
import { useResource } from "@/lib/api/provider";
import type { Dashboard, ItemSummary, Shelf } from "@/lib/api/types";
import { formatCount, labelFor, CATEGORY_LABELS } from "@/lib/format";
import { HomeIcon } from "./icons";
import { ItemRow, ItemRowSkeleton } from "./item-row";
import { ErrorState } from "./states";
import { LibraryMapHome } from "./library-map";
import { LiveStatus, PageHeader, StatePanel } from "./ui";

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

function LinkShelf({ id, title, description, links }: { id: string; title: string; description: string; links: { href: string; label: string; count: number }[] }) {
  if (!links.length) return null;
  return (
    <section aria-labelledby={id} data-shelf={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="font-serif text-xl font-semibold text-ink">{title}</h2>
        <p className="text-base text-ink-2">{description}</p>
      </div>
      <ul className="flex flex-wrap gap-2">
        {links.map((link) => (
          <li key={link.href}>
            <Link href={link.href} prefetch={false}
              className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-surface px-4 text-base font-medium text-ink hover:border-control">
              <span className="wrap-anywhere">{link.label}</span>
              <span className="text-sm text-ink-3">{formatCount(link.count)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

function renderShelf(shelf: Shelf, items: Map<string, ItemSummary>) {
  switch (shelf.kind) {
    case "recent":
      return <ItemShelf key="recent" id="shelf-recent" title="Recently added" description="The newest items in your library." ids={shelf.item_ids} items={items} />;
    case "resume":
      return <ItemShelf key="resume" id="shelf-resume" title="Continue" description="Items you marked as in progress." ids={shelf.item_ids} items={items} />;
    case "categories":
      return <LinkShelf key="categories" id="shelf-categories" title="Categories" description="Broad categories, from your choices or AI suggestions."
        links={shelf.categories.filter((c) => c.item_count > 0).map((c) => ({ href: `/?category=${c.id}`, label: labelFor(CATEGORY_LABELS, c.id), count: c.item_count }))} />;
    case "topics":
      return <LinkShelf key="topics" id="shelf-topics" title="Topics" description="Your most used topics. Open one to rename, merge or remove it."
        links={shelf.topics.filter((t) => t.item_count > 0).map((t) => ({ href: `/topics/${t.id}`, label: t.name, count: t.item_count }))} />;
    default:
      return null;
  }
}

export function HomeDashboard() {
  const [dashboard, reload] = useResource<Dashboard>((c) => c.getDashboard(), []);
  const uiState = dashboard.status === "loading" ? "loading" : dashboard.status === "error" ? "error"
    : dashboard.data.shelves.length ? "ready" : "empty";
  const items = new Map(dashboard.status === "ready" ? dashboard.data.items.map((item) => [item.id, item]) : []);
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-8">
      <PageHeader title="Home" description="Your library organized by topic. Browse categories, search by words or meaning, and pick up where you left off." />
      {dashboard.status === "loading" ? (
        <>
          <LiveStatus>Loading your dashboard…</LiveStatus>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
        </>
      ) : dashboard.status === "error" ? (
        <ErrorState error={dashboard.error} onRetry={reload} />
      ) : !dashboard.data.shelves.length ? (
        <StatePanel icon={<HomeIcon />} title="Nothing to show yet"
          action={<Link href="/import" prefetch={false} className={`${ACTION} bg-accent text-on-accent hover:bg-accent-strong`}>Import an export</Link>}>
          Shelves appear here once your library has items, categories or topics.
        </StatePanel>
      ) : (
        <>
          <LibraryMapHome />
          {dashboard.data.shelves.map((shelf) => renderShelf(shelf, items))}
        </>
      )}
    </div>
  );
}
