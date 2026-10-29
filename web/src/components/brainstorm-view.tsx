"use client";
// One brainstorm (plan M7). Always labelled speculative: uses, alternatives, assumptions, missing evidence and
// risks are ideas to weigh, not facts or advice. Only the saved items the person chose are used. Versions are
// append-only and attributed; a model draft becomes a version only through explicit adoption.
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { Brainstorm, BrainstormBody } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { Dialog } from "./dialog";
import { DraftsPanel } from "./drafts-panel";
import { NewPlanForm } from "./plan-list";
import { Badge, Button, Card, SectionTitle, SelectField, TextAreaField } from "./ui";
import { LineList, Status, failure, toLines, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";
const FIELDS = [
  { key: "uses", label: "Uses" },
  { key: "alternatives", label: "Alternatives" },
  { key: "assumptions", label: "Assumptions" },
  { key: "missing_evidence", label: "Missing evidence" },
  { key: "risks", label: "Risks" },
] as const;
type Field = (typeof FIELDS)[number]["key"];

function VersionForm({ brainstorm, onSaved, onCancel, onStale }: { brainstorm: Brainstorm; onSaved: (b: Brainstorm) => void; onCancel: () => void; onStale: () => void }) {
  const api = useApi();
  const latest = brainstorm.versions[brainstorm.versions.length - 1];
  const [values, setValues] = useState<Record<Field, string>>(() => Object.fromEntries(FIELDS.map(({ key }) => [key, (latest?.[key] ?? []).join("\n")])) as Record<Field, string>);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const body = Object.fromEntries(FIELDS.map(({ key }) => [key, toLines(values[key])])) as Required<BrainstormBody>;
    const bad = FIELDS.find(({ key }) => body[key].length > 10 || body[key].some((line) => line.length > 300));
    if (bad) { setMessage({ tone: "error", text: `${bad.label}: at most 10 lines of up to 300 characters.` }); return; }
    setBusy(true);
    setMessage(null);
    try {
      onSaved(await api.addBrainstormVersion(brainstorm.id, body, latest?.number ?? 0));
    } catch (problem) {
      const error = asApiError(problem);
      setMessage(failure(error, "Nothing was saved."));
      if (error.code === "version_mismatch") onStale();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4">
      {FIELDS.map(({ key, label }, n) => (
        <TextAreaField key={key} label={label} value={values[key]} hint="One idea per line, up to 10." data-autofocus={n === 0 || undefined}
          onChange={(e) => setValues({ ...values, [key]: e.target.value })} />
      ))}
      <Status message={message} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" busy={busy}>Save as new version</Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

export function BrainstormWorkspace({ brainstorm, refresh, onChange, onDeleted }: {
  brainstorm: Brainstorm; refresh: () => Promise<void>; onChange: (b: Brainstorm) => void; onDeleted: () => void;
}) {
  const api = useApi();
  const versions = [...brainstorm.versions].sort((a, b) => b.number - a.number);
  const latest = versions[0] ?? null;
  const [shownId, setShownId] = useState<string | null>(null);
  const shown = versions.find((v) => v.id === shownId) ?? latest;
  const [dialog, setDialog] = useState<"version" | "plan" | "delete" | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const available = brainstorm.items.filter((i) => i.available).map((i) => i.item_id);

  async function remove() {
    if (!api || busy) return;
    setBusy(true);
    try {
      await api.deleteBrainstorm(brainstorm.id);
      setDialog(null);
      onDeleted();
    } catch (problem) {
      setDialog(null);
      setMessage(failure(asApiError(problem), "Nothing was deleted."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <p className="text-sm text-ink-3">Brainstorm</p>
        <h1 className="bidi-isolate font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{brainstorm.question}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="warn">Speculative</Badge>
          <span className="text-sm text-ink-3">Created {formatDateTime(brainstorm.created_at)}</span>
        </div>
        <p className="text-base text-warn" data-testid="speculative-note">Speculative: these are ideas to weigh, not facts, findings or advice.</p>
      </header>
      <Status message={message} onReload={() => void refresh()} />
      <div className="grid gap-8 xl:grid-cols-5">
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-3">
          <Card aria-labelledby="ideas-heading" className="flex flex-col gap-4" data-brainstorm-version={shown?.number ?? "none"}>
            <SectionTitle id="ideas-heading">{shown ? `Ideas, version ${shown.number}` : "Ideas"}</SectionTitle>
            {versions.length > 1 ? (
              <div className="max-w-md">
                <SelectField label="Show version" value={shown?.id ?? ""} onChange={(e) => setShownId(e.target.value)}
                  options={versions.map((v): [string, string] => [v.id, [`Version ${v.number}`, v.author === "model" ? "model draft" : "yours",
                    v.fake ? "fake/offline" : null].filter(Boolean).join(" · ")])} />
              </div>
            ) : null}
            {shown ? (
              <>
                <div className="flex flex-wrap gap-2">
                  {shown.author === "model" ? <Badge tone="accent">Model draft</Badge> : <Badge tone="success">Your ideas</Badge>}
                  {shown.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
                </div>
                {FIELDS.map(({ key, label }) => <LineList key={key} title={label} items={shown[key]} empty="None noted." />)}
              </>
            ) : <p className="text-base text-ink-2">No ideas written yet.</p>}
            <div className="flex flex-wrap gap-3">
              <Button onClick={() => setDialog("version")}>Write a new version…</Button>
              <Button onClick={() => setDialog("plan")}>Make a plan from this…</Button>
              <Button variant="ghost" onClick={() => setDialog("delete")}>Delete brainstorm…</Button>
            </div>
          </Card>
          <Card aria-labelledby="chosen-heading" className="flex flex-col gap-2">
            <SectionTitle id="chosen-heading">Saved items you chose</SectionTitle>
            <ul className="flex flex-col gap-2">
              {brainstorm.items.map((item, n) => (
                <li key={item.item_id} className="flex flex-wrap items-center gap-2">
                  {item.available ? <Link href={`/items/${item.item_id}`} prefetch={false} className={LINK}>Item {n + 1}</Link>
                    : <span className="text-base text-ink-2">Item {n + 1}</span>}
                  {item.available ? null : <Badge tone="warn">No longer in your library</Badge>}
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-2">
          <DraftsPanel kind="brainstorm" parentId={brainstorm.id} expectedVersion={latest?.number ?? 0} onAdopted={() => void refresh()} onStale={() => void refresh()} />
        </div>
      </div>
      <Dialog open={dialog === "version"} onClose={() => setDialog(null)} title="New brainstorm version" variant="sheet"
        description="Saving adds a version written by you. Earlier versions are kept.">
        {dialog === "version" ? (
          <VersionForm brainstorm={brainstorm} onCancel={() => setDialog(null)} onStale={() => void refresh()} onSaved={(next) => {
            onChange(next);
            setShownId(null);
            setDialog(null);
            setMessage({ tone: "ok", text: "Saved as a new version." });
          }} />
        ) : null}
      </Dialog>
      <Dialog open={dialog === "plan"} onClose={() => setDialog(null)} title="Plan from this brainstorm" variant="sheet"
        description={`The plan refers to the ${available.length === 1 ? "saved item" : `${available.length} saved items`} you chose. You write its goal and steps.`}>
        {dialog === "plan" ? <NewPlanForm brainstormId={brainstorm.id} references={available} onCancel={() => setDialog(null)} /> : null}
      </Dialog>
      <Dialog open={dialog === "delete"} onClose={() => setDialog(null)} title="Delete this brainstorm?"
        description="Its versions and drafts are deleted. Plans made from it are kept.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={() => void remove()}>Delete brainstorm</Button>
          <Button data-autofocus onClick={() => setDialog(null)}>Keep it</Button>
        </div>
      </Dialog>
    </div>
  );
}
