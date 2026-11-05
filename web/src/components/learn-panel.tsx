"use client";
// Learn: a ChatGPT-like conversation about one saved post or starred repository, answered by a real model
// (Sarvam) on the server. No form, policy or worker: type a question (or pick a starter) and the answer streams
// in. The server keeps answering if the page closes; reopening the page follows the same answer. Failed, stopped
// and cut-off answers keep their honest state, and the allowance shows what has been charged. A repository
// answer lists exactly what it was given: the README revision and any source files (path at a commit). Saved
// context (S4): other saved things a relevance check found useful are cited as chips; one-tap follow-ups sit under
// the latest complete answer.
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { LearnConversation, LearnEvent, LearnMessage, LearnSourceRef } from "@/lib/api/types";
import { useAnswerStream } from "@/lib/answer-stream";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { AnswerView, REASONS, REFUSALS, SETUP, TONE, rupees, type Notice } from "./answer-parts";
import { Dialog } from "./dialog";
import { Badge, Button, Card, SectionTitle, Skeleton } from "./ui";

type Kind = "post" | "repo";
const STARTERS: Record<Kind, string[]> = {
  post: ["Explain this post simply", "What are the key ideas here?", "Why does this matter?", "Give me a concrete example"],
  repo: ["What does this repository do?", "How do I get started with it?", "How is the code organized?", "When would I use it?"],
};
const SAVED_CONTEXT = "A relevance check may also send excerpts of other things you saved (and your notes on them) when they help; the chips under an answer show exactly which.";
const WORDS: Record<Kind, { noun: string; intro: string; earlier: string; quotes: string }> = {
  post: {
    noun: "post",
    intro: `Ask anything about this post. Answers say “The post says” for what comes from the post and “Beyond the post” for general explanation. Your question and this post's text, author, date, links and your note on it go to Sarvam. ${SAVED_CONTEXT}`,
    earlier: "From an earlier version of this post", quotes: "not found in the post",
  },
  repo: {
    noun: "repository",
    intro: `Ask anything about this repository. Answers say “The README says” or name the file for what comes from the repository, and “Beyond the repository” for general explanation. For a question about the code, up to 3 relevant public source files are read from GitHub at its current commit, and every answer lists exactly what it read. Your question, this repository's details, README, those files and your note on it go to Sarvam. ${SAVED_CONTEXT}`,
    earlier: "From an earlier version of this repository", quotes: "not found in the README or files read",
  },
};

/** One-tap follow-ups under the latest complete answer (plan 7.1). */
const FOLLOW_UPS: [string, string][] = [
  ["Explain more simply", "Explain that more simply, in plain words."],
  ["Give an example", "Give me one concrete example of that."],
  ["Show as a diagram", "Show that as a diagram: one ```graph block with the main parts and how they connect, then one sentence on how to read it."],
];

