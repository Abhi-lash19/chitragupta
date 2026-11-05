"use client";
// Draws a validated ```graph spec as React SVG: geometry attributes and className only, never a style attribute
// (the CSP is style-src 'self'). Flow and architecture diagrams are laid out by dagre, loaded as its own chunk
// on first use; sequence diagrams use a fixed column and row layout and need no layout library.
import { useEffect, useId, useState } from "react";
import { describeGraph, wrapLabel, type GraphSpec } from "@/lib/graph-spec";

type Dagre = typeof import("@dagrejs/dagre");
type Point = { x: number; y: number };
type Label = { lines: string[]; x: number; y: number; width: number; height: number };
type Box = { id: string; lines: string[]; x: number; y: number; width: number; height: number };
type Link = { key: string; points: Point[]; label?: Label };
type Layout = { width: number; height: number; boxes: Box[]; links: Link[]; lifelines: { key: string; x: number; top: number }[] };

const CHAR = 8;          // approximate advance of one 14 px character
const SMALL_CHAR = 8;    // edge labels use the same 14 px text
const LINE = 18;
const SMALL_LINE = 18;
const PAD_X = 12;
const PAD_Y = 10;

function nodeBox(id: string, label: string): Box {
  const lines = wrapLabel(label, 24);
  const width = Math.max(64, Math.max(...lines.map((l) => l.length)) * CHAR + 2 * PAD_X);
  return { id, lines, x: 0, y: 0, width, height: lines.length * LINE + 2 * PAD_Y };
}

function edgeLabel(text: string, width = 20): Label {
  const lines = wrapLabel(text, width);
  return { lines, x: 0, y: 0, width: Math.max(...lines.map((l) => l.length)) * SMALL_CHAR + 8, height: lines.length * SMALL_LINE + 4 };
}

let dagrePromise: Promise<Dagre> | null = null;
const loadDagre = () => (dagrePromise ??= import("@dagrejs/dagre").then((m) => ((m as unknown as { default?: Dagre }).default ?? m)));

function useDagre(needed: boolean): Dagre | null {
  const [dagre, setDagre] = useState<Dagre | null>(null);
  useEffect(() => {
    if (!needed) return;
    let live = true;
    loadDagre().then((m) => { if (live) setDagre(() => m); }, () => undefined);
    return () => { live = false; };
  }, [needed]);
  return dagre;
}

function layoutGraph(spec: GraphSpec, dagre: Dagre): Layout {
  const g = new dagre.graphlib.Graph({ multigraph: true });
  g.setGraph({ rankdir: spec.direction, nodesep: 24, ranksep: 48, edgesep: 16, marginx: 8, marginy: 8 });
  const boxes = spec.nodes.map((n) => nodeBox(n.id, n.label));
  for (const box of boxes) g.setNode(box.id, { width: box.width, height: box.height });
  const labels = spec.edges.map((e) => (e.label ? edgeLabel(e.label) : undefined));
  spec.edges.forEach((e, i) => {
    const label = labels[i];
    g.setEdge(e.from, e.to, label ? { width: label.width, height: label.height, labelpos: "c" } : {}, String(i));
  });
  dagre.layout(g);
  const graph = g.graph();
  for (const box of boxes) {
    const placed = g.node(box.id);
    box.x = placed.x - box.width / 2;
    box.y = placed.y - box.height / 2;
  }
  const links = spec.edges.map((e, i) => {
    const placed = g.edge({ v: e.from, w: e.to, name: String(i) }) as { points?: Point[]; x?: number; y?: number };
    const label = labels[i];
    return { key: String(i), points: placed.points ?? [],
      label: label && placed.x !== undefined && placed.y !== undefined ? { ...label, x: placed.x - label.width / 2, y: placed.y - label.height / 2 } : undefined };
  });
  return { width: Math.ceil(graph.width ?? 0), height: Math.ceil(graph.height ?? 0), boxes, links, lifelines: [] };
}

