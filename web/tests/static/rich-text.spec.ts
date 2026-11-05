// Browser-free S1 checks: the ```graph spec validator's limits and the answer link allowlist. The rendered markup of
// hostile Markdown is checked in the browser (tests/ui/rich-text.spec.ts), where the renderer actually runs.
import { expect, test } from "@playwright/test";
import { GRAPH_LIMITS, parseGraphSpec } from "../../src/lib/graph-spec";
import { safeHref } from "../../src/lib/safe-href";

const nodes = (n: number) => Array.from({ length: n }, (_, i) => ({ id: `n${i}`, label: `Step ${i}` }));
const spec = (value: Record<string, unknown>) => JSON.stringify({ kind: "flow", nodes: nodes(2), edges: [{ from: "n0", to: "n1" }], ...value });

test("S1: graph specs are drawn only within the documented limits", () => {
  expect(parseGraphSpec(spec({}))).toEqual({ kind: "flow", direction: "LR", nodes: nodes(2), edges: [{ from: "n0", to: "n1" }] });
  expect(parseGraphSpec(spec({ nodes: nodes(GRAPH_LIMITS.nodes), edges: [] }))?.nodes).toHaveLength(50);
  const edges = (n: number) => Array.from({ length: n }, () => ({ from: "n0", to: "n1", label: "x".repeat(80) }));
  expect(parseGraphSpec(spec({ edges: edges(100) }))?.edges).toHaveLength(100);
  expect(parseGraphSpec(spec({ kind: "sequence", direction: "TB" }))?.kind).toBe("sequence");
  for (const [why, source] of [
    ["51 nodes", spec({ nodes: nodes(51), edges: [] })],
    ["101 edges", spec({ edges: edges(101) })],
    ["81-character label", spec({ nodes: [{ id: "n0", label: "x".repeat(81) }, { id: "n1", label: "b" }] })],
    ["duplicate id", spec({ nodes: [{ id: "n0", label: "a" }, { id: "n0", label: "b" }], edges: [] })],
    ["unknown edge target", spec({ edges: [{ from: "n0", to: "n9" }] })],
    ["unknown kind", spec({ kind: "pie" })],
    ["unknown direction", spec({ direction: "RL" })],
    ["unknown key", spec({ style: "fill:red" })],
    ["unknown node key", spec({ nodes: [{ id: "n0", label: "a", href: "javascript:alert(1)" }, { id: "n1", label: "b" }] })],
    ["no nodes", spec({ nodes: [], edges: [] })],
    ["blank label", spec({ nodes: [{ id: "n0", label: " " }, { id: "n1", label: "b" }] })],
    ["not JSON", "{kind: flow"],
    ["not an object", "[1, 2]"],
  ] as const) expect(parseGraphSpec(source), why).toBeNull();
});

test("S1: answer links keep only internal routes and credential-free https URLs", () => {
  expect(safeHref("/items/abc?x=1#y")).toBe("/items/abc?x=1#y");
  expect(safeHref("https://example.com/a%20b")).toBe("https://example.com/a%20b");
  for (const url of ["javascript:alert(1)", "JAVASCRIPT:alert(1)", "data:text/html,x", "http://example.com", "//evil.example/a",
    "/\\evil.example", "/\t/evil.example", " https://example.com", "https://user:pw@example.com/", "mailto:a@example.com", "#top",
    "relative/path", "vbscript:x", "streamdown:incomplete-link"]) {
    expect(safeHref(url), url).toBeNull();
  }
});