export default function LearnPanel({ item, kind = "post", repoUrl }: { item: { id: string }; kind?: Kind; repoUrl?: string }) {
  const words = WORDS[kind];
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [data, setData] = useState<LearnConversation | null>(null);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [researching, setResearching] = useState(false);
  const listRef = useRef<HTMLOListElement>(null);

  const load = useCallback(async () => {
    if (!api) throw new Error("no client");
    const fresh = await api.getLearn(item.id);
    setData(fresh);
    return fresh.messages;
  }, [api, item.id]);
  const stream = useAnswerStream<LearnMessage, LearnEvent>({
    view: api ? item.id : null,
    load,
    followAnswer: (answerId) => (onEvent, signal) => api!.followLearnAnswer(answerId, onEvent, signal),
    onEvent: (event) => {
      if (event.type !== "done") return;
      if (event.budget) setData((current) => (current ? { ...current, budget: event.budget! } : current));
      const state = event.answer?.state;
      setNotice(state === "complete" ? { tone: "ok", text: "Answer ready." }
        : { tone: "warn", text: REASONS[event.answer?.reason ?? ""] ?? "The answer did not finish." });
    },
  });
  const { busy } = stream;
  const messages = stream.messages ?? [];

  useEffect(() => {
    const list = listRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [stream.messages]);

  async function send(text: string) {
    const question = text.trim();
    if (!api || busy || !question) return;
    setDraft("");
    setNotice({ tone: "ok", text: "Thinking…" });
    const error = await stream.run((onEvent, signal) => api.askLearn(item.id, question, onEvent, signal));
    if (error) refused(error.code, question);
  }

  async function continueAnswer(answerId: string) {
    if (!api || busy) return;
    setNotice({ tone: "ok", text: "Continuing…" });
    const error = await stream.run((onEvent, signal) => api.continueLearn(answerId, onEvent, signal));
    if (error) refused(error.code);
  }

  function refused(code: string, restore?: string) {
    if (restore !== undefined) setDraft(restore);   // nothing was sent: keep the question for another try
    setNotice({ tone: "error", text: REFUSALS[code] ?? "Not sent. Try again." });
    if (code.startsWith("learn_") || ["budget_exhausted", "invalid_state", "stale_input"].includes(code)) void stream.reload();
  }

  async function stop() {
    const running = messages.find((m) => m.state === "streaming");
    if (!api || !running) return;
    try {
      await api.stopLearnAnswer(running.id);
    } catch {
      setNotice({ tone: "error", text: "Could not stop the answer. It will finish on its own." });
    }
  }

  async function clear() {
    if (!api) return;
    setConfirmClear(false);
    try {
      await api.clearLearn(item.id);
      setNotice({ tone: "ok", text: "Conversation cleared. Charges already made stay in the allowance." });
    } catch (failure) {
      setNotice({ tone: "error", text: REFUSALS[asApiError(failure).code] ?? "The conversation was not cleared. Try again." });
    }
    await stream.reload();
  }

  /** Research this: records the question as a research session about this item and opens Research this there. */
  async function research(question: string) {
    if (!api || researching) return;
    const text = `Research: ${question}`.slice(0, 1000);
    setResearching(true);
    try {
      const session = await api.createResearch({ question: text, anchor_item_id: item.id, client_operation_id: operation.keyFor(`${item.id}:${text}`) });
      operation.settle();
      router.push(`/research/${session.id}?investigate=1`);
    } catch (failure) {
      const error = asApiError(failure);
      if (!outcomeUnknown(error)) operation.settle();
      setNotice({ tone: "error", text: `Research was not started. Try again. (${error.code})` });
      setResearching(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
  }

  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send(draft);
    }
  }

  const running = messages.find((m) => m.state === "streaming");
  const lastAnswer = messages.map((m) => m.role).lastIndexOf("assistant");   // only the last answer can be continued
  const setup = data?.setup;
  const budget = data?.budget;
  const loaded = data && stream.messages;

  return (
    <Card id="learn" aria-labelledby="learn-heading" className="flex flex-col gap-4" data-learn-state={running ? "streaming" : busy ? "busy" : "idle"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionTitle id="learn-heading">Learn</SectionTitle>
        {messages.length && !running ? <Button variant="ghost" onClick={() => setConfirmClear(true)}>Clear conversation…</Button> : null}
      </div>
      {!loaded ? (stream.loadFailed ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Learn could not be loaded.</p>
          <Button onClick={() => void stream.reload()}>Try again</Button>
        </div>
      ) : <Skeleton className="h-72" />) : (
        <>
          <p className="text-sm text-ink-2">{words.intro} Model: {data.setup.model}.</p>
          {setup && !setup.ready ? (
            <div role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink" data-testid="learn-setup">
              <p className="font-semibold">Learn is not set up yet. Nothing will be sent.</p>
              <p>{SETUP[setup.issue ?? ""] ?? "Learn is unavailable."}</p>
            </div>
          ) : null}
          {messages.length ? (
            <ol ref={listRef} aria-label="Learn conversation" className="flex max-h-144 flex-col gap-3 overflow-y-auto pr-1">
              {messages.map((m, index) => {
                const question = messages[index - 1]?.role === "user" ? messages[index - 1]!.content : null;
                return (
                  <li key={m.id} data-role={m.role} data-state={m.state}
                    className={m.role === "user" ? "self-end rounded-lg bg-accent-soft px-4 py-2 text-base text-ink sm:max-w-xl" : "flex flex-col gap-2 rounded-lg border border-line p-4"}>
                    {m.role === "user" ? (
                      <p dir="auto" className="bidi-isolate whitespace-pre-wrap wrap-anywhere">{m.content}</p>
                    ) : (
                      <AnswerView message={m} busy={busy} quotes={words.quotes} question={question}
                        badges={m.revision_id && data.current_revision_id && m.revision_id !== data.current_revision_id ? <Badge tone="warn">{words.earlier}</Badge> : null}
                        continuable={index === lastAnswer && (m.state === "interrupted" || m.state === "failed") && !!m.content.trim()
                          && m.revision_id === data.current_revision_id}
                        onRetry={(q) => void send(q)} onContinue={() => void continueAnswer(m.id)}>
                        <Sources sources={m.sources ?? []} repoUrl={repoUrl} />
                        {index === lastAnswer && index === messages.length - 1 && m.state === "complete" && !running ? (
                          <div className="flex flex-wrap gap-2" role="group" aria-label="Follow-up questions" data-testid="learn-follow-ups">
                            {FOLLOW_UPS.map(([label, text]) => <Button key={label} busy={busy} onClick={() => void send(text)}>{label}</Button>)}
                            <Button busy={busy || researching} onClick={() => void research(question ?? `this ${words.noun}`)}>Research this</Button>
                          </div>
                        ) : null}
                      </AnswerView>
                    )}
                  </li>
                );
              })}
            </ol>
          ) : setup?.ready ? (
            <div className="flex flex-wrap gap-2" role="group" aria-label="Starter questions">
              {STARTERS[kind].map((starter) => (
                <Button key={starter} busy={busy} onClick={() => void send(starter)}>{starter}</Button>
              ))}
            </div>
          ) : null}
          <form onSubmit={submit} className="flex flex-col gap-2">
            <label htmlFor="learn-question" className="text-base font-medium text-ink">Your question</label>
            <textarea id="learn-question" value={draft} maxLength={2000} rows={3} onChange={(e) => setDraft(e.target.value)} onKeyDown={keyDown}
              placeholder={messages.length ? "Ask a follow-up…" : `Ask anything about this ${words.noun}…`}
              className="w-full rounded-md border border-control bg-surface px-3 py-2 text-base text-ink placeholder:text-ink-3" />
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" variant="primary" busy={busy || !!running}>Ask</Button>
              {running ? <Button onClick={() => void stop()}>Stop answer</Button> : null}
              <span className="text-sm text-ink-3">Enter sends · Shift+Enter adds a line</span>
            </div>
          </form>
          {budget ? (
            <p className="text-sm text-ink-3" data-testid="learn-budget">
              Learn allowance: {rupees(budget.spent_micros + budget.reserved_micros)} of {rupees(budget.cap_micros)} used · {budget.requests} of {budget.request_cap} requests
            </p>
          ) : null}
        </>
      )}
      <div role="status" aria-live="polite">
        {notice ? <p className={`text-base ${TONE[notice.tone]}`}>{notice.text}</p> : null}
      </div>
      <Dialog open={confirmClear} onClose={() => setConfirmClear(false)} title="Clear this conversation?"
        description={`Every question and answer about this ${words.noun} is deleted. Charges already made stay in the allowance.`}>
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" onClick={() => void clear()}>Clear conversation</Button>
          <Button data-autofocus onClick={() => setConfirmClear(false)}>Keep it</Button>
        </div>
      </Dialog>
    </Card>
  );
}

/** Exactly what a repository answer was given; a file links to that file at that commit on GitHub. */
function Sources({ sources, repoUrl }: { sources: LearnSourceRef[]; repoUrl?: string }) {
  if (!sources.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-3" data-testid="learn-sources">
      <span>Read for this answer:</span>
      {sources.map((s, n) => s.kind === "readme" ? (
        <span key={n}>{s.path ?? "README"} (saved README)</span>
      ) : repoUrl && s.path ? (
        <a key={n} href={`${repoUrl}/blob/${s.ref}/${s.path.split("/").map(encodeURIComponent).join("/")}`} target="_blank" rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center font-mono text-accent-strong underline underline-offset-2 wrap-anywhere">
          {s.path} @ {s.ref.slice(0, 7)}
        </a>
      ) : <span key={n} className="font-mono">{s.path} @ {s.ref.slice(0, 7)}</span>)}
    </div>
  );
}
