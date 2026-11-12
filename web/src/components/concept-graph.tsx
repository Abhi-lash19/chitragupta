"use client";
// The concept graph (v2 prototype port), drawn with Cytoscape.js and laid out once by fCoSE, loaded only when the
// Graph view is shown. Concepts are sized by how many saved sources mention them; a line joins two concepts that saved
// sources mention together, thicker when more do. Concepts that mostly link to each other are grouped (computed in the
// browser from the overview); a group's name is its busiest concept "and N more". Names appear in three steps as you
// zoom in and keep a readable size on screen. Hover shows a short summary; selecting a concept or a line keeps its
// neighbourhood bright and fits it into the free part of the canvas. The page shows the details (the Concepts view
// gives the same access by keyboard).
//
// Floating controls (prototype .gbar/.gzoom/.gstat): Find a concept (matches glow; the list selects one), Filters
// (your marks, a minimum number of sources, group outlines), Neighbours only, a short help, zoom, fit and tidy.
//
// Performance safeguards: at most GRAPH_MAX_CONCEPTS concepts are drawn (the most mentioned). The layout runs once,
// with Math.random seeded during it so the same graph always lands the same way, and again only on Tidy. Thin lines
// hide when zoomed out on large graphs; edges hide and textures are used while panning large graphs.
//
// CSP (style-src 'self'): on first use Cytoscape adds one <style> element, which the policy blocks. An element carrying
// its id makes Cytoscape skip it, and the container is positioned by its own class (.graph-canvas). Colors are read
// from the design tokens through computed styles and re-read when the theme changes.
import { useEffect, useRef, useState } from "react";
import type { Collection, Core, ElementDefinition, LayoutOptions, NodeSingular, StylesheetJson } from "cytoscape";
import type { ConceptLink, ConceptNode, ConceptProgress } from "@/lib/api/types";
import { plural } from "@/lib/format";
import { communities, seeded, strength } from "@/lib/graph-groups";
import { FilterIcon, FitIcon, FocusIcon, HelpIcon, MinusIcon, PlusIcon, RefreshIcon, SearchIcon } from "./icons";

export const GRAPH_MAX_CONCEPTS = 400;
const STYLESHEET_ID = "__________cytoscape_stylesheet";
const PHONE = "(max-width: 47.99rem)";
export type ProgressFilter = "all" | ConceptProgress | "unmarked";
/** What the page selected: a concept, or a line between two concepts. */
export type GraphSelection = { kind: "node"; id: string } | { kind: "edge"; a: string; b: string } | null;
/** Canvas the page covers (the docked or sliding inspector, the phone sheet), so fits use the free part. */
export type GraphCover = { right: number; bottom: number };

type Built = { defs: ElementDefinition[]; drawn: number; spread: number; rank: Map<string, number>; groupRank: Map<string, number>; groupOf: Map<string, string> };

function build(concepts: ConceptNode[], links: ConceptLink[]): Built {
  const shown = [...concepts].sort((a, b) => b.sources - a.sources || a.label.localeCompare(b.label)).slice(0, GRAPH_MAX_CONCEPTS);
  const ids = new Set(shown.map((c) => c.id));
  const kept = links.filter((l) => ids.has(l.a) && ids.has(l.b));
  const most = Math.max(1, ...shown.map((c) => c.sources));
  const groups = communities(shown, kept).sort((a, b) => b.length - a.length);
  const parentOf = new Map<string, string>();
  const groupOf = new Map<string, string>();
  const groupRank = new Map<string, number>();
  const parents = groups.map((g, i): ElementDefinition => {
    const top = [...g].sort((a, b) => b.sources - a.sources)[0]!;
    const label = `${top.label} and ${g.length - 1} more`;
    for (const c of g) {
      parentOf.set(c.id, `g${i}`);
      groupOf.set(c.id, label);
    }
    groupRank.set(`g${i}`, i);
    return { group: "nodes", data: { id: `g${i}`, label } };
  });
  const rank = new Map(shown.map((c, n) => [c.id, n / shown.length]));
  const nodes = shown.map((c): ElementDefinition => ({
    group: "nodes",
    data: { id: c.id, label: c.label, size: 13 + 33 * Math.sqrt(c.sources / most), progress: c.progress ?? "none", sources: c.sources,
      ...(parentOf.has(c.id) ? { parent: parentOf.get(c.id) } : {}) },
  }));
  const heaviest = Math.max(1, ...kept.map((l) => l.weight));
  const edges = kept.map((l): ElementDefinition => {
    const s = strength(l.weight, heaviest);
    return { group: "edges", data: { id: `${l.a}|${l.b}`, source: l.a, target: l.b, weight: l.weight, s, w: 0.8 + s * 0.6 } };
  });
  // The prototype's lengths suit a sparse graph (about two links per concept); denser libraries get longer lines so
  // the circles do not pile up.
  const spread = Math.min(3, 1 + Math.max(0, kept.length / Math.max(1, shown.length) - 2) * 0.35);
  return { defs: [...parents, ...nodes, ...edges], drawn: shown.length, spread, rank, groupRank, groupOf };
}

