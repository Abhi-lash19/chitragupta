"use client";
// Knowledge (D-78, v2 layout): the concepts found in what was saved, how they connect, discoveries and the learning
// path, as four views in the address (?view=graph|concepts|discoveries|path; ?concept=<id> opens one concept).
// Reading this page never calls a provider; explanations and suggestions are explicit, marigold, paid actions.
// The Concepts view is the keyboard and screen-reader path to everything the graph shows.
import dynamic from "next/dynamic";
import Link from "next/link";
import type { ReactNode } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { MAP_LIMIT } from "@/lib/api/client";
import { useResource } from "@/lib/api/provider";
import type { ConceptNode, ConceptPairEvidence, GraphOverview } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";
import { itemHref, itemTitle } from "@/lib/items";
import { ConceptDetail, type ConceptSection } from "./concept-detail";
import type { GraphCover, GraphSelection } from "./concept-graph";
import { Discoveries } from "./discoveries";
import { ChevronDownIcon, ChevronUpIcon, CloseIcon, SparkIcon } from "./icons";
import { PROGRESS_TEXT, Quote } from "./knowledge-parts";
import { LearningPathView } from "./learning-path";
import { ErrorState } from "./states";
import { Badge, Button, LiveStatus, PageHeader, Skeleton, StatePanel, Tabs, Tile, buttonClass, tabPanelProps } from "./ui";

const ConceptGraph = dynamic(() => import("./concept-graph"), { ssr: false, loading: () => <Skeleton className="absolute inset-0" /> });
const LIST_PAGE = 30;
type View = "graph" | "concepts" | "discoveries" | "path";
const VIEWS: View[] = ["graph", "concepts", "discoveries", "path"];
const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere";

export function KnowledgeView() {
  const params = useSearchParams();
  const router = useRouter();
  const asked = params.get("view") as View | null;
  const view: View = asked && VIEWS.includes(asked) ? asked : "graph";
  const linkedConcept = params.get("concept");
  const [graphVersion, setGraphVersion] = useState(0);
  const [pathVersion, setPathVersion] = useState(0);
  const [resource, reload] = useResource<GraphOverview>((c) => c.getKnowledgeGraph(MAP_LIMIT), [graphVersion]);
  const [last, setLast] = useState<GraphOverview | null>(null);
  // A reread after an owner change keeps showing the previous overview instead of a loading flash.
  if (resource.status === "ready" && resource.data !== last) setLast(resource.data);
  const overview = resource.status === "ready" ? resource.data : last;
  const refreshGraph = useCallback(() => setGraphVersion((n) => n + 1), []);
  const changedElsewhere = useCallback(() => { setGraphVersion((n) => n + 1); setPathVersion((n) => n + 1); }, []);
  const go = (next: View) => router.replace(`/knowledge?view=${next}`, { scroll: false });

  const uiState = overview ? (overview.concept_count ? "ready" : "empty") : resource.status === "error" ? "error" : "loading";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-3">
      {!overview || !overview.concept_count ? (
        <PageHeader title="Knowledge" description="Concepts found in what you saved, how they connect, and what to learn next. Every concept shows the exact text it was found in." />
      ) : null}
      {!overview ? (resource.status === "error" ? <ErrorState error={resource.error} onRetry={reload} /> : (
        <>
          <LiveStatus>Loading your knowledge graph…</LiveStatus>
          <Skeleton className="h-64" />
        </>
      )) : !overview.concept_count ? (
        <StatePanel icon={<SparkIcon />} title="No concepts yet"
          action={<Link href="/import" prefetch={false} className={buttonClass("primary")}>Import your bookmarks</Link>}>
          Concepts appear here once your saved posts and repositories have been read. A concept needs at least two saved sources that mention it.
        </StatePanel>
      ) : (
        <>
          {/* Prototype sub-header: the title and the four views on one row; the graph's own counts sit on the canvas. */}
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <h1 className="font-serif text-2xl font-semibold text-ink md:text-3xl">Knowledge</h1>
            <Tabs label="Knowledge views" idPrefix="knowledge" value={view} onChange={go} className="max-md:w-full"
              items={[{ key: "graph", label: "Graph" }, { key: "concepts", label: "Concepts" },
                { key: "discoveries", label: "Discoveries", count: overview.discoveries }, { key: "path", label: "Path" }]} />
          </div>
          <p className={view === "graph" ? "sr-only" : "text-sm text-ink-2"} data-testid="graph-counts">
            {plural(overview.concept_count, "concept")} from {plural(overview.sources, "saved source")}, {plural(overview.edges, "evidence-backed connection")} between saved items.
          </p>
          {overview.pending ? (
            <p role="status" className="rounded-md border border-line bg-subtle p-3 text-base text-ink-2" data-testid="graph-pending">
              Still adding new or changed sources. Concepts and connections grow as they are read.
            </p>
          ) : null}
          <div {...tabPanelProps("knowledge", view)} className="outline-none">
            {view === "graph" ? <GraphView key={linkedConcept ?? ""} overview={overview} initial={linkedConcept} onChanged={changedElsewhere} />
              : view === "concepts" ? <ConceptsList overview={overview} initial={linkedConcept} onChanged={changedElsewhere} />
              : view === "discoveries" ? (
                <section aria-labelledby="discoveries-heading" className="flex flex-col gap-3">
                  <h2 id="discoveries-heading" className="font-serif text-xl font-semibold text-ink">Discoveries</h2>
                  <p className="reading-measure text-base text-ink-2">Two saved items that share concepts. Useful confirms the connection, Not useful hides it for good, Dismiss only hides this suggestion.</p>
                  <Discoveries onAnswered={refreshGraph} />
                </section>
              ) : (
                <Tile aria-labelledby="path-heading">
                  <h2 id="path-heading" className="font-serif text-xl font-semibold text-ink">Learning path</h2>
                  <LearningPathView version={pathVersion} onChanged={refreshGraph} />
                </Tile>
              )}
          </div>
        </>
      )}
    </div>
  );
}

