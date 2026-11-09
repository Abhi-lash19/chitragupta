"use client";
// Learning path (D-78): only the owner's explicit marks (Learning, Known, Not interested) count as progress; reading
// or asking never implies mastery. Next concepts are recommended from those marks (or, with none yet, from what was
// saved recently), each with the concepts it is "because" of and the exact saved text that mentions it. The owner
// can correct a recommendation (Not relevant for good, Later for a while) and undo that correction.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ConceptProgress, LearningPath, Recommendation, RecommendationCorrection } from "@/lib/api/types";
import { itemHref, itemTitle } from "@/lib/items";
import { ConceptDetail } from "./concept-detail";
import { PROGRESS_TEXT, ProgressSelect, Quote } from "./knowledge-parts";
import { Badge, Button, Skeleton } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere";
const CORRECTED: Record<NonNullable<RecommendationCorrection>, string> = {
  not_relevant: "marked not relevant: it will not be recommended again",
  later: "moved to later: it comes back in a while",
};

/** `version` changes when progress changed elsewhere on the page; `onChanged` tells the page this view changed it. */
export function LearningPathView({ version, onChanged }: { version: number; onChanged: () => void }) {
  const api = useApi();
  const [resource, reload] = useResource<LearningPath>((c) => c.getLearningPath(), [version]);
  const [fresh, setFresh] = useState<{ version: number; path: LearningPath } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [undo, setUndo] = useState<{ id: string; label: string } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const path = fresh?.version === version ? fresh.path : resource.status === "ready" ? resource.data : null;

  async function act(key: string, call: () => Promise<LearningPath>, done: string, after?: () => void) {
    if (!api || busy) return;
    setBusy(key);
    setMessage(null);
    try {
      setFresh({ version, path: await call() });
      setMessage({ tone: "ok", text: done });
      after?.();
      onChanged();
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was changed."));
    } finally {
      setBusy(null);
    }
  }

  /** A change made inside a concept's details: reread the path without a loading flash. */
  async function refresh() {
    onChanged();
    if (!api) return;
    try {
      setFresh({ version, path: await api.getLearningPath() });
    } catch {
      reload();
    }
  }

  const mark = (id: string, label: string, status: ConceptProgress | null) =>
    void act(`progress:${id}`, () => api!.setConceptProgress(id, status), status ? `${label}: marked ${PROGRESS_TEXT[status]}.` : `${label}: mark cleared.`);
  const correct = (r: Recommendation, action: NonNullable<RecommendationCorrection>) =>
    void act(`${action}:${r.id}`, () => api!.correctRecommendation(r.id, action), `${r.label} ${CORRECTED[action]}.`, () => setUndo({ id: r.id, label: r.label }));

  if (!path) {
    return resource.status === "error" ? (
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-base text-danger">Your learning path could not be loaded. ({resource.error.code})</p>
        <Button onClick={reload}>Try again</Button>
      </div>
    ) : <Skeleton className="h-40" />;
  }

  const details = (id: string, label: string) => (
    <>
      <Button variant="ghost" className="self-start" aria-expanded={open === id} aria-label={`${open === id ? "Hide" : "Show"} details for ${label}`}
        onClick={() => setOpen(open === id ? null : id)}>{open === id ? "Hide details" : "Show details"}</Button>
      {open === id ? <div className="rounded-md border border-line p-3"><ConceptDetail conceptId={id} onChanged={() => void refresh()} /></div> : null}
    </>
  );

  return (
    <div className="flex flex-col gap-5" data-testid="learning-path" data-basis={path.basis}>
      <p className="text-sm text-ink-3">Progress is only what you mark. Reading, asking or saving never marks a concept as learned.</p>
      <Status message={message}>
        {undo ? <Button variant="ghost" busy={busy === `undo:${undo.id}`} aria-label={`Undo the correction for ${undo.label}`}
          onClick={() => void act(`undo:${undo.id}`, () => api!.correctRecommendation(undo.id, null), `${undo.label} can be recommended again.`, () => setUndo(null))}>
          Undo</Button> : null}
      </Status>
      <div className="flex flex-col gap-3">
        <h3 className="text-base font-semibold text-ink">Next to learn</h3>
        {path.basis === "library" ? (
          <p className="text-base text-ink-2">Nothing is marked yet, so these come from what you saved most about. Mark a concept Learning or Known to base this on your own progress.</p>
        ) : null}
        {path.next.length ? (
          <ol className="flex flex-col gap-3" aria-label="Recommended concepts">
            {path.next.map((r) => (
              <li key={r.id} className="flex flex-col gap-2 rounded-md bg-canvas p-3" data-recommendation={r.id}>
                <p className="text-base font-semibold text-ink wrap-anywhere">{r.label}</p>
                {r.because.length ? <p className="text-sm text-ink-2">Because you marked: {r.because.map((b) => b.label).join(", ")}</p> : null}
                {r.memory_match ? <Badge tone="accent">A confirmed learning memory names it</Badge> : null}
                {r.items.map((e, n) => (
                  <div key={n} className="flex flex-col gap-1">
                    <Link href={itemHref(e.item)} prefetch={false} className={LINK}>{itemTitle(e.item)}</Link>
                    <Quote label="Exact text">{e.quote}</Quote>
                  </div>
                ))}
                <ProgressSelect label={r.label} value={null} busy={busy === `progress:${r.id}`} onChange={(status) => mark(r.id, r.label, status)} />
                <div className="flex flex-wrap gap-2" role="group" aria-label={`Correct the recommendation ${r.label}`}>
                  <Button busy={busy === `not_relevant:${r.id}`} aria-label={`${r.label} is not relevant`} onClick={() => correct(r, "not_relevant")}>Not relevant</Button>
                  <Button busy={busy === `later:${r.id}`} aria-label={`Later: ${r.label}`} onClick={() => correct(r, "later")}>Later</Button>
                </div>
                {details(r.id, r.label)}
              </li>
            ))}
          </ol>
        ) : <p className="text-base text-ink-2">{path.basis === "progress" ? "No new concepts appear with the ones you marked yet." : "No concepts to recommend yet."}</p>}
      </div>
      <div className="flex flex-col gap-3">
        <h3 className="text-base font-semibold text-ink">Your marks</h3>
        {path.progress.length ? (
          <ul className="flex flex-col gap-3" aria-label="Your marked concepts">
            {path.progress.map((p) => (
              <li key={p.id} className="flex flex-col gap-2 rounded-md border border-line p-3" data-progress={p.status}>
                <p className="flex flex-wrap items-center gap-2 text-base font-medium text-ink wrap-anywhere">
                  {p.label}
                  {!p.active ? <Badge tone="warn">Not in the graph now</Badge> : null}
                </p>
                <ProgressSelect label={p.label} value={p.status} busy={busy === `progress:${p.id}`} onChange={(status) => mark(p.id, p.label, status)} />
                {details(p.id, p.label)}
              </li>
            ))}
          </ul>
        ) : <p className="text-base text-ink-2">You have not marked any concept yet.</p>}
      </div>
    </div>
  );
}
