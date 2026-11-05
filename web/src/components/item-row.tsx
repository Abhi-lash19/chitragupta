// One library result: a balanced original-text card. Text renders as escaped plain text; cards in a row
// share one height, with the text clamped and the badges aligned along the bottom edge.
import Link from "next/link";
import type { ReactNode } from "react";
import type { ItemSummary } from "@/lib/api/types";
import { INTENT_LABELS, WORKFLOW_LABELS, formatDate, plural } from "@/lib/format";
import { CardImages } from "./post-images";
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

/** A decorative monogram stands in for avatars, which are never loaded. */
export function Monogram({ name }: { name: string | null }) {
  const initial = Array.from((name ?? "").trim())[0]?.toLocaleUpperCase("en-US") ?? "?";
  return (
    <span aria-hidden="true" className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent-soft font-serif text-base font-semibold text-accent-strong">
      {initial}
    </span>
  );
}

/** Where an item opens: a saved post's page or a starred repository's page. */
export function itemHref(item: Pick<ItemSummary, "id" | "source">): string {
  return item.source === "github" ? `/github/${item.id}` : `/items/${item.id}`;
}

/** A starred GitHub repository: its name, description, language, stars and whether it is still starred. */
function RepoRow({ item, passage }: { item: ItemSummary; passage?: ReactNode }) {
  const repo = item.repo!;
  return (
    <li className="flex list-none">
      <Link href={itemHref(item)} prefetch={false} data-source="github"
        className="group flex w-full min-w-0 flex-col gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md sm:p-5">
        <div className="flex items-start gap-3">
          <Monogram name={repo.full_name} />
          <div className="flex min-w-0 flex-1 flex-col">
            <h3 className="font-semibold text-ink wrap-anywhere group-hover:text-accent-strong">{item.user_title ?? repo.full_name}</h3>
            <p className="text-sm text-ink-3 wrap-anywhere">
              <span>GitHub repository · </span>
              <span>{repo.starred_at ? `starred ${formatDate(repo.starred_at)}` : "starred"}</span>
            </p>
          </div>
        </div>
        {item.excerpt ? <p dir="auto" className="bidi-isolate line-clamp-4 text-base leading-relaxed text-ink wrap-anywhere">{item.excerpt}</p>
          : <p className="rounded-md border border-dashed border-control bg-canvas p-3 text-base text-ink-2">No description or README.</p>}
        {passage}
        <div className="mt-auto flex flex-wrap gap-1.5 pt-1">
          <Badge tone="accent">GitHub</Badge>
          {repo.language ? <Badge>{repo.language}</Badge> : null}
          {repo.stargazers !== null ? <Badge>{`★ ${repo.stargazers.toLocaleString("en-US")}`}</Badge> : null}
          {repo.readme_state !== "present" ? <Badge>No README</Badge> : null}
          {!repo.starred ? <Badge tone="warn">No longer starred</Badge> : null}
          {repo.archived ? <Badge>Archived</Badge> : null}
        </div>
      </Link>
    </li>
  );
}

/** `passage`: extra text under the excerpt (Home search: the best matching paragraph inside the item). */
export function ItemRow({ item, passage }: { item: ItemSummary; passage?: ReactNode }) {
  if (item.source === "github" && item.repo) return <RepoRow item={item} passage={passage} />;
  const author = item.author_label ?? "Unknown author";
  const extras = [item.link_count ? plural(item.link_count, "link") : null, item.media_count ? plural(item.media_count, "media file", "media files") : null].filter(Boolean);
  return (
    <li className="flex list-none">
      <Link href={`/items/${item.id}`} prefetch={false}
        className="group flex w-full min-w-0 flex-col gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md sm:p-5">
        <div className="flex items-start gap-3">
          <Monogram name={item.author_label} />
          <div className="flex min-w-0 flex-1 flex-col">
            <h3 className="font-semibold text-ink wrap-anywhere group-hover:text-accent-strong">{item.user_title ?? author}</h3>
            <p className="text-sm text-ink-3 wrap-anywhere">
              {item.user_title ? <span>{author} · </span> : null}
              {item.author_handle ? <span>@{item.author_handle} · </span> : null}
              <span>{item.published_at ? formatDate(item.published_at) : "Unknown date"}</span>
            </p>
          </div>
        </div>
        {item.body_state === "metadata_only" ? (
          <p className="rounded-md border border-dashed border-control bg-canvas p-3 text-base text-ink-2">No text was captured for this item. Only its metadata is available.</p>
        ) : (
          <p dir="auto" className="bidi-isolate line-clamp-6 font-serif text-base leading-relaxed text-ink wrap-anywhere">{item.excerpt}</p>
        )}
        {passage}
        <CardImages media={item.media} />
        <div className="mt-auto flex flex-col gap-2 pt-1">
          <ItemBadges item={item} />
          {extras.length ? <p className="text-sm text-ink-3">{extras.join(" · ")}</p> : null}
        </div>
      </Link>
    </li>
  );
}

export function ItemRowSkeleton() {
  return (
    <li aria-hidden="true" className="flex list-none flex-col gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm sm:p-5">
      <div className="flex items-center gap-3"><div className="size-9 rounded-full bg-subtle" /><div className="flex flex-1 flex-col gap-1.5"><div className="h-5 w-40 rounded-md bg-subtle" /><div className="h-4 w-28 rounded-md bg-subtle" /></div></div>
      <div className="h-5 w-full rounded-md bg-subtle" />
      <div className="h-5 w-11/12 rounded-md bg-subtle" />
      <div className="h-5 w-3/4 rounded-md bg-subtle" />
      <div className="mt-1 flex gap-1.5"><div className="h-6 w-20 rounded-full bg-subtle" /><div className="h-6 w-16 rounded-full bg-subtle" /></div>
    </li>
  );
}
