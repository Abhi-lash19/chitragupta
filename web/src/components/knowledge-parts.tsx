"use client";
// Small pieces the knowledge graph views share (D-78): relation and progress wording, the owner's progress mark and
// an exact saved quote. A quote is always the source's own text, shown apart from anything generated.
import { useId, type ReactNode } from "react";
import type { ConceptProgress, EdgeRelation, Relation } from "@/lib/api/types";

/** A relationship as shown on a connection (the owner's correction or Prism's type). */
export const RELATION_TEXT: Record<Relation | EdgeRelation, string> = {
  builds_on: "builds on", alternative_to: "alternative to", contradicts: "contradicts", same_idea: "same idea", uses: "uses",
  unrelated: "not meaningfully related", related: "related",
};

/** Types an owner can correct a connection to; "related" is the plain "connected, no specific relation" choice. */
export const CORRECTABLE: EdgeRelation[] = ["builds_on", "alternative_to", "contradicts", "same_idea", "uses", "related"];

export const PROGRESS_TEXT: Record<ConceptProgress, string> = { learning: "Learning", known: "Known", not_interested: "Not interested" };
const PROGRESS_OPTIONS: [string, string][] = [["", "Not marked"], ["learning", "Learning"], ["known", "Known"], ["not_interested", "Not interested"]];

/** `builds_on (owner)` → `linked: builds on (you)`; anything unexpected is shown as sent, never dropped. */
export function viaText(via: string): string {
  const match = /^([a-z_]+) \((owner|model|graph)\)$/.exec(via.trim());
  if (!match) return `linked: ${via}`;
  const relation = Object.hasOwn(RELATION_TEXT, match[1]!) ? RELATION_TEXT[match[1] as Relation] : match[1]!.replaceAll("_", " ");
  const who = { owner: "you", model: "model judgement", graph: "shared concepts" }[match[2] as "owner" | "model" | "graph"];
  return `linked: ${relation} (${who})`;
}

/** The owner's explicit mark for a concept. Nothing else sets it: reading or asking never implies progress. */
export function ProgressSelect({ label, value, busy, onChange }: {
  label: string; value: ConceptProgress | null; busy?: boolean; onChange: (next: ConceptProgress | null) => void;
}) {
  const id = useId();
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="text-sm font-medium text-ink-2">Your mark</label>
      <select id={id} aria-label={`Your mark for ${label}`} value={value ?? ""} aria-busy={busy || undefined}
        onChange={(event) => { if (!busy) onChange((event.target.value || null) as ConceptProgress | null); }}
        className="min-h-11 rounded-md border border-control bg-surface px-3 pr-8 text-base text-ink">
        {PROGRESS_OPTIONS.map(([option, text]) => <option key={option} value={option}>{text}</option>)}
      </select>
    </div>
  );
}

/** Exact text from a saved source, visibly separate from generated text. */
export function Quote({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <figure className="flex flex-col gap-1 border-l-2 border-accent pl-3">
      {label ? <figcaption className="text-sm text-ink-3">{label}</figcaption> : null}
      <blockquote dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">{children}</blockquote>
    </figure>
  );
}
