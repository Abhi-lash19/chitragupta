"use client";
// Topic-first Home (library map): category cards with counts, nested browsing, search over words and
// meaning, the review inbox and the background organizer's progress. Organizing runs on the server; this
// page only starts it and polls its status (bounded polling, I10).
import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { LibraryMap, MapNode, MapSearch, MapStatus } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";
import { usePolling } from "@/lib/polling";
import { InboxIcon, SearchIcon, SparkIcon } from "./icons";
import { ItemRow } from "./item-row";
import { Badge, Button, Card, LiveStatus, SectionTitle, SelectField } from "./ui";

export const ISSUE_TEXT: Record<string, string> = {
  embeddings_unavailable: "The local embedding library is not installed in this environment (see docs/library-map.md).",
  embedding_model_missing: "The local embedding model is not downloaded yet (see docs/library-map.md).",
  embedding_model_mismatch: "The local embedding model files do not match the pinned version. Download them again.",
  library_map_unavailable: "The topic map runs only with the local library.",
  learn_disabled: "Sarvam is turned off. Start the app with Learn enabled to let Sarvam decide.",
  learn_key_missing: "Add your Sarvam API key to the local key file (see docs/learn.md).",
  learn_retention_unconfirmed: "Confirm Sarvam's zero data retention in the local key file (see docs/learn.md).",
  learn_key_file_invalid: "The local key file could not be read (see docs/learn.md).",
  budget_exhausted: "The shared Sarvam allowance has no room left for this.",
  job_budget_reached: "Stopped at the spending limit you set.",
};

export const REASON_TEXT: Record<string, string> = {
  keyword_and_meaning: "keyword and meaning", clear_meaning: "clear meaning", github_link: "GitHub link",
  keyword: "keyword", like_confirmed: "like a post you placed", sarvam: "Sarvam", owner: "you", candidate: "suggestion",
};

export const ORIGIN_TEXT: Record<string, string> = { auto: "Auto", sarvam: "Sarvam", manual: "You" };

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
  const active = Boolean(status?.job && (status.job.state === "queued" || status.job.state === "running"));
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

function JobLine({ status }: { status: MapStatus }) {
  const job = status.job;
  if (!job) return null;
  const what = job.kind === "organize" ? "Organizing" : "Sarvam is deciding";
  if (job.state === "queued" || job.state === "running") {
    const pct = job.total ? Math.round((100 * job.done) / job.total) : 0;
    return (
      <div className="flex flex-col gap-2" data-testid="map-job" data-job-state={job.state}>
        <LiveStatus>{what}: {job.done} of {plural(job.total, "post")} done.</LiveStatus>
        <div className="h-2 w-full overflow-hidden rounded-full bg-subtle" role="progressbar" aria-label={what}
          aria-valuemin={0} aria-valuemax={job.total || 1} aria-valuenow={job.done}>
          <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
        </div>
      </div>
    );
  }
  const text = job.state === "done"
    ? `${job.kind === "organize" ? "Last organized" : "Sarvam decided"}: ${plural(job.done, "post")} (${job.placed} placed${job.kind === "organize" ? `, ${job.review} for review, ${job.unsorted} unsorted` : `, ${job.unsorted} fit nothing`})${job.kind === "decide" ? `, cost ${rupees(job.spent_micros)}` : ""}.`
    : job.state === "cancelled" ? "The last run was stopped." : "The last run did not finish.";
  return (
    <p className="text-sm text-ink-2" data-testid="map-job" data-job-state={job.state}>
      {text}{job.error && ISSUE_TEXT[job.error] ? ` ${ISSUE_TEXT[job.error]}` : ""}
    </p>
  );
}