type Section = Exclude<ConceptSection, "all">;

/** Matches a media query on the client (false during the server render). */
function useMedia(query: string): boolean {
  return useSyncExternalStore((change) => {
    const list = window.matchMedia(query);
    list.addEventListener("change", change);
    return () => list.removeEventListener("change", change);
  }, () => window.matchMedia(query).matches, () => false);
}

function GraphView({ overview, initial, onChanged }: { overview: GraphOverview; initial: string | null; onChanged: () => void }) {
  const [selected, setSelected] = useState<string | null>(initial);
  const [pair, setPair] = useState<[string, string] | null>(null);
  const [section, setSection] = useState<Section>("mentions");
  const [full, setFull] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const docked = useMedia("(min-width: 62.5rem)");
  const small = useMedia("(max-width: 47.99rem)");
  const [peek, setPeek] = useState(168);
  const chooseConcept = (id: string | null) => { setPair(null); setSelected(id); if (!id) setFull(false); };
  const choosePair = (a: string, b: string) => { setPair([a, b]); };
  const closeAll = () => { setPair(null); setSelected(null); setFull(false); };
  const hasSelection = Boolean(selected || pair);
  const selection: GraphSelection = pair ? { kind: "edge", a: pair[0], b: pair[1] } : selected ? { kind: "node", id: selected } : null;
  const links = (id: string) => overview.links.filter((l) => l.a === id || l.b === id).length;

  // The phone sheet peeks by exactly the height of the inspector's head, so the head is never clipped.
  useEffect(() => {
    const host = frame.current;
    if (!host || !small) return;
    const measure = () => {
      const head = host.querySelector<HTMLElement>("[data-kn-head]");
      if (!head) return;
      const height = Math.ceil(head.getBoundingClientRect().height);
      host.style.setProperty("--peek", `${height}px`);
      setPeek(height);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    const head = host.querySelector("[data-kn-head]");
    if (head) observer.observe(head);
    return () => observer.disconnect();
  }, [small, selected, pair, section]);

  // Escape closes the selection (and the sheet), as in the prototype.
  useEffect(() => {
    if (!hasSelection) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape" && !event.defaultPrevented) closeAll(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [hasSelection]);

  const cover: GraphCover = small ? { right: 0, bottom: hasSelection ? (full ? 0 : peek + 8) : 0 }
    : { right: docked ? 0 : hasSelection ? 360 : 0, bottom: 0 };
  const iconButton = "inline-flex size-11 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-accent-soft hover:text-ink";
  const chrome = (closeLabel: string) => (
    <>
      {small ? (
        <button type="button" className={iconButton} aria-label={full ? "Collapse details and show the graph" : "Expand details"} onClick={() => setFull(!full)}>
          {full ? <ChevronDownIcon /> : <ChevronUpIcon />}
        </button>
      ) : null}
      <button type="button" className={iconButton} aria-label={closeLabel} onClick={closeAll}><CloseIcon /></button>
    </>
  );
  const grab = small && hasSelection ? (
    <button type="button" className="kn-grab min-h-11 w-full" aria-label={full ? "Collapse details" : "Expand details"} onClick={() => setFull(!full)}>
      <span aria-hidden="true" className="mx-auto block h-1.5 w-11 rounded-full bg-edge opacity-60" />
    </button>
  ) : null;

  return (
    <div ref={frame} className="kn-frame" data-selected={hasSelection ? "" : undefined} data-sheet={full ? "full" : "peek"}>
      <div className="kn-canvas">
        <ConceptGraph concepts={overview.concepts} links={overview.links} selection={selection} onSelect={chooseConcept} onSelectEdge={choosePair} cover={cover} />
      </div>
      <aside aria-label="Details" className="kn-insp" data-testid="graph-inspector" inert={!docked && !hasSelection}>
        {grab}
        {pair ? (
          <PairEvidence key={pair.join("|")} a={pair[0]} b={pair[1]} chrome={chrome("Close the connection")} onSelect={chooseConcept} />
        ) : selected ? (
          <ConceptDetail key={selected} conceptId={selected} section={section} onChanged={onChanged} onSelect={chooseConcept} onSelectPair={choosePair}
            inspector={{ chrome: chrome("Close the concept"), onSection: setSection, links: links(selected) }} />
        ) : (
          <Overview overview={overview} onSelect={chooseConcept} links={links} />
        )}
      </aside>
    </div>
  );
}

/** The inspector with nothing selected (prototype "Your knowledge"): counts and the most connected concepts. */
function Overview({ overview, onSelect, links }: { overview: GraphOverview; onSelect: (id: string) => void; links: (id: string) => number }) {
  const top = [...overview.concepts].map((c) => ({ c, n: links(c.id) })).sort((a, b) => b.n - a.n || b.c.sources - a.c.sources).slice(0, 8);
  const learning = overview.concepts.filter((c) => c.progress === "learning").length;
  const stat = (value: number, label: string) => (
    <div className="flex flex-col rounded-md bg-subtle px-3 py-2"><span className="font-serif text-2xl font-semibold text-ink">{formatCount(value)}</span><span className="text-sm text-ink-3">{label}</span></div>
  );
  return (
    <>
      <div data-kn-head="" className="flex flex-col gap-1 border-b border-line px-4 pb-2.5 pt-3.5">
        <h2 className="font-serif text-2xl font-semibold text-ink">Your knowledge</h2>
        <p className="text-sm text-ink-3">Reading this page never calls a provider.</p>
      </div>
      <div className="kn-body flex flex-col gap-3.5 px-4 pb-5 pt-3.5">
        <div className="grid grid-cols-3 gap-2">{stat(overview.concept_count, "Concepts")}{stat(overview.links.length, "Links")}{stat(learning, "Learning")}</div>
        <h3 className="text-sm font-semibold text-ink-2">Most connected</h3>
        <ul className="flex flex-col">
          {top.map(({ c, n }) => (
            <li key={c.id} className="flex items-center gap-2.5 border-t border-line py-1">
              <span aria-hidden="true" className={`size-2.5 shrink-0 rounded-full ${c.progress === "learning" ? "bg-gold" : c.progress === "known" ? "bg-success" : "bg-node"}`} />
              <button type="button" onClick={() => onSelect(c.id)}
                className="inline-flex min-h-11 min-w-0 flex-1 items-center text-left font-semibold text-accent-strong underline underline-offset-2 wrap-anywhere">{c.label}</button>
              <span className="shrink-0 text-sm text-ink-3">{plural(n, "link")}</span>
            </li>
          ))}
        </ul>
        <p className="rounded-md border border-line bg-subtle p-3 text-sm text-ink-2">Select a concept to see where your sources mention it. Select a line to see what two concepts share.</p>
      </div>
    </>
  );
}

/** One line of the map: every saved source that mentions both concepts, with the exact text for each (free). */
function PairEvidence({ a, b, chrome, onSelect }: { a: string; b: string; chrome: ReactNode; onSelect: (id: string) => void }) {
  const [resource, reload] = useResource<ConceptPairEvidence>((c) => c.getConceptPairEvidence(a, b), [a, b]);
  if (resource.status !== "ready") {
    return (
      <div className="flex flex-col gap-3 p-4">
        <div data-kn-head="" className="flex items-start justify-end gap-2">{chrome}</div>
        {resource.status === "loading" ? <Skeleton className="h-40" /> : (
          <>
            <p className="text-base text-danger">The shared sources could not be loaded. ({resource.error.code})</p>
            <div className="flex gap-2"><Button onClick={reload}>Try again</Button></div>
          </>
        )}
      </div>
    );
  }
  const e = resource.data;
  const strength = e.shared >= 4 ? "A strong link." : e.shared >= 2 ? "A moderate link." : "A weak link.";
  return (
    <div className="flex min-h-0 flex-1 flex-col" data-testid="pair-evidence">
      <div data-kn-head="" className="flex items-start gap-2 border-b border-line px-4 pb-2.5 pt-3.5">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <p className="text-sm text-ink-3">Link between two concepts</p>
          <h2 className="font-serif text-xl font-semibold text-ink wrap-anywhere">{e.a.label} and {e.b.label}</h2>
          <p className="text-sm text-ink-3">
            {plural(e.shared, "saved source")} {e.shared === 1 ? "mentions" : "mention"} both. {strength}{e.shared > e.sources.length ? ` The first ${e.sources.length} are shown.` : ""}
          </p>
        </div>
        {chrome}
      </div>
      <div className="kn-body flex flex-col gap-3.5 px-4 pb-5 pt-3.5">
      <div className="grid grid-cols-2 gap-2">
        <Button onClick={() => onSelect(e.a.id)} className="min-w-0 whitespace-normal text-center">{e.a.label}</Button>
        <Button onClick={() => onSelect(e.b.id)} className="min-w-0 whitespace-normal text-center">{e.b.label}</Button>
      </div>
      <h3 className="text-sm font-semibold text-ink-2">Where they appear together</h3>
      {e.sources.length ? (
        <ul className="flex flex-col gap-3" aria-label="Shared sources">
          {e.sources.map((s, n) => {
            const href = s.item ? itemHref(s.item) : s.session_id ? `/research/${s.session_id}` : null;
            const name = s.item ? itemTitle(s.item) : s.kind === "evidence" ? "Research evidence" : "Saved source";
            return (
              <li key={n} className="flex flex-col gap-1.5">
                {href ? <Link href={href} prefetch={false} className={LINK}>{name}</Link> : <p className="font-medium text-ink">{name}</p>}
                <Quote label={e.a.label}>{s.quote_a}</Quote>
                {s.quote_b !== s.quote_a ? <Quote label={e.b.label}>{s.quote_b}</Quote> : null}
              </li>
            );
          })}
        </ul>
      ) : <p className="text-base text-ink-2">No saved source mentions both any more.</p>}
      </div>
    </div>
  );
}

function ConceptsList({ overview, initial, onChanged }: { overview: GraphOverview; initial: string | null; onChanged: () => void }) {
  const [selected, setSelected] = useState<string | null>(initial);
  const [filter, setFilter] = useState("");
  const [all, setAll] = useState(false);
  const needle = filter.trim().toLocaleLowerCase();
  const matching = needle ? overview.concepts.filter((c) => c.label.toLocaleLowerCase().includes(needle)) : overview.concepts;
  const listed = all || needle ? matching : matching.slice(0, LIST_PAGE);
  const selectedNode = overview.concepts.find((c) => c.id === selected);

  return (
    <section aria-labelledby="concepts-heading" className="flex flex-col gap-4" data-testid="concepts">
      <h2 id="concepts-heading" className="sr-only">Concepts</h2>
      <div className="flex flex-col gap-1.5 md:w-96">
        <label htmlFor="concept-filter" className="text-sm font-medium text-ink-2">Find a concept</label>
        <input id="concept-filter" type="search" value={filter} maxLength={80} onChange={(e) => setFilter(e.target.value)}
          className="min-h-11 w-full rounded-md border border-control bg-surface px-3 text-base text-ink placeholder:text-ink-3" />
      </div>
      {selected && !selectedNode ? (
        // A concept the owner just rejected (or one no longer in the graph) stays open here, so it can be undone.
        <div className="rounded-md border border-line bg-surface p-3">
          <p className="text-sm text-ink-3">This concept is no longer in the graph.</p>
          <ConceptDetail key={selected} conceptId={selected} onChanged={onChanged} onSelect={setSelected} />
        </div>
      ) : null}
      {listed.length ? (
        <ul className="grid grid-cols-1 gap-2 lg:grid-cols-2" aria-label="Concepts">
          {listed.map((c) => <ConceptRow key={c.id} concept={c} open={selected === c.id} onToggle={() => setSelected(selected === c.id ? null : c.id)}
            onChanged={onChanged} onSelect={setSelected} />)}
        </ul>
      ) : <p className="text-base text-ink-2">No concept matches “{filter.trim()}”.</p>}
      {!all && !needle && matching.length > LIST_PAGE ? (
        <Button className="self-start" onClick={() => setAll(true)}>Show all {formatCount(matching.length)} concepts</Button>
      ) : null}
    </section>
  );
}

function ConceptRow({ concept: c, open, onToggle, onChanged, onSelect }: {
  concept: ConceptNode; open: boolean; onToggle: () => void; onChanged: () => void; onSelect: (id: string) => void;
}) {
  return (
    <li className={`flex flex-col gap-2 rounded-md border bg-surface ${open ? "border-edge shadow-sm lg:col-span-2" : "border-line"}`} data-concept={c.id}>
      <button type="button" aria-expanded={open} onClick={onToggle}
        className="flex min-h-11 w-full flex-wrap items-center justify-between gap-2 rounded-md px-3 py-2 text-left hover:bg-subtle">
        <span className="font-medium text-ink wrap-anywhere">{c.label}</span>
        <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
          {c.progress ? <Badge tone={c.progress === "known" ? "success" : c.progress === "learning" ? "warn" : "neutral"}>{PROGRESS_TEXT[c.progress]}</Badge> : null}
          <span>{plural(c.sources, "source")}</span>
        </span>
      </button>
      {open ? <div className="px-3 pb-3"><ConceptDetail conceptId={c.id} onChanged={onChanged} onSelect={onSelect} /></div> : null}
    </li>
  );
}
