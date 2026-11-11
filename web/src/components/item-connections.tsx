"use client";
// Connections (S5, D-78): other saved items close in meaning (local vectors), sharing concepts (knowledge graph), or
// sharing a topic or author. Reading the list is free and says "similar in meaning", never a relationship. Typing
// them (one Prism request) and explaining one (one short Sarvam call) are owner actions that cost a little; their
// labels and text are model judgements and are marked outdated when either item changes. The owner can confirm,
// reject (never shown again; undoable right away) or correct a connection's relation; the shown relation then says
// it was set by the owner. Shared concepts show the exact text in both items. Loaded lazily by item pages.
import Link from "next/link";
import { useId, useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Connections, EdgeRelation, FeedbackAction, ItemConnection } from "@/lib/api/types";
import { itemHref, itemTitle } from "@/lib/items";
import { PairExplain } from "./explanations";
import { CORRECTABLE, Quote, RELATION_TEXT } from "./knowledge-parts";
import { Badge, Button, Card, Coin, SectionTitle, Skeleton } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const REASON_TEXT: Record<string, string> = { meaning: "similar in meaning", concepts: "shared concepts", shared_topic: "shared topic", same_author: "same author" };
const percent = (value: number) => `${Math.round(value * 100)}%`;

function reasons(c: ItemConnection): string {
  return c.reasons.map((r) => Object.hasOwn(REASON_TEXT, r) ? REASON_TEXT[r]! : r.replaceAll("_", " ")).join(" · ");
}

function relationBadge(c: ItemConnection): string | null {
  if (c.relation) {
    const who = c.relation_origin === "owner" ? "set by you" : `model judgement${c.confidence !== null ? ` · ${percent(c.confidence)}` : ""}`;
    return `${RELATION_TEXT[c.relation] ?? c.relation} · ${who}`;
  }
  return null;
}

export default function ItemConnections({ itemId }: { itemId: string }) {
  const api = useApi();
  const [resource, reload] = useResource<Connections>((c) => c.getItemConnections(itemId), [itemId]);
  const [fresh, setFresh] = useState<Connections | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [rejected, setRejected] = useState<{ id: string; title: string } | null>(null);
  const data = fresh ?? (resource.status === "ready" ? resource.data : null);

  async function act(key: string, call: () => Promise<Connections>, done: string) {
    if (!api || busy) return;
    setBusy(key);
    setMessage(null);
    try {
      setFresh(await call());
      setMessage({ tone: "ok", text: done });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was changed."));
    } finally {
      setBusy(null);
    }
  }

  /** Records the owner's feedback on this pair, then rereads the list (the server recomputes both items). */
  function feedback(c: { id: string; title: string }, action: FeedbackAction, done: string, relation?: EdgeRelation) {
    void act(`${c.id}:${action ?? "clear"}`, async () => {
      await api!.setGraphFeedback({ target: "edge", a_id: itemId, b_id: c.id, action, ...(relation ? { relation } : {}) });
      setRejected(action === "rejected" ? c : null);
      return api!.getItemConnections(itemId);
    }, done);
  }

  const list = data?.connections ?? [];
  return (
    <Card aria-labelledby="connections-heading" className="flex flex-col gap-4" data-testid="item-connections">
      <div className="flex flex-col gap-1">
        <SectionTitle id="connections-heading">Connections</SectionTitle>
        <p className="text-sm text-ink-3">Other saved items close in meaning, sharing concepts, or sharing a topic or author. Reading this list is free and sends nothing.</p>
      </div>
      {!data ? (resource.status === "error" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Connections could not be loaded.</p>
          <Button onClick={reload}>Try again</Button>
        </div>
      ) : <Skeleton className="h-24" />) : (
        <>
          {!data.embeddings_ready ? <p className="text-sm text-ink-2">Similarity in meaning needs the local model, which is not set up: only shared concepts, topics and authors are shown.</p> : null}
          {list.length ? (
            <ul className="flex flex-col gap-3" aria-label="Connected items">
              {list.map((c) => (
                <ConnectionRow key={c.item.id} here={itemId} c={c} busy={busy}
                  onExplain={() => void act(c.item.id, () => api!.explainConnection(itemId, c.item.id), "Explanation added. It is generated text, not a source claim.")}
                  onFeedback={(action, done, relation) => feedback({ id: c.item.id, title: itemTitle(c.item) }, action, done, relation)} />
              ))}
            </ul>
          ) : <p className="text-base text-ink-2">No connections yet. Items appear here when they are close in meaning or share concepts, a topic or an author.</p>}
          {list.length ? (
            <div className="flex flex-col gap-1">
              <Button className="self-start" busy={busy === "classify"}
                onClick={() => void act("classify", () => api!.classifyConnections(itemId), "Connections typed. The labels are model judgements.")}>
                Type these connections
              </Button>
              <p className="text-sm text-ink-3">
                Typing sends these items&apos; excerpts to Sarvam&apos;s Prism model in one request (a small charge, about ₹0.01, on the shared allowance).
                Explain makes one short Sarvam call. Labels and explanations are model judgements; a relation you set replaces them.
              </p>
            </div>
          ) : null}
        </>
      )}
      <Status message={message}>
        {rejected ? (
          <Button variant="ghost" busy={busy === `${rejected.id}:clear`} aria-label={`Undo rejecting ${rejected.title}`}
            onClick={() => feedback(rejected, null, "Your rejection was undone.")}>Undo</Button>
        ) : null}
      </Status>
    </Card>
  );
}

