"use client";
// Knowledge (D-78): the concepts found in what was saved, how they connect, discoveries and the learning path.
// Reading this page never calls a provider. Concepts come from matching saved text; each one shows the exact
// text it was found in. The list is the default on narrow screens and always available (keyboard and screen
// readers); the graph is a drawing of the same concepts.
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useState, useSyncExternalStore } from "react";
import { useResource } from "@/lib/api/provider";
import type { ConceptNode, GraphOverview } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";
import { ConceptDetail } from "./concept-detail";
import { Discoveries } from "./discoveries";
import { SparkIcon } from "./icons";
import { PROGRESS_TEXT } from "./knowledge-parts";
import { LearningPathView } from "./learning-path";
import { ErrorState } from "./states";
import { Badge, Button, Card, LiveStatus, PageHeader, SectionTitle, Skeleton, StatePanel } from "./ui";

const ConceptGraph = dynamic(() => import("./concept-graph"), { ssr: false, loading: () => <Skeleton className="h-96" /> });
const LIST_PAGE = 30;
const WIDE = "(min-width: 48rem)";
const ANCHOR = "inline-flex min-h-11 items-center rounded-md px-3 font-medium text-accent-strong underline underline-offset-2";

function subscribe(onChange: () => void) {
  const query = window.matchMedia(WIDE);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

export function KnowledgeView() {
  const [graphVersion, setGraphVersion] = useState(0);
  const [pathVersion, setPathVersion] = useState(0);
  const [resource, reload] = useResource<GraphOverview>((c) => c.getKnowledgeGraph(), [graphVersion]);
  const [last, setLast] = useState<GraphOverview | null>(null);
  // A reread after an owner change keeps showing the previous overview instead of a loading flash.
  if (resource.status === "ready" && resource.data !== last) setLast(resource.data);
  const overview = resource.status === "ready" ? resource.data : last;
  const refreshGraph = useCallback(() => setGraphVersion((n) => n + 1), []);
  const changedElsewhere = useCallback(() => { setGraphVersion((n) => n + 1); setPathVersion((n) => n + 1); }, []);

  const uiState = overview ? (overview.concept_count ? "ready" : "empty") : resource.status === "error" ? "error" : "loading";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Knowledge"
        description="Concepts found in what you saved, how they connect, and what to learn next. Every concept shows the exact text it was found in." />
      {!overview ? (resource.status === "error" ? <ErrorState error={resource.error} onRetry={reload} /> : (
        <>
          <LiveStatus>Loading your knowledge graph…</LiveStatus>
          <Skeleton className="h-64" />
        </>
      )) : (
        <>
          {overview.pending ? (
            <p role="status" className="rounded-md border border-line bg-subtle p-3 text-base text-ink-2" data-testid="graph-pending">
              Still adding new or changed sources. Concepts and connections grow as they are read.
            </p>
          ) : null}
          {!overview.concept_count ? (
            <StatePanel icon={<SparkIcon />} title="No concepts yet"
              action={<Link href="/import" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Import your bookmarks</Link>}>
              Concepts appear here once your saved posts and repositories have been read. A concept needs at least two saved sources that mention it.
            </StatePanel>
          ) : (
            <>
              <p className="text-base text-ink-2" data-testid="graph-counts">
                {plural(overview.concept_count, "concept")} from {plural(overview.sources, "saved source")} · {plural(overview.edges, "evidence-backed connection")} between saved items
              </p>
              <nav aria-label="On this page" className="flex flex-wrap gap-2">
                <a href="#discoveries-heading" className={ANCHOR}>Discoveries{overview.discoveries ? ` (${formatCount(overview.discoveries)})` : ""}</a>
                <a href="#concepts-heading" className={ANCHOR}>Concepts</a>
                <a href="#path-heading" className={ANCHOR}>Learning path</a>
              </nav>
              <Card aria-labelledby="discoveries-heading" className="flex flex-col gap-3">
                <SectionTitle id="discoveries-heading">Discoveries</SectionTitle>
                <p className="text-sm text-ink-3">Two saved items that share concepts. Useful confirms the connection, Not useful hides it for good, Dismiss only hides this suggestion.</p>
                <Discoveries onAnswered={refreshGraph} />
              </Card>
              <ConceptsSection overview={overview} onChanged={changedElsewhere} />
              <Card aria-labelledby="path-heading" className="flex flex-col gap-3">
                <SectionTitle id="path-heading">Learning path</SectionTitle>
                <LearningPathView version={pathVersion} onChanged={refreshGraph} />
              </Card>
            </>
          )}
        </>
      )}
    </div>
  );
}

