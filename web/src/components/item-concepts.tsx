"use client";
// Concepts in one saved item (D-78): each with the exact text where this item mentions it, the owner's progress
// mark, and "Not about this item" (rejects only this item's mention; undoable right away). Reading sends nothing.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ConceptProgress, ItemConcept, ItemConcepts } from "@/lib/api/types";
import { plural } from "@/lib/format";
import { ProgressSelect, Quote } from "./knowledge-parts";
import { Button, Card, SectionTitle, Skeleton } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

export default function ItemConceptsPanel({ itemId, noun = "post" }: { itemId: string; noun?: "post" | "repository" }) {
  const api = useApi();
  const [resource, reload] = useResource<ItemConcepts>((c) => c.getItemConcepts(itemId), [itemId]);
  const [fresh, setFresh] = useState<ItemConcepts | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [removed, setRemoved] = useState<ItemConcept | null>(null);
  const data = fresh ?? (resource.status === "ready" ? resource.data : null);

  async function act(key: string, call: () => Promise<unknown>, done: string, after?: () => void) {
    if (!api || busy) return;
    setBusy(key);
    setMessage(null);
    try {
      await call();
      after?.();
      setFresh(await api.getItemConcepts(itemId));
      setMessage({ tone: "ok", text: done });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was changed."));
    } finally {
      setBusy(null);
    }
  }

  const mention = (c: ItemConcept, action: "rejected" | null) => api!.setGraphFeedback({ target: "mention", a_id: c.id, b_id: itemId, action });
  const mark = (c: ItemConcept, status: ConceptProgress | null) =>
    void act(`progress:${c.id}`, () => api!.setConceptProgress(c.id, status), status ? `${c.label}: your mark is saved.` : `${c.label}: mark cleared.`);

  return (
    <Card aria-labelledby="item-concepts-heading" className="flex flex-col gap-4" data-testid="item-concepts">
      <div className="flex flex-col gap-1">
        <SectionTitle id="item-concepts-heading">Concepts</SectionTitle>
        <p className="text-sm text-ink-3">Concepts this {noun} mentions, found by matching its text. Only you set progress marks.</p>
      </div>
      {!data ? (resource.status === "error" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Concepts could not be loaded. ({resource.error.code})</p>
          <Button onClick={reload}>Try again</Button>
        </div>
      ) : <Skeleton className="h-24" />) : data.concepts.length ? (
        <ul className="flex flex-col gap-3" aria-label={`Concepts in this ${noun}`}>
          {data.concepts.map((c) => (
            <li key={c.id} className="flex flex-col gap-2 rounded-md bg-canvas p-3" data-concept={c.id}>
              <p className="flex flex-wrap items-baseline gap-x-2 text-base font-medium text-ink wrap-anywhere">
                {c.label} <span className="text-sm font-normal text-ink-3">{plural(c.sources, "saved source")}</span>
              </p>
              <Quote label={`Where this ${noun} mentions it`}>{c.quote}</Quote>
              <div className="flex flex-wrap items-center gap-2">
                <ProgressSelect label={c.label} value={c.progress} busy={busy === `progress:${c.id}`} onChange={(status) => mark(c, status)} />
                <Button variant="ghost" busy={busy === `mention:${c.id}`} aria-label={`${c.label} is not about this ${noun}`}
                  onClick={() => void act(`mention:${c.id}`, () => mention(c, "rejected"), `“${c.label}” is no longer linked to this ${noun}.`, () => setRemoved(c))}>
                  Not about this {noun}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">No concepts found in this {noun} yet.</p>}
      {data?.concepts.length ? (
        <Link href="/knowledge?view=concepts" prefetch={false} className="inline-flex min-h-11 items-center self-start font-medium text-accent-strong underline underline-offset-2">
          See all concepts in Knowledge
        </Link>
      ) : null}
      <Status message={message}>
        {removed ? (
          <Button variant="ghost" busy={busy === `undo:${removed.id}`} aria-label={`Undo: ${removed.label} is about this ${noun}`}
            onClick={() => void act(`undo:${removed.id}`, () => mention(removed, null), `“${removed.label}” is linked to this ${noun} again.`, () => setRemoved(null))}>
            Undo
          </Button>
        ) : null}
      </Status>
    </Card>
  );
}
