"use client";
// Knowledge (D-78, v2 layout): the concepts found in what was saved, how they connect, discoveries and the learning
// path, as four views in the address (?view=graph|concepts|discoveries|path; ?concept=<id> opens one concept).
// Reading this page never calls a provider; explanations and suggestions are explicit, marigold, paid actions.
// The Concepts view is the keyboard and screen-reader path to everything the graph shows.
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { useResource } from "@/lib/api/provider";
import type { ConceptNode, ConceptPairEvidence, GraphOverview } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";
import { itemHref, itemTitle } from "@/lib/items";
import { ConceptDetail, type ConceptSection } from "./concept-detail";
import type { ProgressFilter } from "./concept-graph";
import { Discoveries } from "./discoveries";
import { CloseIcon, SearchIcon, SparkIcon } from "./icons";
import { PROGRESS_TEXT, Quote } from "./knowledge-parts";
import { LearningPathView } from "./learning-path";
import { ErrorState } from "./states";
import { Badge, Button, LiveStatus, PageHeader, Skeleton, StatePanel, Tabs, Tile, buttonClass, tabPanelProps } from "./ui";

const ConceptGraph = dynamic(() => import("./concept-graph"), { ssr: false, loading: () => <Skeleton className="h-112 md:h-136 lg:h-160" /> });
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
  const [resource, reload] = useResource<GraphOverview>((c) => c.getKnowledgeGraph(), [graphVersion]);
  const [last, setLast] = useState<GraphOverview | null>(null);
  // A reread after an owner change keeps showing the previous overview instead of a loading flash.
  if (resource.status === "ready" && resource.data !== last) setLast(resource.data);
  const overview = resource.status === "ready" ? resource.data : last;
  const refreshGraph = useCallback(() => setGraphVersion((n) => n + 1), []);
  const changedElsewhere = useCallback(() => { setGraphVersion((n) => n + 1); setPathVersion((n) => n + 1); }, []);
  const go = (next: View) => router.replace(`/knowledge?view=${next}`, { scroll: false });

  const uiState = overview ? (overview.concept_count ? "ready" : "empty") : resource.status === "error" ? "error" : "loading";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <PageHeader title="Knowledge" description="Concepts found in what you saved, how they connect, and what to learn next. Every concept shows the exact text it was found in." />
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
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Tabs label="Knowledge views" idPrefix="knowledge" value={view} onChange={go}
              items={[{ key: "graph", label: "Graph" }, { key: "concepts", label: "Concepts" },
                { key: "discoveries", label: "Discoveries", count: overview.discoveries }, { key: "path", label: "Learning path" }]} />
            <p className="text-sm text-ink-2" data-testid="graph-counts">
              {plural(overview.concept_count, "concept")} from {plural(overview.sources, "saved source")} · {plural(overview.edges, "evidence-backed connection")} between saved items
            </p>
          </div>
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

const FILTERS: [ProgressFilter, string][] = [["all", "All"], ["learning", "Learning"], ["known", "Known"], ["unmarked", "Not marked"]];
const SECTIONS: { key: Exclude<ConceptSection, "all">; label: string }[] = [
  { key: "mentions", label: "Mentions" }, { key: "linked", label: "Linked" }, { key: "explain", label: "Explain" }, { key: "manage", label: "Manage" },
];

