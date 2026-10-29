"use client";
// Topic rename, merge and removal (plan M2; invariant I3). Every change is versioned (If-Match) and only
// changes topic membership: no source text is touched. Merge and removal show the affected item count first.
import { useEffect, useState, type FormEvent } from "react";
import type { ApiError } from "@/lib/api/client";
import { asApiError, useApi } from "@/lib/api/provider";
import type { Topic, TopicEntry } from "@/lib/api/types";
import { plural } from "@/lib/format";
import { Dialog } from "./dialog";
import { Button, Card, SectionTitle, SelectField, TextField } from "./ui";

type Message = { tone: "ok" | "conflict" | "error"; text: string };

function failure(error: ApiError, action: string): Message {
  if (error.code === "version_mismatch") return { tone: "conflict", text: "This topic changed elsewhere. Reload to see the latest before trying again." };
  if (error.code === "topic_exists") return { tone: "error", text: "Another topic already has that name. Merge into it instead." };
  if (error.code === "not_found") return { tone: "error", text: "This topic no longer exists." };
  return { tone: "error", text: `The topic was not ${action}. Try again.` };
}

export function TopicEditor({ topic, onRenamed, onMerged, onDeleted }: {
  topic: Topic; onRenamed: (topic: Topic) => void; onMerged: (target: Topic, affected: number) => void; onDeleted: (affected: number) => void;
}) {
  const api = useApi();
  const [name, setName] = useState(topic.name);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<"merge" | "delete" | null>(null);
  const [targets, setTargets] = useState<TopicEntry[] | null>(null);
  const [target, setTarget] = useState("");
  const [preview, setPreview] = useState<{ key: string; affected: number } | null>(null);

  // Opening a dialog loads what it needs: merge targets, then a preview of the affected items.
  useEffect(() => {
    if (!api || dialog !== "merge") return;
    let live = true;
    api.listTopics().then((page) => { if (live) setTargets(page.topics.filter((t) => t.id !== topic.id)); },
      (e: unknown) => { if (live) { setDialog(null); setMessage(failure(asApiError(e), "merged")); } });
    return () => { live = false; };
  }, [api, dialog, topic.id]);

  const previewKey = dialog === "delete" ? "delete" : dialog === "merge" && target ? `merge:${target}` : "";
  useEffect(() => {
    if (!api || !previewKey) return;
    let live = true;
    const request = previewKey === "delete" ? api.deleteTopic(topic.id, topic.version, true) : api.mergeTopic(topic.id, target, topic.version, true);
    request.then((result) => { if (live) setPreview({ key: previewKey, affected: result.affected_items }); },
      (e: unknown) => { if (live) { setDialog(null); setMessage(failure(asApiError(e), previewKey === "delete" ? "removed" : "merged")); } });
    return () => { live = false; };
  }, [api, previewKey, target, topic.id, topic.version]);
  const affected = preview?.key === previewKey ? preview.affected : null;

  async function rename(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const trimmed = name.trim();
    if (!trimmed || trimmed === topic.name) return;
    setBusy(true);
    setMessage(null);
    try {
      const renamed = await api.renameTopic(topic.id, trimmed.slice(0, 40), topic.version);
      onRenamed(renamed);
      setMessage({ tone: "ok", text: "Topic renamed. Your items keep it under the new name." });
    } catch (e) {
      setMessage(failure(asApiError(e), "renamed"));
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!api || busy || affected === null) return;
    setBusy(true);
    try {
      if (dialog === "delete") {
        const result = await api.deleteTopic(topic.id, topic.version, false);
        onDeleted(result.affected_items);
      } else {
        const result = await api.mergeTopic(topic.id, target, topic.version, false);
        if (result.target) onMerged(result.target, result.affected_items);
      }
    } catch (e) {
      setMessage(failure(asApiError(e), dialog === "delete" ? "removed" : "merged"));
    } finally {
      setBusy(false);
      setDialog(null);
    }
  }

  const close = () => { setDialog(null); setTarget(""); };
  const targetName = targets?.find((t) => t.id === target)?.name;
  return (
    <Card aria-labelledby="topic-edit-heading" className="flex flex-col gap-4">
      <SectionTitle id="topic-edit-heading">Manage this topic</SectionTitle>
      <form onSubmit={rename} className="flex flex-col gap-3">
        <TextField label="Topic name" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} hint="Renaming keeps every item in this topic." />
        <Button type="submit" busy={busy} className="self-start">Rename</Button>
      </form>
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => { setTargets(null); setDialog("merge"); }}>Merge into another topic…</Button>
        <Button variant="ghost" onClick={() => setDialog("delete")}>Remove topic…</Button>
      </div>
      <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
        {message ? <p className={`text-base ${message.tone === "ok" ? "text-success" : message.tone === "conflict" ? "text-warn" : "text-danger"}`}>{message.text}</p> : null}
        {message?.tone === "conflict" ? <Button onClick={() => window.location.reload()}>Reload topic</Button> : null}
      </div>

      <Dialog open={dialog === "merge"} onClose={close} title="Merge topic"
        description={`Items with “${topic.name}” move to the topic you choose. No item or source text is deleted.`}>
        <div className="flex flex-col gap-4">
          {targets === null ? <p className="text-base text-ink-2">Loading topics…</p>
            : targets.length === 0 ? <p className="text-base text-ink-2">There is no other topic to merge into.</p>
            : <SelectField label="Merge into" value={target} data-autofocus onChange={(e) => setTarget(e.target.value)}
                options={[["", "Choose a topic"], ...targets.map((t): [string, string] => [t.id, t.name])]} />}
          <div role="status" aria-live="polite">
            {target && affected !== null ? <p className="text-base text-ink-2">{plural(affected, "item")} will move to “{targetName}”.</p> : null}
          </div>
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" busy={busy} disabled={!target || affected === null} onClick={confirm}>Merge topics</Button>
            <Button onClick={close}>Cancel</Button>
          </div>
        </div>
      </Dialog>

      <Dialog open={dialog === "delete"} onClose={close} title="Remove this topic?"
        description="The topic is removed from your items and will not be suggested again. The items themselves are kept.">
        <div className="flex flex-col gap-4">
          <div role="status" aria-live="polite">
            <p className="text-base text-ink-2">{affected === null ? "Counting affected items…" : `${plural(affected, "item")} will lose this topic.`}</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button variant="danger" busy={busy || affected === null} onClick={confirm}>Remove topic</Button>
            <Button data-autofocus onClick={close}>Keep it</Button>
          </div>
        </div>
      </Dialog>
    </Card>
  );
}
