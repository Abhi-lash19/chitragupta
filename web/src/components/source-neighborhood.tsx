"use client";
import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import type cytoscape from "cytoscape";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { EvidenceRelation, Neighborhood } from "@/lib/api/types";
import { itemHref, itemTitle } from "@/lib/items";
import { useOperationKey } from "@/lib/operation";
import { Button, Card, Skeleton, TextAreaField, TextField } from "./ui";
import { ErrorState } from "./states";
import { Dialog } from "./dialog";

const positions = new Map<string, { zoom: number; pan: { x: number; y: number } }>();
const sourceTitle = (item: Neighborhood["nodes"][number]["item"]) => item.user_title ?? item.repo?.full_name ?? (item.excerpt.slice(0, 90) || itemTitle(item));
const subscribeSize = (changed: () => void) => {
  const mq = window.matchMedia("(max-width: 1023px)");
  mq.addEventListener("change", changed);
  return () => mq.removeEventListener("change", changed);
};
function EvidenceLayout({ open, close, children }: { open: boolean; close: () => void; children: ReactNode }) {
  const small = useSyncExternalStore(subscribeSize, () => window.matchMedia("(max-width: 1023px)").matches, () => false);
  const ref = useRef<HTMLElement>(null);
  const closeRef = useRef(close);
  useEffect(() => { closeRef.current = close; }, [close]);
  useEffect(() => {
    if (!open || small) return;
    const opener = document.activeElement as HTMLElement | null;
    ref.current?.focus({ preventScroll: true });
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") closeRef.current(); };
    window.addEventListener("keydown", escape);
    return () => { window.removeEventListener("keydown", escape); if (opener?.isConnected) opener.focus({ preventScroll: true }); };
  }, [open, small]);
  const content = <section ref={ref} tabIndex={-1} aria-label="Connection evidence" className="min-w-0 outline-none">{children}</section>;
  return small ? <Dialog open={open} onClose={close} title="Connection evidence" variant="sheet">{content}</Dialog> : content;
}

function drawingStyles(host: HTMLElement): cytoscape.StylesheetJson {
  const colors: Record<string, string> = {};
  for (const tone of ["node", "ink", "graph", "gold", "link"]) {
    const probe = document.createElement("span");
    probe.className = `tone-${tone}`; probe.hidden = true;
    host.appendChild(probe); colors[tone] = getComputedStyle(probe).color; probe.remove();
  }
  return [
    { selector: "node", style: { label: "data(label)", "background-color": colors.node!, color: colors.ink!, width: 42, height: 42,
      "text-valign": "bottom", "text-margin-y": 8, "font-size": 13, "text-wrap": "wrap", "text-max-width": "130px",
      "text-background-color": colors.graph!, "text-background-opacity": 0.94, "text-background-padding": "4px" } },
    { selector: 'node[kind="github"]', style: { shape: "round-rectangle", "background-color": colors.gold! } },
    { selector: "edge", style: { label: "data(label)", width: 2, "line-color": colors.link!, "curve-style": "bezier", "font-size": 11,
      "text-margin-y": 70, "target-arrow-shape": "triangle", "target-arrow-color": colors.link!,
      color: colors.ink!, "text-background-color": colors.graph!, "text-background-opacity": 1, "text-background-padding": "3px" } },
    { selector: 'edge[origin="owner"]', style: { "target-arrow-shape": "none" } },
  ];
}