export function OrganizePanel({ status, onStatus, onFinished }: { status: MapStatus; onStatus: (s: MapStatus) => void; onFinished?: () => void }) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const running = Boolean(status.job && (status.job.state === "queued" || status.job.state === "running"));
  const issue = status.setup.embeddings_issue;

  async function run(action: () => Promise<MapStatus>) {
    setBusy(true);
    setError(null);
    try {
      onStatus(await action());
    } catch (failure) {
      setError(asApiError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="organize-heading" className="flex flex-col gap-3" data-testid="organize-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SectionTitle id="organize-heading">Organizing</SectionTitle>
        <span className="text-sm text-ink-2">{formatCount(status.organized_items)} of {plural(status.total_items, "post")} organized</span>
      </div>
      <p className="text-base text-ink-2">
        New imports are organized automatically on this computer. Nothing leaves it unless you ask Sarvam to decide.
        {status.pending_items ? ` ${plural(status.pending_items, "post")} not organized yet.` : ""}
      </p>
      {issue ? <p role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink">{ISSUE_TEXT[issue] ?? issue}</p> : null}
      <JobLine status={status} />
      {error ? <p role="alert" className="text-base text-danger">{ISSUE_TEXT[error.code] ?? "That did not work. Try again."}</p> : null}
      <div className="flex flex-wrap gap-3">
        {running && status.job ? (
          <Button onClick={() => run(() => api!.cancelMapJob(status.job!.id))} busy={busy}>Stop</Button>
        ) : (
          <Button variant="primary" disabled={Boolean(issue) || !api} busy={busy}
            onClick={() => run(async () => { const s = await api!.organizeLibrary(); onFinished?.(); return s; })}>
            <SparkIcon /> Organize library
          </Button>
        )}
      </div>
    </Card>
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
              <Link href={`/home/map/${t.id}`} prefetch={false}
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
          {result.items.map((entry) => <ItemRow key={entry.item.id} item={entry.item} />)}
        </ul>
      ) : <p className="text-base text-ink-2">No posts match.</p>}
    </section>
  );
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
            <Link href={`/home/map/${node.id}`} prefetch={false} className="inline-flex min-h-11 items-center hover:underline">{node.name}</Link>
          </h3>
          <Badge tone={node.item_count ? "accent" : "neutral"}>{plural(node.item_count, "post")}</Badge>
        </div>
        {node.description ? <p className="text-base text-ink-2">{node.description}</p> : null}
        {topics.length ? (
          <ul aria-label={`Topics in ${node.name}`} className="flex flex-wrap gap-2">
            {topics.map((t) => (
              <li key={t.id}>
                <Link href={`/home/map/${t.id}`} prefetch={false}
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

/** The topic-first part of Home. Renders nothing when the library is empty (the page shows its own state). */
export function LibraryMapHome() {
  const api = useApi();
  const [map, reloadMap] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const { status, set, reload } = useMapStatus();
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState<{ q: string; result?: MapSearch; error?: ApiError } | null>(null);
  const [sort, setSort] = useState<Sort>("count");
  const [seenDone, setSeenDone] = useState<string | null>(null);

  // When a job finishes, refresh the tree once so counts follow.
  const finished = status?.job && !["queued", "running"].includes(status.job.state) ? status.job.id + status.job.updated_at : null;
  if (finished && finished !== seenDone) {
    setSeenDone(finished);
    if (seenDone !== null) reloadMap();
  }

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

  if (map.status === "error") {
    if (map.error.code === "library_map_unavailable") return null;
    return <p role="alert" className="text-base text-danger" data-testid="map-error">The topic map could not be loaded.</p>;
  }
  if (map.status === "loading" || !status) return <LiveStatus>Loading your topics…</LiveStatus>;
  const data = map.data;
  if (!data.total_items) return null;
  const categories = sortNodes(data.categories, sort);

  return (
    <div className="flex flex-col gap-6" data-testid="library-map" data-map-state={data.seeded ? "seeded" : "new"}>
      <form role="search" onSubmit={submit} className="flex min-w-0 gap-2">
        <label htmlFor="map-search" className="sr-only">Search topics and posts</label>
        <div className="relative min-w-0 flex-1">
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-3" />
          <input id="map-search" type="search" value={draft} maxLength={256} placeholder="Search topics and posts by words or meaning"
            onChange={(e) => setDraft(e.target.value)}
            className="min-h-11 w-full rounded-md border border-control bg-surface pl-10 pr-3 text-base text-ink placeholder:text-ink-3" />
        </div>
        <Button type="submit" variant="primary">Search</Button>
        {search ? <Button variant="ghost" onClick={() => { setSearch(null); setDraft(""); }}>Clear</Button> : null}
      </form>
      {search ? (search.result ? <SearchResults result={search.result} />
        : search.error ? <p role="alert" className="text-base text-danger">{search.error.code === "invalid_search_query" ? "Try fewer or simpler words." : "Search did not work. Try again."}</p>
        : <LiveStatus>Searching…</LiveStatus>) : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <OrganizePanel status={status} onStatus={set} onFinished={reload} />
        <Card aria-labelledby="review-heading" className="flex flex-col gap-3" data-testid="review-card">
          <SectionTitle id="review-heading">Review</SectionTitle>
          <p className="text-base text-ink-2">
            {data.review_count ? `${plural(data.review_count, "post")} need a topic: pick one, or let Sarvam decide.` : "Nothing is waiting for review."}
            {data.unsorted_count ? ` ${plural(data.unsorted_count, "post")} fit no topic.` : ""}
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/home/review" prefetch={false}
              className="inline-flex min-h-11 items-center gap-2 rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">
              <InboxIcon /> Open review{data.review_count ? ` (${formatCount(data.review_count)})` : ""}
            </Link>
            {data.unsorted_count ? (
              <Link href="/home/review?status=unsorted" prefetch={false}
                className="inline-flex min-h-11 items-center rounded-md border border-control px-4 font-medium text-ink hover:bg-subtle">
                Unsorted ({formatCount(data.unsorted_count)})
              </Link>
            ) : null}
          </div>
        </Card>
      </div>

      {data.seeded ? (
        <section aria-labelledby="categories-heading" className="flex flex-col gap-3">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 id="categories-heading" className="font-serif text-xl font-semibold text-ink">Browse by topic</h2>
              <p className="text-base text-ink-2">{formatCount(data.placed_items)} of {plural(data.total_items, "post")} placed. Open a category or topic to see its posts.</p>
            </div>
            <div className="w-48">
              <SelectField label="Sort categories" value={sort} onChange={(e) => setSort(e.target.value as Sort)}
                options={[["count", "Most posts"], ["name", "A to Z"], ["original", "Default order"]]} />
            </div>
          </div>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="category-cards">
            {categories.map((c) => <CategoryCard key={c.id} node={c} sort={sort} />)}
          </ul>
        </section>
      ) : null}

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
