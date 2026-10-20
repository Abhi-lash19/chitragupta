"use client";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import { usePostImages } from "@/lib/images";
import { displayableImages } from "./post-images";
import type { Annotation, ItemDetail, Provenance, RevisionList } from "@/lib/api/types";
import { INTENT_LABELS, WORKFLOW_LABELS, displayUrl, formatCount, formatDateTime, plural, safeHref } from "@/lib/format";
import { ExternalIcon } from "./icons";
import { Badge, Button, Card, SectionTitle, SelectField, Skeleton, TextAreaField, TextField } from "./ui";

const COLLAPSE_AT = 1500;

export function SourceText({ item }: { item: ItemDetail }) {
  const [expanded, setExpanded] = useState(false);
  const id = useId();
  if (item.quality.body_state === "metadata_only") {
    return (
      <div className="rounded-md border border-dashed border-control bg-canvas p-4 text-base text-ink-2">
        No text was captured for this item. The export only provided its metadata, so nothing is shown or inferred here.
      </div>
    );
  }
  const long = item.text.length > COLLAPSE_AT;
  const shown = long && !expanded ? `${item.text.slice(0, COLLAPSE_AT).trimEnd()}…` : item.text;
  return (
    <div className="flex flex-col gap-3">
      <div id={id} dir="auto" className="bidi-isolate reading-measure whitespace-pre-wrap font-serif text-lg leading-relaxed text-ink wrap-anywhere">{shown}</div>
      {long ? (
        <Button variant="ghost" className="self-start" aria-expanded={expanded} aria-controls={id} onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show less" : `Show full text (${formatCount(item.text.length)} characters)`}
        </Button>
      ) : null}
    </div>
  );
}

