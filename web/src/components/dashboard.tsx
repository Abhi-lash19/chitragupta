"use client";
// Home (v2 Ledger bento). Every number on this page comes from the library: the topic map (counts, review), the
// knowledge graph (concepts, connections, your marks), the Ask allowance (actual spending), GitHub Stars (sync state),
// discoveries, the learning path and the supporting shelves (Recently added, Continue). A tile whose source cannot be
// read says so briefly or stays out; nothing is padded or invented. Reading Home never calls a provider.
import Link from "next/link";
import type { ReactNode } from "react";
import { useResource } from "@/lib/api/provider";
import type { AskHome, Dashboard, GitHubStatus, GraphOverview, ItemSummary, LearningPath, LibraryMap, Shelf } from "@/lib/api/types";
import { formatCount, formatDateTime, plural } from "@/lib/format";
import { Discoveries } from "./discoveries";
import { GraphIcon, HomeIcon, InboxIcon, SparkIcon, StarIcon } from "./icons";
import { ItemRow, ItemRowSkeleton } from "./item-row";
import { rupees, topicHref, useMapSearch } from "./library-map";
import { ErrorState } from "./states";
import { Coin, LiveStatus, StatePanel, Tile, buttonClass } from "./ui";

const TILE_LINK = "inline-flex min-h-11 items-center font-medium underline underline-offset-2";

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

function renderShelf(shelf: Shelf, items: Map<string, ItemSummary>) {
  switch (shelf.kind) {
    case "resume":
      return <ItemShelf key="resume" id="shelf-resume" title="Continue" description="Posts you marked as in progress." ids={shelf.item_ids} items={items} />;
    case "recent":
      return <ItemShelf key="recent" id="shelf-recent" title="Recently added" description="The newest posts you saved." ids={shelf.item_ids} items={items} />;
    default:
      return null;
  }
}

/** A thin bar for a share of a whole; drawn in SVG so no inline style is needed (CSP). */
function Meter({ value, max, label, className = "fill-accent" }: { value: number; max: number; label?: string; className?: string }) {
  const share = max > 0 ? Math.max(0, Math.min(100, (100 * value) / max)) : 0;
  return (
    <svg viewBox="0 0 100 4" preserveAspectRatio="none" className="h-1.5 w-full overflow-hidden rounded-full"
      role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <rect width="100" height="4" className="fill-current opacity-15" />
      <rect width={share} height="4" className={className} />
    </svg>
  );
}

/**
 * A small drawing of the concept graph: the most mentioned concepts on a spiral (the busiest in the middle) with the
 * links between them. Decorative: the counts beside it and the Knowledge page carry the information.
 */
