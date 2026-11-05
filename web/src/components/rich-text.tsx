"use client";
// The rich answer renderer (plan section 6.5), loaded lazily through rich-text-lazy.tsx. Model output is untrusted:
// raw HTML is skipped, only an element allowlist survives a GitHub-schema sanitize pass, URLs are limited to internal
// routes and https, images are never rendered and no element ever gets a style attribute (the CSP is
// style-src 'self'; table alignment becomes classes). Every element is rendered by an explicit component that passes
// only known props. remend closes unfinished Markdown while an answer streams; highlighting (lowlight) and diagram
// layout (dagre) are separate lazy chunks, and highlighting runs only on finished fences.
import Link from "next/link";
import Markdown, { type Components, type ExtraProps } from "react-markdown";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import remend from "remend";
import { createContext, useContext, useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";
import { parseGraphSpec } from "@/lib/graph-spec";
import { safeHref } from "@/lib/safe-href";
import { Diagram } from "./diagram";

export type Citation = { href: string; title: string };
export type RichTextProps = { text: string; citations?: Record<string, Citation>; headingLevel?: number };

const ALLOWED = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "input", "blockquote", "pre", "code", "table", "thead",
  "tbody", "tr", "th", "td", "strong", "em", "del", "a", "hr", "br", "cite-ref"];
const LABEL = /^[LS][1-9]\d{0,2}$/;
const SCHEMA = {
  ...defaultSchema,
  tagNames: [...(defaultSchema.tagNames ?? []), "cite-ref"],
  attributes: { ...defaultSchema.attributes, "cite-ref": [["dataLabel", LABEL] as [string, RegExp]] },
};

/** Whether the text ends inside an unclosed ``` or ~~~ fence (its code block is still arriving). */
function endsInOpenFence(text: string): boolean {
  let open: { char: string; length: number } | null = null;
  for (const line of text.split(/\r?\n/)) {
    const match = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line);
    if (!match) continue;
    const [fence, info] = [match[1]!, match[2]!];
    if (!open) {
      if (!(fence[0] === "`" && info.includes("`"))) open = { char: fence[0]!, length: fence.length };
    } else if (fence[0] === open.char && fence.length >= open.length && !info.trim()) open = null;
  }
  return open !== null;
}

type MdNode = { type: string; value?: string; children?: MdNode[]; data?: Record<string, unknown> };
const SKIP = new Set(["link", "linkReference", "inlineCode", "code", "definition", "html"]);

/** `[L1]`/`[S2]` become citation elements, but only for labels the answer's own source list contains. */
function remarkCitations({ labels }: { labels: ReadonlySet<string> }) {
  return (tree: MdNode) => {
    if (!labels.size) return;
    const walk = (node: MdNode) => {
      if (!node.children || SKIP.has(node.type)) return;
      node.children = node.children.flatMap((child) => {
        if (child.type !== "text" || !child.value) { walk(child); return [child]; }
        const parts: MdNode[] = [];
        let last = 0;
        for (const match of child.value.matchAll(/\[([LS][1-9]\d{0,2})\]/g)) {
          if (!labels.has(match[1]!)) continue;
          if (match.index > last) parts.push({ type: "text", value: child.value.slice(last, match.index) });
          parts.push({ type: "citation", data: { hName: "cite-ref", hProperties: { dataLabel: match[1] } },
            children: [{ type: "text", value: match[0] }] });
          last = match.index + match[0].length;
        }
        if (!parts.length) return [child];
        if (last < child.value.length) parts.push({ type: "text", value: child.value.slice(last) });
        return parts;
      });
    };
    walk(tree);
  };
}

type HastNode = { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HastNode[] };

/** Marks the last code block when its fence is still open, so it is shown plain until it finishes. */
function rehypeOpenFence({ open }: { open: boolean }) {
  return (tree: HastNode) => {
    if (!open) return;
    let last: HastNode | null = null;
    const walk = (node: HastNode) => {
      for (const child of node.children ?? []) {
        if (node.tagName === "pre" && child.tagName === "code") last = child;
        walk(child);
      }
    };
    walk(tree);
    if (last) (last as HastNode).properties = { ...(last as HastNode).properties, dataUnfinished: "true" };
  };
}

const textOf = (node: HastNode | undefined): string =>
  !node ? "" : node.type === "text" ? node.value ?? "" : (node.children ?? []).map(textOf).join("");

const Context = createContext<{ citations: Map<string, Citation>; headingLevel: number }>({ citations: new Map(), headingLevel: 3 });