function layout(spread = 1): LayoutOptions {
  return {
    name: "fcose", quality: "default", randomize: true, animate: false, fit: false, nodeDimensionsIncludeLabels: false,
    uniformNodeDimensions: false, packComponents: false,
    nodeRepulsion: () => 4500, idealEdgeLength: (e: { data: (k: string) => number }) => (52 - e.data("s") * 4) * spread,
    edgeElasticity: (e: { data: (k: string) => number }) => 0.3 + e.data("s") * 0.07, nestingFactor: 0.4, gravity: 0.3,
    gravityRange: 3.8, gravityCompound: 1.6, gravityRangeCompound: 1.5, numIter: 2500, tile: true, tilingPaddingVertical: 20,
    tilingPaddingHorizontal: 20, nodeSeparation: 48, samplingType: true, sampleSize: 25,
  } as unknown as LayoutOptions;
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
  const root = getComputedStyle(document.documentElement);
  const sans = root.fontFamily;
  const serif = root.getPropertyValue("--font-serif").trim() || "serif";
  return [
    { selector: "node[size]", style: { width: "data(size)", height: "data(size)" } },
    { selector: "node", style: {
      "background-color": c.node!, "border-width": 2, "border-color": c.graph!, label: "", color: c["ink-2"]!, "font-family": sans,
      "font-size": 13, "font-weight": 600, "text-valign": "bottom", "text-margin-y": 5, "text-wrap": "wrap", "text-max-width": "150px",
      "text-outline-color": c.graph!, "text-outline-width": 3, "overlay-opacity": 0,
    } },
    { selector: "node[progress = 'learning']", style: { "background-color": c.gold! } },
    { selector: "node[progress = 'known']", style: { "background-color": c.success! } },
    { selector: "node[progress = 'not_interested']", style: { "background-color": c.graph!, "border-color": c["ink-3"]!, "border-style": "dashed", "border-width": 1.5 } },
    { selector: "node.lbl", style: { label: "data(label)" } },
    { selector: ":parent", style: {
      "background-color": c.node!, "background-opacity": 0, "border-width": 0, "border-style": "dashed", "border-color": c.node!,
      "border-opacity": 0.45, shape: "round-rectangle", padding: "24px", label: "", "font-family": serif, "font-size": 17,
      "font-weight": 600, "font-style": "italic", color: c["ink-3"]!, "text-valign": "top", "text-halign": "center", "text-margin-y": -5,
      "text-outline-width": 3, "text-outline-color": c.graph!, "text-wrap": "none", events: "no", "text-events": "no",
    } },
    { selector: ":parent.glbl", style: { label: "data(label)" } },
    { selector: ":parent.outline", style: { "background-opacity": 0.05, "border-width": 1.5 } },
    { selector: "edge", style: { width: "data(w)", "line-color": c.link!, opacity: 0.75, "curve-style": "haystack", "overlay-opacity": 0 } },
    { selector: "edge.thin", style: { display: "none" } },
    { selector: ".dim", style: { opacity: 0.13, label: "" } },
    { selector: "node.nb", style: { label: "data(label)", color: c.ink!, "z-index": 9 } },
    { selector: "edge.nb", style: { "line-color": c.accent!, opacity: 1, display: "element", "z-index": 9 } },
    { selector: "node.sel", style: { "border-color": c.ink!, "border-width": 4, "border-style": "solid", label: "data(label)", color: c.ink!, "z-index": 10 } },
    { selector: "edge.sel", style: { "line-color": c.gold!, opacity: 1, "z-index": 10 } },
    { selector: "node.match", style: { "border-color": c.gold!, "border-width": 3.5, label: "data(label)", color: c.ink! } },
    { selector: ".off", style: { display: "none" } },
  ];
}

