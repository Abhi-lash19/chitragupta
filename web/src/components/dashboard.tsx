"use client";
// Home (v2 Ledger bento, prototype layout). Every number on this page comes from the library: the topic map (counts,
// review), the knowledge graph (concepts, connections, your marks), the Ask allowance (actual spending), GitHub Stars
// (sync state), discoveries, the learning path and the supporting shelves (Continue, Recently added). A tile whose
// source cannot be read says so briefly or stays out; nothing is padded or invented. Reading Home never calls a
// provider; Sync now asks GitHub (read-only, free) only when pressed.
//
// Grid: 12 columns from 1180 px (hero 7 + Ask 5; Topics 4 and Knowledge 5 over two rows beside Review and Stars;
// then Discovery 5, Next 4, Continue 3), halves from 768 px, two columns on phones. Only the tiles present at first
// render settle in (.rise); tiles that wait for their own data appear without motion, so nothing is caught mid-fade.
import Link from "next/link";
import { useState, type ReactNode } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { AskHome, Dashboard, GitHubStatus, GraphOverview, ItemSummary, LearningPath, LibraryMap, Shelf } from "@/lib/api/types";
import { formatCount, formatDateTime, plural } from "@/lib/format";
import { communities, seeded, strength } from "@/lib/graph-groups";
import { itemHref, itemTitle } from "@/lib/items";
import { Discoveries } from "./discoveries";
import { GraphIcon, HomeIcon, InboxIcon, SparkIcon, StarIcon } from "./icons";
import { ItemRow, ItemRowSkeleton, Monogram } from "./item-row";
import { rupees, topicHref, useMapSearch } from "./library-map";
import { ErrorState } from "./states";
import { Coin, LiveStatus, StatePanel, Tile, buttonClass } from "./ui";

const TILE_LINK = "inline-flex min-h-11 min-w-11 items-center justify-center text-sm font-semibold underline underline-offset-2";
const HEADING = "flex items-center gap-2 font-serif text-xl font-semibold";

/** A thin bar for a share of a whole; drawn in SVG so no inline style is needed (CSP). */
function Meter({ value, max, label, className = "fill-accent", thin = false }: { value: number; max: number; label?: string; className?: string; thin?: boolean }) {
  const share = max > 0 ? Math.max(0, Math.min(100, (100 * value) / max)) : 0;
  return (
    <svg viewBox="0 0 100 4" preserveAspectRatio="none" className={`${thin ? "h-1" : "h-1.5"} w-full overflow-hidden rounded-full`}
      role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <rect width="100" height="4" className="fill-current opacity-15" />
      <rect width={share} height="4" className={className} />
    </svg>
  );
}

/** Each concept keeps only its strongest links, so the small drawing stays readable on dense libraries. */
function strongest(links: GraphOverview["links"], per: number): GraphOverview["links"] {
  const kept = new Set<string>();
  const byNode = new Map<string, GraphOverview["links"]>();
  for (const l of links) for (const id of [l.a, l.b]) byNode.set(id, [...(byNode.get(id) ?? []), l]);
  for (const list of byNode.values()) for (const l of [...list].sort((x, y) => y.weight - x.weight).slice(0, per)) kept.add(`${l.a}|${l.b}`);
  return links.filter((l) => kept.has(`${l.a}|${l.b}`));
}

/**
 * A small drawing of the concept graph (prototype mini map): groups of concepts that mostly link to each other start
 * around a ring with seeded jitter, then a short, seeded force layout spreads them so lines do not tangle; the result
 * is fitted inside the box, so nothing is clipped, and is the same on every visit. Links inside a group are drawn
 * fully, links between groups faintly. Decorative: the caption and the Knowledge page carry the information.
 */
