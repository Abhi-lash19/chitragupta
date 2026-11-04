// Minimal, safe rendering of model answers and research reports: paragraphs, headings, lists, block quotes,
// dividers, code, tables as text, **bold** and `code`. React elements only (never innerHTML), so model output can
// never inject markup, links or scripts. URLs stay plain text.
import { Fragment, type ReactNode } from "react";

const INLINE = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g;
const BULLET = /^\s*[-*•]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;
const HEADING = /^\s*#{1,6}\s+/;
const QUOTE = /^\s*>\s?/;
const RULE = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const HEADING_CLASS = ["font-serif text-lg font-semibold text-ink", "text-base font-semibold text-ink", "text-base font-medium text-ink-2"];

function Heading({ depth, base, children }: { depth: number; base: number; children: ReactNode }) {
  // `# `/`## ` are the text's top level; the first level renders one below the surrounding section heading.
  const level = Math.min(6, base + Math.max(0, depth - 2));
  const Tag = `h${level}` as "h3";
  return <Tag className={`${HEADING_CLASS[Math.min(2, Math.max(0, depth - 2))]} pt-1`}>{children}</Tag>;
}

function inline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    const token = match[0];
    const at = match.index ?? 0;
    if (at > last) parts.push(text.slice(last, at));
    parts.push(token.startsWith("**")
      ? <strong key={at} className="font-semibold text-ink">{token.slice(2, -2)}</strong>
      : <code key={at} className="rounded bg-subtle px-1 font-mono">{token.slice(1, -1)}</code>);
    last = at + token.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

/** `headingLevel` is the HTML level used for the text's top-level (`#`/`##`) headings (default h3). */
export function MarkdownText({ text, headingLevel = 3 }: { text: string; headingLevel?: number }) {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  const take = (test: (line: string) => boolean) => {
    const taken: string[] = [];
    while (i < lines.length && test(lines[i]!)) taken.push(lines[i++]!);
    return taken;
  };
  while (i < lines.length) {
    const line = lines[i]!;
    const key = blocks.length;
    if (!line.trim()) { i++; continue; }
    if (line.trim().startsWith("```")) {
      i++;
      const code = take((l) => !l.trim().startsWith("```"));
      i++;
      blocks.push(<pre key={key} className="overflow-x-auto rounded-md bg-subtle p-3 font-mono text-sm whitespace-pre">{code.join("\n")}</pre>);
    } else if (line.trim().startsWith("|")) {
      const rows = take((l) => l.trim().startsWith("|"));
      blocks.push(<pre key={key} className="overflow-x-auto rounded-md bg-subtle p-3 font-mono text-sm whitespace-pre">{rows.join("\n")}</pre>);
    } else if (HEADING.test(line)) {
      i++;
      const depth = Math.max(2, line.trim().match(/^#+/)![0].length);
      blocks.push(<Heading key={key} depth={depth} base={headingLevel}>{inline(line.replace(HEADING, ""))}</Heading>);
    } else if (RULE.test(line)) {
      i++;
      blocks.push(<hr key={key} className="border-line" />);
    } else if (QUOTE.test(line)) {
      const quoted = take((l) => QUOTE.test(l)).map((l) => l.replace(QUOTE, ""));
      blocks.push(<blockquote key={key} className="flex flex-col gap-1 border-l-4 border-accent-soft pl-3 font-serif text-ink-2">
        {quoted.filter((l) => l.trim()).map((l, n) => <p key={n}>{inline(l)}</p>)}
      </blockquote>);
    } else if (BULLET.test(line) || NUMBERED.test(line)) {
      const numbered = NUMBERED.test(line);
      const pattern = numbered ? NUMBERED : BULLET;
      const items = take((l) => pattern.test(l) || (/^\s{2,}\S/.test(l) && !BULLET.test(l) && !NUMBERED.test(l)));
      const merged = items.reduce<string[]>((all, l) => (pattern.test(l) ? [...all, l.replace(pattern, "")] : [...all.slice(0, -1), `${all.at(-1) ?? ""} ${l.trim()}`]), []);
      const List = numbered ? "ol" : "ul";
      blocks.push(<List key={key} className={`flex flex-col gap-1 pl-6 ${numbered ? "list-decimal" : "list-disc"}`}>
        {merged.map((item, n) => <li key={n}>{inline(item)}</li>)}
      </List>);
    } else {
      const paragraph = take((l) => !!l.trim() && !HEADING.test(l) && !BULLET.test(l) && !NUMBERED.test(l)
        && !QUOTE.test(l) && !RULE.test(l) && !l.trim().startsWith("```") && !l.trim().startsWith("|"));
      blocks.push(<p key={key}>{paragraph.map((l, n) => <Fragment key={n}>{n ? <br /> : null}{inline(l)}</Fragment>)}</p>);
    }
  }
  return <div dir="auto" className="bidi-isolate flex flex-col gap-3 text-base text-ink wrap-anywhere">{blocks}</div>;
}
