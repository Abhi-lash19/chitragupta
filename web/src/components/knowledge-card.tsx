"use client";
// Evidence-aware knowledge card (plan M1 card contract, M2 "UI"; invariants I3, I5, I10). Claim labels say
// what kind of statement each claim is and are never shown as checked facts. Citation spans are re-checked
// against the exact cited revision before they are highlighted. Loaded lazily by the item page.
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { ApiError } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { CardClaim, CardList, CitationSpan, ItemDetail, KnowledgeCard, Learning, RevisionDetail } from "@/lib/api/types";
import { newOperationId, quoteDigest, spanText, splitAtSpan } from "@/lib/citations";
import { CLAIM_HINTS, CLAIM_LABELS, LIMITATION_LABELS, formatDateTime, labelFor } from "@/lib/format";
import { Dialog } from "./dialog";
import { Badge, Button, Card, SectionTitle, Skeleton, type Tone } from "./ui";

const CLAIM_TONES: Record<string, Tone> = { source_report: "accent", inference: "neutral", recommendation: "success", unknown: "warn" };

/** What the item's learning state means for the person, stated without implying success. */
function stateText(learning: Learning, hasCard: boolean): string | null {
  const reason = learning.reason;
  switch (learning.state) {
    case "not_enabled": return reason === "policy_inactive"
      ? "Learning is paused because the learning policy is not active. Nothing is sent for this item."
      : "Learning is not enabled. Nothing has been sent or generated for this item.";
    case "none": return "No card yet. This item has no work scheduled.";
    case "queued": return hasCard ? "A new card is queued. The current card stays until a new one is made successfully."
      : "Queued. Cards are made only while the learning worker is running.";
    case "active": return "A card is being generated now.";
    case "retry": return "Waiting to retry after an attempt that was not sent.";
    case "paused": return reason === "batch_paused" ? "Paused with its batch." : reason === "budget_exhausted" ? "Paused: a spending cap was reached."
      : "Paused until an active learning policy allows it.";
    case "uncertain": return "The last attempt's outcome is unknown. It is not retried automatically and nothing new is shown until it is resolved.";
    case "failed": return hasCard ? "The latest attempt failed. The card below is the last one that succeeded." : "Generation failed. No card was saved.";
    case "cancelled": return "Cancelled before a card was made.";
    case "superseded": return "Earlier work for this item was replaced by newer work.";
    default: return null;
  }
}

type Check = "checking" | "match" | "mismatch" | "unchecked" | "invalid";

