"use client";
// Topic-first Home (library map): category cards with counts, nested browsing, search over words and
// meaning, the review inbox and the background organizer's progress. Organizing starts on its own on the
// server; this page only shows its progress (bounded polling, I10).
import Link from "next/link";
import { useCallback, useState, type FormEvent, type ReactNode } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { LibraryMap, MapNode, MapSearch, MapStatus, SearchPassage } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";
import { usePolling } from "@/lib/polling";
import { InboxIcon, SearchIcon } from "./icons";
import { ItemRow } from "./item-row";
import { Badge, Button, Card, LiveStatus, SectionTitle, SelectField } from "./ui";

export const ISSUE_TEXT: Record<string, string> = {
  embeddings_unavailable: "Automatic topics are not set up on this computer yet (see docs/library-map.md).",
  embedding_model_missing: "Automatic topics need their local model, which is not downloaded yet (see docs/library-map.md).",
  embedding_model_mismatch: "The local model for automatic topics is damaged. Download it again (see docs/library-map.md).",
  library_map_unavailable: "The topic map runs only with the local library.",
  learn_disabled: "Sarvam is turned off. Start the app with Learn enabled to let Sarvam decide.",
  learn_key_missing: "Add your Sarvam API key to the local key file (see docs/learn.md).",
  learn_retention_unconfirmed: "Confirm Sarvam's zero data retention in the local key file (see docs/learn.md).",
  learn_key_file_invalid: "The local key file could not be read (see docs/learn.md).",
  learn_training_unconfirmed: "Add SARVAM_TRAINING=opted_out to the local key file to confirm the training opt-out (see docs/learn.md, step 2).",
  budget_exhausted: "The shared Sarvam allowance has no room left for this.",
  job_budget_reached: "Stopped at the spending limit you set.",
};

export const REASON_TEXT: Record<string, string> = {
  keyword_and_meaning: "keyword and meaning", clear_meaning: "clear meaning", github_link: "GitHub link",
  keyword: "keyword", like_confirmed: "like a post you placed", sarvam: "Sarvam", owner: "you", candidate: "suggestion",
};

export const ORIGIN_TEXT: Record<string, string> = { auto: "Auto", sarvam: "Sarvam", manual: "You" };

/** A topic of the map opens its own page (items sorted by newest, its subtopics and controls). */
export const topicHref = (id: string) => `/home/map/${id}`;

export function rupees(micros: number): string {
  return `₹${(micros / 1_000_000).toFixed(2)}`;
}

/** Every node as a picker option, labelled with its full path ("Category › Topic › Subtopic"). */
export function nodeOptions(categories: MapNode[]): [string, string][] {
  const out: [string, string][] = [];
  const walk = (node: MapNode, path: string[]) => {
    const here = [...path, node.name];
    out.push([node.id, here.join(" › ")]);
    node.children.forEach((child) => walk(child, here));
  };
  categories.forEach((c) => walk(c, []));
  return out;
}

/** Map status, polled while a job is queued or running. */
export function useMapStatus() {
  const api = useApi();
  const [loaded, reload] = useResource<MapStatus>((c) => c.getMapStatus(), []);
  const [latest, setLatest] = useState<MapStatus | null>(null);
  const status = latest ?? (loaded.status === "ready" ? loaded.data : null);
  const active = Boolean(status?.running || (status?.job && (status.job.state === "queued" || status.job.state === "running")));
  const tick = useCallback(async () => {
    if (!api) return false;
    try {
      setLatest(await api.getMapStatus());
      return true;
    } catch {
      return false;
    }
  }, [api]);
  const polling = usePolling(active, tick);
  return { status, error: loaded.status === "error" ? loaded.error : null, set: setLatest, reload, active, polling };
}

