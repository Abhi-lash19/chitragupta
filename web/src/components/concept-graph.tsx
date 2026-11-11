"use client";
// The concept graph (v2), drawn with Cytoscape.js and laid out once by fCoSE, loaded only when the Graph view is shown.
// Concepts are sized by how many saved sources mention them; a line joins two concepts that saved sources mention
// together, thicker when more do. Tapping a concept or a line selects it; the page shows its details and evidence
// (the Concepts view gives the same access by keyboard). Wheel and pinch zoom work on the canvas, which has its own
// fixed height, so the page still scrolls around it.
//
// Performance safeguards: at most GRAPH_MAX_CONCEPTS concepts are drawn (the most mentioned); the layout runs once from
// a seeded spiral (no random start, so the same graph always lands the same way) and only again on Tidy; labels follow
// the zoom level (only the larger concepts are labelled when zoomed out); edges hide while panning large graphs.
//
// CSP (style-src 'self'): on first use Cytoscape adds one <style> element, which the policy blocks. An element carrying
// its id makes Cytoscape skip it, and the container is positioned by its own class (.graph-canvas). Colors are read
// from the design tokens through computed styles and re-read when the theme changes.
import { useEffect, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions, StylesheetJson } from "cytoscape";
import type { ConceptLink, ConceptNode, ConceptProgress } from "@/lib/api/types";
import { FitIcon, MinusIcon, PlusIcon, RefreshIcon } from "./icons";

export const GRAPH_MAX_CONCEPTS = 400;
const STYLESHEET_ID = "__________cytoscape_stylesheet";
const LABEL_ZOOM = 0.9;
export type ProgressFilter = "all" | ConceptProgress | "unmarked";

function elements(concepts: ConceptNode[], links: ConceptLink[]): ElementDefinition[] {
  const shown = [...concepts].sort((a, b) => b.sources - a.sources || a.label.localeCompare(b.label)).slice(0, GRAPH_MAX_CONCEPTS);
  const ids = new Set(shown.map((c) => c.id));
  const most = Math.max(1, ...shown.map((c) => c.sources));
  const heaviest = Math.max(1, ...links.map((l) => l.weight));
  // Labels stay visible when zoomed out only for the most mentioned concepts.
  const major = Math.max(8, Math.ceil(shown.length * 0.12));
  const nodes = shown.map((c, n): ElementDefinition => ({
    group: "nodes",
    data: { id: c.id, label: c.label, size: 16 + Math.round(40 * Math.sqrt(c.sources / most)), progress: c.progress ?? "none" },
    classes: n < major ? "major" : "",
    // A golden-angle spiral, busiest concept first: a deterministic starting point for the layout.
    position: { x: 34 * Math.sqrt(n + 1) * Math.cos(n * 2.39996), y: 34 * Math.sqrt(n + 1) * Math.sin(n * 2.39996) },
  }));
  const edges = links.filter((l) => ids.has(l.a) && ids.has(l.b)).map((l): ElementDefinition => ({
    group: "edges", data: { id: `${l.a}|${l.b}`, source: l.a, target: l.b, weight: l.weight, width: 1 + Math.round(5 * (l.weight / heaviest)) },
  }));
  return [...nodes, ...edges];
}

function layout(count: number): LayoutOptions {
  return {
    // A fixed (seeded) start needs "proof" quality in fCoSE; the iteration cap bounds its time on large graphs.
    name: "fcose", quality: "proof", randomize: false, animate: false, fit: true, padding: 32,
    nodeRepulsion: () => 9000, idealEdgeLength: () => 80, edgeElasticity: () => 0.3, nodeSeparation: 60, numIter: count > 200 ? 1500 : 2500,
  } as LayoutOptions;
}

/** After a fit, a small graph is not blown up past a readable size. */
function calm(cy: Core) {
  if (cy.zoom() > 1.5) {
    cy.zoom(1.5);
    cy.center();
  }
}

