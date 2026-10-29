"use client";
// Research index (plan M5/M6): sessions start only when the person asks. Starting one records the question
// and nothing else: no search, fetch, disclosure or save happens until a matching permission is granted.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ResearchList } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { InboxIcon } from "./icons";
import { ErrorState } from "./states";
import { Badge, Button, Card, LiveStatus, PageHeader, SectionTitle, Skeleton, StatePanel, TextAreaField } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";

function NewResearch() {
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [question, setQuestion] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const text = question.trim();
    if (!text) { setMessage({ tone: "error", text: "Write the question you want to research." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const session = await api.createResearch({ question: text, client_operation_id: operation.keyFor(text) });
      operation.settle();
      router.push(`/research/${session.id}`);
    } catch (problem) {
      const error = asApiError(problem);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: `We could not confirm whether it started. Start it again: it will not be duplicated. (${error.code})` });
      else { operation.settle(); setMessage(failure(error, "Nothing was started.")); }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="new-research-heading" className="flex flex-col gap-4">
      <SectionTitle id="new-research-heading">Start research</SectionTitle>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <TextAreaField label="Research question" value={question} maxLength={1000} onChange={(e) => setQuestion(e.target.value)}
          hint="Up to 1,000 characters. Starting only records the question." />
        <Status message={message} />
        <Button type="submit" variant="primary" busy={busy} className="self-start">Start research</Button>
      </form>
    </Card>
  );
}

export function ResearchIndex() {
  const [sessions, reload] = useResource<ResearchList>((c) => c.listResearch(), []);
  const list = sessions.status === "ready" ? sessions.data.sessions : null;
  const uiState = sessions.status === "error" ? "error" : !list ? "loading" : list.length ? "ready" : "empty";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Research" description={<>
        Research happens only when you ask. Nothing is searched, fetched, sent to a model or saved until you grant a permission
        for that exact question and address.{" "}
        <Link href="/plans" prefetch={false} className={LINK}>Plans and brainstorms</Link>
      </>} />
      {sessions.status === "error" ? <ErrorState error={sessions.error} onRetry={reload} /> : (
        <div className="grid gap-8 xl:grid-cols-5">
          <section aria-labelledby="research-list-heading" className="flex min-w-0 flex-col gap-4 xl:col-span-3">
            <SectionTitle id="research-list-heading">Your research</SectionTitle>
            {!list ? (
              <>
                <LiveStatus>Loading research…</LiveStatus>
                {Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-20" />)}
              </>
            ) : !list.length ? (
              <StatePanel icon={<InboxIcon />} title="No research yet">Start with a question. Nothing else happens until you allow it.</StatePanel>
            ) : (
              <ul className="flex flex-col gap-3" aria-label="Research sessions">
                {list.map((session) => (
                  <li key={session.id}>
                    <Link href={`/research/${session.id}`} prefetch={false}
                      className="flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md">
                      <span dir="auto" className="bidi-isolate font-semibold text-ink wrap-anywhere">{session.question}</span>
                      <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                        <Badge tone={session.state === "open" ? "accent" : "neutral"}>{session.state === "open" ? "Open" : "Closed"}</Badge>
                        <span>Updated {formatDateTime(session.updated_at)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <div className="flex min-w-0 flex-col gap-6 xl:col-span-2"><NewResearch /></div>
        </div>
      )}
    </div>
  );
}