/** A concept with its neighbours, or a line with its two ends. */
function hoodOf(el: Collection): Collection {
  return el.union(el.nodes().closedNeighborhood()).union(el.edges().connectedNodes());
}

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const phone = () => window.matchMedia(PHONE).matches;

export default function ConceptGraph({ concepts, links, selection, onSelect, onSelectEdge, cover = { right: 0, bottom: 0 } }: {
  concepts: ConceptNode[]; links: ConceptLink[]; selection: GraphSelection; onSelect: (id: string | null) => void;
  onSelectEdge?: (a: string, b: string) => void; cover?: GraphCover;
}) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const meta = useRef<Built | null>(null);
  const select = useRef(onSelect);
  const selectEdge = useRef(onSelectEdge);
  const view = useRef({ tier: -1, share: -1, step: Number.NaN, hover: null as string | null });
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [stat, setStat] = useState("");
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const [find, setFind] = useState("");
  const [filter, setFilter] = useState<ProgressFilter>("all");
  const [minSources, setMinSources] = useState(1);
  const [outline, setOutline] = useState<boolean | null>(null);
  const [focusOnly, setFocusOnly] = useState(false);
  const [open, setOpen] = useState<"filters" | "help" | null>(null);
  const [version, setVersion] = useState(0);   // bumps when hover changes, so the painter reruns
  useEffect(() => { select.current = onSelect; selectEdge.current = onSelectEdge; });
  const coverRef = useRef(cover);
  coverRef.current = cover;
  const selectionRef = useRef(selection);
  selectionRef.current = selection;

  const needle = find.trim().toLocaleLowerCase();
  const drawn = Math.min(concepts.length, GRAPH_MAX_CONCEPTS);
  const outlined = outline ?? (drawn <= 150 && typeof window !== "undefined" && !phone());

  /** Fits elements into the part of the canvas the floating bar, the zoom controls and the inspector leave free. */
  function fit(eles?: Collection, ms = 0, cap = 1.15) {
    const cy = graph.current;
    if (!cy) return;
    const target = eles && eles.length ? eles : cy.nodes(":childless:visible");
    if (!target.length) return;
    const small = phone();
    const top = small ? 62 : 66, bottom = (small ? 8 : 46) + coverRef.current.bottom, pad = small ? 22 : 40;
    const right = (small ? 0 : 56) + coverRef.current.right;
    const bb = target.boundingBox({}), W = cy.width(), H = cy.height();
    const aw = Math.max(40, W - right - 2 * pad), ah = Math.max(40, H - top - bottom - 2 * pad);
    const zoom = Math.max(cy.minZoom(), Math.min(aw / Math.max(bb.w, 1), ah / Math.max(bb.h, 1), cap));
    const pan = { x: (W - right - zoom * (bb.x1 + bb.x2)) / 2, y: top + pad + (ah - zoom * bb.h) / 2 - zoom * bb.y1 };
    if (ms && !reduced()) cy.animate({ zoom, pan }, { duration: ms, easing: "ease-out-cubic" });
    else {
      cy.viewport({ zoom, pan });
      lod();
    }
  }

  /** Level of detail: names appear in three steps as you zoom in, and stay a readable size on screen. */
  function lod() {
    const cy = graph.current, built = meta.current;
    if (!cy || !built) return;
    const z = cy.zoom(), n = built.drawn, t = z < 0.5 ? 0 : z < 0.95 ? 1 : 2, small = phone();
    const share = t === 2 ? 1 : t === 1 ? (n > 200 ? 0.22 : small ? 0.35 : 0.5) : (n > 200 ? 0.05 : n > 100 || small ? 0.1 : 0.22);
    const px = small ? 12.5 : 12, step = Math.round(Math.log(Math.max(z, 0.12)) / Math.log(1.1));
    const v = view.current;
    cy.batch(() => {
      if (step !== v.step) {
        v.step = step;
        const fs = px / Math.pow(1.1, step);
        cy.nodes(":childless").style({ "font-size": fs, "text-max-width": `${fs * 11}px`, "text-outline-width": fs / 4.2, "text-margin-y": fs / 3 });
        cy.nodes(":parent").style({ "font-size": fs * 0.96, "text-outline-width": fs / 4 });
      }
      if (t !== v.tier || share !== v.share) {
        v.tier = t;
        v.share = share;
        cy.nodes(":childless").forEach((node) => { node.toggleClass("lbl", (built.rank.get(node.id()) ?? 1) < share); });
        cy.edges().forEach((e) => { e.toggleClass("thin", t === 0 && n > 120 && e.data("s") < 2); });
        const gmax = t === 2 ? 0 : t === 1 ? (n > 200 ? 26 : small ? 0 : 99) : (n > 200 ? 12 : small ? 5 : 99);
        cy.nodes(":parent").forEach((g) => { g.toggleClass("glbl", (built.groupRank.get(g.id()) ?? 99) < gmax); });
      }
    });
  }

  function counts(ms: number) {
    const cy = graph.current;
    if (!cy) return;
    const hidden = concepts.length - drawn;
    setStat(`${plural(cy.nodes(":childless:visible").length, "concept")}, ${plural(cy.edges(":visible").length, "link")}. fCoSE layout in ${ms} ms.`
      + (hidden > 0 ? ` The ${drawn} most mentioned are drawn; the Concepts view lists all ${concepts.length}.` : ""));
  }

  function run(cy: Core) {
    const real = Math.random;
    const started = performance.now();
    Math.random = seeded(42);
    const l = cy.layout(layout(meta.current?.spread));
    l.one("layoutstop", () => {
      Math.random = real;
      const ms = Math.round(performance.now() - started);
      const host = container.current;
      const bb = cy.elements().boundingBox({});
      // Turn the drawing to the canvas: a tall canvas gets a tall drawing, a wide one a wide drawing.
      if (host) {
        const tall = host.clientHeight > host.clientWidth;
        if ((tall && bb.w > bb.h * 1.1) || (!tall && bb.h > bb.w * 1.1)) {
          cy.nodes(":childless").positions((n) => { const p = (n as NodeSingular).position(); return { x: p.y, y: p.x }; });
        }
      }
      view.current.tier = -1;
      fit(undefined, 0);
      lod();
      counts(ms);
    });
    try {
      l.run();
    } finally {
      Math.random = real;
    }
  }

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
      const built = build(concepts, links);
      meta.current = built;
      const host = container.current;
      const big = built.drawn > 200;
      cy = cytoscape({
        container: host, elements: built.defs, style: stylesheet(palette(host)), layout: { name: "preset" },
        boxSelectionEnabled: false, autoungrabify: false, selectionType: "single", minZoom: 0.12, maxZoom: 3.5,
        hideEdgesOnViewport: built.drawn > 300, textureOnViewport: big, motionBlur: false, pixelRatio: big ? 1 : "auto",
      });
      const core = cy;
      graph.current = core;
      view.current = { tier: -1, share: -1, step: Number.NaN, hover: null };
      core.on("zoom", () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; lod(); }); });
      core.on("tap", "node:childless", (event) => select.current(event.target.id()));
      core.on("tap", "edge", (event) => selectEdge.current?.(event.target.data("source"), event.target.data("target")));
      core.on("tap", (event) => { if (event.target === core) { setOpen(null); select.current(null); } });
      core.on("mouseover", "node:childless", (event) => {
        const n = event.target as NodeSingular;
        view.current.hover = n.id();
        setVersion((v) => v + 1);
        const p = n.renderedPosition();
        const mark = n.data("progress") as string;
        const near = n.neighborhood("node").length;
        setTip({ x: p.x, y: p.y, text: `${n.data("label")}, ${plural(n.data("sources"), "source")}, ${plural(near, "link")}${mark === "learning" ? ", learning" : mark === "known" ? ", known" : ""}` });
        host.classList.add("cursor-pointer");
      });
      core.on("mouseout", "node:childless", () => {
        view.current.hover = null;
        setVersion((v) => v + 1);
        setTip(null);
        host.classList.remove("cursor-pointer");
      });
      core.on("mouseover", "edge", (event) => {
        const d = event.target.data();
        const label = (id: string) => core.getElementById(id).data("label") as string;
        setTip({ x: event.renderedPosition.x, y: event.renderedPosition.y, text: `${label(d.source)} and ${label(d.target)}: ${d.weight} shared` });
        host.classList.add("cursor-pointer");
      });
      core.on("mouseout", "edge", () => { setTip(null); host.classList.remove("cursor-pointer"); });
      core.on("pan zoom drag", () => setTip(null));
      run(core);
      // Theme changes (system setting or the session switch) re-read the token colors.
      const restyle = () => { core.style(stylesheet(palette(host))); view.current.step = Number.NaN; lod(); };
      const query = window.matchMedia("(prefers-color-scheme: dark)");
      query.addEventListener("change", restyle);
      const mutation = new MutationObserver(restyle);
      mutation.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      observers.push(() => query.removeEventListener("change", restyle), () => mutation.disconnect());
      setState("ready");
    }, () => { if (!cancelled) setState("failed"); });
    return () => {
      cancelled = true;
      if (frame) cancelAnimationFrame(frame);
      observers.forEach((stop) => stop());
      cy?.destroy();
      graph.current = null;
      meta.current = null;
    };
    // The drawing is rebuilt only when the data changes; fit, lod and run read refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [concepts, links]);

  // Filters: marks, minimum sources, Neighbours only and group outlines.
  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready") return;
    cy.batch(() => {
      cy.elements().removeClass("off");
      cy.nodes(":childless").forEach((n) => {
        const progress = n.data("progress") as string;
        const keep = filter === "all" || (filter === "unmarked" ? progress === "none" : progress === filter);
        if (!keep || n.data("sources") < minSources) n.addClass("off");
      });
      const sel = selectionRef.current;
      if (focusOnly && sel) {
        const focus = sel.kind === "node" ? cy.getElementById(sel.id) : cy.getElementById(`${sel.a}|${sel.b}`).union(cy.getElementById(`${sel.b}|${sel.a}`));
        if (focus.nonempty()) {
          const hood = hoodOf(focus);
          cy.elements().not(":parent").not(hood).addClass("off");
          hood.removeClass("off");
        }
      }
      cy.nodes(":parent").forEach((p) => {
        p.toggleClass("off", p.children().filter((c) => !c.hasClass("off")).empty());
        p.toggleClass("outline", outlined);
      });
    });
    view.current.tier = -1;
    lod();
    setStat((s) => s.replace(/^\d[\d,]* concepts?, \d[\d,]* links?/, `${plural(cy.nodes(":childless:visible").length, "concept")}, ${plural(cy.edges(":visible").length, "link")}`));
    if (focusOnly) fit(undefined, 200);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, minSources, focusOnly, outlined, state, selection]);

  // One painter decides what is emphasised: hover first, then the selection, then the search.
  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready") return;
    const kids = cy.elements().not(":parent");
    cy.batch(() => {
      kids.removeClass("dim nb sel match");
      const hover = view.current.hover ? cy.getElementById(view.current.hover) : null;
      const chosen = selection?.kind === "node" ? cy.getElementById(selection.id)
        : selection ? cy.getElementById(`${selection.a}|${selection.b}`).union(cy.getElementById(`${selection.b}|${selection.a}`)) : null;
      const focus = hover && hover.nonempty() ? hover : chosen && chosen.nonempty() ? chosen : null;
      if (focus) {
        const hood = hoodOf(focus);
        kids.not(hood).addClass("dim");
        hood.addClass("nb");
        if (chosen && chosen.nonempty()) {
          chosen.addClass("sel");
          if (chosen.isEdge()) chosen.connectedNodes().addClass("sel");
        }
      } else if (needle) {
        const m = cy.nodes(":childless").filter((n) => (n.data("label") as string).toLocaleLowerCase().includes(needle));
        kids.not(m).addClass("dim");
        m.addClass("match");
      }
    });
  }, [selection, needle, state, version]);

  // A new selection is fitted with its neighbourhood into the free part of the canvas.
  const selectedKey = selection ? (selection.kind === "node" ? selection.id : `${selection.a}|${selection.b}`) : "";
  useEffect(() => {
    const cy = graph.current;
    if (!cy || state !== "ready" || !selection) return;
    const el = selection.kind === "node" ? cy.getElementById(selection.id) : cy.getElementById(`${selection.a}|${selection.b}`).union(cy.getElementById(`${selection.b}|${selection.a}`));
    if (el.empty() || el.hasClass("off")) return;
    const timer = window.setTimeout(() => {
      cy.resize();
      fit(hoodOf(el), 200, phone() ? 1.05 : 1.2);
    }, 30);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedKey, state, cover.right, cover.bottom]);

  function zoom(factor: number) {
    const cy = graph.current;
    if (!cy) return;
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  }

  function tidy() {
    const cy = graph.current;
    if (!cy) return;
    setFilter("all");
    setMinSources(1);
    setFocusOnly(false);
    setFind("");
    run(cy);
  }

  const found = needle ? concepts.filter((c) => c.label.toLocaleLowerCase().includes(needle)).slice(0, 6) : [];
  const highest = Math.min(12, Math.max(2, ...concepts.map((c) => c.sources)));
  const glassButton = (pressed: boolean) => `glass inline-flex min-h-11 items-center gap-2 rounded-md px-3 text-sm font-semibold ${pressed ? "bg-inverse text-on-inverse" : "text-ink"}`;
  const control = "inline-flex size-11 items-center justify-center rounded-md text-ink hover:bg-accent-soft disabled:opacity-50";
  return (
    <div className="absolute inset-0 overflow-hidden" data-testid="concept-graph" data-graph-state={state} data-drawn={drawn}>
      <div ref={container} role="img" data-cy-container=""
        aria-label={`Concept graph of ${drawn} concepts. Select a concept or a line to see its evidence; the Concepts view offers the same by keyboard.`}
        className="graph-canvas" />
      {state === "loading" ? <p role="status" className="absolute left-4 top-20 text-base text-ink-2">Drawing the graph…</p> : null}
      {state === "failed" ? <p role="alert" className="absolute left-4 top-20 text-base text-danger">The graph could not be drawn. Use the Concepts view.</p> : null}

      <div className="pointer-events-none absolute inset-x-2 top-2 z-10 flex items-start gap-2 md:inset-x-3 md:top-3">
        <div className="pointer-events-auto relative min-w-0 flex-1 md:max-w-72">
          <div className="glass flex min-h-11 items-center gap-1.5 rounded-md pl-3 pr-1.5 text-ink-3">
            <SearchIcon className="size-5 shrink-0" />
            <label htmlFor="graph-find" className="sr-only">Find a concept in the graph</label>
            <input id="graph-find" type="search" value={find} maxLength={80} placeholder="Find a concept" autoComplete="off"
              onChange={(e) => setFind(e.target.value)}
              className="min-h-11 min-w-0 flex-1 bg-transparent text-base text-ink outline-none placeholder:text-ink-3" />
            {needle ? <span className="shrink-0 text-sm text-ink-3">{found.length === 6 ? "6+" : found.length} found</span> : null}
          </div>
          {needle ? (
            <ul className="glass absolute inset-x-0 top-full z-20 mt-1 flex flex-col rounded-md bg-surface p-1" aria-label="Matching concepts">
              {found.length ? found.map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => { select.current(c.id); setFind(""); }}
                    className="flex min-h-11 w-full items-center justify-between gap-2 rounded-md px-3 text-left hover:bg-accent-soft">
                    <span className="truncate font-medium text-ink">{c.label}</span><span className="shrink-0 text-sm text-ink-3">{plural(c.sources, "source")}</span>
                  </button>
                </li>
              )) : <li className="px-3 py-2 text-base text-ink-2">No concept matches.</li>}
            </ul>
          ) : null}
        </div>
        <button type="button" aria-expanded={open === "filters"} aria-controls="graph-filters" onClick={() => setOpen(open === "filters" ? null : "filters")}
          className={`pointer-events-auto ${glassButton(open === "filters" || filter !== "all" || minSources > 1)}`}>
          <FilterIcon className="size-5 shrink-0" /><span className="max-md:sr-only">Filters</span>
        </button>
        <button type="button" aria-pressed={focusOnly} title="Show only the selected concept and what it links to" onClick={() => setFocusOnly(!focusOnly)}
          className={`pointer-events-auto ${glassButton(focusOnly)}`}>
          <FocusIcon className="size-5 shrink-0" /><span className="max-md:sr-only">Neighbours only</span>
        </button>
        <button type="button" aria-expanded={open === "help"} aria-controls="graph-help" aria-label="How to read and use the graph"
          onClick={() => setOpen(open === "help" ? null : "help")} className={`pointer-events-auto ${glassButton(open === "help")}`}>
          <HelpIcon className="size-5 shrink-0" />
        </button>
      </div>

      {open === "filters" ? (
        <div id="graph-filters" role="group" aria-label="Graph filters" className="glass absolute left-2 right-2 top-16 z-20 flex max-h-96 flex-col gap-3 overflow-auto rounded-lg bg-surface p-3.5 md:left-3 md:right-auto md:w-84">
          <h3 className="font-serif text-base font-semibold text-ink">Show concepts you marked as</h3>
          <div role="group" aria-label="Show concepts" className="flex flex-wrap gap-2">
            {([["all", "All"], ["learning", "Learning"], ["known", "Known"], ["unmarked", "Unmarked"]] as [ProgressFilter, string][]).map(([key, label]) => (
              <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}
                className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-3.5 text-sm font-medium ${filter === key ? "border-edge bg-inverse text-on-inverse" : "border-line bg-surface text-ink-2 hover:border-edge"}`}>
                {key === "learning" ? <span aria-hidden="true" className="size-2.5 rounded-full bg-gold" /> : key === "known" ? <span aria-hidden="true" className="size-2.5 rounded-full bg-success" /> : null}
                {label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-sm font-semibold text-ink-2">
            <span className="shrink-0">At least <span className="text-ink">{minSources}</span> saved {minSources === 1 ? "source" : "sources"}</span>
            <input type="range" min={1} max={highest} value={minSources} onChange={(e) => setMinSources(Number(e.target.value))}
              className="min-h-11 min-w-0 flex-1 accent-accent" />
          </label>
          <label className="flex min-h-11 items-center gap-2 text-sm font-semibold text-ink-2">
            <input type="checkbox" checked={outlined} onChange={(e) => setOutline(e.target.checked)} className="size-5 accent-accent" />
            Draw an outline around each group
          </label>
        </div>
      ) : null}
      {open === "help" ? (
        <div id="graph-help" className="glass absolute left-2 right-2 top-16 z-20 flex max-h-96 flex-col gap-2 overflow-auto rounded-lg bg-surface p-3.5 md:left-3 md:right-auto md:w-84">
          <h3 className="font-serif text-base font-semibold text-ink">Reading the graph</h3>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2">
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-2.5 rounded-full bg-node" />unmarked</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-2.5 rounded-full bg-gold" />learning</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-2.5 rounded-full bg-success" />known</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-2.5 rounded-full border border-dashed border-ink-3" />not interested</span>
          </p>
          <p className="text-sm text-ink-2">A bigger circle has more saved sources. A thicker line means more sources mention both concepts. Names in italics mark groups of concepts that mostly link to each other; zoom in and the concepts&apos; own names take over.</p>
          <h3 className="font-serif text-base font-semibold text-ink">Using it</h3>
          <p className="text-sm text-ink-2">Drag the background to move, scroll or pinch to zoom, drag a circle to rearrange. Select a circle or a line for details. The Concepts view lists every concept for the keyboard.</p>
        </div>
      ) : null}

      {stat ? <p className="glass absolute bottom-3 left-3 z-10 max-w-md rounded-md px-3 py-1.5 text-sm text-ink-2 max-md:hidden" data-testid="graph-stat">{stat}</p> : null}
      <div className="kn-zoom glass absolute bottom-3 right-3 z-10 flex flex-col gap-2 rounded-md p-1" role="group" aria-label="Graph view controls">
        <button type="button" className={`${control} max-md:hidden`} aria-label="Zoom in" onClick={() => zoom(1.25)} disabled={state !== "ready"}><PlusIcon /></button>
        <button type="button" className={`${control} max-md:hidden`} aria-label="Zoom out" onClick={() => zoom(0.8)} disabled={state !== "ready"}><MinusIcon /></button>
        <button type="button" className={control} aria-label="Fit the whole graph" onClick={() => fit(undefined, 200)} disabled={state !== "ready"}><FitIcon /></button>
        <button type="button" className={control} aria-label="Tidy the layout" onClick={tidy} disabled={state !== "ready"}><RefreshIcon /></button>
      </div>
      {tip ? <TipBox x={tip.x} y={tip.y} text={tip.text} /> : null}
    </div>
  );
}

/** The hover summary, placed through CSSOM (inline style attributes are blocked by the CSP). */
function TipBox({ x, y, text }: { x: number; y: number; text: string }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!box.current) return;
    box.current.style.left = `${x}px`;
    box.current.style.top = `${y}px`;
  }, [x, y]);
  return <div ref={box} aria-hidden="true" className="kn-tip glass rounded-md px-2.5 py-1.5 text-sm text-ink">{text}</div>;
}
