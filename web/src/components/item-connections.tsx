"use client";
// Connections (S5): other saved items close in meaning (local vectors) or sharing a topic or author. Reading the
// list is free and says "similar in meaning", never a relationship. Typing them (one Prism request) and explaining
// one (one short Sarvam call) are owner actions that cost a little; their labels and text are model judgements and
// are marked outdated when either item changes. Loaded lazily by the item and repository pages.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Connections, ItemConnection, ItemSummary, Relation } from "@/lib/api/types";
import { Badge, Button, Card, SectionTitle, Skeleton } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const RELATION_TEXT: Record<Relation, string> = {
  builds_on: "builds on", alternative_to: "alternative to", contradicts: "contradicts", same_idea: "same idea", uses: "uses",
  unrelated: "not meaningfully related",
};
const REASON_TEXT: Record<string, string> = { meaning: "similar in meaning", shared_topic: "shared topic", same_author: "same author" };

const title = (item: ItemSummary) => item.user_title ?? item.repo?.full_name ?? item.author_label ?? "Unknown author";
const href = (item: ItemSummary) => (item.source === "github" ? `/github/${item.id}` : `/items/${item.id}`);
const percent = (value: number) => `${Math.round(value * 100)}%`;

function reasons(c: ItemConnection): string {
  return c.reasons.map((r) => Object.hasOwn(REASON_TEXT, r) ? REASON_TEXT[r]! : r.replaceAll("_", " ")).join(" · ");
}

export default function ItemConnections({ itemId }: { itemId: string }) {
  const api = useApi();
  const [resource, reload] = useResource<Connections>((c) => c.getItemConnections(itemId), [itemId]);
  const [fresh, setFresh] = useState<Connections | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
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

  const list = data?.connections ?? [];
  return (
    <Card aria-labelledby="connections-heading" className="flex flex-col gap-4" data-testid="item-connections">
      <div className="flex flex-col gap-1">
        <SectionTitle id="connections-heading">Connections</SectionTitle>
        <p className="text-sm text-ink-3">Other saved items close in meaning, or sharing a topic or author. Reading this list is free and sends nothing.</p>
      </div>
      {!data ? (resource.status === "error" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Connections could not be loaded.</p>
          <Button onClick={reload}>Try again</Button>
        </div>
      ) : <Skeleton className="h-24" />) : (
        <>
          {!data.embeddings_ready ? <p className="text-sm text-ink-2">Similarity in meaning needs the local model, which is not set up: only shared topics and authors are shown.</p> : null}
          {list.length ? (
            <ul className="flex flex-col gap-3" aria-label="Connected items">
              {list.map((c) => (
                <li key={c.item.id} className="flex flex-col gap-1.5 rounded-md bg-canvas p-3" data-relation={c.relation ?? "none"}>
                  <Link href={href(c.item)} prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere">
                    {title(c.item)}
                  </Link>
                  <p className="text-sm text-ink-3" data-testid="connection-reasons">
                    {reasons(c)}{c.similarity !== null && c.reasons.includes("meaning") ? ` (${percent(c.similarity)})` : ""}
                  </p>
                  {c.relation || c.outdated ? (
                    <p className="flex flex-wrap items-center gap-2">
                      {c.relation ? <Badge tone={c.relation === "contradicts" ? "warn" : "accent"}>
                        {`${RELATION_TEXT[c.relation] ?? c.relation} · model judgement${c.confidence !== null ? ` · ${percent(c.confidence)}` : ""}`}
                      </Badge> : null}
                      {c.outdated ? <Badge tone="warn">Outdated: an item changed since</Badge> : null}
                    </p>
                  ) : null}
                  {c.explanation ? (
                    <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere" data-testid="connection-explanation">
                      <span className="font-medium text-ink">Sarvam (generated):</span> {c.explanation}
                    </p>
                  ) : null}
                  <Button variant="ghost" className="self-start" busy={busy === c.item.id} aria-label={`Explain how this relates to ${title(c.item)}`}
                    onClick={() => void act(c.item.id, () => api!.explainConnection(itemId, c.item.id), "Explanation added. It is generated text, not a source claim.")}>
                    Explain
                  </Button>
                </li>
              ))}
            </ul>
          ) : <p className="text-base text-ink-2">No connections yet. Items appear here when they are close in meaning or share a topic or author.</p>}
          {list.length ? (
            <div className="flex flex-col gap-1">
              <Button className="self-start" busy={busy === "classify"}
                onClick={() => void act("classify", () => api!.classifyConnections(itemId), "Connections typed. The labels are model judgements.")}>
                Type these connections
              </Button>
              <p className="text-sm text-ink-3">
                Typing sends these items&apos; excerpts to Sarvam&apos;s Prism model in one request (a small charge, about ₹0.01, on the shared allowance).
                Explain makes one short Sarvam call. Labels and explanations are model judgements.
              </p>
            </div>
          ) : null}
        </>
      )}
      <Status message={message} />
    </Card>
  );
}