/** Organizing runs by itself on this computer; Home only says so while it is working or cannot run. */
function OrganizingNote({ status, paused, onRefresh }: { status: MapStatus; paused: boolean; onRefresh: () => void }) {
  const issue = status.setup.embeddings_issue;
  const job = status.job?.kind === "organize" ? status.job : null;
  // An open Sarvam job is not sorting. Without an open job the thread is about to sort only when posts are pending;
  // otherwise it is indexing (search, knowledge graph), which is not sorting and needs no note.
  const open = status.job?.state === "queued" || status.job?.state === "running";
  const working = open ? Boolean(job) : status.running && status.job?.kind !== "decide" && status.pending_items > 0;
  if (issue) {
    return <p role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink" data-testid="map-job">{ISSUE_TEXT[issue] ?? issue}</p>;
  }
  if (working) {
    const total = (open ? job?.total : 0) || status.pending_items;
    const done = job?.state === "running" ? job.done : 0;
    return (
      <div className="flex flex-col gap-2 rounded-md bg-subtle p-3" data-testid="map-job" data-job-state="running">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <LiveStatus>Sorting {total ? plural(total, "post") : "new posts"} into topics{total ? `: ${formatCount(done)} done` : ""}…</LiveStatus>
          {paused ? <Button variant="ghost" onClick={onRefresh}>Refresh</Button> : null}
        </div>
        {total ? (
          <div className="h-2 w-full overflow-hidden rounded-full bg-surface" role="progressbar" aria-label="Sorting posts into topics"
            aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
            <div className="h-full bg-accent" style={{ width: `${Math.round((100 * done) / total)}%` }} />
          </div>
        ) : null}
      </div>
    );
  }
  if (job?.state === "failed") {
    return <p className="text-sm text-ink-2" data-testid="map-job" data-job-state="failed">Sorting new posts paused after a problem. It tries again in a few minutes.</p>;
  }
  return null;
}

const PASSAGE_KIND: Record<string, string> = {
  post: "Matching paragraph", readme: "In the README", evidence: "From research evidence", report: "From an accepted research report",
  learn_answer: "From an earlier Learn answer", library_answer: "From an earlier Ask answer",
};

/** The best matching paragraph inside an item (S2): a README section or an earlier answer, with its heading. */
function Passage({ passage }: { passage: SearchPassage }) {
  return (
    <div className="flex flex-col gap-1 rounded-md bg-subtle p-3" data-testid="search-passage">
      <p className="text-sm text-ink-3">{PASSAGE_KIND[passage.kind] ?? passage.kind}{passage.heading ? ` · ${passage.heading}` : ""}</p>
      <p dir="auto" className="bidi-isolate line-clamp-4 text-base text-ink-2 wrap-anywhere">{passage.excerpt}</p>
    </div>
  );
}

