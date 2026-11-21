"use client";
// Saved (v2): every saved post and starred repository, in four views. Everything browses the topic map, Posts is the
// full list with search, filters and triage, GitHub Stars lists starred repositories with their sync state, and Review
// holds the posts the organizer could not place. The view is in the address (?view=), so each one can be linked.
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Dialog } from "@/components/dialog";
import { CloseIcon, FilterIcon, InboxIcon, SearchIcon } from "@/components/icons";
import { ItemRow, ItemRowSkeleton } from "@/components/item-row";
import { DEFAULT_FILTERS, LibraryFilters, activeFilterCount, type Filters } from "@/components/library-filters";
import { GitHubStars } from "@/components/github-stars";
import { LibraryMapHome } from "@/components/library-map";
import { ReviewInbox } from "@/components/review-inbox";
import { ErrorState } from "@/components/states";
import { Button, LiveStatus, PageHeader, StatePanel, Tabs, buttonClass, tabPanelProps } from "@/components/ui";
import type { ApiClient, ApiError } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ItemSummary, LibraryMap } from "@/lib/api/types";
import { CATEGORY_IDS, CATEGORY_LABELS, INTENT_LABELS, labelFor, plural } from "@/lib/format";

const PAGE_SIZE = 25;
const RENDER_CAP = 200;
const GRID = "grid grid-cols-1 gap-4 md:grid-cols-2";

type Status = "loading" | "ready" | "error";
type Results = { key: string; items: ItemSummary[]; total: number; cursor: string | null } | { key: string; error: ApiError };

const VIEWS: [Filters["workflow"], string][] = [[undefined, "All"], ["inbox", "Inbox"], ["in_progress", "In progress"], ["archived", "Archived"]];

/** Removable summaries of the active filters (the workflow view has its own control). */
function chips(filters: Filters): [string, Partial<Filters>][] {
  const result: [string, Partial<Filters>][] = [];
  if (filters.intent) result.push([filters.intent === "unset" ? "Intent not set" : `Intent: ${INTENT_LABELS[filters.intent]}`, { intent: undefined }]);
  if (filters.body_state) result.push([filters.body_state === "metadata_only" ? "Metadata only" : "With text", { body_state: undefined }]);
  if (filters.has_conflict !== undefined && filters.has_conflict !== null) result.push([filters.has_conflict ? "Has conflicts" : "No conflicts", { has_conflict: undefined }]);
  if (filters.topic) result.push([`Topic: ${filters.topic}`, { topic: undefined }]);
  if (filters.category) result.push([`Category: ${labelFor(CATEGORY_LABELS, filters.category)}`, { category: undefined }]);
  if (filters.label_origin) result.push([filters.label_origin === "manual" ? "Labels set by you" : "Labels from AI suggestions", { label_origin: undefined }]);
  if (filters.include_removed) result.push(["Including removed", { include_removed: false }]);
  if (filters.sort === "published_desc") result.push(["Newest published first", { sort: "imported_desc" }]);
  return result;
}

/** Discovery links (Home shelves, topic pages) open the library with one category or topic filter preset. */
function linkedFilters(params: Pick<URLSearchParams, "get">): Filters {
  const category = params.get("category");
  const topic = params.get("topic")?.trim().slice(0, 40);
  return {
    ...DEFAULT_FILTERS,
    ...((CATEGORY_IDS as readonly string[]).includes(category ?? "") ? { category: category as Filters["category"] } : {}),
    ...(topic ? { topic } : {}),
  };
}

type View = "everything" | "posts" | "stars" | "review";
const VIEW_KEYS: View[] = ["everything", "posts", "stars", "review"];

/** Links that preset a category or topic filter open the Posts view; otherwise Saved opens on Everything. */
function viewFrom(params: Pick<URLSearchParams, "get">): View {
  const asked = params.get("view") as View | null;
  if (asked && VIEW_KEYS.includes(asked)) return asked;
  return params.get("topic") || params.get("category") ? "posts" : "everything";
}