/** Token colors through computed `color` of helper elements (light-dark() custom properties do not resolve directly). */
function palette(host: HTMLElement): Record<string, string> {
  const out: Record<string, string> = {};
  for (const tone of ["node", "link", "graph", "gold", "success", "accent", "ink", "ink-2", "ink-3"]) {
    const probe = document.createElement("span");
    probe.className = `tone-${tone}`;
    probe.hidden = true;
    host.appendChild(probe);
    out[tone] = getComputedStyle(probe).color;
    probe.remove();
  }
  return out;
}

function stylesheet(c: Record<string, string>): StylesheetJson {
  const font = getComputedStyle(document.documentElement).fontFamily;
  return [
    { selector: "node", style: {
      width: "data(size)", height: "data(size)", "background-color": c.node!, "border-width": 2, "border-color": c.graph!,
      label: "", color: c.ink!, "font-size": 13, "font-family": font, "text-valign": "bottom", "text-margin-y": 5,
      "text-wrap": "wrap", "text-max-width": "120px", "text-outline-color": c.graph!, "text-outline-width": 3,
      "min-zoomed-font-size": 7,
    } },
    { selector: "node.labeled", style: { label: "data(label)" } },
    { selector: "node[progress = 'learning']", style: { "background-color": c.gold! } },
    { selector: "node[progress = 'known']", style: { "background-color": c.success! } },
    { selector: "node[progress = 'not_interested']", style: { "background-color": c["ink-3"]!, "background-opacity": 0.45 } },
    { selector: "edge", style: { width: "data(width)", "line-color": c.link!, "curve-style": "straight", opacity: 0.9 } },
    { selector: ".faded", style: { opacity: 0.18 } },
    { selector: "node.near", style: { label: "data(label)" } },
    { selector: "edge.near", style: { "line-color": c.accent!, opacity: 1 } },
    { selector: "node:selected", style: { "border-color": c.ink!, "border-width": 4, label: "data(label)", "font-weight": 600 } },
    { selector: "edge:selected", style: { "line-color": c.ink!, opacity: 1 } },
    { selector: ".hidden", style: { display: "none" } },
  ];
}