function MiniGraph({ graph }: { graph: GraphOverview }) {
  const shown = [...graph.concepts].sort((a, b) => b.sources - a.sources).slice(0, 36);
  const most = Math.max(1, ...shown.map((c) => c.sources));
  const at = new Map(shown.map((c, n) => {
    const angle = n * 2.39996;
    const r = 18 + 11 * Math.sqrt(n) * 2.4;
    return [c.id, { x: 200 + r * Math.cos(angle) * 1.5, y: 120 + r * Math.sin(angle) * 0.9 }];
  }));
  const tone = (p: string | null) => (p === "learning" ? "fill-gold" : p === "known" ? "fill-success" : "fill-node");
  return (
    <svg viewBox="0 0 400 240" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className="h-40 w-full md:h-44">
      {graph.links.filter((l) => at.has(l.a) && at.has(l.b)).map((l) => {
        const a = at.get(l.a)!, b = at.get(l.b)!;
        return <line key={`${l.a}-${l.b}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="stroke-link" strokeWidth={0.5 + Math.min(1.5, l.weight * 0.05)} />;
      })}
      {shown.map((c) => {
        const p = at.get(c.id)!;
        return <circle key={c.id} cx={p.x} cy={p.y} r={2.5 + 6 * Math.sqrt(c.sources / most)} className={tone(c.progress)} />;
      })}
    </svg>
  );
}

function HeroTile({ map, graph, search }: { map: LibraryMap | null; graph: GraphOverview | null; search: ReactNode }) {
  const saved = map?.total_items ? plural(map.total_items, "saved post or repository", "saved posts and repositories") : "Your saved posts and repositories";
  const read = graph?.concept_count ? `, read into ${plural(graph.concept_count, "concept")} and ${plural(graph.edges, "connection")}` : "";
  const lede = map?.total_items || graph?.concept_count ? `${saved}${read}. ` : "";
  return (
    <Tile className="ledger-page rise pl-14 md:col-span-6 lg:col-span-7" aria-labelledby="home-hero">
      <h1 className="sr-only">Home</h1>
      <p id="home-hero" className="max-w-md font-serif text-2xl font-semibold text-ink md:text-3xl">Everything you saved, kept in order.</p>
      <p className="reading-measure text-base text-ink-2">
        {lede}Nothing leaves this computer unless you ask for an answer.
      </p>
      {search}
      <p className="text-sm text-ink-2">Search is free and finds what you saved. It does not write answers.</p>
    </Tile>
  );
}

function AskTile({ ask }: { ask: AskHome | null }) {
  const budget = ask?.budget;
  return (
    <Tile tone="block" className="rise rise-1 md:col-span-6 lg:col-span-5" aria-labelledby="home-ask">
      <h2 id="home-ask" className="flex items-center gap-2 font-serif text-xl font-semibold"><SparkIcon />Ask Chitragupta</h2>
      <p className="text-base">A written answer drawn from your saved items, with citations you can open and check.</p>
      <Link href="/ask" prefetch={false}
        className="flex min-h-12 items-center justify-between gap-3 rounded-md border-2 border-edge bg-surface px-4 text-base text-ink-2 shadow-sm">
        <span>Ask about what you saved</span><span className="font-medium text-ink">Ask</span>
      </Link>
      <div className="mt-auto flex flex-col gap-2">
        {budget ? (
          <>
            <p className="flex items-center gap-2 text-sm"><Coin />Answers use Sarvam. {rupees(budget.spent_micros)} of {rupees(budget.cap_micros)} used.</p>
            <Meter value={budget.spent_micros} max={budget.cap_micros} className="fill-gold" />
          </>
        ) : <p className="flex items-center gap-2 text-sm"><Coin />Each answer is one paid Sarvam request; Ask shows the cost first.</p>}
        {ask && !ask.setup.ready ? <p className="text-sm">Sarvam is not set up yet, so Ask cannot answer. Ask explains what is missing.</p> : null}
      </div>
    </Tile>
  );
}

function TopicsTile({ map }: { map: LibraryMap }) {
  const top = [...map.categories].filter((c) => c.item_count > 0).sort((a, b) => b.item_count - a.item_count).slice(0, 6);
  const most = Math.max(1, ...top.map((c) => c.item_count));
  return (
    <Tile className="rise rise-2 md:col-span-3 lg:col-span-5" aria-labelledby="home-topics" data-testid="home-topics">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="home-topics" className="font-serif text-xl font-semibold">Topics</h2>
        <Link href="/library" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>Browse all {formatCount(map.total_items)}</Link>
      </div>
      {top.length ? (
        <ul className="flex flex-col">
          {top.map((c) => (
            <li key={c.id}>
              <Link href={topicHref(c.id)} prefetch={false} className="flex min-h-11 flex-col justify-center gap-1 rounded-md px-1 py-1.5 hover:bg-accent-soft">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="truncate font-medium text-ink">{c.name}</span>
                  <span className="shrink-0 text-sm text-ink-2">{formatCount(c.item_count)}</span>
                </span>
                <Meter value={c.item_count} max={most} />
              </Link>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">Saved items are being sorted into topics on this computer.</p>}
      <p className="mt-auto text-sm text-ink-2">
        {formatCount(map.placed_items)} of {formatCount(map.total_items)} placed. New items are sorted on this computer, by themselves.
      </p>
    </Tile>
  );
}

function KnowledgeTile({ graph }: { graph: GraphOverview | null }) {
  const learning = graph?.concepts.filter((c) => c.progress === "learning").length ?? 0;
  const known = graph?.concepts.filter((c) => c.progress === "known").length ?? 0;
  return (
    <Tile tone="graph" className="rise rise-3 md:col-span-3 lg:col-span-7" aria-labelledby="home-knowledge-heading" data-testid="home-knowledge">
      <h2 id="home-knowledge-heading" className="flex items-center gap-2 font-serif text-xl font-semibold"><GraphIcon />Knowledge</h2>
      {graph?.concept_count ? <MiniGraph graph={graph} /> : null}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3">
        <p className="min-w-0 flex-1 text-base text-ink-2">
          {graph ? (graph.concept_count
            ? `${plural(graph.concept_count, "concept")}${learning ? `, ${formatCount(learning)} you are learning` : ""}${known ? `, ${formatCount(known)} you know` : ""}.`
            : "Concepts appear once two saved sources mention the same idea.")
            : "Concepts in what you saved, how they connect, and what to learn next."}
        </p>
        <Link href="/knowledge" prefetch={false} className={buttonClass("primary")}>Open Knowledge</Link>
      </div>
    </Tile>
  );
}

function ReviewTile({ map }: { map: LibraryMap }) {
  const waiting = map.review_count + map.unsorted_count;
  return (
    <Tile tone="review" className="rise rise-4 md:col-span-2 lg:col-span-3" aria-labelledby="home-review" data-testid="review-card">
      <h2 id="home-review" className="flex items-center gap-2 font-serif text-xl font-semibold"><InboxIcon />Review</h2>
      <p className="font-serif text-3xl font-semibold">{formatCount(waiting)}</p>
      <p className="text-base">{waiting ? `${waiting === 1 ? "post needs" : "posts need"} a place.` : "Every organized post has a place."}</p>
      {waiting ? (
        <Link href={map.review_count ? "/library?view=review" : "/library?view=review&status=unsorted"} prefetch={false}
          className="mt-auto inline-flex min-h-11 items-center justify-center rounded-md border-2 border-on-review px-4 font-medium">
          Review {formatCount(waiting)}
        </Link>
      ) : null}
    </Tile>
  );
}

function StarsTile({ stars, wide }: { stars: GitHubStatus | null; wide: boolean }) {
  return (
    <Tile className={`rise rise-4 ${wide ? "md:col-span-3 lg:col-span-5" : "md:col-span-2 lg:col-span-3"}`} aria-labelledby="home-stars" data-testid="home-stars">
      <h2 id="home-stars" className="flex items-center gap-2 font-serif text-xl font-semibold"><StarIcon />GitHub Stars</h2>
      {stars?.configured ? (
        <>
          <p className="font-serif text-3xl font-semibold">{formatCount(stars.counts.starred)}</p>
          <p className="text-base text-ink-2">
            starred {stars.counts.starred === 1 ? "repository" : "repositories"}. Last sync: {formatDateTime(stars.last_success_at)}.
          </p>
        </>
      ) : <p className="text-base text-ink-2">{stars ? "Not set up yet. Saved shows how to connect it." : "Your starred repositories, with their READMEs."}</p>}
      <Link href="/library?view=stars" prefetch={false} className={`${buttonClass("secondary")} mt-auto`}>Open GitHub Stars</Link>
    </Tile>
  );
}

function NextTile({ path }: { path: LearningPath }) {
  const next = path.next.slice(0, 3);
  return (
    <Tile className="rise rise-5 md:col-span-3 lg:col-span-6" aria-labelledby="home-next" data-testid="home-next">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="home-next" className="font-serif text-xl font-semibold">Next to learn</h2>
        <Link href="/knowledge?view=path" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>Learning path</Link>
      </div>
      {next.length ? (
        <ul className="flex flex-col gap-2">
          {next.map((r) => (
            <li key={r.id} className="flex flex-col">
              <Link href={`/knowledge?concept=${r.id}`} prefetch={false} className={`${TILE_LINK} self-start text-ink`}>{r.label}</Link>
              <p className="line-clamp-2 text-sm text-ink-2">{r.why}</p>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">Mark a concept as learning or known, and suggestions follow from what you saved.</p>}
    </Tile>
  );
}

function DiscoveryTile({ wide }: { wide: boolean }) {
  return (
    <Tile className={`rise rise-6 ${wide ? "md:col-span-6 lg:col-span-12" : "md:col-span-3 lg:col-span-6"}`} aria-labelledby="home-discovery" data-testid="home-discovery">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="home-discovery" className="font-serif text-xl font-semibold">Discovery</h2>
        <Link href="/knowledge?view=discoveries" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>All discoveries</Link>
      </div>
      <Discoveries limit={1} quiet />
      <p className="mt-auto text-sm text-ink-2">Two saved items that share concepts, with the exact text in each.</p>
    </Tile>
  );
}

export function HomeDashboard() {
  const [dashboard, reload] = useResource<Dashboard>((c) => c.getDashboard(), []);
  const [mapResource] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const [graphResource] = useResource<GraphOverview>((c) => c.getKnowledgeGraph(), []);
  const [askResource] = useResource<AskHome>((c) => c.getAsk(), []);
  const [starsResource] = useResource<GitHubStatus>((c) => c.getGitHubStatus(), []);
  const [pathResource] = useResource<LearningPath>((c) => c.getLearningPath(), []);
  const search = useMapSearch();

  const map = mapResource.status === "ready" ? mapResource.data : null;
  const graph = graphResource.status === "ready" ? graphResource.data : null;
  const shelves = dashboard.status === "ready" ? dashboard.data.shelves : [];
  const empty = dashboard.status === "ready" && !shelves.length && mapResource.status !== "loading" && !map?.total_items;
  const uiState = dashboard.status === "loading" ? "loading" : dashboard.status === "error" ? "error" : empty ? "empty" : "ready";
  const items = new Map(dashboard.status === "ready" ? dashboard.data.items.map((item) => [item.id, item]) : []);

  if (dashboard.status === "loading") {
    return (
      <div data-ui-state={uiState} className="flex flex-col gap-6">
        <h1 className="sr-only">Home</h1>
        <LiveStatus>Loading your library…</LiveStatus>
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
      </div>
    );
  }
  if (dashboard.status === "error") {
    return <div data-ui-state={uiState}><h1 className="sr-only">Home</h1><ErrorState error={dashboard.error} onRetry={reload} /></div>;
  }
  if (empty) {
    return (
      <div data-ui-state={uiState} className="flex flex-col gap-6">
        <h1 className="sr-only">Home</h1>
        <StatePanel icon={<HomeIcon />} title="Nothing here yet"
          action={<Link href="/import" prefetch={false} className={buttonClass("primary")}>Import your bookmarks</Link>}>
          Import your saved posts, or sync your GitHub Stars, and they are sorted into topics automatically.
        </StatePanel>
      </div>
    );
  }
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-8">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-6 lg:grid-cols-12 lg:gap-5">
        <HeroTile map={map} graph={graph} search={search.form} />
        <AskTile ask={askResource.status === "ready" ? askResource.data : null} />
        {search.results ? <div className="md:col-span-6 lg:col-span-12">{search.results}</div> : null}
        {map?.total_items ? <TopicsTile map={map} /> : null}
        <KnowledgeTile graph={graph} />
        {map?.total_items ? <ReviewTile map={map} /> : null}
        <StarsTile stars={starsResource.status === "ready" ? starsResource.data : null} wide={!map?.total_items} />
        {pathResource.status === "ready" && graph?.concept_count ? <NextTile path={pathResource.data} /> : null}
        {graph?.concept_count ? <DiscoveryTile wide={Boolean(map?.total_items) || pathResource.status !== "ready"} /> : null}
      </div>
      {mapResource.status === "error" && mapResource.error.code !== "library_map_unavailable"
        ? <p role="alert" className="text-base text-danger" data-testid="map-error">Your topics could not be loaded.</p> : null}
      {shelves.map((shelf) => renderShelf(shelf, items))}
    </div>
  );
}
