"use client";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Dialog } from "@/components/dialog";
import { FilterIcon, InboxIcon, SearchIcon } from "@/components/icons";
import { ItemRow, ItemRowSkeleton } from "@/components/item-row";
import { DEFAULT_FILTERS, LibraryFilters, activeFilterCount, type Filters } from "@/components/library-filters";
import { ErrorState } from "@/components/states";
import { Button, LiveStatus, PageHeader, StatePanel } from "@/components/ui";
import type { ApiClient, ApiError } from "@/lib/api/client";
import { asApiError, useApi } from "@/lib/api/provider";
import type { ItemSummary } from "@/lib/api/types";
import { plural } from "@/lib/format";

const PAGE_SIZE = 25;
const RENDER_CAP = 200;

type Status = "loading" | "ready" | "error";
type Results = { key: string; items: ItemSummary[]; total: number; cursor: string | null } | { key: string; error: ApiError };

export default function LibraryPage() {
  const client = useApi();
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [results, setResults] = useState<Results | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [attempt, setAttempt] = useState(0);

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
    if (!client || !cursor) return;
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
  const refined = Boolean(query) || filterCount > 0;
  const uiState = status !== "ready" ? status : total === 0 ? (refined ? "no-results" : "empty") : "ready";
  const capped = items.length >= RENDER_CAP && cursor !== null;

  return (
    <div data-ui-state={uiState} className="flex flex-col">
      <PageHeader
        title="Library"
        description="Everything you have imported, searchable and ready to triage."
      />

      <div className="flex flex-col gap-3 sm:flex-row">
        <form role="search" onSubmit={submit} className="flex min-w-0 flex-1 gap-2">
          <label htmlFor="library-search" className="sr-only">Search your library</label>
          <div className="relative min-w-0 flex-1">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-3" />
            <input id="library-search" type="search" value={draft} maxLength={256} placeholder="Search text, authors, titles and topics"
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

      <div className="mt-6 flex gap-8">
        <aside aria-labelledby="filters-heading" className="hidden w-70 shrink-0 xl:block">
          <div className="sticky top-8 flex flex-col gap-4 rounded-lg border border-line bg-surface p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 id="filters-heading" className="text-lg font-semibold">Filters</h2>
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
              <ul className="mt-2 flex flex-col gap-3 md:gap-0 md:divide-y md:divide-line md:rounded-lg md:border md:border-line md:bg-surface md:px-2 md:py-1 md:shadow-sm">
                {Array.from({ length: 6 }, (_, i) => <ItemRowSkeleton key={i} />)}
              </ul>
            </>
          ) : status === "error" && error ? (
            <ErrorState error={error} onRetry={() => setAttempt((n) => n + 1)} />
          ) : uiState === "empty" ? (
            <StatePanel icon={<InboxIcon />} title="Your library is empty"
              action={<Link href="/import" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Import an export</Link>}>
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
              <ul className="mt-2 flex flex-col gap-3 md:gap-0 md:divide-y md:divide-line md:rounded-lg md:border md:border-line md:bg-surface md:px-2 md:py-1 md:shadow-sm">
                {items.map((item) => <ItemRow key={item.id} item={item} />)}
              </ul>
              <div className="mt-5 flex flex-col items-center gap-3">
                {capped ? (
                  <p className="text-center text-base text-ink-2">Showing the first {RENDER_CAP} items. Refine your search or filters to find others.</p>
                ) : cursor ? (
                  <Button onClick={loadMore} disabled={loadingMore} className="w-full sm:w-auto">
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