function MiniGraph({ graph }: { graph: GraphOverview }) {
  const shown = [...graph.concepts].sort((a, b) => b.sources - a.sources).slice(0, 40);
  const ids = new Set(shown.map((c) => c.id));
  const links = strongest(graph.links.filter((l) => ids.has(l.a) && ids.has(l.b)), 3);
  const heaviest = Math.max(1, ...links.map((l) => l.weight));
  const groups = communities(shown, links).sort((a, b) => b.length - a.length);
  const grouped = new Set(groups.flat().map((c) => c.id));
  const rest = shown.filter((c) => !grouped.has(c.id));
  const buckets = rest.length ? [...groups, rest] : groups;
  const bucketOf = new Map<string, number>();
  buckets.forEach((b, k) => b.forEach((c) => bucketOf.set(c.id, k)));
  const random = seeded(5);
  const at = new Map<string, { x: number; y: number }>();
  buckets.forEach((bucket, k) => {
    const angle = (2 * Math.PI * k) / buckets.length + 0.4;
    const cx = 200 + (buckets.length > 1 ? 138 * Math.cos(angle) : 0), cy = 130 + (buckets.length > 1 ? 82 * Math.sin(angle) : 0);
    for (const c of bucket) at.set(c.id, { x: cx + 56 * (random() - 0.5), y: cy + 50 * (random() - 0.5) });
  });
  settle(shown.map((c) => c.id), links, at, heaviest);
  const most = Math.max(1, ...shown.map((c) => c.sources));
  const tone = (p: string | null) => (p === "learning" ? "fill-gold" : p === "known" ? "fill-success" : "fill-node");
  return (
    <svg viewBox="0 0 400 260" preserveAspectRatio="xMidYMid meet" aria-hidden="true" className="mini-map">
      {links.map((l) => {
        const a = at.get(l.a)!, b = at.get(l.b)!;
        const inside = bucketOf.get(l.a) === bucketOf.get(l.b) && bucketOf.get(l.a)! < groups.length;
        return <line key={`${l.a}-${l.b}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="stroke-link"
          strokeWidth={0.4 + strength(l.weight, heaviest) * 0.22} opacity={inside ? 1 : 0.3} />;
      })}
      {shown.map((c) => {
        const p = at.get(c.id)!;
        return <circle key={c.id} cx={p.x} cy={p.y} r={2.2 + 4.5 * Math.sqrt(c.sources / most)} className={tone(c.progress)} />;
      })}
    </svg>
  );
}

/**
 * A short Fruchterman-Reingold pass (deterministic: fixed start, fixed rounds), then a fit into the drawing box with a
 * margin for the heading above and the caption below. Forty concepts at most, so this is a few thousand steps.
 */
function settle(ids: string[], links: GraphOverview["links"], at: Map<string, { x: number; y: number }>, heaviest: number) {
  const n = ids.length;
  if (n < 2) return;
  const k = Math.sqrt((400 * 260) / n) * 0.55;
  let heat = 40;
  for (let round = 0; round < 120; round++) {
    const move = new Map(ids.map((id) => [id, { x: 0, y: 0 }]));
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = at.get(ids[i]!)!, b = at.get(ids[j]!)!;
        const dx = a.x - b.x || 0.01, dy = a.y - b.y || 0.01, d = Math.max(1, Math.hypot(dx, dy)), f = (k * k) / d;
        const ma = move.get(ids[i]!)!, mb = move.get(ids[j]!)!;
        ma.x += (dx / d) * f; ma.y += (dy / d) * f; mb.x -= (dx / d) * f; mb.y -= (dy / d) * f;
      }
    }
    for (const l of links) {
      const a = at.get(l.a)!, b = at.get(l.b)!;
      const dx = a.x - b.x, dy = a.y - b.y, d = Math.max(1, Math.hypot(dx, dy)), f = ((d * d) / k) * (0.4 + 0.15 * strength(l.weight, heaviest));
      const ma = move.get(l.a)!, mb = move.get(l.b)!;
      ma.x -= (dx / d) * f; ma.y -= (dy / d) * f; mb.x += (dx / d) * f; mb.y += (dy / d) * f;
    }
    for (const id of ids) {
      const p = at.get(id)!, m = move.get(id)!, len = Math.max(0.01, Math.hypot(m.x, m.y));
      // A gentle pull to the middle keeps separate parts of the graph from drifting apart.
      p.x += (m.x / len) * Math.min(len, heat) + (200 - p.x) * 0.02;
      p.y += (m.y / len) * Math.min(len, heat) + (130 - p.y) * 0.02;
    }
    heat *= 0.96;
  }
  const xs = ids.map((id) => at.get(id)!.x), ys = ids.map((id) => at.get(id)!.y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const scale = Math.min(360 / Math.max(1, x1 - x0), 165 / Math.max(1, y1 - y0));
  for (const id of ids) {
    const p = at.get(id)!;
    p.x = 200 + (p.x - (x0 + x1) / 2) * scale;
    p.y = 134 + (p.y - (y0 + y1) / 2) * scale;
  }
}

function HeroTile({ map, graph, search }: { map: LibraryMap | null; graph: GraphOverview | null; search: ReactNode }) {
  const saved = map?.total_items ? plural(map.total_items, "saved post or repository", "saved posts and repositories") : "Your saved posts and repositories";
  const read = graph?.concept_count ? `, read into ${plural(graph.concept_count, "concept")} and ${plural(graph.edges, "connection")}` : "";
  const lede = map?.total_items || graph?.concept_count ? `${saved}${read}. ` : "";
  return (
    <Tile className="ledger-page rise col-span-2 gap-3.5 pl-9 md:col-span-12 md:pl-14 bento:col-span-7" aria-labelledby="home-hero">
      <h1 className="sr-only">Home</h1>
      <p id="home-hero" className="hero-title font-serif text-2xl font-semibold leading-tight text-ink md:text-3xl">Everything you saved, kept in order.</p>
      <p className="reading-measure text-base text-ink-2">
        {lede}Nothing leaves this computer unless you ask for an answer.
      </p>
      {search}
      <p className="text-sm text-ink-3">Search is free and finds what you saved. It does not write answers.</p>
    </Tile>
  );
}

function AskTile({ ask, topic }: { ask: AskHome | null; topic: string | null }) {
  const budget = ask?.budget;
  const each = budget && budget.requests > 0 ? `About ${rupees(Math.round(budget.spent_micros / budget.requests))} an answer. ` : "";
  return (
    <Tile tone="block" className="rise rise-1 col-span-2 md:col-span-12 bento:col-span-5" aria-labelledby="home-ask">
      <h2 id="home-ask" className="flex items-center gap-2 font-serif text-2xl font-semibold"><SparkIcon />Ask Chitragupta</h2>
      <p className="text-base text-on-block/85">A written answer drawn from your saved items, with citations you can open and check.</p>
      <Link href="/ask" prefetch={false}
        className="flex min-h-12 w-full items-center gap-2 rounded-md border-2 border-on-block/45 bg-on-block/15 py-1 pl-3.5 pr-1.5 text-base text-on-block">
        <span className="min-w-0 flex-1 truncate">{topic ? `What have I saved about ${topic}?` : "Ask about what you saved"}</span>
        <span className="rounded-sm bg-on-block px-3.5 py-1.5 font-semibold text-block">Ask</span>
      </Link>
      <div className="mt-auto flex flex-col gap-2">
        {budget ? (
          <>
            <p className="flex items-center gap-2 text-sm text-on-block/85"><Coin />{each}{rupees(budget.spent_micros)} of {rupees(budget.cap_micros)} used.</p>
            <Meter value={budget.spent_micros} max={budget.cap_micros} className="fill-gold" />
          </>
        ) : <p className="flex items-center gap-2 text-sm text-on-block/85"><Coin />Each answer is one paid Sarvam request; Ask shows the cost first.</p>}
        {ask && !ask.setup.ready ? <p className="text-sm">Sarvam is not set up yet, so Ask cannot answer. Ask explains what is missing.</p> : null}
      </div>
    </Tile>
  );
}

function TopicsTile({ map }: { map: LibraryMap }) {
  const top = [...map.categories].filter((c) => c.item_count > 0).sort((a, b) => b.item_count - a.item_count).slice(0, 7);
  const most = Math.max(1, ...top.map((c) => c.item_count));
  return (
    <Tile className="col-span-2 md:col-span-6 bento:col-span-4 bento:row-span-2" aria-labelledby="home-topics" data-testid="home-topics">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="home-topics" className={HEADING}>Topics</h2>
        <Link href="/library" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>Browse all {formatCount(map.total_items)}</Link>
      </div>
      {top.length ? (
        <ul className="-mx-2.5 flex flex-col gap-2">
          {top.map((c) => (
            <li key={c.id}>
              <Link href={topicHref(c.id)} prefetch={false} className="flex min-h-11 flex-col justify-center gap-1 rounded-md px-2.5 py-2 hover:bg-accent-soft">
                <span className="flex items-baseline justify-between gap-2.5">
                  <span className="truncate font-semibold text-ink">{c.name}</span>
                  <span className="shrink-0 text-sm tabular-nums text-ink-3">{formatCount(c.item_count)}</span>
                </span>
                <Meter value={c.item_count} max={most} thin />
              </Link>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">Saved items are being sorted into topics on this computer.</p>}
      <p className="mt-auto text-sm text-ink-3">
        {formatCount(map.placed_items)} of {formatCount(map.total_items)} placed. New items are sorted on this computer, by themselves.
      </p>
    </Tile>
  );
}

function KnowledgeTile({ graph, wide }: { graph: GraphOverview | null; wide: boolean }) {
  const learning = graph?.concepts.filter((c) => c.progress === "learning").length ?? 0;
  const known = graph?.concepts.filter((c) => c.progress === "known").length ?? 0;
  return (
    <Tile tone="graph" flush className={`rise rise-3 tile-graph-min col-span-2 md:col-span-6 bento:row-span-2 ${wide ? "bento:col-span-9" : "bento:col-span-5"}`}
      aria-labelledby="home-knowledge-heading" data-testid="home-knowledge">
      {graph?.concept_count ? <MiniGraph graph={graph} /> : null}
      <div className="relative px-4 pt-4">
        <h2 id="home-knowledge-heading" className={`${HEADING} text-ink`}><GraphIcon />Knowledge</h2>
      </div>
      <div className="caption-fade relative mt-auto flex flex-wrap items-end gap-2.5 px-4 pb-3.5 pt-8">
        <p className="min-w-0 flex-1 text-base text-ink-2">
          {graph ? (graph.concept_count
            ? `${plural(graph.concept_count, "concept")}${learning ? `, ${formatCount(learning)} you are learning` : ""}${known ? `, ${formatCount(known)} you know` : ""}.`
            : "Concepts appear once two saved sources mention the same idea.")
            : "Concepts in what you saved, how they connect, and what to learn next."}
        </p>
        <Link href="/knowledge" prefetch={false} className={buttonClass("primary")}>Open the graph</Link>
      </div>
    </Tile>
  );
}

function ReviewTile({ map }: { map: LibraryMap }) {
  const waiting = map.review_count + map.unsorted_count;
  const content = (
    <>
      <h2 id="home-review" className={HEADING}><InboxIcon />Review</h2>
      <span className="tile-figure">{formatCount(waiting)}</span>
      <span className="text-base">{waiting ? `${waiting === 1 ? "post needs" : "posts need"} a place` : "Every organized post has a place"}</span>
    </>
  );
  return (
    <Tile tone="review" className="col-span-1 md:col-span-6 bento:col-span-3" aria-labelledby="home-review" data-testid="review-card">
      {waiting ? (
        <Link href={map.review_count ? "/library?view=review" : "/library?view=review&status=unsorted"} prefetch={false}
          aria-label={`Review ${formatCount(waiting)} ${waiting === 1 ? "post that needs" : "posts that need"} a place`}
          className="flex flex-1 flex-col gap-2.5 rounded-md">
          {content}
        </Link>
      ) : <div className="flex flex-1 flex-col gap-2.5">{content}</div>}
    </Tile>
  );
}

function StarsTile({ initial, single }: { initial: GitHubStatus | null; single: boolean }) {
  // `single`: no Topics or Review tiles, so Stars takes the phone row and stands beside Knowledge for both rows.
  const api = useApi();
  const [latest, setLatest] = useState<GitHubStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const stars = latest ?? initial;
  async function sync() {
    if (!api || busy) return;
    setBusy(true);
    setError(null);
    try {
      setLatest(await api.syncGitHub());
    } catch (problem) {
      setError(asApiError(problem));
    } finally {
      setBusy(false);
    }
  }
  const added = stars?.run?.finished_at && stars.run.added ? `, ${formatCount(stars.run.added)} new` : "";
  return (
    <Tile tone="inverse" className={`rise rise-4 ${single ? "col-span-2 bento:row-span-2" : "col-span-1"} md:col-span-6 bento:col-span-3`} aria-labelledby="home-stars" data-testid="home-stars">
      <Link href="/library?view=stars" prefetch={false} aria-label="Open GitHub Stars" className="flex flex-1 flex-col gap-2.5 rounded-md">
        <h2 id="home-stars" className={HEADING}><StarIcon />GitHub Stars</h2>
        {stars?.configured ? (
          <>
            <span className="tile-figure">{formatCount(stars.counts.starred)}</span>
            <span className="text-sm text-on-inverse/75">
              {stars.counts.starred === 1 ? "repository" : "repositories"}. Last sync {formatDateTime(stars.last_success_at)}{added}.
            </span>
          </>
        ) : <span className="text-base text-on-inverse/75">{stars ? "Not set up yet. Saved shows how to connect it." : "Your starred repositories, with their READMEs."}</span>}
      </Link>
      {stars?.configured ? (
        <button type="button" onClick={() => void sync()} aria-disabled={busy || undefined}
          className="inline-flex min-h-11 items-center justify-center self-start rounded-md border border-on-inverse/55 px-4 text-base font-medium text-on-inverse hover:bg-on-inverse/10 aria-disabled:opacity-60">
          {busy ? "Syncing…" : "Sync now"}
        </button>
      ) : null}
      {error ? <p role="alert" className="text-sm">Sync did not run. ({error.code})</p> : null}
    </Tile>
  );
}

function DiscoveryTile({ open, span }: { open: number; span: string }) {
  return (
    <Tile className={`col-span-2 md:col-span-12 ${span}`} aria-labelledby="home-discovery" data-testid="home-discovery">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="home-discovery" className={HEADING}>Discovery</h2>
        <Link href="/knowledge?view=discoveries" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>{open ? `All ${formatCount(open)}` : "All discoveries"}</Link>
      </div>
      <Discoveries limit={1} compact />
      {open ? null : <p className="text-sm text-ink-3">No discoveries waiting. New ones appear when a new source shares concepts with another.</p>}
    </Tile>
  );
}

function NextTile({ path, span }: { path: LearningPath; span: string }) {
  const next = path.next.slice(0, 3);
  return (
    <Tile className={`col-span-2 ${span}`} aria-labelledby="home-next" data-testid="home-next">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="home-next" className={HEADING}>Next to learn</h2>
        <Link href="/knowledge?view=path" prefetch={false} className={`${TILE_LINK} text-accent-strong`}>Path</Link>
      </div>
      {next.length ? (
        <ul className="flex flex-col">
          {next.map((r) => (
            <li key={r.id} className="flex items-start gap-2.5 border-t border-line py-2">
              <span aria-hidden="true" className="mt-4 size-2.5 shrink-0 rounded-full bg-node" />
              <div className="flex min-w-0 flex-col">
                <Link href={`/knowledge?concept=${r.id}`} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-accent-strong underline underline-offset-2 wrap-anywhere">{r.label}</Link>
                <p className="line-clamp-2 text-sm text-ink-3">{r.because.length ? `Because you marked ${r.because.map((b) => b.label).join(" and ")}` : r.why}</p>
              </div>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">Mark a concept as learning or known, and suggestions follow from what you saved.</p>}
    </Tile>
  );
}

function ContinueTile({ items, span }: { items: ItemSummary[]; span: string }) {
  return (
    <Tile className={`col-span-2 ${span}`} aria-labelledby="shelf-resume" data-shelf="shelf-resume" data-testid="home-continue">
      <h2 id="shelf-resume" className={HEADING}>Continue</h2>
      <ul className="flex flex-col">
        {items.slice(0, 4).map((item) => (
          <li key={item.id} className="flex items-center gap-2.5 border-t border-line py-1.5">
            <Monogram name={item.author_label ?? itemTitle(item)} />
            <Link href={itemHref(item)} prefetch={false} className="inline-flex min-h-11 min-w-0 items-center font-semibold text-accent-strong underline underline-offset-2">
              <span className="line-clamp-2 wrap-anywhere">{itemTitle(item)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Tile>
  );
}

function RecentShelf({ ids, items }: { ids: string[]; items: Map<string, ItemSummary> }) {
  const shown = ids.map((itemId) => items.get(itemId)).filter((item): item is ItemSummary => Boolean(item));
  if (!shown.length) return null;
  return (
    <section aria-labelledby="shelf-recent" data-shelf="shelf-recent" className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id="shelf-recent" className="font-serif text-xl font-semibold text-ink">Recently added</h2>
        <p className="text-base text-ink-2">The newest posts you saved.</p>
      </div>
      <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {shown.map((item) => <ItemRow key={item.id} item={item} />)}
      </ul>
    </section>
  );
}

type ItemShelf = Extract<Shelf, { item_ids: string[] }>;

function itemShelf(shelves: Shelf[], kind: ItemShelf["kind"]): ItemShelf | undefined {
  return shelves.find((s): s is ItemShelf => s.kind === kind);
}

function shelfItems(shelves: Shelf[], kind: ItemShelf["kind"], items: Map<string, ItemSummary>): ItemSummary[] {
  return (itemShelf(shelves, kind)?.item_ids ?? []).map((id) => items.get(id)).filter((item): item is ItemSummary => Boolean(item));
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
  const topic = map ? [...map.categories].filter((c) => c.item_count > 0).sort((a, b) => b.item_count - a.item_count)[0]?.name ?? null : null;
  const resume = shelfItems(shelves, "resume", items);
  const recent = itemShelf(shelves, "recent");
  const hasMap = Boolean(map?.total_items);
  const hasNext = pathResource.status === "ready" && Boolean(graph?.concept_count);
  const hasDisc = Boolean(graph?.concept_count);
  // The last row shares 12 columns: Discovery 5, Next 4, Continue 3; a missing tile's columns go to Discovery.
  const discSpan = hasNext && resume.length ? "bento:col-span-5" : hasNext ? "bento:col-span-8" : resume.length ? "bento:col-span-9" : "bento:col-span-12";
  const pairSpan = hasNext && resume.length ? "md:col-span-6" : "md:col-span-12";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-8">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-12 md:gap-4">
        <HeroTile map={map} graph={graph} search={search.form} />
        <AskTile ask={askResource.status === "ready" ? askResource.data : null} topic={topic} />
        {search.results ? <div className="col-span-2 md:col-span-12">{search.results}</div> : null}
        {hasMap ? <TopicsTile map={map!} /> : null}
        <KnowledgeTile graph={graph} wide={!hasMap} />
        {hasMap ? <ReviewTile map={map!} /> : null}
        <StarsTile initial={starsResource.status === "ready" ? starsResource.data : null} single={!hasMap} />
        {hasDisc ? <DiscoveryTile open={graph!.discoveries} span={discSpan} /> : null}
        {hasNext ? <NextTile path={pathResource.data as LearningPath} span={`${pairSpan} ${hasDisc ? "bento:col-span-4" : "bento:col-span-6"}`} /> : null}
        {resume.length ? <ContinueTile items={resume} span={`${pairSpan} ${hasDisc ? "bento:col-span-3" : "bento:col-span-6"}`} /> : null}
      </div>
      {mapResource.status === "error" && mapResource.error.code !== "library_map_unavailable"
        ? <p role="alert" className="text-base text-danger" data-testid="map-error">Your topics could not be loaded.</p> : null}
      {recent ? <RecentShelf ids={recent.item_ids} items={items} /> : null}
    </div>
  );
}