function Drawing({ data, select }: { data: Neighborhood; select: (r: EvidenceRelation) => void }) {
  const [ready, setReady] = useState(false);
  const element = useRef<HTMLDivElement>(null);
  const instance = useRef<cytoscape.Core | null>(null);
  const selectRef = useRef(select);
  useEffect(() => { selectRef.current = select; }, [select]);
  useEffect(() => {
    let stopped = false;
    let clearTheme = () => {};
    const host = element.current;
    if (!host) return;
    void import("cytoscape").then(({ default: create }) => {
      if (stopped) return;
      // Match the existing concept canvas; this host has its own positioning classes.
      // Prevent Cytoscape injecting a <style> blocked by style-src 'self'.
      if (!document.getElementById("__________cytoscape_stylesheet")) {
        const marker = document.createElement("meta");
        marker.id = "__________cytoscape_stylesheet";
        document.head.appendChild(marker);
      }
      const nodes = data.nodes.filter(n => n.item.id === data.anchor || data.relations.some(r => r.a === n.item.id || r.b === n.item.id));
      const state = positions.get(data.anchor ?? "");
      const cy = create({ container: host, layout: { name: "preset" }, minZoom: 0.4, maxZoom: 2.5,
        elements: [...nodes.map((n, i) => ({ data: { id: n.item.id, label: sourceTitle(n.item).slice(0, 65), kind: n.item.source },
          position: i === 0 ? { x: 280, y: 200 } : { x: 280 + 180 * Math.cos(i * 2.4), y: 200 + 150 * Math.sin(i * 2.4) } })),
          ...data.relations.map((r, i) => ({ data: { id: `r${i}`, source: r.a, target: r.b, label: r.body.relation.replaceAll("_", " "), origin:r.body.origin, index: i } }))],
        style: drawingStyles(host) });
      instance.current = cy;
      const updateTheme = () => cy.style(drawingStyles(host));
      const theme = new MutationObserver(updateTheme);
      theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      const scheme = window.matchMedia("(prefers-color-scheme: dark)");
      scheme.addEventListener("change", updateTheme);
      clearTheme = () => { theme.disconnect(); scheme.removeEventListener("change", updateTheme); };
      setReady(true);
      if (state) { cy.zoom(state.zoom); cy.pan(state.pan); } else cy.fit(undefined, 65);
      cy.on("tap", "edge", e => { const r = data.relations[e.target.data("index")]; if (r) selectRef.current(r); });
      cy.on("tap", "node", e => {
        const r = data.relations.find(r => r.a === e.target.id() || r.b === e.target.id());
        if (r) selectRef.current(r);
      });
    });
    const observer = new ResizeObserver(() => instance.current?.resize());
    observer.observe(host);
    return () => {
      stopped = true; observer.disconnect(); clearTheme();
      if (instance.current) {
        positions.set(data.anchor ?? "", { zoom: instance.current.zoom(), pan: instance.current.pan() });
        instance.current.destroy(); instance.current = null;
      }
    };
  }, [data]);
  return <div className="relative min-h-80 rounded-md border border-line bg-subtle" data-testid="source-neighborhood-graph" data-graph-state={ready ? "ready" : "loading"}>
    <div ref={element} className="absolute inset-0" aria-label="Source neighborhood graph; use the connection list below for keyboard access" role="img" />
    <Button className="absolute top-2 left-2" onClick={() => instance.current?.fit(undefined, 65)}>Fit graph</Button>
  </div>;
}

