"use client";
// Related items (plan M2): at most ten, each with the exact shared reason the server found (a topic or the
// same source author). Nothing here claims semantic similarity. Loaded lazily by the item page.
import Link from "next/link";
import { useResource } from "@/lib/api/provider";
import type { RelatedItem, RelatedList } from "@/lib/api/types";
import { Button, Card, SectionTitle, Skeleton } from "./ui";

function reasonText(reason: RelatedItem["reasons"][number]): string {
  return reason.kind === "shared_topic" ? `Shared topic: ${reason.topic}` : `Same author: @${reason.author_handle}`;
}

export default function RelatedItems({ itemId }: { itemId: string }) {
  const [related, reload] = useResource<RelatedList>((c) => c.listRelatedItems(itemId), [itemId]);
  return (
    <Card aria-labelledby="related-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <SectionTitle id="related-heading">Related items</SectionTitle>
        <p className="text-sm text-ink-3">Items that share a topic or author with this one. Each shows why it is listed.</p>
      </div>
      {related.status === "loading" ? <Skeleton className="h-24" />
        : related.status === "error" ? (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-base text-danger">Related items could not be loaded.</p>
            <Button onClick={reload}>Try again</Button>
          </div>
        ) : related.data.related.length === 0 ? (
          <p className="text-base text-ink-2">No related items yet. Items appear here when they share a topic or an author with this one.</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {related.data.related.slice(0, 10).map(({ item, reasons }) => (
              <li key={item.id} className="flex flex-col gap-1.5 rounded-md bg-canvas p-3">
                <Link href={`/items/${item.id}`} prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere">
                  {item.user_title ?? item.author_label ?? "Unknown author"}
                </Link>
                {item.body_state === "text_present" ? <p dir="auto" className="bidi-isolate line-clamp-2 text-base text-ink-2 wrap-anywhere">{item.excerpt}</p> : null}
                <ul className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-ink-3" aria-label="Why it is related">
                  {reasons.map((reason) => <li key={reasonText(reason)}>{reasonText(reason)}</li>)}
                </ul>
              </li>
            ))}
          </ul>
        )}
    </Card>
  );
}