function EvidenceDrawer({ itemId, claim, citation, onClose }: { itemId: string; claim: CardClaim | null; citation: CitationSpan | null; onClose: () => void }) {
  const [revision] = useResource<RevisionDetail>(citation ? (c) => c.getRevision(itemId, citation.revision_id) : null, [itemId, citation?.revision_id]);
  const [check, setCheck] = useState<{ key: string; value: Check } | null>(null);
  const mark = useRef<HTMLElement>(null);
  const text = revision.status === "ready" ? revision.data.text : null;
  const key = citation && text !== null ? `${citation.revision_id}:${citation.start}:${citation.end}:${citation.quote_digest}` : "";

  useEffect(() => {
    if (!citation || text === null) return;
    let live = true;
    const quote = spanText(text, citation.start, citation.end);
    const verify = quote === null ? Promise.resolve<Check>("invalid")
      : quoteDigest(quote).then((digest) => (digest === null ? "unchecked" : digest === citation.quote_digest ? "match" : "mismatch"));
    void verify.then((value) => { if (live) setCheck({ key, value }); });
    return () => { live = false; };
  }, [citation, text, key]);

  const status: Check = check?.key === key ? check.value : "checking";
  useEffect(() => {
    if (status === "match" || status === "unchecked") mark.current?.scrollIntoView({ block: "center" });
  }, [status]);

  const parts = citation && text !== null && (status === "match" || status === "unchecked") ? splitAtSpan(text, citation.start, citation.end) : null;
  return (
    <Dialog open={citation !== null} onClose={onClose} title="Evidence" variant="sheet"
      description={claim ? `${labelFor(CLAIM_LABELS, claim.label)} · the cited passage from the saved source` : undefined}>
      <div className="flex flex-col gap-4">
        {claim ? <p dir="auto" className="bidi-isolate rounded-md bg-canvas p-3 text-base text-ink wrap-anywhere">{claim.text}</p> : null}
        <div role="status" aria-live="polite">
          {revision.status === "error" ? <p className="text-base text-danger">The cited revision could not be loaded.</p>
            : status === "checking" ? <p className="text-base text-ink-2">Checking the cited passage…</p>
            : status === "match" ? <p className="text-base text-ink-2">The highlighted passage matches the text this citation was saved from.</p>
            : status === "unchecked" ? <p className="text-base text-warn">This browser cannot re-check the passage; it is highlighted as stored.</p>
            : <p className="text-base text-danger">This citation does not match the saved source text, so no passage is highlighted.</p>}
        </div>
        {revision.status === "loading" && citation ? <Skeleton className="h-40" /> : null}
        {parts ? (
          <div dir="auto" data-testid="evidence-text" className="bidi-isolate max-h-96 overflow-y-auto whitespace-pre-wrap rounded-md border border-line p-3 font-serif text-base leading-relaxed text-ink-2 wrap-anywhere">
            {parts[0]}<mark ref={mark} className="rounded-sm bg-accent-soft px-0.5 text-ink underline decoration-accent decoration-2 underline-offset-2">{parts[1]}</mark>{parts[2]}
          </div>
        ) : null}
        <Button data-autofocus onClick={onClose} className="self-start">Close</Button>
      </div>
    </Dialog>
  );
}