const HEADING_CLASS = ["font-serif text-lg font-semibold text-ink", "text-base font-semibold text-ink", "text-base font-medium text-ink-2"];
function heading(depth: number) {
  return function Heading({ children }: { children?: ReactNode }) {
    const { headingLevel } = useContext(Context);
    // `#`/`##` are the text's top level and render at `headingLevel`, one below the surrounding section heading.
    const effective = Math.max(2, depth);
    const Tag = `h${Math.min(6, headingLevel + effective - 2)}` as "h3";
    return <Tag className={`${HEADING_CLASS[Math.min(2, effective - 2)]} pt-1`}>{children}</Tag>;
  };
}

const ALIGN: Record<string, string> = { left: "text-left", center: "text-center", right: "text-right" };
function alignment(node: ExtraProps["node"], style: unknown): string {
  const value = node?.properties?.align ?? (style as { textAlign?: string } | undefined)?.textAlign;
  return typeof value === "string" ? ALIGN[value] ?? "" : "";
}

const HIGHLIGHTED = new Set(["python", "py", "typescript", "ts", "tsx", "javascript", "js", "jsx", "bash", "sh", "shell", "zsh", "json",
  "sql", "rust", "rs", "go", "yaml", "yml"]);
type Highlighter = typeof import("./code-highlight");
let highlighterPromise: Promise<Highlighter> | null = null;

function useHighlighter(needed: boolean): Highlighter | null {
  const [module, setModule] = useState<Highlighter | null>(null);
  useEffect(() => {
    if (!needed) return;
    let live = true;
    (highlighterPromise ??= import("./code-highlight")).then((m) => { if (live) setModule(m); }, () => undefined);
    return () => { live = false; };
  }, [needed]);
  return needed ? module : null;
}

function CodeBlock({ language, code, finished }: { language: string; code: string; finished: boolean }) {
  const [copied, setCopied] = useState<"idle" | "copied" | "failed">("idle");
  const highlighter = useHighlighter(finished && HIGHLIGHTED.has(language));
  const content = useMemo(() => highlighter?.highlight(code, language) ?? code, [highlighter, code, language]);
  useEffect(() => {
    if (copied === "idle") return;
    const timer = setTimeout(() => setCopied("idle"), 2000);
    return () => clearTimeout(timer);
  }, [copied]);
  const copy = () => {
    if (!navigator.clipboard) { setCopied("failed"); return; }
    navigator.clipboard.writeText(code).then(() => setCopied("copied"), () => setCopied("failed"));
  };
  return (
    <div className="flex flex-col rounded-md bg-subtle" data-code-block={language || "text"}>
      <div className="flex items-center justify-between gap-2 pb-2 pl-3 text-sm text-ink-2">
        <span className="font-mono">{language || "text"}</span>
        <button type="button" onClick={copy} className="min-h-11 min-w-11 rounded-md px-3 text-sm font-medium text-ink-2 hover:bg-line">
          {copied === "copied" ? "Copied" : copied === "failed" ? "Copy failed" : "Copy"}
          <span className="sr-only"> {language || "text"} code</span>
        </button>
      </div>
      <pre tabIndex={0} className="overflow-x-auto px-3 pb-3 font-mono text-sm whitespace-pre wrap-normal" data-highlighted={highlighter ? "true" : undefined}>
        <code>{content}</code>
      </pre>
    </div>
  );
}

function CitationChip({ label }: { label: string }) {
  const { citations } = useContext(Context);
  const citation = citations.get(label);
  if (!citation) return <>[{label}]</>;
  // The 44 px target extends above and below the line; negative margins keep the line height unchanged.
  const className = "-my-2.5 inline-flex min-h-11 min-w-11 items-center justify-center align-middle no-underline";
  const chip = <span className="rounded bg-accent-soft px-1.5 font-mono text-sm text-accent-strong">{label}</span>;
  if (citation.href.startsWith("/")) {
    return <Link href={citation.href} title={citation.title} data-citation={label} className={className}>{chip}<span className="sr-only">: {citation.title}</span></Link>;
  }
  return (
    <a href={citation.href} title={citation.title} data-citation={label} className={className} target="_blank" rel="noopener noreferrer">
      {chip}<span className="sr-only">: {citation.title} (opens in a new tab)</span>
    </a>
  );
}