export function SourceNeighborhood() {
  const api = useApi();
  const router = useRouter();
  const params = useSearchParams();
  const anchor = params.get("item") ?? undefined;
  const [limit, setLimit] = useState(() => Math.min(12, Math.max(5, Number(params.get("neighbors")) || 5)));
  const [version, setVersion] = useState(0);
  const [resource, reload] = useResource<Neighborhood>(c => c.getKnowledgeNeighborhood(anchor, limit), [anchor, limit, version]);
  const [chosen, setSelected] = useState<EvidenceRelation | null>(null);
  const selected = chosen && `${chosen.a}:${chosen.b}` === params.get("pair") ? chosen :
    (resource.status === "ready" ? resource.data.relations.find(r => `${r.a}:${r.b}` === params.get("pair")) ?? null : null);
  const [question, setQuestion] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const operation = useOperationKey();
  function selectionUrl(pair?: string, count = limit) {
    const next = new URLSearchParams(params.toString());
    if (pair) next.set("pair", pair); else next.delete("pair");
    next.set("neighbors", String(count));
    router.replace(`/knowledge?${next}`, { scroll: false });
  }
  function closeEvidence() { setSelected(null); selectionUrl(); }
  function choose(r: EvidenceRelation) {
    setSelected(r); setQuestion(`Investigate: ${r.body.sentence}`.slice(0, 1000));
    selectionUrl(`${r.a}:${r.b}`);
  }
  async function check(other: string) {
    if (!api || !resource || resource.status !== "ready" || !resource.data.anchor || busy) return;
    setBusy(true); setNotice("Checking the specific evidence…");
    try {
      const relation = await api.checkKnowledgeRelation(resource.data.anchor, other);
      setNotice(relation.body.status === "insufficient" ? "Connection withheld: insufficient evidence." : "Evidence interpretation ready.");
      if (relation.body.status === "supported") choose(relation);
      setVersion(v => v+1);
    } catch (e) { setNotice(`Could not check this connection (${asApiError(e).code}). Saved sources remain available.`); }
    finally { setBusy(false); }
  }
  async function draft() {
    if (!api || !selected || busy) return;
    const questionText = (question ?? `Investigate: ${selected.body.sentence}`.slice(0, 1000)).trim();
    if (!questionText) return;
    setBusy(true);
    try {
      const sources = [{ item_id: selected.a, revision: selected.revision_a }, { item_id: selected.b, revision: selected.revision_b }];
      const body = { question: questionText, anchor_item_id: selected.a, sources };
      const session = await api.createResearch({ ...body, client_operation_id: operation.keyFor(JSON.stringify(body)) });
      operation.settle(); router.push(`/research/${session.id}`);
    } catch (e) { setNotice(`Draft not created (${asApiError(e).code}). Review changed or removed evidence before retrying.`); }
    finally { setBusy(false); }
  }
  if (resource.status === "loading") return <Skeleton className="h-80" />;
  if (resource.status === "error") return <ErrorState error={resource.error} onRetry={reload} />;
  const data = resource.data;
  const node = (id: string) => data.nodes.find(n => n.item.id === id)?.item;
  return <section aria-label="Explore saved sources" className="flex flex-col gap-4">
    <p className="text-sm text-ink-2">Start from a save or a suggested topic. Circles are posts; rectangles are repositories. Lines show specific evidence interpretations.</p>
    <div className="flex flex-wrap items-end gap-3">
      <TextField label="Find a suggested topic" value={search} onChange={e => setSearch(e.target.value)} />
      {data.topics.filter(t => t.label.toLowerCase().includes(search.toLowerCase())).slice(0, 8).map(t =>
        <Button key={t.id} onClick={() => { setSelected(null); router.replace(`/knowledge?item=${t.items[0]}`, { scroll: false }); }}>{t.label}</Button>)}
      <Link href="/library?view=everything" prefetch={false} className="inline-flex min-h-11 items-center text-accent-strong underline">Choose a saved source</Link>
    </div>
    {!data.anchor ? <Card className="flex flex-col gap-3"><h2 className="font-serif text-xl">No saved sources yet</h2>
      <Link href="/import" prefetch={false} className="inline-flex min-h-11 items-center text-accent-strong underline">Import your bookmarks</Link>
    </Card> : <>
      <p className="text-sm text-ink-2">Showing {data.relations.length} connections · {data.nodes.filter(n => !data.candidates.includes(n.item.id)).length} sources · {data.candidates.length} unverified candidates</p>
      <div className="source-neighborhood-layout grid min-w-0 gap-4">
        <div className="flex min-w-0 flex-col gap-3">
          <Drawing data={data} select={choose} />
          <section aria-label="Connection list"><ul className="flex flex-col gap-2">{data.relations.map(r => <li key={`${r.a}:${r.b}`}>
            <Button onClick={() => choose(r)}>{r.body.sentence}</Button>
          </li>)}</ul>{!data.relations.length ? <p>No supported connections yet. This save remains usable on its own.</p> : null}</section>
          <Button disabled={limit >= 12} onClick={() => { const count = Math.min(12, limit+3); setLimit(count); selectionUrl(selected ? `${selected.a}:${selected.b}` : undefined, count); }}>Expand neighborhood</Button>
          {data.nodes.filter(n => data.candidates.includes(n.item.id)).map(n => <Card key={n.item.id} className="flex flex-col gap-2">
            <Link href={itemHref(n.item)} prefetch={false} className="min-h-11 text-accent-strong underline wrap-anywhere">{sourceTitle(n.item)}</Link>
            <p className="text-sm text-ink-2">Candidate only; similarity or shared topics do not establish a relationship.</p>
            <Button disabled={busy} onClick={() => void check(n.item.id)}>Check connection · paid</Button>
          </Card>)}
        </div>
        <EvidenceLayout open={selected !== null} close={closeEvidence}>
          {selected ? <Card className="flex flex-col gap-3">
            <Button onClick={closeEvidence}>Close evidence</Button>
            <h2 className="font-serif text-xl">{selected.body.sentence}</h2>
            <p className="text-sm text-ink-2">{selected.body.origin === "owner" ? "Your interpretation" : "Model interpretation"} · not independent verification</p>
            {([selected.a, selected.b] as const).map((id, i) => {
              const item = node(id);
              return <section key={id} className="flex flex-col gap-2">
                <h3 className="font-semibold">{item ? sourceTitle(item) : "Saved source"}</h3>
                <p>{i === 0 ? selected.body.contribution_a : selected.body.contribution_b}</p>
                {(i === 0 ? selected.body.start_a : selected.body.start_b) != null && <small>Source characters {i === 0 ? selected.body.start_a : selected.body.start_b}–{i === 0 ? selected.body.end_a : selected.body.end_b}</small>}
                <blockquote className="border-l-2 border-accent pl-3 whitespace-pre-wrap wrap-anywhere">{i === 0 ? selected.body.quote_a : selected.body.quote_b}</blockquote>
                {item ? <Link href={itemHref(item)} prefetch={false} className="inline-flex min-h-11 items-center text-accent-strong underline">Open saved source</Link> : null}
                {data.nodes.find(n => n.item.id === id)?.original_url ? <a href={data.nodes.find(n => n.item.id === id)!.original_url!}
                  target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center text-accent-strong underline">Open original</a> : null}
              </section>;
            })}
            <Button onClick={async () => {
              if (!api) return;
              try {
                await api.setGraphFeedback({ target: "edge", a_id: selected.a, b_id: selected.b, action: "rejected" });
              closeEvidence(); setVersion(v => v+1);
              } catch (e) { setNotice(`Feedback was not saved (${asApiError(e).code}).`); }
            }}>Reject connection</Button>
            <TextAreaField label="Question for Research" maxLength={1000} value={question ?? `Investigate: ${selected.body.sentence}`.slice(0, 1000)} onChange={e => setQuestion(e.target.value)} />
            <Button disabled={busy || question !== null && !question.trim()} onClick={() => void draft()}>Create Research draft</Button>
            <p className="text-sm text-ink-3">Carries both saved revisions. You start investigation separately in Research.</p>
          </Card> : <p className="text-ink-2">Select a connection to read what each source contributes.</p>}
        </EvidenceLayout>
      </div>
    </>}
    {notice ? <p role="status">{notice}</p> : null}
  </section>;
}
