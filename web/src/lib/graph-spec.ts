// The fenced ```graph block of an answer: a small JSON diagram spec, strictly validated before anything is drawn.
// A spec that fails any rule is shown as plain code text, never partially drawn.

export type GraphKind = "flow" | "architecture" | "sequence";
export type GraphNode = { id: string; label: string };
export type GraphEdge = { from: string; to: string; label?: string };
export type GraphSpec = { kind: GraphKind; direction: "LR" | "TB"; nodes: GraphNode[]; edges: GraphEdge[] };

export const GRAPH_LIMITS = { nodes: 50, edges: 100, label: 80, id: 64, source: 20_000 } as const;

const KINDS: readonly string[] = ["flow", "architecture", "sequence"];
const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const onlyKeys = (value: Record<string, unknown>, allowed: string[]) => Object.keys(value).every((key) => allowed.includes(key));
const text = (value: unknown, max: number): value is string => typeof value === "string" && value.trim().length > 0 && value.length <= max;

/** Returns the validated spec, or null when the source is not a complete, valid spec. */
export function parseGraphSpec(source: string): GraphSpec | null {
  if (source.length > GRAPH_LIMITS.source) return null;
  let value: unknown;
  try { value = JSON.parse(source); } catch { return null; }
  if (!isObject(value) || !onlyKeys(value, ["kind", "direction", "nodes", "edges"])) return null;
  const { kind, direction = "LR", nodes, edges = [] } = value;
  if (typeof kind !== "string" || !KINDS.includes(kind)) return null;
  if (direction !== "LR" && direction !== "TB") return null;
  if (!Array.isArray(nodes) || nodes.length < 1 || nodes.length > GRAPH_LIMITS.nodes) return null;
  if (!Array.isArray(edges) || edges.length > GRAPH_LIMITS.edges) return null;
  const ids = new Set<string>();
  const parsedNodes: GraphNode[] = [];
  for (const node of nodes) {
    if (!isObject(node) || !onlyKeys(node, ["id", "label"]) || !text(node.id, GRAPH_LIMITS.id) || !text(node.label, GRAPH_LIMITS.label)) return null;
    if (ids.has(node.id)) return null;
    ids.add(node.id);
    parsedNodes.push({ id: node.id, label: node.label });
  }
  const parsedEdges: GraphEdge[] = [];
  for (const edge of edges) {
    if (!isObject(edge) || !onlyKeys(edge, ["from", "to", "label"])) return null;
    if (typeof edge.from !== "string" || typeof edge.to !== "string" || !ids.has(edge.from) || !ids.has(edge.to)) return null;
    if (edge.label !== undefined && !text(edge.label, GRAPH_LIMITS.label)) return null;
    parsedEdges.push(edge.label === undefined ? { from: edge.from, to: edge.to } : { from: edge.from, to: edge.to, label: edge.label });
  }
  return { kind: kind as GraphKind, direction, nodes: parsedNodes, edges: parsedEdges };
}

/** Accessible description: every node label and every connection, in order. */
export function describeGraph(spec: GraphSpec): string {
  const label = new Map(spec.nodes.map((node) => [node.id, node.label]));
  const name = spec.kind === "sequence" ? "Sequence diagram" : spec.kind === "architecture" ? "Architecture diagram" : "Flow diagram";
  const parts = spec.kind === "sequence" ? "Participants" : "Parts";
  const links = spec.edges.map((edge) => `${label.get(edge.from)} to ${label.get(edge.to)}${edge.label ? ` (${edge.label})` : ""}`);
  return `${name}. ${parts}: ${spec.nodes.map((node) => node.label).join(", ")}.${links.length ? ` ${spec.kind === "sequence" ? "Messages" : "Connections"}: ${links.join("; ")}.` : ""}`;
}

/** Splits a label into lines of at most `width` characters (long words are cut). */
export function wrapLabel(label: string, width = 24): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of label.trim().split(/\s+/)) {
    for (let rest = word; rest; ) {
      const room = line ? width - line.length - 1 : width;
      if (rest.length <= room) { line = line ? `${line} ${rest}` : rest; rest = ""; }
      else if (line) { lines.push(line); line = ""; }
      else { lines.push(rest.slice(0, width)); rest = rest.slice(width); }
    }
  }
  if (line) lines.push(line);
  return lines;
}