export default function SavedPage() {
  const params = useSearchParams();
  const router = useRouter();
  const view = viewFrom(params);
  const [map] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const review = map.status === "ready" ? map.data.review_count : 0;
  // Posts and Review report their own state; Everything follows the topic map and Stars is ready once shown.
  const mapState = map.status === "loading" ? "loading" : map.status === "error"
    ? (map.error.code === "library_map_unavailable" ? "empty" : "error") : map.data.total_items ? "ready" : "empty";
  const panelState = view === "everything" ? mapState : view === "stars" ? "ready" : undefined;
  return (
    <div className="flex flex-col gap-4" data-view={view}>
      <PageHeader title="Saved" description="Everything you saved, in its original words. Browse by topic, search the full list, or place what still needs a topic."
        aside={<Tabs label="Saved views" idPrefix="saved" value={view} onChange={(key) => router.replace(`/library?view=${key}`, { scroll: false })}
          className="max-md:w-full"
          items={[{ key: "everything", label: "Everything" }, { key: "posts", label: "Posts" }, { key: "stars", label: "GitHub Stars" },
            { key: "review", label: "Review", count: review, reserveCount: true }]} />} />
      <div {...tabPanelProps("saved", view)} data-ui-state={panelState} className="outline-none">
        {view === "everything" ? (
          <LibraryMapHome empty={map.status === "error" && map.error.code === "library_map_unavailable" ? (
            <StatePanel icon={<InboxIcon />} title="Topics run with the local library"
              action={<Link href="/library?view=posts" prefetch={false} className={buttonClass("primary")}>Open all posts</Link>}>
              Browsing by topic needs the topic map on this computer. Every saved post is still listed under Posts.
            </StatePanel>
          ) : (
            <StatePanel icon={<InboxIcon />} title="Nothing saved yet"
              action={<Link href="/import" prefetch={false} className={buttonClass("primary")}>Import your bookmarks</Link>}>
              Import your saved posts, or sync your GitHub Stars, and they are sorted into topics automatically.
            </StatePanel>
          )} />
        ) : view === "posts" ? <PostsView /> : view === "stars" ? (
          <div className="flex flex-col gap-5"><GitHubStars /><StarredRepos /></div>
        ) : <ReviewInbox />}
      </div>
    </div>
  );
}