export function LinksAndMedia({ item }: { item: ItemDetail }) {
  if (!item.links.length && !item.media.length) return null;
  return (
    <Card className="flex flex-col gap-4" aria-labelledby="links-heading">
      <SectionTitle id="links-heading">Links and media</SectionTitle>
      {item.links.length ? (
        <ul className="flex flex-col gap-2">
          {item.links.map((link) => {
            const href = safeHref(link.url);
            return (
              <li key={link.url} className="flex flex-col gap-1 rounded-md bg-canvas p-3 sm:flex-row sm:items-center sm:justify-between">
                {href ? (
                  <a href={href} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer"
                    className="inline-flex min-h-11 min-w-0 items-center gap-2 font-medium text-accent-strong underline decoration-accent/40 underline-offset-2 wrap-anywhere">
                    <span className="min-w-0 wrap-anywhere" title={link.url}>{displayUrl(link.url)}</span>
                    <ExternalIcon className="size-4 shrink-0" />
                    <span className="sr-only">(opens a new tab)</span>
                  </a>
                ) : <span className="text-ink-2 wrap-anywhere" title={link.url}>{displayUrl(link.url)}</span>}
                <span className="flex shrink-0 gap-1.5">
                  {link.transport === "http" ? <Badge tone="warn">HTTP · not encrypted</Badge> : null}
                  <Badge>{link.origin === "text_extracted" ? "From text" : link.origin === "relationship" ? "Quoted post" : "Structured"}</Badge>
                </span>
              </li>
            );
          })}
        </ul>
      ) : null}
      {item.media.length ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">Media references</h3>
          <p className="text-sm text-ink-3">Links to the original files. Chitragupta never downloads or stores media.</p>
          <ul className="flex flex-wrap gap-2">
            {item.media.map((media, index) => {
              const href = safeHref(media.url);
              const label = `Media ${index + 1}${media.kind ? ` · ${media.kind.replace("_", " ")}` : " · type unknown"}`;
              return (
                <li key={media.url}>
                  {href ? (
                    <a href={href} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer"
                      className="inline-flex min-h-11 items-center gap-2 rounded-md border border-control px-3 text-base text-ink hover:bg-subtle">
                      {label}<ExternalIcon className="size-4" /><span className="sr-only">(opens a new tab)</span>
                    </a>
                  ) : <span className="text-ink-2">{label}</span>}
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}

/** States where post images come from, or that they are off, with the way to change it. */
export function ImageNotice({ media }: { media: ItemDetail["media"] }) {
  const enabled = usePostImages();
  const shown = displayableImages(media).length;
  if (!media.length) return null;
  const settings = <Link href="/data-controls" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">Image settings</Link>;
  return (
    <p className="flex flex-wrap items-center gap-x-2 text-sm text-ink-3">
      <span>
        {!enabled ? "Post images are turned off."
          : shown ? "Images load directly from their source, without sending this page's address."
          : "Media from this source is not displayed. Use the media links below."}
      </span>
      {settings}
    </p>
  );
}

export function CapturedDetails({ item }: { item: ItemDetail }) {
  const metrics: [string, number | null][] = [["Replies", item.metrics.replies], ["Reposts", item.metrics.retweets],
    ["Likes", item.metrics.likes], ["Bookmarks", item.metrics.bookmarks], ["Views", item.metrics.views], ["Quotes", item.metrics.quotes]];
  const context = [
    item.relationships.is_reply ? "This post replies to another post whose text was not captured." : null,
    item.relationships.is_quote ? "This post quotes another post whose text was not captured." : null,
  ].filter(Boolean);
  return (
    <Card className="flex flex-col gap-4" aria-labelledby="captured-heading">
      <SectionTitle id="captured-heading">Captured details</SectionTitle>
      <p className="text-sm text-ink-3">Counts are observations from the export, not verified engagement.</p>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {metrics.map(([label, value]) => (
          <div key={label} className="rounded-md bg-canvas p-3">
            <dt className="text-sm text-ink-3">{label}</dt>
            <dd className={`text-lg font-semibold ${value === null ? "text-ink-3" : "text-ink"}`}>{formatCount(value)}</dd>
          </div>
        ))}
      </dl>
      {context.length ? <ul className="flex flex-col gap-1 text-base text-ink-2">{context.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      {item.quality.issues.length ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">Quality notes</h3>
          <div className="flex flex-wrap gap-1.5">{item.quality.issues.map((issue) => <Badge key={issue}>{issue.replaceAll("_", " ")}</Badge>)}</div>
        </div>
      ) : null}
    </Card>
  );
}

export function LearningCard() {
  return (
    <Card className="flex flex-col gap-2 border-dashed" aria-labelledby="learning-heading">
      <SectionTitle id="learning-heading">Learning</SectionTitle>
      <p className="text-base text-ink-2">
        Learning is not enabled. Categories and short cards will appear here only after learning is separately approved. Nothing has been generated for this item.
      </p>
    </Card>
  );
}

function topicsFrom(text: string): string[] {
  return [...new Set(text.split(",").map((t) => t.trim()).filter(Boolean))].slice(0, 10).map((t) => t.slice(0, 40));
}

export function TriageForm({ item, onSaved }: { item: ItemDetail; onSaved: (annotation: Annotation) => void }) {
  const api = useApi();
  const a = item.annotation;
  const [title, setTitle] = useState(a.user_title ?? "");
  const [intent, setIntent] = useState(a.intent_override_set ? a.intent ?? "" : "");
  const [topics, setTopics] = useState(a.topics.join(", "));
  const [workflow, setWorkflow] = useState(a.workflow_state);
  const [note, setNote] = useState(a.note);
  const [message, setMessage] = useState<{ tone: "ok" | "conflict" | "error"; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const workflowName = useId();

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || saving) return;   // Enter in a field submits too; one save at a time
    setSaving(true);
    setMessage(null);
    const topicList = topicsFrom(topics);
    try {
      const saved = await api.updateAnnotation(item.id, {
        user_title: title.trim() ? title.trim().slice(0, 120) : null,
        intent_override_set: intent !== "", intent: intent ? (intent as Annotation["intent"]) : null,
        topics_override_set: topicList.length > 0, topics: topicList, workflow_state: workflow, note: note.slice(0, 4000),
      }, a.version);
      onSaved(saved);
      setMessage({ tone: "ok", text: "Saved." });
    } catch (failure) {
      const error = asApiError(failure);
      setMessage(error.code === "version_mismatch"
        ? { tone: "conflict", text: "This item changed elsewhere. Reload it to see the latest triage before saving again." }
        : { tone: "error", text: "Your changes were not saved. Try again." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card as="section" aria-labelledby="triage-heading">
      <form onSubmit={save} className="flex flex-col gap-4">
        <SectionTitle id="triage-heading">Triage and notes</SectionTitle>
        <TextField label="Your title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder="Optional" />
        <SelectField label="Intent" value={intent} onChange={(e) => setIntent(e.target.value)}
          options={[["", "Not set"], ...Object.entries(INTENT_LABELS)]} />
        <TextField label="Topics" value={topics} onChange={(e) => setTopics(e.target.value)} hint="Up to 10 topics, separated by commas." />
        <fieldset className="flex flex-col gap-1.5">
          <legend className="pb-1.5 text-sm font-medium text-ink-2">Workflow</legend>
          <div className="grid grid-cols-3 gap-2 rounded-md bg-subtle p-1">
            {Object.entries(WORKFLOW_LABELS).map(([value, label]) => (
              <label key={value} className={`flex min-h-11 cursor-pointer items-center justify-center rounded-sm px-2 text-center text-sm font-medium has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus ${workflow === value ? "bg-accent text-on-accent shadow-sm" : "text-ink-2 hover:bg-surface hover:text-ink"}`}>
                <input type="radio" name={workflowName} value={value} checked={workflow === value} onChange={() => setWorkflow(value as typeof workflow)} className="sr-only" />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <TextAreaField label="Private note" value={note} maxLength={4000} onChange={(e) => setNote(e.target.value)}
          hint={`${formatCount(note.length)} of 4,000 characters. Notes are never searched or sent anywhere.`} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="primary" busy={saving}>{saving ? "Saving…" : "Save triage"}</Button>
          {message?.tone === "conflict" ? <Button onClick={() => window.location.reload()}>Reload item</Button> : null}
        </div>
        <div role="status" aria-live="polite" className="min-h-6">
          {message ? (
            <p className={`text-base ${message.tone === "ok" ? "text-success" : message.tone === "conflict" ? "text-warn" : "text-danger"}`}>{message.text}</p>
          ) : null}
        </div>
      </form>
    </Card>
  );
}

export function RevisionsPanel({ item, onChanged }: { item: ItemDetail; onChanged: (next: ItemDetail) => void }) {
  const api = useApi();
  const [revisions] = useResource<RevisionList>(item.conflict_count > 0 ? (c) => c.listRevisions(item.id) : null, [item.id, item.current_revision_id]);
  const [selected, setSelected] = useState(item.current_revision_id);
  const [previewText, setPreviewText] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const groupName = useId();
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (!api || item.conflict_count === 0) return;
    let active = true;
    api.getRevision(item.id, selected).then((revision) => { if (active) setPreviewText(revision.text); }, () => setPreviewText(null));
    return () => { active = false; };
  }, [api, item.id, item.conflict_count, selected]);

  if (item.conflict_count === 0) return null;

  async function choose() {
    if (!api) return;
    try {
      const next = await api.selectCurrentRevision(item.id, { revision_id: selected, expected_current_revision_id: item.current_revision_id });
      setMessage("This revision is now shown and pinned. Later imports will not replace your choice.");
      onChanged(next);
      // The pressed button becomes disabled and the list reloads, so focus moves to the panel heading.
      requestAnimationFrame(() => heading.current?.focus());
    } catch (failure) {
      setMessage(asApiError(failure).code === "revision_changed"
        ? "The current revision changed since you opened this item. Reload to compare again."
        : "The revision was not changed. Try again.");
    }
  }

  return (
    <Card aria-labelledby="revisions-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="revisions-heading" ref={heading} tabIndex={-1} className="font-serif text-lg font-semibold text-ink">Conflicting revisions</h2>
        <p className="text-base text-ink-2">A later import changed this item&apos;s text. Compare the versions and choose which one to show.</p>
      </div>
      {revisions.status !== "ready" ? <Skeleton className="h-24" /> : (
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">Revisions</legend>
          {revisions.data.revisions.map((revision, index) => (
            <label key={revision.id} className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-md border p-3 has-focus-visible:outline-2 has-focus-visible:outline-focus ${selected === revision.id ? "border-accent bg-accent-soft" : "border-line"}`}>
              <input type="radio" name={groupName} value={revision.id} checked={selected === revision.id} onChange={() => setSelected(revision.id)} className="mt-1 size-5 accent-accent" />
              <span className="flex flex-col gap-1">
                <span className="font-medium">{index === 0 ? "Original revision" : `Revision ${index + 1}`}</span>
                <span className="text-sm text-ink-3">Observed {formatDateTime(revision.created_at)}</span>
                <span className="flex flex-wrap gap-1.5">
                  {revision.is_current ? <Badge tone="accent">Shown now</Badge> : null}
                  {revision.is_selected_by_user ? <Badge tone="success">Your choice</Badge> : null}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
      )}
      {previewText !== null && selected !== item.current_revision_id ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">Selected revision</h3>
          <p dir="auto" className="bidi-isolate max-h-64 overflow-y-auto whitespace-pre-wrap rounded-md bg-canvas p-3 text-base text-ink-2 wrap-anywhere">{previewText}</p>
        </div>
      ) : null}
      <Button variant="primary" disabled={selected === item.current_revision_id} onClick={choose} className="self-start">Show this revision</Button>
      <div role="status" aria-live="polite">{message ? <p className="text-base text-ink-2">{message}</p> : null}</div>
    </Card>
  );
}

export function RemovalPanel({ item, onChanged }: { item: ItemDetail; onChanged: (removed: boolean) => void }) {
  const api = useApi();
  const [message, setMessage] = useState<string | null>(null);
  async function toggle() {
    if (!api) return;
    try {
      const state = await api.setRemoved(item.id, !item.removed);
      onChanged(state.removed);
      setMessage(state.removed ? "Removed from your library. It stays recoverable here." : "Restored to your library.");
    } catch {
      setMessage("Nothing changed. Try again.");
    }
  }
  return (
    <Card aria-labelledby="removal-heading" className="flex flex-col gap-3">
      <SectionTitle id="removal-heading">{item.removed ? "Removed item" : "Remove from library"}</SectionTitle>
      <p className="text-base text-ink-2">
        {item.removed ? "This item is hidden from your library and search. Its source record is kept." : "Hide this item from your library and search. Its source record is kept and you can restore it."}
      </p>
      <Button onClick={toggle} className="self-start">{item.removed ? "Restore to library" : "Remove from library"}</Button>
      <div role="status" aria-live="polite">{message ? <p className="text-base text-ink-2">{message}</p> : null}</div>
    </Card>
  );
}

export function ProvenancePanel({ itemId }: { itemId: string }) {
  const [provenance] = useResource<Provenance>((c) => c.getProvenance(itemId), [itemId]);
  const count = provenance.status === "ready" ? provenance.data.observations.length : null;
  return (
    <Card aria-labelledby="provenance-heading" className="p-0">
      <details className="group">
        <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 rounded-lg px-5 py-3">
          <span className="flex flex-col">
            <span id="provenance-heading" className="text-lg font-semibold">Provenance</span>
            <span className="text-sm text-ink-3">{count === null ? "Import observations" : plural(count, "import observation")}</span>
          </span>
          <span aria-hidden="true" className="text-ink-3 group-open:rotate-180">▾</span>
        </summary>
        <div className="border-t border-line px-5 py-4">
          {provenance.status !== "ready" ? <Skeleton className="h-20" /> : (
            <ol className="flex flex-col gap-3">
              {provenance.data.observations.map((obs) => (
                <li key={`${obs.run_id}-${obs.ordinal}`} className="flex flex-col gap-2 rounded-md bg-canvas p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{formatDateTime(obs.run_completed_at)}</span>
                    <Badge tone={obs.outcome === "conflict" ? "warn" : obs.outcome === "accepted" ? "success" : "neutral"}>{obs.outcome}</Badge>
                    <Badge>{obs.effect}</Badge>
                  </div>
                  <p className="text-sm text-ink-3">
                    Record #{obs.ordinal} · {obs.adapter} v{obs.adapter_version} · normalizer v{obs.normalizer_version}
                    {obs.link_origins.length ? ` · links: ${obs.link_origins.join(", ").replaceAll("_", " ")}` : ""}
                  </p>
                  {obs.issues.length ? <p className="text-sm text-ink-2 wrap-anywhere">Issues: {obs.issues.join(", ").replaceAll("_", " ")}</p> : null}
                </li>
              ))}
            </ol>
          )}
        </div>
      </details>
    </Card>
  );
}
