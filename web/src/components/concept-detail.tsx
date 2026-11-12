"use client";
// One concept (D-78): where each saved source mentions it (exact quotes, linked), the owner's feedback (confirm,
// reject, rename), the owner's progress mark, related concepts, and generated experiments and applications. Only
// "Suggest experiments and applications" calls a provider (one Sarvam request); its output is labelled generated.
import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Concept, ConceptMention, ConceptProgress, ConceptSuggestion, FeedbackAction, SuggestionList } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { itemHref, itemTitle } from "@/lib/items";
import { ConceptExplain } from "./explanations";
import { ProgressMarks, ProgressSelect, Quote } from "./knowledge-parts";
import { Badge, Button, Skeleton, Tabs, TextField, tabPanelProps } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const FEEDBACK_TEXT: Record<NonNullable<FeedbackAction>, string> = { confirmed: "Confirmed by you", rejected: "Rejected by you", corrected: "Renamed by you" };
const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere";

function mentionHref(m: ConceptMention): string | null {
  if (m.item) return itemHref(m.item);
  return m.session_id ? `/research/${m.session_id}` : null;
}

/** `section` shows one part (the graph inspector's tabs); "all" shows every part (the Concepts list). */
export type ConceptSection = "all" | "mentions" | "linked" | "explain" | "manage";
type InspectorSection = Exclude<ConceptSection, "all">;
const SECTIONS: { key: InspectorSection; label: string }[] = [
  { key: "mentions", label: "Mentions" }, { key: "linked", label: "Linked" }, { key: "explain", label: "Explain" }, { key: "manage", label: "Manage" },
];

/**
 * The graph inspector's layout (prototype): a fixed head with the name, counts, the owner's mark and the controls the
 * page supplies (`chrome`), then underline tabs and the chosen section in a scrolling body.
 */
export type InspectorFrame = { chrome: ReactNode; onSection: (section: InspectorSection) => void; links?: number };