export default function ConceptGraph({ concepts, links, selected, onSelect, onSelectEdge, filter = "all", className = "" }: {
  concepts: ConceptNode[]; links: ConceptLink[]; selected: string | null; onSelect: (id: string | null) => void;
  onSelectEdge?: (a: string, b: string) => void; filter?: ProgressFilter; className?: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const select = useRef(onSelect);
  const selectEdge = useRef(onSelectEdge);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => { select.current = onSelect; selectEdge.current = onSelectEdge; });

  useEffect(() => {
    let cancelled = false;
    let cy: Core | null = null;
    let frame = 0;
    const observers: (() => void)[] = [];
    Promise.all([import("cytoscape"), import("cytoscape-fcose")]).then(([{ default: cytoscape }, { default: fcose }]) => {
      if (cancelled || !container.current) return;
      if (!document.getElementById(STYLESHEET_ID)) {
        const marker = document.createElement("meta");
        marker.id = STYLESHEET_ID;
        document.head.appendChild(marker);
      }
      try { cytoscape.use(fcose); } catch { /* already registered */ }
      const defs = elements(concepts, links);
      const count = defs.filter((d) => d.group === "nodes").length;
      const host = container.current;
      cy = cytoscape({
        container: host, elements: defs, style: stylesheet(palette(host)), layout: layout(count),
        boxSelectionEnabled: false, autoungrabify: true, minZoom: 0.15, maxZoom: 3.5,
        hideEdgesOnViewport: count > 150, textureOnViewport: count > 250, motionBlur: false,
      });
      const core = cy;
      const labels = () => {
        frame = 0;
        const zoomed = core.zoom() >= LABEL_ZOOM;
        core.batch(() => {
          core.nodes().forEach((n) => { n.toggleClass("labeled", zoomed || n.hasClass("major")); });
        });
      };
      calm(core);
      labels();
      core.on("zoom", () => { if (!frame) frame = requestAnimationFrame(labels); });
      core.on("tap", "node", (event) => select.current(event.target.id()));
      core.on("tap", "edge", (event) => selectEdge.current?.(event.target.data("source"), event.target.data("target")));
      core.on("tap", (event) => { if (event.target === core) select.current(null); });
      // Theme changes (system setting or the session switch) re-read the token colors.
      const restyle = () => core.style(stylesheet(palette(host)));
      const query = window.matchMedia("(prefers-color-scheme: dark)");
      query.addEventListener("change", restyle);
      const mutation = new MutationObserver(restyle);
      mutation.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      observers.push(() => query.removeEventListener("change", restyle), () => mutation.disconnect());
      graph.current = core;
      setState("ready");
    }, () => { if (!cancelled) setState("failed"); });
    return () => {
      cancelled = true;
      if (frame) cancelAnimationFrame(frame);
      observers.forEach((stop) => stop());
      cy?.destroy();
      graph.current = null;
    };
  }, [concepts, links]);

  // Selection: the concept, its neighbours and their lines stay bright; the rest fades.
  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready") return;
    cy.batch(() => {
      cy.elements().removeClass("faded near");
      cy.nodes(":selected").unselect();
      if (!selected) return;
      const node = cy.getElementById(selected);
      if (node.empty()) return;
      node.select();
      const hood = node.closedNeighborhood();
      cy.elements().not(hood).addClass("faded");
      hood.addClass("near");
    });
    const node = cy.getElementById(selected ?? "");
    if (selected && node.nonempty() && !node.hasClass("hidden")) {
      cy.animate({ center: { eles: node }, zoom: Math.max(cy.zoom(), 1) }, { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 250 });
    }
  }, [selected, state]);

  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready") return;
    cy.batch(() => {
      cy.nodes().forEach((n) => {
        const progress = n.data("progress") as string;
        const keep = filter === "all" || (filter === "unmarked" ? progress === "none" : progress === filter);
        n.toggleClass("hidden", !keep);
      });
    });
  }, [filter, state]);

  function zoom(factor: number) {
    const cy = graph.current;
    if (!cy) return;
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  }

  const drawn = Math.min(concepts.length, GRAPH_MAX_CONCEPTS);
  const hidden = concepts.length - drawn;
  const control = "inline-flex size-11 items-center justify-center rounded-md text-ink hover:bg-accent-soft disabled:opacity-50";
  return (
    <div className={`relative overflow-hidden rounded-lg border-2 border-edge bg-graph ${className}`} data-testid="concept-graph" data-graph-state={state}
      data-drawn={drawn}>
      <div ref={container} role="img" data-cy-container=""
        aria-label={`Concept graph of ${drawn} concepts. Select a concept or a line to see its evidence; the Concepts view offers the same by keyboard.`}
        className="graph-canvas" />
      {state === "loading" ? <p role="status" className="absolute left-4 top-4 text-base text-ink-2">Drawing the graph…</p> : null}
      {state === "failed" ? <p role="alert" className="absolute left-4 top-4 text-base text-danger">The graph could not be drawn. Use the Concepts view.</p> : null}
      <div className="glass absolute bottom-3 right-3 flex flex-col gap-2 rounded-lg p-1" role="group" aria-label="Graph view controls">
        <button type="button" className={control} aria-label="Zoom in" onClick={() => zoom(1.25)} disabled={state !== "ready"}><PlusIcon /></button>
        <button type="button" className={control} aria-label="Zoom out" onClick={() => zoom(0.8)} disabled={state !== "ready"}><MinusIcon /></button>
        <button type="button" className={control} aria-label="Fit the whole graph" onClick={() => { const cy = graph.current; if (cy) { cy.fit(undefined, 32); calm(cy); } }} disabled={state !== "ready"}><FitIcon /></button>
        <button type="button" className={control} aria-label="Tidy the layout" disabled={state !== "ready"}
          onClick={() => { const cy = graph.current; if (cy) { cy.layout(layout(drawn)).run(); calm(cy); } }}><RefreshIcon /></button>
      </div>
      {hidden > 0 ? (
        <p className="glass absolute bottom-3 left-3 max-w-xs rounded-md px-3 py-2 text-sm text-ink-2">
          The {drawn} most mentioned concepts are drawn; the Concepts view lists all {concepts.length}.
        </p>
      ) : null}
    </div>
  );
}