function GraphView({ overview, initial, onChanged }: { overview: GraphOverview; initial: string | null; onChanged: () => void }) {
  const [selected, setSelected] = useState<string | null>(initial);
  const [pair, setPair] = useState<[string, string] | null>(null);
  const [section, setSection] = useState<Exclude<ConceptSection, "all">>("mentions");
  const [filter, setFilter] = useState<ProgressFilter>("all");
  const [find, setFind] = useState("");
  const needle = find.trim().toLocaleLowerCase();
  const found = needle ? overview.concepts.filter((c) => c.label.toLocaleLowerCase().includes(needle)).slice(0, 6) : [];
  const chooseConcept = (id: string | null) => { setPair(null); setSelected(id); };
  const choosePair = (a: string, b: string) => { setPair([a, b]); };
  const node = overview.concepts.find((c) => c.id === selected);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div className="relative md:w-80">
          <label htmlFor="graph-find" className="sr-only">Find a concept in the graph</label>
          <SearchIcon className="pointer-events-none absolute left-3 top-3 size-5 text-ink-3" />
          <input id="graph-find" type="search" value={find} maxLength={80} placeholder="Find a concept" autoComplete="off"
            onChange={(e) => setFind(e.target.value)}
            className="min-h-11 w-full rounded-md border border-control bg-surface pl-10 pr-3 text-base text-ink placeholder:text-ink-3" />
          {needle ? (
            <ul className="glass absolute inset-x-0 top-full z-10 mt-1 flex flex-col rounded-md bg-surface p-1" aria-label="Matching concepts">
              {found.length ? found.map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => { chooseConcept(c.id); setFind(""); }}
                    className="flex min-h-11 w-full items-center justify-between gap-2 rounded-md px-3 text-left hover:bg-accent-soft">
                    <span className="truncate font-medium text-ink">{c.label}</span><span className="shrink-0 text-sm text-ink-3">{plural(c.sources, "source")}</span>
                  </button>
                </li>
              )) : <li className="px-3 py-2 text-base text-ink-2">No concept matches.</li>}
            </ul>
          ) : null}
        </div>
        <div role="group" aria-label="Show concepts" className="flex flex-wrap gap-2">
          {FILTERS.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}
              className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium ${filter === key ? "border-edge bg-inverse text-on-inverse" : "border-line bg-surface text-ink-2 hover:border-edge"}`}>
              {key === "learning" ? <span aria-hidden="true" className="size-2.5 rounded-full bg-gold" /> : key === "known" ? <span aria-hidden="true" className="size-2.5 rounded-full bg-success" />
                : key === "unmarked" ? <span aria-hidden="true" className="size-2.5 rounded-full bg-node" /> : null}
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <ConceptGraph concepts={overview.concepts} links={overview.links} selected={selected} onSelect={chooseConcept} onSelectEdge={choosePair}
          filter={filter} className="h-112 md:h-136 lg:col-span-2 lg:h-160" />
        <aside aria-label="Selection" className="flex min-w-0 flex-col gap-3 rounded-lg border-2 border-edge bg-surface p-4 shadow-md lg:max-h-160 lg:overflow-y-auto"
          data-testid="graph-inspector">
          {pair ? (
            <PairEvidence key={pair.join("|")} a={pair[0]} b={pair[1]} onClose={() => setPair(null)} onSelect={chooseConcept} />
          ) : selected ? (
            <>
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm text-ink-3">{node?.progress ? `Your mark: ${PROGRESS_TEXT[node.progress]}` : "Concept"}</p>
                <button type="button" aria-label="Close the concept" onClick={() => chooseConcept(null)}
                  className="inline-flex size-11 items-center justify-center rounded-md text-ink-2 hover:bg-accent-soft"><CloseIcon /></button>
              </div>
              {!node ? <p className="text-sm text-ink-3">This concept is no longer in the graph.</p> : null}
              <Tabs label="Concept details" idPrefix="concept" value={section} onChange={setSection} items={SECTIONS} />
              <div {...tabPanelProps("concept", section)} className="outline-none">
                <ConceptDetail key={selected} conceptId={selected} section={section} onChanged={onChanged} onSelect={chooseConcept} onSelectPair={choosePair} />
              </div>
            </>
          ) : (
            <div className="flex flex-col gap-3">
              <h2 className="font-serif text-xl font-semibold text-ink">Pick a concept or a line</h2>
              <p className="text-base text-ink-2">A concept shows where your saved sources mention it. A line shows the saved sources that mention both ends, with the exact text.</p>
              <p className="text-sm font-medium text-ink-2">Most mentioned</p>
              <ul className="flex flex-wrap gap-2">
                {[...overview.concepts].sort((a, b) => b.sources - a.sources).slice(0, 8).map((c) => (
                  <li key={c.id}><Button variant="secondary" onClick={() => chooseConcept(c.id)}>{c.label}</Button></li>
                ))}
              </ul>
              <p className="text-sm text-ink-3">Larger circles: more saved sources. Marigold: learning. Jade: known (your marks).</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

/** One line of the map: every saved source that mentions both concepts, with the exact text for each (free). */
function PairEvidence({ a, b, onClose, onSelect }: { a: string; b: string; onClose: () => void; onSelect: (id: string) => void }) {
  const [resource, reload] = useResource<ConceptPairEvidence>((c) => c.getConceptPairEvidence(a, b), [a, b]);
  if (resource.status === "loading") return <Skeleton className="h-40" />;
  if (resource.status === "error") {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-base text-danger">The shared sources could not be loaded. ({resource.error.code})</p>
        <div className="flex gap-2"><Button onClick={reload}>Try again</Button><Button variant="ghost" onClick={onClose}>Close</Button></div>
      </div>
    );
  }
  const e = resource.data;
  return (
    <div className="flex flex-col gap-3" data-testid="pair-evidence">
      <div className="flex items-start justify-between gap-2">
        <h2 className="font-serif text-xl font-semibold text-ink wrap-anywhere">{e.a.label} and {e.b.label}</h2>
        <button type="button" aria-label="Close the connection" onClick={onClose}
          className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-accent-soft"><CloseIcon /></button>
      </div>
      <p className="text-base text-ink-2">
        {plural(e.shared, "saved source")} {e.shared === 1 ? "mentions" : "mention"} both.{e.shared > e.sources.length ? ` The first ${e.sources.length} are shown.` : ""}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => onSelect(e.a.id)}>Open {e.a.label}</Button>
        <Button onClick={() => onSelect(e.b.id)}>Open {e.b.label}</Button>
      </div>
      {e.sources.length ? (
        <ul className="flex flex-col gap-3" aria-label="Shared sources">
          {e.sources.map((s, n) => {
            const href = s.item ? itemHref(s.item) : s.session_id ? `/research/${s.session_id}` : null;
            const name = s.item ? itemTitle(s.item) : s.kind === "evidence" ? "Research evidence" : "Saved source";
            return (
              <li key={n} className="flex flex-col gap-2 rounded-md bg-subtle p-3">
                {href ? <Link href={href} prefetch={false} className={LINK}>{name}</Link> : <p className="font-medium text-ink">{name}</p>}
                <Quote label={`Where it mentions ${e.a.label}`}>{s.quote_a}</Quote>
                {s.quote_b !== s.quote_a ? <Quote label={`Where it mentions ${e.b.label}`}>{s.quote_b}</Quote> : null}
              </li>
            );
          })}
        </ul>
      ) : <p className="text-base text-ink-2">No saved source mentions both any more.</p>}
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
