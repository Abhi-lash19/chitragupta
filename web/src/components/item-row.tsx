// One library result: a card on phones, a dense row from tablet width. Text renders as escaped plain text.
import Link from "next/link";
import type { ItemSummary } from "@/lib/api/types";
import { INTENT_LABELS, WORKFLOW_LABELS, formatDate } from "@/lib/format";
import { Badge } from "./ui";

export function ItemBadges({ item }: { item: Pick<ItemSummary, "body_state" | "conflict_count" | "possible_truncation" | "intent" | "workflow_state" | "removed"> }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {item.removed ? <Badge tone="danger">Removed</Badge> : null}
      {item.body_state === "metadata_only" ? <Badge>Metadata only</Badge> : null}
      {item.conflict_count > 0 ? <Badge tone="warn">{item.conflict_count === 1 ? "1 conflict" : `${item.conflict_count} conflicts`}</Badge> : null}
      {item.possible_truncation ? <Badge>Possibly truncated</Badge> : null}
      {item.intent ? <Badge tone="accent">{INTENT_LABELS[item.intent]}</Badge> : null}
      {item.workflow_state !== "inbox" ? <Badge>{WORKFLOW_LABELS[item.workflow_state]}</Badge> : null}
    </div>
  );
}

export function ItemRow({ item }: { item: ItemSummary }) {
  const title = item.user_title ?? item.author_label ?? "Unknown author";
  return (
    <li className="list-none md:py-1">
      <Link href={`/items/${item.id}`} prefetch={false}
        className="group flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control md:rounded-md md:border-0 md:px-4 md:py-3 md:shadow-none md:hover:bg-canvas">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <p className="min-w-0 wrap-anywhere">
            <span className="font-semibold text-ink group-hover:text-accent-strong">{title}</span>
            {item.author_handle ? <span className="ml-2 text-sm text-ink-3">@{item.author_handle}</span> : null}
          </p>
          <p className="shrink-0 text-sm text-ink-3">{item.published_at ? formatDate(item.published_at) : "Unknown date"}</p>
        </div>
        {item.body_state === "metadata_only" ? (
          <p className="text-base text-ink-3">No text was captured for this item. Only its metadata is available.</p>
        ) : (
          <p dir="auto" className="bidi-isolate line-clamp-3 text-base text-ink-2 wrap-anywhere md:line-clamp-2">{item.excerpt}</p>
        )}
        <ItemBadges item={item} />
      </Link>
    </li>
  );
}

export function ItemRowSkeleton() {
  return (
    <li aria-hidden="true" className="list-none rounded-lg border border-line bg-surface p-4 md:rounded-none md:border-0 md:px-4 md:py-4">
      <div className="flex justify-between gap-4"><div className="h-6 w-48 rounded-md bg-subtle" /><div className="h-5 w-20 rounded-md bg-subtle" /></div>
      <div className="mt-2 h-5 w-full rounded-md bg-subtle" />
      <div className="mt-1.5 h-5 w-3/4 rounded-md bg-subtle" />
      <div className="mt-2 flex gap-1.5"><div className="h-6 w-20 rounded-full bg-subtle" /><div className="h-6 w-16 rounded-full bg-subtle" /></div>
    </li>
  );
}
