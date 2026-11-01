// Minimal, safe rendering of model answers: paragraphs, headings, lists, code, tables as text, **bold** and
// `code`. React elements only (never innerHTML), so model output can never inject markup, links or scripts.
import { Fragment, type ReactNode } from "react";

const INLINE = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g;
const BULLET = /^\s*[-*•]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;
const HEADING = /^\s*#{1,6}\s+/;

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

export function MarkdownText({ text }: { text: string }) {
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
      blocks.push(<p key={key} className="font-semibold text-ink">{inline(line.replace(HEADING, ""))}</p>);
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
        && !l.trim().startsWith("```") && !l.trim().startsWith("|"));
      blocks.push(<p key={key}>{paragraph.map((l, n) => <Fragment key={n}>{n ? <br /> : null}{inline(l)}</Fragment>)}</p>);
    }
  }
  return <div dir="auto" className="bidi-isolate flex flex-col gap-3 text-base text-ink wrap-anywhere">{blocks}</div>;
}