function ConceptsSection({ overview, onChanged }: { overview: GraphOverview; onChanged: () => void }) {
  const wide = useSyncExternalStore(subscribe, () => window.matchMedia(WIDE).matches, () => false);
  const [chosen, setChosen] = useState<"list" | "graph" | null>(null);
  const view = chosen ?? (wide ? "graph" : "list");
  const [selected, setSelected] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [all, setAll] = useState(false);
  const needle = filter.trim().toLocaleLowerCase();
  const matching = needle ? overview.concepts.filter((c) => c.label.toLocaleLowerCase().includes(needle)) : overview.concepts;
  const listed = all || needle ? matching : matching.slice(0, LIST_PAGE);
  const selectedNode = overview.concepts.find((c) => c.id === selected);

  return (
    <Card aria-labelledby="concepts-heading" className="flex flex-col gap-4" data-testid="concepts" data-view={view}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SectionTitle id="concepts-heading">Concepts</SectionTitle>
        <div className="flex gap-2" role="group" aria-label="Show concepts as">
          <Button aria-pressed={view === "list"} variant={view === "list" ? "primary" : "secondary"} onClick={() => setChosen("list")}>List</Button>
          <Button aria-pressed={view === "graph"} variant={view === "graph" ? "primary" : "secondary"} onClick={() => setChosen("graph")}>Graph</Button>
        </div>
      </div>
      {view === "graph" ? (
        <>
          <ConceptGraph concepts={overview.concepts} links={overview.links} selected={selected} onSelect={setSelected} />
          {selected ? (
            <div className="rounded-md border border-line p-3" aria-live="polite">
              {selectedNode ? null : <p className="text-sm text-ink-3">This concept is no longer in the graph.</p>}
              <ConceptDetail key={selected} conceptId={selected} onChanged={onChanged} onSelect={setSelected} />
            </div>
          ) : <p className="text-base text-ink-2">Tap a concept to see where your saved sources mention it.</p>}
        </>
      ) : (
        <>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="concept-filter" className="text-sm font-medium text-ink-2">Find a concept</label>
            <input id="concept-filter" type="search" value={filter} maxLength={80} onChange={(e) => setFilter(e.target.value)}
              className="min-h-11 w-full rounded-md border border-control bg-surface px-3 text-base text-ink placeholder:text-ink-3" />
          </div>
          {selected && !selectedNode ? (
            // A concept the owner just rejected (or one no longer in the graph) stays open here, so it can be undone.
            <div className="rounded-md border border-line p-3">
              <p className="text-sm text-ink-3">This concept is no longer in the graph.</p>
              <ConceptDetail key={selected} conceptId={selected} onChanged={onChanged} onSelect={setSelected} />
            </div>
          ) : null}
          {listed.length ? (
            <ul className="flex flex-col gap-2" aria-label="Concepts">
              {listed.map((c) => <ConceptRow key={c.id} concept={c} open={selected === c.id} onToggle={() => setSelected(selected === c.id ? null : c.id)}
                onChanged={onChanged} onSelect={setSelected} />)}
            </ul>
          ) : <p className="text-base text-ink-2">No concept matches “{filter.trim()}”.</p>}
          {!all && !needle && matching.length > LIST_PAGE ? (
            <Button className="self-start" onClick={() => setAll(true)}>Show all {formatCount(matching.length)} concepts</Button>
          ) : null}
        </>
      )}
    </Card>
  );
}

function ConceptRow({ concept: c, open, onToggle, onChanged, onSelect }: {
  concept: ConceptNode; open: boolean; onToggle: () => void; onChanged: () => void; onSelect: (id: string) => void;
}) {
  return (
    <li className="flex flex-col gap-2 rounded-md border border-line" data-concept={c.id}>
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
