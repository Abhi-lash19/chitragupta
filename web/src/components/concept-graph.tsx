"use client";
// The concept graph drawn with Cytoscape.js (D-78), loaded only when this view is shown. Concepts are sized by how
// many saved sources mention them and joined by how many sources mention both. Tapping a concept selects it; the
// page shows its details (and the list view gives the same access by keyboard). Zoom is by the buttons, not the
// mouse wheel, so scrolling the page never gets caught by the drawing.
//
// CSP (style-src 'self'): on first use Cytoscape adds one <style> element (".__________cytoscape_container
// { position: relative }"), which the policy blocks. An element carrying that id makes Cytoscape skip it, and the
// container is positioned by its own class. Its other styling goes through element.style (CSSOM), which CSP allows.
import { useEffect, useRef, useState } from "react";
import type { Core, ElementDefinition, StylesheetJson } from "cytoscape";
import type { ConceptLink, ConceptNode } from "@/lib/api/types";
import { Button } from "./ui";

export const GRAPH_MAX_CONCEPTS = 40;
const STYLESHEET_ID = "__________cytoscape_stylesheet";

function elements(concepts: ConceptNode[], links: ConceptLink[]): ElementDefinition[] {
  const shown = concepts.slice(0, GRAPH_MAX_CONCEPTS);
  const ids = new Set(shown.map((c) => c.id));
  const most = Math.max(1, ...shown.map((c) => c.sources));
  const heaviest = Math.max(1, ...links.map((l) => l.weight));
  // A circle as the starting position keeps the force layout deterministic (no random start).
  const nodes = shown.map((c, n): ElementDefinition => ({
    group: "nodes",
    data: { id: c.id, label: c.label, size: 18 + Math.round(38 * Math.sqrt(c.sources / most)), progress: c.progress ?? "none" },
    position: { x: 300 * Math.cos((2 * Math.PI * n) / shown.length), y: 300 * Math.sin((2 * Math.PI * n) / shown.length) },
  }));
  const edges = links.filter((l) => ids.has(l.a) && ids.has(l.b)).map((l): ElementDefinition => ({
    group: "edges", data: { id: `${l.a}-${l.b}`, source: l.a, target: l.b, width: 1 + Math.round(5 * (l.weight / heaviest)) },
  }));
  return [...nodes, ...edges];
}

/** Colors come from the design tokens (globals.css); a token that is missing leaves Cytoscape's default. */
function stylesheet(): StylesheetJson {
  const css = getComputedStyle(document.documentElement);
  const style = (pairs: Record<string, string | number>) => Object.fromEntries(Object.entries(pairs).filter(([, value]) => value !== ""));
  const token = (name: string) => css.getPropertyValue(`--${name}`).trim();
  return [
    { selector: "node", style: style({
      width: "data(size)", height: "data(size)", "background-color": token("color-accent-soft"), "border-width": 2, "border-color": token("color-accent"),
      label: "data(label)", color: token("color-ink"), "font-size": 12, "font-family": token("font-sans"), "text-valign": "bottom",
      "text-margin-y": 4, "text-wrap": "wrap", "text-max-width": "110px", "text-background-color": token("color-surface"),
      "text-background-opacity": 0.85, "text-background-padding": "2px",
    }) },
    { selector: "node[progress = 'known']", style: style({ "background-color": token("color-success-soft"), "border-color": token("color-success") }) },
    { selector: "node[progress = 'learning']", style: style({ "background-color": token("color-warn-soft"), "border-color": token("color-warn") }) },
    { selector: "node[progress = 'not_interested']", style: style({ "border-color": token("color-control"), "border-style": "dashed" }) },
    { selector: "node:selected", style: style({ "background-color": token("color-accent"), "border-color": token("color-accent-strong"), "border-width": 4 }) },
    { selector: "edge", style: style({ width: "data(width)", "line-color": token("color-line"), "curve-style": "straight" }) },
  ];
}

export default function ConceptGraph({ concepts, links, selected, onSelect }: {
  concepts: ConceptNode[]; links: ConceptLink[]; selected: string | null; onSelect: (id: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const select = useRef(onSelect);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => { select.current = onSelect; });

  useEffect(() => {
    let cancelled = false;
    let cy: Core | null = null;
    import("cytoscape").then(({ default: cytoscape }) => {
      if (cancelled || !container.current) return;
      if (!document.getElementById(STYLESHEET_ID)) {
        const marker = document.createElement("meta");
        marker.id = STYLESHEET_ID;
        document.head.appendChild(marker);
      }
      cy = cytoscape({
        container: container.current, elements: elements(concepts, links), style: stylesheet(),
        layout: { name: "cose", animate: false, randomize: false, fit: true, padding: 24, nodeRepulsion: () => 9000, idealEdgeLength: () => 90 },
        userZoomingEnabled: false, boxSelectionEnabled: false, autoungrabify: true, minZoom: 0.25, maxZoom: 3,
      });
      cy.on("tap", "node", (event) => select.current(event.target.id()));
      graph.current = cy;
      setState("ready");
    }, () => { if (!cancelled) setState("failed"); });
    return () => {
      cancelled = true;
      cy?.destroy();
      graph.current = null;
    };
  }, [concepts, links]);

  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready") return;
    cy.nodes(":selected").unselect();
    if (selected) cy.getElementById(selected).select();
  }, [selected, state]);

  function zoom(factor: number) {
    const cy = graph.current;
    if (!cy) return;
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  }

  const hidden = Math.max(0, concepts.length - GRAPH_MAX_CONCEPTS);
  return (
    <div className="flex flex-col gap-2" data-testid="concept-graph" data-graph-state={state}>
      <div ref={container} role="img" data-cy-container=""
        aria-label={`Concept graph of ${Math.min(concepts.length, GRAPH_MAX_CONCEPTS)} concepts. Tap a concept to see where it is mentioned; the list view offers the same by keyboard.`}
        className="relative h-96 w-full overflow-hidden rounded-md border border-line bg-canvas" />
      {state === "failed" ? <p className="text-base text-danger">The graph could not be drawn. Use the list view.</p> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button aria-label="Zoom in" onClick={() => zoom(1.25)} disabled={state !== "ready"}>+</Button>
        <Button aria-label="Zoom out" onClick={() => zoom(0.8)} disabled={state !== "ready"}>−</Button>
        <Button onClick={() => graph.current?.fit(undefined, 24)} disabled={state !== "ready"}>Fit</Button>
        <p className="text-sm text-ink-3">
          Larger circles: more saved sources. Green: known · amber: learning · dashed: not interested (your marks).
          {hidden ? ` The ${GRAPH_MAX_CONCEPTS} most mentioned are drawn; the list shows all.` : ""}
        </p>
      </div>
    </div>
  );
}