function layoutSequence(spec: GraphSpec): Layout {
  const boxes = spec.nodes.map((n) => nodeBox(n.id, n.label));
  const column = Math.max(120, Math.max(...boxes.map((b) => b.width)) + 32);
  const header = Math.max(...boxes.map((b) => b.height));
  const centre = new Map<string, number>();
  boxes.forEach((box, i) => {
    const x = 8 + column * i + column / 2;
    centre.set(box.id, x);
    box.x = x - box.width / 2;
    box.y = 8 + (header - box.height) / 2;
  });
  let y = 8 + header + 20;
  const links: Link[] = spec.edges.map((e, i) => {
    const from = centre.get(e.from)!;
    const to = centre.get(e.to)!;
    const self = from === to;
    const span = self ? column : Math.abs(to - from);
    const label = e.label ? edgeLabel(e.label, Math.max(10, Math.floor(span / SMALL_CHAR) - 3)) : undefined;
    const top = y;
    const arrow = top + (label?.height ?? 0) + 6;
    const points = self
      ? [{ x: from, y: arrow }, { x: from + 32, y: arrow }, { x: from + 32, y: arrow + 16 }, { x: from, y: arrow + 16 }]
      : [{ x: from, y: arrow }, { x: to, y: arrow }];
    y = arrow + (self ? 16 : 0) + 18;
    const middle = self ? from + 32 + 4 + (label?.width ?? 0) / 2 : (from + to) / 2;
    return { key: String(i), points, label: label ? { ...label, x: middle - label.width / 2, y: top } : undefined };
  });
  const width = Math.max(16 + column * boxes.length, ...links.map((l) => (l.label ? l.label.x + l.label.width + 8 : 0)));
  return { width: Math.ceil(width), height: Math.ceil(y + 8), boxes, links,
    lifelines: boxes.map((box) => ({ key: box.id, x: centre.get(box.id)!, top: box.y + box.height })) };
}

export function Diagram({ spec }: { spec: GraphSpec }) {
  const needsDagre = spec.kind !== "sequence";
  const dagre = useDagre(needsDagre);
  const marker = `arrow-${useId().replace(/[^A-Za-z0-9_-]/g, "")}`;
  const description = describeGraph(spec);
  const layout = needsDagre ? (dagre ? layoutGraph(spec, dagre) : null) : layoutSequence(spec);
  if (!layout) return <p className="text-sm text-ink-3" data-diagram-loading>Drawing the diagram…</p>;
  return (
    <div className="overflow-x-auto rounded-md border border-line bg-surface p-2" tabIndex={0} data-diagram={spec.kind}>
      <svg role="img" aria-label={description} viewBox={`0 0 ${layout.width} ${layout.height}`} width={layout.width} height={layout.height}
        className="max-w-none">
        <defs>
          <marker id={marker} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="fill-ink-2" />
          </marker>
        </defs>
        {layout.lifelines.map((l) => (
          <line key={l.key} x1={l.x} y1={l.top} x2={l.x} y2={layout.height - 8} strokeDasharray="4 4" className="stroke-control" />
        ))}
        {layout.boxes.map((box) => (
          <g key={box.id} transform={`translate(${box.x},${box.y})`} data-node={box.id}>
            <rect width={box.width} height={box.height} rx="6" className="fill-subtle stroke-ink-2" />
            {box.lines.map((line, i) => (
              <text key={i} x={box.width / 2} y={PAD_Y + LINE * i + LINE / 2} dominantBaseline="central" textAnchor="middle"
                className="fill-ink text-sm">{line}</text>
            ))}
          </g>
        ))}
        {layout.links.map((link) => (
          <g key={link.key}>
            <path d={link.points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" ")} markerEnd={`url(#${marker})`}
              className="fill-none stroke-ink-2" />
            {link.label ? (
              <g transform={`translate(${link.label.x},${link.label.y})`}>
                <rect width={link.label.width} height={link.label.height} rx="3" className="fill-surface" />
                {link.label.lines.map((line, i) => (
                  <text key={i} x={link.label!.width / 2} y={2 + SMALL_LINE * i + SMALL_LINE / 2} dominantBaseline="central"
                    textAnchor="middle" className="fill-ink-2 text-sm">{line}</text>
                ))}
              </g>
            ) : null}
          </g>
        ))}
      </svg>
    </div>
  );
}