function ConnectionRow({ here, c, busy, onExplain, onFeedback }: {
  here: string; c: ItemConnection; busy: string | null; onExplain: () => void;
  onFeedback: (action: FeedbackAction, done: string, relation?: EdgeRelation) => void;
}) {
  const [correcting, setCorrecting] = useState(false);
  const [deeper, setDeeper] = useState(false);
  const [relation, setRelation] = useState<EdgeRelation | "">("");
  const selectId = useId();
  const title = itemTitle(c.item);
  const badge = relationBadge(c);
  const id = c.item.id;
  return (
    <li className="flex flex-col gap-2 rounded-md border border-line bg-surface p-3" data-relation={c.relation ?? "none"} data-origin={c.relation_origin ?? "none"}
      data-feedback={c.feedback ?? "none"}>
      <Link href={itemHref(c.item)} prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere">
        {title}
      </Link>
      <p className="text-sm text-ink-3" data-testid="connection-reasons">
        {reasons(c)}{c.similarity !== null && c.reasons.includes("meaning") ? ` (${percent(c.similarity)})` : ""}
      </p>
      {badge || c.outdated || c.uncertain || c.feedback || c.feedback_outdated ? (
        <p className="flex flex-wrap items-center gap-2">
          {badge ? <Badge tone={c.relation === "contradicts" ? "warn" : "accent"}>{badge}</Badge> : null}
          {c.uncertain ? <Badge tone="warn">Uncertain</Badge> : null}
          {c.feedback === "confirmed" ? <Badge tone="success">Confirmed by you</Badge> : null}
          {c.feedback === "corrected" ? <Badge tone="success">Corrected by you</Badge> : null}
          {c.feedback_outdated ? <Badge tone="warn">Your feedback was given on an older version</Badge> : null}
          {c.outdated && c.relation_origin !== "owner" ? <Badge tone="warn">Outdated: an item changed since</Badge> : null}
        </p>
      ) : null}
      {c.shared_concepts.length ? (
        <details className="text-base" data-testid="shared-concepts">
          <summary className="w-fit cursor-pointer py-3 text-sm font-medium text-ink-2">
            {c.shared_concepts.length === 1 ? "1 shared concept" : `${c.shared_concepts.length} shared concepts`}: {c.shared_concepts.map((s) => s.label).join(", ")}
          </summary>
          <ul className="flex flex-col gap-3">
            {c.shared_concepts.map((s) => (
              <li key={s.concept_id} className="flex flex-col gap-2">
                <p className="text-base font-medium text-ink">{s.label}</p>
                {s.quote_here ? <Quote label="In this item">{s.quote_here}</Quote> : null}
                {s.quote_there ? <Quote label={`In ${title}`}>{s.quote_there}</Quote> : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {c.explanation ? (
        <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere" data-testid="connection-explanation">
          <span className="font-medium text-ink">Sarvam (generated):</span> {c.explanation}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2" role="group" aria-label={`Your feedback on the connection to ${title}`}>
        <Button busy={busy === `${id}:confirmed`} aria-pressed={c.feedback === "confirmed"} aria-label={`Confirm the connection to ${title}`}
          onClick={() => onFeedback("confirmed", "Confirmed. This connection is kept and used.")}>Confirm</Button>
        <Button busy={busy === `${id}:rejected`} aria-label={`Reject the connection to ${title}`}
          onClick={() => onFeedback("rejected", `Rejected: “${title}” is no longer shown as connected.`)}>Reject</Button>
        <Button aria-expanded={correcting} aria-label={`Correct the relation to ${title}`} onClick={() => setCorrecting(!correcting)}>Correct relation…</Button>
        {c.feedback ? (
          <Button variant="ghost" busy={busy === `${id}:clear`} aria-label={`Clear your feedback on ${title}`}
            onClick={() => onFeedback(null, "Your feedback was cleared.")}>Clear feedback</Button>
        ) : null}
        <Button variant="paid" busy={busy === id} aria-label={`Explain how this relates to ${title}`} onClick={onExplain}><Coin />Explain</Button>
      </div>
      <details className="rounded-md border border-dashed border-warn p-3" onToggle={(e) => setDeeper((e.currentTarget as HTMLDetailsElement).open)}>
        <summary className="flex min-h-11 cursor-pointer items-center font-medium text-ink">How these two items relate, in depth</summary>
        {deeper ? <div className="mt-2"><PairExplain aId={here} bId={id} /></div> : null}
      </details>
      {correcting ? (
        <form className="flex flex-wrap items-end gap-2" aria-label={`Correct the relation to ${title}`} onSubmit={(event) => {
          event.preventDefault();
          if (!relation) return;
          onFeedback("corrected", `Relation set to “${RELATION_TEXT[relation]}”. It is shown as set by you.`, relation);
          setCorrecting(false);
        }}>
          <div className="flex flex-col gap-1.5">
            <label htmlFor={selectId} className="text-sm font-medium text-ink-2">Relation</label>
            <select id={selectId} value={relation} onChange={(e) => setRelation(e.target.value as EdgeRelation | "")}
              className="min-h-11 rounded-md border border-control bg-surface px-3 pr-8 text-base text-ink">
              <option value="">Choose a relation</option>
              {CORRECTABLE.map((r) => <option key={r} value={r}>{RELATION_TEXT[r]}</option>)}
            </select>
          </div>
          <Button type="submit" variant="primary" disabled={!relation} busy={busy === `${id}:corrected`}>Save relation</Button>
          <Button onClick={() => setCorrecting(false)}>Cancel</Button>
        </form>
      ) : null}
    </li>
  );
}