function ClaimList({ card, onEvidence }: { card: KnowledgeCard; onEvidence: (claim: CardClaim, citation: CitationSpan) => void }) {
  if (!card.claims.length) return null;
  return (
    <div className="flex flex-col gap-2">
      <h4 className="text-base font-semibold">Claims</h4>
      <ol className="flex flex-col gap-3">
        {card.claims.map((claim, index) => (
          <li key={claim.id} data-claim={claim.id} className="flex flex-col gap-2 rounded-md border border-line p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm text-ink-3">Claim {index + 1}</span>
              <Badge tone={CLAIM_TONES[claim.label] ?? "neutral"}>{labelFor(CLAIM_LABELS, claim.label)}</Badge>
            </div>
            <p dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">{claim.text}</p>
            <p className="text-sm text-ink-3">{labelFor(CLAIM_HINTS, claim.label)}</p>
            {claim.citations.length ? (
              <div className="flex flex-wrap gap-2">
                {claim.citations.map((citation, n) => (
                  <Button key={`${citation.start}-${citation.end}-${n}`} variant="ghost" onClick={() => onEvidence(claim, citation)}
                    aria-label={`Show evidence ${n + 1} for claim ${index + 1}`}>
                    Show evidence{claim.citations.length > 1 ? ` ${n + 1}` : ""}
                  </Button>
                ))}
              </div>
            ) : <p className="text-sm text-ink-3">No passage is cited for this claim.</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}

export default function KnowledgeCardPanel({ item, onLearning }: { item: ItemDetail; onLearning: (learning: Learning) => void }) {
  const api = useApi();
  const [cards, reload] = useResource<CardList>((c) => c.listCards(item.id), [item.id, item.current_revision_id, item.learning.card_id]);
  const [evidence, setEvidence] = useState<{ claim: CardClaim; citation: CitationSpan } | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string; policy?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  const list = cards.status === "ready" ? cards.data.cards : [];
  // The current card for the current revision first; otherwise the latest card, clearly marked stale.
  const card = list.find((c) => c.id === item.learning.card_id) ?? list.find((c) => c.state === "current") ?? list.find((c) => c.state === "stale") ?? null;
  const stale = card !== null && (card.state !== "current" || card.revision_id !== item.current_revision_id);
  const pending = item.learning.state === "queued" || item.learning.state === "active";
  const status = stateText(item.learning, card !== null);

  async function regenerate() {
    if (!api || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const run = await api.regenerateCard(item.id, newOperationId());   // a fresh key per explicit request
      onLearning({ ...item.learning, state: run.state === "approval_paused" || run.state === "budget_paused" ? "paused" : "queued", reason: run.reason });
      setMessage({ tone: "ok", text: "Regeneration queued. The current card stays until a new one is made successfully." });
    } catch (failure) {
      const error: ApiError = asApiError(failure);
      setMessage(error.code === "policy_required"
        ? { tone: "error", text: "Nothing was queued: learning needs an active policy.", policy: true }
        : { tone: "error", text: "Nothing was queued. Try again." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="card-heading" className="flex flex-col gap-4" data-card-state={card ? (stale ? "stale" : card.outcome) : item.learning.state}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionTitle id="card-heading">Knowledge card</SectionTitle>
        {card ? (
          <div className="flex flex-wrap gap-1.5">
            {card.fake ? <Badge tone="warn">Fake test output</Badge> : null}
            {card.outcome === "limited" ? <Badge>Limited</Badge> : null}
            {stale ? <Badge tone="warn">Stale: earlier revision</Badge> : null}
          </div>
        ) : null}
      </div>
      {status && !(card && (item.learning.state === "completed" || item.learning.state === "completed_limited")) ? (
        <p className="text-base text-ink-2" data-testid="learning-state">{status}</p>
      ) : null}
      {cards.status === "loading" ? <Skeleton className="h-40" />
        : cards.status === "error" ? (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-base text-danger">The card could not be loaded.</p>
            <Button onClick={reload}>Try again</Button>
          </div>
        ) : card ? (
          <article aria-labelledby="card-title" className="flex flex-col gap-4">
            <h3 id="card-title" dir="auto" className="bidi-isolate font-serif text-lg font-semibold text-ink wrap-anywhere">{card.title}</h3>
            {card.fake ? <p className="text-sm text-warn">Made by the offline fake provider for testing. It is not an analysis of this item.</p> : null}
            {stale ? <p className="text-sm text-warn">This card was made from an earlier revision of the item, not the text shown now.</p> : null}
            {card.blocks.map((block, index) => (
              <div key={index} className="flex flex-col gap-1">
                <h4 className="text-base font-semibold">{block.kind === "summary" ? "Summary" : "Explanation"}</h4>
                <p dir="auto" className="bidi-isolate reading-measure text-base text-ink-2 wrap-anywhere">{block.text}</p>
                {block.claim_ids.some((id) => card.claims.some((c) => c.id === id)) ? (
                  <p className="text-sm text-ink-3">
                    Based on {card.claims.flatMap((c, n) => (block.claim_ids.includes(c.id) ? [`claim ${n + 1}`] : [])).join(", ")}
                  </p>
                ) : null}
              </div>
            ))}
            <ClaimList card={card} onEvidence={(claim, citation) => setEvidence({ claim, citation })} />
            {card.limitations.length || card.abstained ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-sm text-ink-3">Limitations:</span>
                {card.abstained ? <Badge tone="warn">Abstained</Badge> : null}
                {card.limitations.map((l) => <Badge key={l} tone="warn">{labelFor(LIMITATION_LABELS, l)}</Badge>)}
              </div>
            ) : null}
            <p className="text-sm text-ink-3">Made {formatDateTime(card.created_at)} from {card.revision_id === item.current_revision_id ? "the text shown above" : "an earlier revision"}.</p>
          </article>
        ) : null}
      <div className="flex flex-col gap-2">
        <Button onClick={regenerate} busy={busy || pending} className="self-start">{pending ? "Card queued" : card ? "Regenerate card" : "Generate card"}</Button>
        <div role="status" aria-live="polite">
          {message ? (
            <p className={`text-base ${message.tone === "ok" ? "text-success" : "text-danger"}`}>
              {message.text}{message.policy ? <> <Link href="/learning" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">Open Learning</Link></> : null}
            </p>
          ) : null}
        </div>
      </div>
      <EvidenceDrawer itemId={item.id} claim={evidence?.claim ?? null} citation={evidence?.citation ?? null} onClose={() => setEvidence(null)} />
    </Card>
  );
}
