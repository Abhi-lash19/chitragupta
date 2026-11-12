"use client";
// Discoveries (D-78): two saved items that share concepts, found when one of them was new or changed. Each shows
// both items and, for every shared concept, the exact text in each. Useful confirms the connection, Not useful
// rejects it for good, Dismiss only hides the suggestion. Knowledge shows them as cards with both quotes side by
// side; Home shows one compact card (both items, the first shared concept and the three responses).
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Discovery, DiscoveryList, DiscoveryResponse } from "@/lib/api/types";
import { itemHref, itemTitle } from "@/lib/items";
import { PairExplain } from "./explanations";
import { Quote } from "./knowledge-parts";
import { Button, Skeleton } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2 wrap-anywhere";
const DONE: Record<DiscoveryResponse, string> = {
  useful: "Marked useful: the connection is confirmed.",
  not_useful: "Marked not useful: this connection will not be suggested again.",
  dismissed: "Dismissed. The items stay as they are.",
};

/** `compact` (Home): one concept, no quotes, nothing rendered while loading or when the list cannot be read. */
export function Discoveries({ limit, compact = false, onAnswered, onLoaded }: {
  limit?: number; compact?: boolean; onAnswered?: () => void; onLoaded?: (list: DiscoveryList) => void;
}) {
  const quiet = compact;
  const api = useApi();
  const [resource, reload] = useResource<DiscoveryList>(async (c) => {
    const list = await c.listDiscoveries();
    onLoaded?.(list);
    return list;
  }, []);
  const [answered, setAnswered] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [explaining, setExplaining] = useState<Set<string>>(new Set());

  async function respond(d: Discovery, state: DiscoveryResponse) {
    if (!api || busy) return;
    setBusy(`${d.id}:${state}`);
    setMessage(null);
    try {
      await api.updateDiscovery(d.id, state);
      setAnswered((current) => new Set(current).add(d.id));
      setMessage({ tone: "ok", text: DONE[state] });
      onAnswered?.();
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was changed."));
    } finally {
      setBusy(null);
    }
  }

  if (resource.status === "loading") return quiet ? null : <Skeleton className="h-32" />;
  if (resource.status === "error") {
    return quiet ? null : (
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-base text-danger">Discoveries could not be loaded. ({resource.error.code})</p>
        <Button onClick={reload}>Try again</Button>
      </div>
    );
  }
  const open = resource.data.discoveries.filter((d) => d.state === "new" && !answered.has(d.id));
  const shown = limit ? open.slice(0, limit) : open;
  return (
    <div className="flex flex-col gap-3" data-testid="discoveries">
      {shown.length ? (
        <ul className={compact ? "flex flex-col gap-3" : "grid grid-cols-1 items-start gap-4 lg:grid-cols-2 xl:grid-cols-3"} aria-label="Discoveries">
          {shown.map((d) => (
            <li key={d.id} className={`flex min-w-0 flex-col gap-3 ${compact ? "" : "rounded-lg border border-line bg-surface p-4"}`} data-discovery={d.id}>
              <div className="flex min-w-0 flex-col">
                <Link href={itemHref(d.item_a)} prefetch={false} className={LINK}>{itemTitle(d.item_a)}</Link>
                <span className="text-sm text-ink-3">shares ideas with</span>
                <Link href={itemHref(d.item_b)} prefetch={false} className={LINK}>{itemTitle(d.item_b)}</Link>
              </div>
              {d.shared.length ? (
                <ul className="flex flex-col gap-3" aria-label="Shared concepts">
                  {(compact ? d.shared.slice(0, 1) : d.shared).map((s) => (
                    <li key={s.concept_id} className="flex min-w-0 flex-col gap-2">
                      <span className="self-start rounded-full bg-accent-soft px-2.5 py-0.5 text-sm font-medium text-accent-strong wrap-anywhere">{s.label}</span>
                      {compact ? null : (
                        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                          {s.quote_a ? <Quote label="In the first">{s.quote_a}</Quote> : null}
                          {s.quote_b ? <Quote label="In the second">{s.quote_b}</Quote> : null}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              ) : null}
              {compact ? null : (
                <details className="rounded-md border border-dashed border-warn p-3"
                  onToggle={(e) => { const open = (e.currentTarget as HTMLDetailsElement).open; setExplaining((cur) => { const next = new Set(cur); if (open) next.add(d.id); else next.delete(d.id); return next; }); }}>
                  <summary className="flex min-h-11 cursor-pointer items-center font-medium text-ink">How these two items relate</summary>
                  {explaining.has(d.id) ? <div className="mt-2"><PairExplain aId={d.item_a.id} bId={d.item_b.id} /></div> : null}
                </details>
              )}
              <div className="flex flex-wrap gap-2" role="group" aria-label="Your response">
                <Button busy={busy === `${d.id}:useful`} onClick={() => void respond(d, "useful")}>Useful</Button>
                <Button busy={busy === `${d.id}:not_useful`} onClick={() => void respond(d, "not_useful")}>Not useful</Button>
                <Button variant="ghost" busy={busy === `${d.id}:dismissed`} onClick={() => void respond(d, "dismissed")}>Dismiss</Button>
              </div>
            </li>
          ))}
        </ul>
      ) : quiet ? null : <p className="text-base text-ink-2">No discoveries waiting. New ones appear when a new or changed source shares concepts with another.</p>}
      <Status message={message} />
    </div>
  );
}