const COMPONENTS = {
  p: ({ children }) => <p>{children}</p>,
  h1: heading(1), h2: heading(2), h3: heading(3), h4: heading(4), h5: heading(5), h6: heading(6),
  ul: ({ children }) => <ul className="flex list-disc flex-col gap-1 pl-6">{children}</ul>,
  ol: ({ children, start }) => <ol start={typeof start === "number" ? start : undefined} className="flex list-decimal flex-col gap-1 pl-6">{children}</ol>,
  li: ({ children }) => <li>{children}</li>,
  input: ({ checked }) => <span className="font-mono text-ink-3">{checked ? "[x] " : "[ ] "}</span>,
  blockquote: ({ children }) => <blockquote className="flex flex-col gap-1 border-l-4 border-accent-soft pl-3 font-serif text-ink-2">{children}</blockquote>,
  hr: () => <hr className="border-line" />,
  br: () => <br />,
  strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
  em: ({ children }) => <em>{children}</em>,
  del: ({ children }) => <del>{children}</del>,
  a: ({ href, children }) => {
    const safe = typeof href === "string" ? safeHref(href) : null;
    if (!safe) return <span>{children}</span>;
    if (safe.startsWith("/")) return <Link href={safe} className="text-accent-strong underline underline-offset-2">{children}</Link>;
    return (
      <a href={safe} target="_blank" rel="noopener noreferrer" className="text-accent-strong underline underline-offset-2">
        {children}<span className="sr-only"> (opens in a new tab)</span>
      </a>
    );
  },
  code: ({ children }) => <code className="rounded bg-subtle px-1 font-mono">{children}</code>,
  pre: ({ node }) => {
    const code = node?.children.find((child) => child.type === "element" && child.tagName === "code") as HastNode | undefined;
    const classes = Array.isArray(code?.properties?.className) ? code.properties.className as unknown[] : [];
    const language = classes.map(String).find((c) => /^language-([A-Za-z0-9_+#-]{1,20})$/.test(c))?.slice(9).toLowerCase() ?? "";
    const source = textOf(code).replace(/\n$/, "");
    const finished = code?.properties?.dataUnfinished === undefined;
    if (language === "graph" && finished) {
      const spec = parseGraphSpec(source);
      if (spec) return <Diagram spec={spec} />;
    }
    return <CodeBlock language={language} code={source} finished={finished} />;
  },
  table: ({ children }) => (
    <div className="overflow-x-auto rounded-md border border-line wrap-break-word" tabIndex={0}>
      <table className="min-w-full border-collapse text-base">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-subtle">{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => <tr className="border-t border-line first:border-t-0">{children}</tr>,
  th: ({ children, node, style }) => <th scope="col" className={`px-3 py-2 font-semibold ${alignment(node, style) || "text-left"}`}>{children}</th>,
  td: ({ children, node, style }) => <td className={`px-3 py-2 align-top ${alignment(node, style)}`}>{children}</td>,
  "cite-ref": (props: { "data-label"?: unknown }) => <CitationChip label={String(props["data-label"] ?? "")} />,
} as Components;

export default function RichTextRenderer({ text, citations, headingLevel = 3 }: RichTextProps) {
  // Streaming answers re-render on every chunk; deferring keeps typing and scrolling responsive.
  const deferred = useDeferredValue(text);
  const safeCitations = useMemo(() => {
    const valid = new Map<string, Citation>();
    for (const [label, citation] of Object.entries(citations ?? {})) {
      const href = LABEL.test(label) && typeof citation?.title === "string" && citation.title.trim() && typeof citation.href === "string"
        ? safeHref(citation.href) : null;
      if (href) valid.set(label, { href, title: citation.title.trim().slice(0, 200) });
    }
    return valid;
  }, [citations]);
  const labels = useMemo(() => new Set(safeCitations.keys()), [safeCitations]);
  const context = useMemo(() => ({ citations: safeCitations, headingLevel }), [safeCitations, headingLevel]);
  const open = useMemo(() => endsInOpenFence(deferred), [deferred]);
  // Inside an open fence everything to the end is code already; remend would append closers (e.g. `**` for an
  // earlier unclosed bold) into that code, so it only runs on text that ends outside a fence.
  const source = useMemo(() => (open ? deferred : remend(deferred, { linkMode: "text-only" })), [deferred, open]);
  return (
    <Context value={context}>
      <div dir="auto" className="bidi-isolate flex flex-col gap-3 text-base text-ink wrap-anywhere" data-rich-text>
        <Markdown skipHtml allowedElements={ALLOWED} unwrapDisallowed components={COMPONENTS}
          remarkPlugins={[remarkGfm, [remarkCitations, { labels }]]}
          rehypePlugins={[[rehypeSanitize, SCHEMA], [rehypeOpenFence, { open }]]}
          urlTransform={(url) => safeHref(url)}>
          {source}
        </Markdown>
      </div>
    </Context>
  );
}
