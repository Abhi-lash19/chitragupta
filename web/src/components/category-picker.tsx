"use client";
// Effective labels and the manual category choice (plan M2; invariant I3, P3-05). Your choice always wins over
// AI suggestions, including an explicit "no categories"; "Use AI suggestions" clears the choice. Saves are
// versioned with the item's annotation (If-Match), so a stale page gets a 412 instead of overwriting.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { CategoryId, CategoryState, ItemDetail, LabelOrigin } from "@/lib/api/types";
import { CATEGORY_IDS, CATEGORY_LABELS, INTENT_LABELS, ORIGIN_LABELS, labelFor } from "@/lib/format";
import { Badge, Button, Card, SectionTitle } from "./ui";

function Origin({ origin }: { origin: LabelOrigin }) {
  return <Badge tone={origin === "manual" ? "success" : "neutral"}>{labelFor(ORIGIN_LABELS, origin)}</Badge>;
}

export function LabelsPanel({ item, onSaved }: { item: ItemDetail; onSaved: (state: CategoryState) => void }) {
  const api = useApi();
  const { labels, category_override: override } = item;
  const suggested = labels.categories.filter((c) => c.origin === "suggested").map((c) => c.id);
  const [chosen, setChosen] = useState<CategoryId[]>(override.override_set ? override.categories : suggested);
  const [message, setMessage] = useState<{ tone: "ok" | "conflict" | "error"; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(overrideSet: boolean) {
    if (!api || saving) return;
    setSaving(true);
    setMessage(null);
    const categories = CATEGORY_IDS.filter((id) => chosen.includes(id));
    try {
      const state = await api.setItemCategories(item.id, { override_set: overrideSet, categories: overrideSet ? categories : [] }, item.annotation.version);
      onSaved(state);
      if (!overrideSet) setChosen(state.labels.categories.map((c) => c.id));
      setMessage({ tone: "ok", text: overrideSet ? (categories.length ? "Saved your categories." : "Saved: no categories.") : "Using AI suggestions again." });
    } catch (failure) {
      setMessage(asApiError(failure).code === "version_mismatch"
        ? { tone: "conflict", text: "This item changed elsewhere. Reload it to see the latest labels before saving again." }
        : { tone: "error", text: "Your categories were not saved. Try again." });
    } finally {
      setSaving(false);
    }
  }

  const summary = override.override_set
    ? override.categories.length
      ? `Your choice: ${override.categories.map((c) => labelFor(CATEGORY_LABELS, c)).join(", ")}. AI suggestions are ignored.`
      : "Your choice: no categories. AI suggestions are ignored."
    : suggested.length ? "Using AI suggestions." : "No categories yet. AI suggestions appear after a card is made.";

  return (
    <Card as="section" aria-labelledby="labels-heading" className="flex flex-col gap-4">
      <SectionTitle id="labels-heading">Labels</SectionTitle>
      <dl className="flex flex-col gap-3">
        <div className="flex flex-col gap-1.5">
          <dt className="text-sm font-medium text-ink-2">Intent</dt>
          <dd className="flex flex-wrap items-center gap-1.5">
            {labels.intent ? <><span className="text-base text-ink">{labelFor(INTENT_LABELS, labels.intent.value)}</span><Origin origin={labels.intent.origin} /></>
              : <span className="text-base text-ink-3">Not set</span>}
          </dd>
        </div>
        <div className="flex flex-col gap-1.5">
          <dt className="text-sm font-medium text-ink-2">Topics</dt>
          <dd>
            {labels.topics.length ? (
              <ul className="flex flex-wrap gap-2">
                {labels.topics.map((topic) => (
                  <li key={topic.id} className="flex items-center gap-1.5">
                    <Link href={`/topics/${topic.id}`} prefetch={false} className="inline-flex min-h-11 items-center rounded-md px-1 font-medium text-accent-strong underline underline-offset-2 wrap-anywhere">{topic.name}</Link>
                    <Origin origin={topic.origin} />
                  </li>
                ))}
              </ul>
            ) : <span className="text-base text-ink-3">None</span>}
          </dd>
        </div>
        <div className="flex flex-col gap-1.5">
          <dt className="text-sm font-medium text-ink-2">Categories</dt>
          <dd className="flex flex-wrap items-center gap-1.5">
            {labels.categories.length ? labels.categories.map((c) => (
              <span key={c.id} className="flex items-center gap-1.5"><span className="text-base text-ink">{labelFor(CATEGORY_LABELS, c.id)}</span><Origin origin={c.origin} /></span>
            )) : <span className="text-base text-ink-3">None</span>}
          </dd>
        </div>
      </dl>
      <fieldset className="flex flex-col gap-2">
        <legend className="pb-1.5 text-sm font-medium text-ink-2">Choose categories</legend>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-1">
          {CATEGORY_IDS.map((id) => (
            <label key={id} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-1 text-base text-ink">
              <input type="checkbox" className="size-5 shrink-0 accent-accent" checked={chosen.includes(id)}
                onChange={(e) => setChosen((list) => (e.target.checked ? [...list, id] : list.filter((c) => c !== id)))} />
              <span>{CATEGORY_LABELS[id]}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <p className="text-sm text-ink-3" data-testid="category-summary">{summary}</p>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" busy={saving} onClick={() => save(true)}>{chosen.length ? "Save categories" : "Save: no categories"}</Button>
        {override.override_set ? <Button busy={saving} onClick={() => save(false)}>Use AI suggestions</Button> : null}
        {message?.tone === "conflict" ? <Button onClick={() => window.location.reload()}>Reload item</Button> : null}
      </div>
      <div role="status" aria-live="polite" className="min-h-6">
        {message ? <p className={`text-base ${message.tone === "ok" ? "text-success" : message.tone === "conflict" ? "text-warn" : "text-danger"}`}>{message.text}</p> : null}
      </div>
    </Card>
  );
}