function SearchResults({ result }: { result: MapSearch }) {
  return (
    <section aria-labelledby="map-search-heading" className="flex flex-col gap-3" data-testid="map-search-results">
      <h2 id="map-search-heading" className="font-serif text-xl font-semibold text-ink">Results for “{result.query}”</h2>
      {!result.meaning_used ? <p className="text-sm text-ink-2">Matching exact words only: the local model is not set up.</p> : null}
      {result.topics.length ? (
        <ul aria-label="Matching topics" className="flex flex-wrap gap-2">
          {result.topics.map((t) => (
            <li key={t.id}>
              <Link href={topicHref(t.id)} prefetch={false}
                className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-surface px-4 text-base font-medium text-ink hover:border-control">
                <span className="wrap-anywhere">{t.path.join(" › ")}</span>
                <span className="text-sm text-ink-3">{formatCount(t.item_count)}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {result.items.length ? (
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {result.items.map((entry) => <ItemRow key={entry.item.id} item={entry.item} passage={entry.passage ? <Passage passage={entry.passage} /> : undefined} />)}
        </ul>
      ) : <p className="text-base text-ink-2">No posts match.</p>}
      {result.research?.length ? (
        <div className="flex flex-col gap-2">
          <h3 className="font-serif text-lg font-semibold text-ink">Research</h3>
          <ul aria-label="Matching research" className="flex flex-col gap-2" data-testid="map-search-research">
            {result.research.map((hit, n) => (
              <li key={`${hit.session_id}-${n}`} className="flex flex-col gap-1 rounded-md border border-line bg-surface p-3">
                <Link href={`/research/${hit.session_id}`} prefetch={false}
                  className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere">
                  {hit.title || (hit.kind === "report" ? "Accepted research report" : "Research evidence")}
                </Link>
                <p className="text-sm text-ink-3">{PASSAGE_KIND[hit.kind] ?? hit.kind}</p>
                <p dir="auto" className="bidi-isolate line-clamp-3 text-base text-ink-2 wrap-anywhere">{hit.excerpt}</p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

/** Search over topics and saved items by words or meaning: the form and its results, placed by the caller. */
export function useMapSearch() {
  const api = useApi();
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState<{ q: string; result?: MapSearch; error?: ApiError } | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    const q = draft.trim().slice(0, 256);
    if (!q || !api) return;
    setSearch({ q });
    try {
      setSearch({ q, result: await api.searchMap(q) });
    } catch (failure) {
      setSearch({ q, error: asApiError(failure) });
    }
  }

  const form = (
    <form role="search" onSubmit={submit} className="flex w-full min-w-0 max-w-xl items-center gap-2">
      <label htmlFor="map-search" className="sr-only">Search topics and posts</label>
      <div className="relative min-w-0 flex-1">
        <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-3" />
        <input id="map-search" type="search" value={draft} maxLength={256} placeholder="Search topics and posts by words or meaning"
          onChange={(e) => setDraft(e.target.value)}
          className="min-h-13 w-full rounded-md border-2 border-edge bg-surface pl-10 pr-3 text-base text-ink shadow-sm placeholder:text-ink-3" />
      </div>
      <Button type="submit" variant="primary">Search</Button>
      {search ? <Button variant="ghost" onClick={() => { setSearch(null); setDraft(""); }}>Clear</Button> : null}
    </form>
  );
  const results = search ? (search.result ? <SearchResults result={search.result} />
    : search.error ? <p role="alert" className="text-base text-danger">{search.error.code === "invalid_search_query" ? "Try fewer or simpler words." : "Search did not work. Try again."}</p>
    : <LiveStatus>Searching…</LiveStatus>) : null;
  return { form, results, active: Boolean(search) };
}

type Sort = "count" | "name" | "original";

function sortNodes(nodes: MapNode[], sort: Sort): MapNode[] {
  if (sort === "original") return nodes;
  return [...nodes].sort((a, b) => sort === "count" ? b.item_count - a.item_count || a.name.localeCompare(b.name) : a.name.localeCompare(b.name));
}

function CategoryCard({ node, sort }: { node: MapNode; sort: Sort }) {
  const topics = sortNodes(node.children.filter((c) => c.item_count > 0), sort === "original" ? "count" : sort).slice(0, 6);
  const headingId = `category-${node.id}`;
  return (
    <li className="flex list-none">
      <Card as="article" aria-labelledby={headingId} className="flex w-full flex-col gap-3" data-category={node.name}>
        <div className="flex items-start justify-between gap-3">
          <h3 id={headingId} className="font-serif text-lg font-semibold text-ink">
            <Link href={topicHref(node.id)} prefetch={false} className="inline-flex min-h-11 items-center hover:underline">{node.name}</Link>
          </h3>
          <Badge tone={node.item_count ? "accent" : "neutral"}>{plural(node.item_count, "post")}</Badge>
        </div>
        {node.description ? <p className="text-base text-ink-2">{node.description}</p> : null}
        {topics.length ? (
          <ul aria-label={`Topics in ${node.name}`} className="flex flex-wrap gap-2">
            {topics.map((t) => (
              <li key={t.id}>
                <Link href={topicHref(t.id)} prefetch={false}
                  className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line px-3 text-sm font-medium text-ink hover:border-control">
                  <span className="wrap-anywhere">{t.name}</span><span className="text-ink-3">{formatCount(t.item_count)}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-ink-3">No posts here yet.</p>}
      </Card>
    </li>
  );
}

/**
 * The topic-first Home: search, Browse by topic (primary), then Review and the page's supporting sections
 * (`children`: Recently added, Continue). With no map (remote library), only the supporting sections show.
 */
export function LibraryMapHome({ children, empty }: { children?: ReactNode; empty?: ReactNode }) {
  const [map, reloadMap] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const { status, polling } = useMapStatus();
  const search = useMapSearch();
  const [sort, setSort] = useState<Sort>("count");
  const [seenDone, setSeenDone] = useState<string | null>(null);

  // When a job finishes, refresh the tree once so counts follow.
  const finished = status?.job && !["queued", "running"].includes(status.job.state) ? status.job.id + status.job.updated_at : null;
  if (finished && finished !== seenDone) {
    setSeenDone(finished);
    if (seenDone !== null) reloadMap();
  }

  if (map.status === "error") {
    if (map.error.code === "library_map_unavailable") return <>{children}{empty}</>;
    return <><p role="alert" className="text-base text-danger" data-testid="map-error">Your topics could not be loaded.</p>{children}{empty}</>;
  }
  if (map.status === "loading" || !status) return <LiveStatus>Loading your topics…</LiveStatus>;
  const data = map.data;
  if (!data.total_items) return <>{children}{empty}</>;
  const categories = sortNodes(data.categories, sort);

  return (
    <div className="flex flex-col gap-8" data-testid="library-map" data-map-state={data.seeded ? "seeded" : "new"}>
      {search.form}
      {search.results}

      <section aria-labelledby="categories-heading" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h2 id="categories-heading" className="font-serif text-2xl font-semibold text-ink">Browse by topic</h2>
            <p className="text-base text-ink-2">
              {formatCount(data.placed_items)} of {plural(data.total_items, "post")} sorted into topics.{" "}
              <Link href="/library?view=posts" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">See all posts</Link>
            </p>
          </div>
          {data.seeded ? (
            <div className="w-48">
              <SelectField label="Sort categories" value={sort} onChange={(e) => setSort(e.target.value as Sort)}
                options={[["count", "Most posts"], ["name", "A to Z"], ["original", "Default order"]]} />
            </div>
          ) : null}
        </div>
        <OrganizingNote status={status} paused={polling.state.phase === "idle"} onRefresh={() => { polling.resume(); reloadMap(); }} />
        {data.seeded ? (
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="category-cards">
            {categories.map((c) => <CategoryCard key={c.id} node={c} sort={sort} />)}
          </ul>
        ) : null}
      </section>

      {data.review_count || data.unsorted_count ? (
        <Card aria-labelledby="review-heading" className="flex flex-col gap-3" data-testid="review-card">
          <SectionTitle id="review-heading">Review</SectionTitle>
          <p className="text-base text-ink-2">
            {data.review_count ? `${plural(data.review_count, "post")} could fit more than one topic. Pick the right one.` : ""}
            {data.unsorted_count ? ` ${plural(data.unsorted_count, "post")} fit no topic yet.` : ""}
          </p>
          <div className="flex flex-wrap gap-3">
            {data.review_count ? (
              <Link href="/library?view=review" prefetch={false}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">
                <InboxIcon /> Review {formatCount(data.review_count)}
              </Link>
            ) : null}
            {data.unsorted_count ? (
              <Link href="/library?view=review&status=unsorted" prefetch={false}
                className="inline-flex min-h-11 items-center rounded-md border border-control px-4 font-medium text-ink hover:bg-subtle">
                Fits nothing ({formatCount(data.unsorted_count)})
              </Link>
            ) : null}
          </div>
        </Card>
      ) : null}

      {children}

      {data.your_topics.length ? (
        <section aria-labelledby="your-topics-heading" className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <h2 id="your-topics-heading" className="font-serif text-xl font-semibold text-ink">Your earlier topics</h2>
            <p className="text-base text-ink-2">Topics you named yourself (or from cards). They stay as they are.</p>
          </div>
          <ul className="flex flex-wrap gap-2">
            {data.your_topics.map((t) => (
              <li key={t.id}>
                <Link href={`/topics/${t.id}`} prefetch={false}
                  className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-surface px-4 text-base font-medium text-ink hover:border-control">
                  <span className="wrap-anywhere">{t.name}</span><span className="text-sm text-ink-3">{formatCount(t.item_count)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
