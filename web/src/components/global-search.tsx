"use client";
// Search library (v2): one overlay, opened by the header button or Ctrl/Cmd+K, that finds saved posts, repositories,
// topics and concepts. It is free and local: it never calls a model and never writes an answer (Ask does that, and
// the footer hands the words over). It closes on Escape, a click outside, its close button and, on phones, the
// system Back action (the overlay adds one history entry while it is open).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import { type ApiError, MAP_LIMIT } from "@/lib/api/client";
import type { ConceptNode, ItemSummary, MapSearch } from "@/lib/api/types";
import { plural } from "@/lib/format";
import { itemHref, itemTitle } from "@/lib/items";
import { BackIcon, CloseIcon, GraphIcon, SearchIcon, SparkIcon } from "./icons";
import { topicHref } from "./library-map";
import { Coin } from "./ui";

type Scope = "all" | "items" | "topics" | "concepts";
const SCOPES: [Scope, string][] = [["all", "Everything"], ["items", "Posts and repositories"], ["topics", "Topics"], ["concepts", "Concepts"]];

type Found = {
  q: string;
  items: { item: ItemSummary; excerpt: string | null }[];
  topics: { id: string; path: string[]; count: number }[];
  concepts: ConceptNode[];
  wordsOnly: boolean;
  error?: ApiError;
};

const ROW = "flex min-h-12 w-full items-center gap-3 rounded-md px-3 py-2 text-left hover:bg-accent-soft focus-visible:bg-accent-soft";