/** Starred repositories, most recently starred first, a page at a time. */
function StarredRepos() {
  const client = useApi();
  const [first, reload] = useResource((c) => c.listGitHubRepos(), []);
  const [more, setMore] = useState<{ items: ItemSummary[]; cursor: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (first.status === "loading") {
    return <><LiveStatus>Loading starred repositories…</LiveStatus><ul className={GRID}>{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul></>;
  }
  if (first.status === "error") {
    return first.error.code === "github_unavailable"
      ? <p className="text-base text-ink-2">Starred repositories are listed only with the local library.</p>
      : <ErrorState error={first.error} onRetry={reload} />;
  }
  const items = [...first.data.items, ...(more?.items ?? [])];
  const cursor = more ? more.cursor : first.data.next_cursor;
  async function loadMore() {
    if (!client || !cursor) return;
    setBusy(true);
    setFailed(false);
    try {
      const page = await client.listGitHubRepos(cursor);
      setMore({ items: [...(more?.items ?? []), ...page.items], cursor: page.next_cursor });
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section aria-labelledby="repos-heading" className="flex flex-col gap-3" data-testid="starred-repos">
      <h2 id="repos-heading" className="font-serif text-xl font-semibold text-ink">Starred repositories</h2>
      {items.length ? (
        <>
          <LiveStatus>Showing {items.length} of {plural(first.data.total, "repository", "repositories")}.</LiveStatus>
          <ul className={GRID}>{items.map((item) => <ItemRow key={item.id} item={item} />)}</ul>
          {cursor ? <Button className="self-center" busy={busy} onClick={() => void loadMore()}>{busy ? "Loading…" : "Load more"}</Button> : null}
          {failed ? <p role="alert" className="text-base text-danger">More repositories could not be loaded. Try again.</p> : null}
        </>
      ) : <p className="text-base text-ink-2">No starred repositories yet. Once GitHub Stars is set up, Sync now brings them in.</p>}
    </section>
  );
}

function PostsView() {
  const client = useApi();
  const params = useSearchParams();
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Filters>(() => linkedFilters(params));
  const [results, setResults] = useState<Results | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const viewName = useId();
  const chipGroup = useRef<HTMLDivElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);

  /** A removed chip takes its focus with it: move to the chip now in its place, else to the search box. */
  function refocus(index: number) {
    requestAnimationFrame(() => {
      const chips = Array.from(chipGroup.current?.querySelectorAll<HTMLElement>("[data-chip]") ?? []);
      const next = index >= 0 ? chips[Math.min(index, chips.length - 1)] : undefined;
      if (next) next.focus();
      else searchInput.current?.focus();
    });
  }

  const fetchPage = useCallback((api: ApiClient, after?: string) => (query
    ? api.searchItems({ ...filters, q: query, cursor: after, limit: PAGE_SIZE })
    : api.listItems({ ...filters, cursor: after, limit: PAGE_SIZE })), [query, filters]);
  // Results are keyed by request: a new query or filter reads as loading until its own page arrives.
  const requestKey = JSON.stringify([query, filters, attempt]);

  useEffect(() => {
    if (!client) return;
    let active = true;
    fetchPage(client).then(
      (page) => { if (active) setResults({ key: requestKey, items: page.items, total: page.total, cursor: page.next_cursor }); },
      (failure: unknown) => { if (active) setResults({ key: requestKey, error: asApiError(failure) }); },
    );
    return () => { active = false; };
  }, [client, fetchPage, requestKey]);

  const current = results?.key === requestKey ? results : null;
  const status: Status = !current ? "loading" : "error" in current ? "error" : "ready";
  const error: ApiError | null = current && "error" in current ? current.error : null;
  const items: ItemSummary[] = current && "items" in current ? current.items : [];
  const total = current && "items" in current ? current.total : 0;
  const cursor = current && "items" in current ? current.cursor : null;

  async function loadMore() {
    if (!client || !cursor || loadingMore) return;
    setLoadingMore(true);
    try {
      const page = await fetchPage(client, cursor);
      setResults((previous) => previous && "items" in previous && previous.key === requestKey
        ? { ...previous, items: [...previous.items, ...page.items].slice(0, RENDER_CAP), cursor: page.next_cursor }
        : previous);
    } catch (failure) {
      setResults({ key: requestKey, error: asApiError(failure) });
    } finally {
      setLoadingMore(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setQuery(draft.trim().slice(0, 256));
  }

  function clearAll() {
    setDraft("");
    setQuery("");
    setFilters(DEFAULT_FILTERS);
  }

  const filterCount = activeFilterCount(filters);
  const refined = Boolean(query) || filterCount > 0 || Boolean(filters.workflow);
  const uiState = status !== "ready" ? status : total === 0 ? (refined ? "no-results" : "empty") : "ready";
  const capped = items.length >= RENDER_CAP && cursor !== null;
  const active = chips(filters);

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <div className="flex flex-col gap-3 sm:flex-row">
        <form role="search" onSubmit={submit} className="flex min-w-0 flex-1 gap-2">
          <label htmlFor="library-search" className="sr-only">Search your library</label>
          <div className="relative min-w-0 flex-1">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-3" />
            <input id="library-search" ref={searchInput} type="search" value={draft} maxLength={256} placeholder="Search text, authors, titles and topics"
              onChange={(e) => setDraft(e.target.value)}
              className="min-h-11 w-full rounded-md border border-control bg-surface pl-10 pr-3 text-base text-ink placeholder:text-ink-3" />
          </div>
          <Button type="submit" variant="primary">Search</Button>
        </form>
        <Button className="xl:hidden" onClick={() => setSheetOpen(true)} aria-haspopup="dialog">
          <FilterIcon />
          Filters{filterCount ? <span className="rounded-full bg-accent px-2 text-sm text-on-accent">{filterCount}</span> : null}
        </Button>
      </div>

      <fieldset>
        <legend className="sr-only">Workflow view</legend>
        <div className="grid grid-cols-4 gap-2 rounded-lg border border-line bg-surface p-1 sm:inline-grid sm:auto-cols-fr sm:grid-flow-col">
          {VIEWS.map(([value, label]) => {
            const selected = filters.workflow === value;
            return (
              <label key={label} className={`flex min-h-11 cursor-pointer items-center justify-center rounded-md px-2 text-center text-sm font-medium has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus sm:px-4 ${selected ? "bg-accent-soft text-ink" : "text-ink-2 hover:bg-subtle hover:text-ink"}`}>
                <input type="radio" name={viewName} checked={selected} onChange={() => setFilters({ ...filters, workflow: value })} className="sr-only" />
                {label}
              </label>
            );
          })}
        </div>
      </fieldset>

      {active.length ? (
        <div ref={chipGroup} className="flex flex-wrap items-center gap-2" aria-label="Active filters" role="group">
          {active.map(([label, patch], index) => (
            <button key={label} type="button" data-chip onClick={() => { setFilters({ ...filters, ...patch }); refocus(index); }}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-line bg-surface pl-3.5 pr-2.5 text-sm font-medium text-ink-2 hover:border-control hover:text-ink">
              <span className="wrap-anywhere">{label}</span><CloseIcon className="size-4 shrink-0" /><span className="sr-only">(remove filter)</span>
            </button>
          ))}
          <Button variant="ghost" onClick={() => { setFilters({ ...DEFAULT_FILTERS, workflow: filters.workflow }); refocus(-1); }}>Clear filters</Button>
        </div>
      ) : null}

      <div className="flex gap-8">
        <aside aria-labelledby="filters-heading" className="hidden w-70 shrink-0 xl:block">
          <div className="sticky top-24 flex flex-col gap-4 rounded-lg border border-edge bg-surface p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 id="filters-heading" className="font-serif text-lg font-semibold">Filters</h2>
              {refined ? <Button variant="ghost" onClick={clearAll}>Reset</Button> : null}
            </div>
            <LibraryFilters filters={filters} onChange={setFilters} />
          </div>
        </aside>

        <section aria-labelledby="results-heading" className="min-w-0 flex-1">
          <h2 id="results-heading" className="sr-only">Results</h2>
          {status === "loading" ? (
            <>
              <LiveStatus>Loading your library…</LiveStatus>
              <ul className={`mt-3 ${GRID}`}>
                {Array.from({ length: 6 }, (_, i) => <ItemRowSkeleton key={i} />)}
              </ul>
            </>
          ) : status === "error" && error ? (
            <ErrorState error={error} onRetry={() => setAttempt((n) => n + 1)} />
          ) : uiState === "empty" ? (
            <StatePanel icon={<InboxIcon />} title="Your library is empty"
              action={<Link href="/import" prefetch={false} className={buttonClass("primary")}>Import an export</Link>}>
              Import an XUtil JSON export to review, search and triage your saved posts here.
            </StatePanel>
          ) : uiState === "no-results" ? (
            <StatePanel icon={<SearchIcon />} title="No items match"
              action={<Button variant="primary" onClick={clearAll}>Clear search and filters</Button>}>
              Try different words or fewer filters. Search matches every word you type.
            </StatePanel>
          ) : (
            <>
              <LiveStatus>
                Showing {items.length} of {plural(total, "item")}
                {query ? <> matching <q className="wrap-anywhere">{query}</q></> : null}.
              </LiveStatus>
              <ul className={`mt-3 ${GRID}`}>
                {items.map((item) => <ItemRow key={item.id} item={item} />)}
              </ul>
              <div className="mt-6 flex flex-col items-center gap-3">
                {capped ? (
                  <p className="text-center text-base text-ink-2">Showing the first {RENDER_CAP} items. Refine your search or filters to find others.</p>
                ) : cursor ? (
                  <Button onClick={loadMore} busy={loadingMore} className="w-full sm:w-auto">
                    {loadingMore ? "Loading…" : "Load more"}
                  </Button>
                ) : (
                  <p className="text-sm text-ink-3">End of results</p>
                )}
              </div>
            </>
          )}
        </section>
      </div>

      <Dialog open={sheetOpen} onClose={() => setSheetOpen(false)} title="Filters" variant="sheet">
        <LibraryFilters filters={filters} onChange={setFilters} />
        <div className="mt-6 flex gap-3">
          <Button variant="primary" className="flex-1" data-autofocus onClick={() => setSheetOpen(false)}>
            Show {status === "ready" ? plural(total, "result") : "results"}
          </Button>
          <Button onClick={clearAll}>Reset</Button>
        </div>
      </Dialog>
    </div>
  );
}