export function ConceptDetail({ conceptId, onChanged, onSelect, onSelectPair, section = "all", inspector }: {
  conceptId: string; onChanged?: () => void; onSelect?: (id: string) => void; onSelectPair?: (a: string, b: string) => void; section?: ConceptSection;
  inspector?: InspectorFrame;
}) {
  const show = (part: ConceptSection) => section === "all" || section === part;
  const api = useApi();
  const [resource, reload] = useResource<Concept>((c) => c.getConcept(conceptId), [conceptId]);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  // After an owner change the concept is reread in place (no loading flash, focus stays on the control used).
  const [fresh, setFresh] = useState<Concept | null>(null);

  async function act(key: string, call: () => Promise<unknown>, done: string, what = "Nothing was changed."): Promise<boolean> {
    if (!api || busy) return false;
    setBusy(key);
    setMessage(null);
    try {
      await call();
    } catch (problem) {
      setMessage(failure(asApiError(problem), what));
      setBusy(null);
      return false;
    }
    setMessage({ tone: "ok", text: done });
    onChanged?.();
    try {
      setFresh(await api.getConcept(conceptId));
    } catch {
      reload();
    }
    setBusy(null);
    return true;
  }

  const concept = fresh?.id === conceptId ? fresh : resource.status === "ready" ? resource.data : null;
  if (!concept && resource.status !== "error") {
    return inspector ? <div className="flex flex-col gap-3 p-4">{inspector.chrome}<Skeleton className="h-40" /></div> : <Skeleton className="h-40" />;
  }
  if (!concept && resource.status === "error") {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-base text-danger">This concept could not be loaded. ({resource.error.code})</p>
        <Button onClick={reload}>Try again</Button>
      </div>
    );
  }
  if (!concept) return null;
  const feedback = (action: FeedbackAction, label?: string) => api!.setGraphFeedback({ target: "concept", a_id: concept.id, b_id: "", action,
    ...(label ? { label } : {}) });

  function rename(event: FormEvent) {
    event.preventDefault();
    const label = (renaming ?? "").trim();
    if (!label || label.length > 80) {
      setMessage({ tone: "error", text: "Use a name of 1 to 80 characters." });
      return;
    }
    void act("rename", () => feedback("corrected", label), `Renamed to “${label}”.`).then((saved) => { if (saved) setRenaming(null); });
  }

  const markChange = (status: ConceptProgress | null) => void act("progress", () => api!.setConceptProgress(concept.id, status),
    status ? "Your mark is saved." : "Your mark was cleared.", "Your mark was not saved.");
  const badges = (
    <>
      {concept.feedback ? <Badge tone={concept.feedback === "rejected" ? "warn" : "success"}>{FEEDBACK_TEXT[concept.feedback]}</Badge> : null}
      {!concept.active ? <Badge tone="warn">Not in the graph: too rare, too common or rejected</Badge> : null}
    </>
  );
  const body = (
    <>
      {show("manage") ? <>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label={`Your feedback on ${concept.label}`}>
        <Button busy={busy === "confirmed"} aria-pressed={concept.feedback === "confirmed"} aria-label={`Confirm concept ${concept.label}`}
          onClick={() => void act("confirmed", () => feedback("confirmed"), "Confirmed. It stays in your graph.")}>Confirm</Button>
        <Button busy={busy === "rejected"} aria-pressed={concept.feedback === "rejected"} aria-label={`Reject concept ${concept.label}`}
          onClick={() => void act("rejected", () => feedback("rejected"), "Rejected. It is left out of your graph and connections.")}>Reject</Button>
        <Button aria-expanded={renaming !== null} aria-label={`Rename concept ${concept.label}`}
          onClick={() => setRenaming(renaming === null ? concept.label : null)}>Rename…</Button>
        {concept.feedback ? (
          <Button variant="ghost" busy={busy === "clear"} onClick={() => void act("clear", () => feedback(null), "Your feedback was removed.")}>Undo feedback</Button>
        ) : null}
      </div>
      {renaming !== null ? (
        <form onSubmit={rename} className="flex flex-col gap-2" aria-label={`Rename ${concept.label}`}>
          <TextField label="New name" value={renaming} maxLength={80} onChange={(e) => setRenaming(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" busy={busy === "rename"}>Save name</Button>
            <Button onClick={() => setRenaming(null)}>Cancel</Button>
          </div>
        </form>
      ) : null}
      {inspector ? null : <ProgressSelect label={concept.label} value={concept.progress} busy={busy === "progress"} onChange={markChange} />}
      {inspector ? null : <Status message={message} />}
      </> : null}
      {show("mentions") ? <div className="flex flex-col gap-2">
        <h4 className="text-base font-semibold text-ink">Where your saved sources mention it</h4>
        {concept.mentions.length ? (
          <ul className="flex flex-col gap-3" aria-label={`Mentions of ${concept.label}`}>
            {concept.mentions.map((m, n) => {
              const href = mentionHref(m);
              const name = m.item ? itemTitle(m.item) : m.kind === "evidence" ? "Research evidence" : "Saved source";
              return (
                <li key={n} className="flex flex-col gap-1 rounded-md bg-canvas p-3">
                  {href ? <Link href={href} prefetch={false} className={LINK}>{name}</Link> : <p className="text-base font-medium text-ink">{name}</p>}
                  <Quote label="Exact text">{m.quote}</Quote>
                </li>
              );
            })}
          </ul>
        ) : <p className="text-base text-ink-2">No saved source mentions it any more.</p>}
      </div> : null}
      {show("linked") && section === "linked" && !concept.related.length ? <p className="text-base text-ink-2">No other concept is mentioned together with it often enough to link.</p> : null}
      {show("linked") && concept.related.length && onSelect ? (
        <div className="flex flex-col gap-2">
          <h4 className="text-base font-semibold text-ink">Often mentioned with</h4>
          <ul className="flex flex-wrap gap-2" aria-label={`Concepts often mentioned with ${concept.label}`}>
            {concept.related.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-1 rounded-md border border-line pl-1">
                <Button variant="ghost" onClick={() => onSelect(r.id)}>{r.label} · {r.shared_sources}</Button>
                {onSelectPair ? <Button variant="ghost" aria-label={`Sources shared by ${concept.label} and ${r.label}`} onClick={() => onSelectPair(concept.id, r.id)}>Shared sources</Button> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {show("explain") ? (
        <div className="flex flex-col gap-2">
          <h4 className="text-base font-semibold text-ink">Explain it</h4>
          <ConceptExplain conceptId={concept.id} />
        </div>
      ) : null}
      {show("explain") ? <Suggestions concept={concept} /> : null}
    </>
  );
  const sources = concept.sources === 1 ? "1 saved source" : `${concept.sources} saved sources`;
  if (inspector) {
    const linked = inspector.links ?? concept.related.length;
    const tab = section === "all" ? "mentions" : section;
    return (
      <div className="flex min-h-0 flex-1 flex-col" data-testid="concept-detail" data-concept-id={concept.id}>
        <div data-kn-head="" className="flex flex-col gap-2.5 border-b border-line px-4 pb-2.5 pt-3.5">
          <div className="flex items-start gap-2">
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <h3 className="font-serif text-2xl font-semibold text-ink wrap-anywhere">{concept.label}</h3>
              <p className="text-sm text-ink-3">{sources}, {linked === 1 ? "1 linked concept" : `${linked} linked concepts`}</p>
            </div>
            {inspector.chrome}
          </div>
          {concept.feedback || !concept.active ? <p className="flex flex-wrap gap-2">{badges}</p> : null}
          <ProgressMarks label={concept.label} value={concept.progress} busy={busy === "progress"} onChange={markChange} />
          <Status message={message} />
        </div>
        <div className="kn-body flex flex-col gap-3.5 px-4 pb-5">
          <Tabs variant="underline" label="Concept details" idPrefix="concept" value={tab} onChange={inspector.onSection} items={SECTIONS}
            className="-mx-4 px-3" />
          <div {...tabPanelProps("concept", tab)} className="flex flex-col gap-4 outline-none">{body}</div>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4" data-testid="concept-detail" data-concept-id={concept.id}>
      <div className="flex flex-col gap-1">
        <h3 className="font-serif text-lg font-semibold text-ink wrap-anywhere">{concept.label}</h3>
        <p className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
          <span>{sources} mention it</span>
          {badges}
        </p>
      </div>
      {body}
    </div>
  );
}

/** Stored and newly generated experiments and applications. Generating is one explicit, charged Sarvam call. */
function Suggestions({ concept }: { concept: Concept }) {
  const api = useApi();
  const [resource, reload] = useResource<SuggestionList>((c) => c.listSuggestions(concept.id), [concept.id]);
  const [added, setAdded] = useState<ConceptSuggestion[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const stored = resource.status === "ready" ? resource.data.suggestions : [];
  const shown = [...added, ...stored.filter((s) => !added.some((a) => a.id === s.id))];

  async function generate() {
    if (!api || busy) return;
    setBusy(true);
    setMessage({ tone: "ok", text: "Asking Sarvam…" });
    try {
      const fresh = await api.generateSuggestions(concept.id);
      setAdded((current) => [fresh, ...current]);
      setMessage({ tone: "ok", text: "Suggestions added. They are generated text, not saved content." });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was generated."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2" data-testid="concept-suggestions">
      <h4 className="text-base font-semibold text-ink">Experiments and applications</h4>
      <p className="text-sm text-ink-3">
        Makes one Sarvam call, charged to the shared allowance (Learn). Excerpts your saved sources have about this concept are sent; what comes back is generated text.
      </p>
      <Button className="self-start" busy={busy} onClick={() => void generate()} aria-label={`Suggest experiments and applications for ${concept.label}`}>
        Suggest experiments and applications
      </Button>
      <Status message={message} />
      {resource.status === "error" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Earlier suggestions could not be loaded.</p>
          <Button onClick={reload}>Try again</Button>
        </div>
      ) : null}
      {shown.length ? (
        <ul className="flex flex-col gap-3" aria-label={`Suggestions for ${concept.label}`}>
          {shown.map((s) => <SuggestionView key={s.id} suggestion={s} concept={concept} />)}
        </ul>
      ) : null}
    </div>
  );
}

function SuggestionView({ suggestion: s, concept }: { suggestion: ConceptSuggestion; concept: Concept }) {
  const quoteFor = (itemId: string | null) => (itemId ? concept.mentions.find((m) => m.item?.id === itemId)?.quote ?? null : null);
  const basedOn = (labels: string[]) => (labels.length ? <p className="text-sm text-ink-3">Based on {labels.join(", ")}</p> : null);
  return (
    <li className="flex flex-col gap-3 rounded-md border border-line p-3" data-generated="true">
      <p className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
        <Badge tone="accent">Generated by {s.model}</Badge>
        {s.created_at ? <span>{formatDateTime(s.created_at)}</span> : null}
      </p>
      {s.experiments.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-base font-medium text-ink">Experiments to try</p>
          {s.experiments.map((e, n) => (
            <div key={n} className="flex flex-col gap-1">
              <p dir="auto" className="bidi-isolate text-base font-medium text-ink wrap-anywhere">{e.title}</p>
              <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{e.why}</p>
              {e.steps.length ? <ol className="flex list-decimal flex-col gap-1 pl-6 text-base text-ink-2">{e.steps.map((step, k) => <li key={k} className="wrap-anywhere">{step}</li>)}</ol> : null}
              {basedOn(e.sources)}
            </div>
          ))}
        </div>
      ) : null}
      {s.applications.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-base font-medium text-ink">Ways to apply it</p>
          {s.applications.map((a, n) => (
            <div key={n} className="flex flex-col gap-1">
              <p dir="auto" className="bidi-isolate text-base font-medium text-ink wrap-anywhere">{a.title}</p>
              <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{a.description}</p>
              {basedOn(a.sources)}
            </div>
          ))}
        </div>
      ) : null}
      {s.sources.length ? (
        <div className="flex flex-col gap-2 rounded-md bg-canvas p-3">
          <p className="text-sm font-medium text-ink-2">Saved sources it was given</p>
          <ul className="flex flex-col gap-2">
            {s.sources.map((source) => {
              const href = source.item_id ? (source.kind === "readme" ? `/github/${source.item_id}` : `/items/${source.item_id}`)
                : source.session_id ? `/research/${source.session_id}` : null;
              const quote = quoteFor(source.item_id);
              const name = `${source.label}: ${source.title ?? "Saved source"}`;
              return (
                <li key={source.label} className="flex flex-col gap-1">
                  {href ? <Link href={href} prefetch={false} className={LINK}>{name}</Link> : <p className="text-base text-ink">{name}</p>}
                  {quote ? <Quote label={`Where ${source.label} mentions ${concept.label}`}>{quote}</Quote> : null}
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </li>
  );
}