export function GlobalSearch({ open, onClose }: { open: boolean; onClose: () => void }) {
  const api = useApi();
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const pushed = useRef(false);
  const [q, setQ] = useState("");
  const [scope, setScope] = useState<Scope>("all");
  const [found, setFound] = useState<Found | null>(null);
  const concepts = useRef<ConceptNode[] | null>(null);

  const close = useCallback(() => {
    if (pushed.current) {
      pushed.current = false;
      window.history.back();            // removes the overlay's own history entry; popstate then closes it
      return;
    }
    onClose();
  }, [onClose]);

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (open && !element.open) {
      opener.current = document.activeElement as HTMLElement | null;
      element.showModal();
      input.current?.focus();
      if (window.matchMedia("(max-width: 47.99rem)").matches) {
        window.history.pushState({ chitraguptaSearch: true }, "");
        pushed.current = true;
      }
    } else if (!open && element.open) {
      element.close();
      opener.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onPop = () => { pushed.current = false; onClose(); };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [open, onClose]);

  // Words are searched shortly after typing stops; the graph's concept list is read once per opening.
  useEffect(() => {
    const words = q.trim().slice(0, 256);
    if (!open || !api || !words) return;
    let active = true;
    const timer = window.setTimeout(async () => {
      let result: Found = { q: words, items: [], topics: [], concepts: [], wordsOnly: false };
      try {
        const map: MapSearch = await api.searchMap(words);
        result = { ...result, wordsOnly: !map.meaning_used,
          items: map.items.map((e) => ({ item: e.item, excerpt: e.passage?.excerpt ?? null })),
          topics: map.topics.map((t) => ({ id: t.id, path: t.path, count: t.item_count })) };
      } catch (problem) {
        const error = asApiError(problem);
        if (error.code === "library_map_unavailable") {
          try {
            const page = await api.searchItems({ q: words, limit: 12 });
            result = { ...result, wordsOnly: true, items: page.items.map((item) => ({ item, excerpt: null })) };
          } catch (fallback) {
            result = { ...result, error: asApiError(fallback) };
          }
        } else {
          result = { ...result, error };
        }
      }
      try {
        concepts.current ??= (await api.getKnowledgeGraph(MAP_LIMIT)).concepts;
      } catch {
        concepts.current = [];
      }
      const needle = words.toLocaleLowerCase();
      result.concepts = concepts.current.filter((c) => c.label.toLocaleLowerCase().includes(needle)).slice(0, 8);
      if (active) setFound(result);
    }, 220);
    return () => { active = false; window.clearTimeout(timer); };
  }, [q, open, api]);

  function go(href: string) {
    // Leave the overlay's history entry first so Back from the destination does not reopen it.
    if (pushed.current) { pushed.current = false; onClose(); window.history.replaceState(null, ""); }
    else onClose();
    router.push(href);
  }

  const words = q.trim();
  const shown = found && found.q === words.slice(0, 256) ? found : null;
  const show = (s: Scope) => scope === "all" || scope === s;
  const empty = shown && !shown.error && !shown.items.length && !shown.topics.length && !shown.concepts.length;

  return (
    <dialog ref={dialog} aria-label="Search library" data-testid="global-search"
      onCancel={(event) => { event.preventDefault(); close(); }}
      onClick={(event) => { if (event.target === event.currentTarget) close(); }}
      className="glass m-0 h-dvh max-h-dvh w-full max-w-none overflow-hidden bg-surface p-0 text-ink backdrop:bg-ink/40 md:mx-auto md:mt-20 md:h-auto md:max-h-160 md:max-w-2xl md:rounded-lg">
      <div className="flex h-full max-h-dvh flex-col md:max-h-160">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2">
          <button type="button" onClick={close} aria-label="Close search"
            className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-accent-soft">
            <span className="md:hidden"><BackIcon /></span><span className="hidden md:inline"><CloseIcon /></span>
          </button>
          <label htmlFor="global-search-input" className="sr-only">Search library</label>
          <input id="global-search-input" ref={input} type="search" value={q} maxLength={256} autoComplete="off"
            placeholder="Search titles, text, topics and concepts" onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); dialog.current?.querySelector<HTMLElement>("[data-result]")?.focus(); }
            }}
            className="min-h-11 min-w-0 flex-1 bg-transparent text-lg text-ink outline-none placeholder:text-ink-3" />
          <SearchIcon className="mr-2 hidden size-5 shrink-0 text-ink-3 md:block" />
        </div>
        <div role="group" aria-label="Search in" className="flex gap-2 overflow-x-auto px-3 pt-3 scrollbar-none">
          {SCOPES.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={scope === key} onClick={() => setScope(key)}
              className={`inline-flex min-h-11 shrink-0 items-center rounded-full border px-4 text-sm font-medium ${scope === key ? "border-edge bg-inverse text-on-inverse" : "border-line text-ink-2 hover:border-edge"}`}>
              {label}
            </button>
          ))}
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-2 py-3" aria-live="polite">
          {!words ? (
            <div className="flex flex-col gap-1 px-2">
              <p className="px-1 pb-2 text-base text-ink-2">Search finds what you saved, on this computer. It is free and never writes an answer.</p>
              <button type="button" data-result className={ROW} onClick={() => go("/library?view=posts")}>Browse all saved posts</button>
              <button type="button" data-result className={ROW} onClick={() => go("/library?view=stars")}>Browse GitHub Stars</button>
              <button type="button" data-result className={ROW} onClick={() => go("/knowledge?view=concepts")}>Browse concepts</button>
            </div>
          ) : !shown ? (
            <p role="status" className="px-3 text-base text-ink-2">Searching…</p>
          ) : shown.error ? (
            <p role="alert" className="px-3 text-base text-danger">
              {shown.error.code === "invalid_search_query" ? "Try fewer or simpler words." : "Search did not work. Try again."}
            </p>
          ) : empty ? (
            <div className="px-3 text-base text-ink-2">
              <p className="font-medium text-ink">Nothing saved matches “{words}”.</p>
              <p>Search looks at titles, text, topics and concept names. Check the spelling or try fewer words.</p>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {shown.wordsOnly ? <p className="px-3 text-sm text-ink-3">Matching exact words only: the local meaning model is not set up.</p> : null}
              {show("items") && shown.items.length ? (
                <section aria-label="Saved posts and repositories">
                  <h3 className="px-3 pb-1 text-sm font-medium text-ink-3">Saved</h3>
                  <ul>
                    {shown.items.slice(0, 8).map(({ item, excerpt }) => (
                      <li key={item.id}>
                        <button type="button" data-result className={ROW} onClick={() => go(itemHref(item))}>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-medium text-ink">{itemTitle(item)}</span>
                            <span className="block truncate text-sm text-ink-2">{excerpt ?? item.excerpt}</span>
                          </span>
                          <span className="shrink-0 text-sm text-ink-3">{item.source === "github" ? "Repository" : "Post"}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
              {show("topics") && shown.topics.length ? (
                <section aria-label="Topics">
                  <h3 className="px-3 pb-1 text-sm font-medium text-ink-3">Topics</h3>
                  <ul>
                    {shown.topics.slice(0, 6).map((t) => (
                      <li key={t.id}>
                        <button type="button" data-result className={ROW} onClick={() => go(topicHref(t.id))}>
                          <span className="min-w-0 flex-1 truncate font-medium text-ink">{t.path.join(" › ")}</span>
                          <span className="shrink-0 text-sm text-ink-3">{plural(t.count, "item")}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
              {show("concepts") && shown.concepts.length ? (
                <section aria-label="Concepts">
                  <h3 className="px-3 pb-1 text-sm font-medium text-ink-3">Concepts</h3>
                  <ul>
                    {shown.concepts.map((c) => (
                      <li key={c.id}>
                        <button type="button" data-result className={ROW} onClick={() => go(`/knowledge?concept=${c.id}`)}>
                          <GraphIcon className="size-5 shrink-0 text-ink-3" />
                          <span className="min-w-0 flex-1 truncate font-medium text-ink">{c.label}</span>
                          <span className="shrink-0 text-sm text-ink-3">{plural(c.sources, "source")}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 border-t border-line px-4 py-3 text-sm text-ink-2">
          {words ? (
            <>
              <span className="min-w-0 flex-1">Want a written answer instead?</span>
              <Link href={`/ask?q=${encodeURIComponent(words)}`} prefetch={false} onClick={(e) => { e.preventDefault(); go(`/ask?q=${encodeURIComponent(words)}`); }}
                className="inline-flex min-h-11 items-center gap-2 rounded-md border border-dashed border-warn bg-warn-soft px-3 font-medium text-ink">
                <Coin /><SparkIcon className="size-4" />Ask Chitragupta
              </Link>
            </>
          ) : <span>Free and local. Press Escape to close.</span>}
        </div>
      </div>
    </dialog>
  );
}
