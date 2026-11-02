"use client";
// Learn: a ChatGPT-like conversation about one saved post or starred repository, answered by a real model
// (Sarvam) on the server. No form, policy or worker: type a question (or pick a starter) and the answer streams
// in. The server keeps answering if the page closes; reopening the page follows the same answer. Failed, stopped
// and cut-off answers keep their honest state, and the allowance shows what has been charged. A repository
// answer lists exactly what it was given: the README revision and any source files (path at a commit).
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { LearnConversation, LearnEvent, LearnMessage, LearnSourceRef } from "@/lib/api/types";
import { formatMicros } from "@/lib/format";
import { Dialog } from "./dialog";
import { MarkdownText } from "./markdown-text";
import { Badge, Button, Card, SectionTitle, Skeleton } from "./ui";

type Kind = "post" | "repo";
const STARTERS: Record<Kind, string[]> = {
  post: ["Explain this post simply", "What are the key ideas here?", "Why does this matter?", "Give me a concrete example"],
  repo: ["What does this repository do?", "How do I get started with it?", "How is the code organized?", "When would I use it?"],
};
const WORDS: Record<Kind, { noun: string; intro: string; earlier: string; quotes: string }> = {
  post: {
    noun: "post",
    intro: "Ask anything about this post. Answers say “The post says” for what comes from the post and “Beyond the post” for general explanation. Your question and this post's text, author, date and links go to Sarvam; your notes and other posts do not.",
    earlier: "From an earlier version of this post", quotes: "not found in the post",
  },
  repo: {
    noun: "repository",
    intro: "Ask anything about this repository. Answers say “The README says” or name the file for what comes from the repository, and “Beyond the repository” for general explanation. For a question about the code, up to 3 relevant public source files are read from GitHub at its current commit, and every answer lists exactly what it read. Your question, this repository's details, README and those files go to Sarvam; your notes and other items do not.",
    earlier: "From an earlier version of this repository", quotes: "not found in the README or files read",
  },
};

/** Why an answer is not complete. Every reason is a fixed server code. */
const REASONS: Record<string, string> = {
  output_limit: "This answer reached its maximum length for now. Continue to get the rest.",
  budget_exhausted: "The Learn allowance ran out while answering. The part shown arrived.",
  stopped_by_you: "You stopped this answer.",
  timed_out: "This answer took too long and was stopped.",
  app_restarted: "Chitragupta stopped before this answer finished.",
  incomplete_stream: "The connection to Sarvam ended before the answer finished.",
  content_filtered: "Sarvam's content filter stopped this answer.",
  provider_error: "Sarvam returned an error.",
  provider_auth_failed: "Sarvam rejected the API key. Nothing was charged.",
  provider_rate_limited: "Sarvam's rate limit or account quota was reached. Nothing was charged.",
  provider_rejected: "Sarvam refused the request. Nothing was charged.",
  provider_unreachable: "Sarvam could not be reached. Nothing was charged.",
  provider_connection_lost: "The connection to Sarvam was lost.",
  provider_bad_response: "Sarvam sent a response Chitragupta could not read.",
  empty_answer: "Sarvam returned an empty answer.",
  internal_error: "Something went wrong in Chitragupta.",
};

const SETUP: Record<string, string> = {
  learn_disabled: "Learn is turned off on this server. Start it without “--learn disabled”.",
  learn_key_missing: "Add your Sarvam API key to the local key file (see docs/learn.md). No restart is needed.",
  learn_retention_unconfirmed: "In Sarvam's dashboard, set data retention to “No retention” for Model APIs. Then add SARVAM_DATA_RETENTION=none to the local key file (see docs/learn.md).",
  learn_key_file_invalid: "The local key file could not be read. Check its format (see docs/learn.md).",
};

const REFUSALS: Record<string, string> = {
  ...SETUP,
  budget_exhausted: "Not sent: the Learn allowance (₹100 or 400 requests) is used up.",
  invalid_state: "Only the last unfinished answer can be continued.",
  stale_input: "The post changed since this answer. Ask again to use the current version.",
  answer_in_progress: "Not sent: wait for the current answer to finish, or stop it first.",
  context_too_large: "Not sent: this conversation is too long. Clear it and start again.",
  invalid_request: "Not sent: write a question of up to 2,000 characters.",
  not_found: "This item is no longer available.",
  rate_limited: "Not sent: too many requests in a minute. Wait a moment.",
};

type Notice = { tone: "ok" | "warn" | "error"; text: string };
const TONE = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

function rupees(micros: number): string {
  return `₹${formatMicros(micros, null)}`;
}

function upsert(messages: LearnMessage[], message: LearnMessage): LearnMessage[] {
  return messages.some((m) => m.id === message.id) ? messages.map((m) => (m.id === message.id ? message : m)) : [...messages, message];
}

export default function LearnPanel({ item, kind = "post", repoUrl }: { item: { id: string }; kind?: Kind; repoUrl?: string }) {
  const words = WORDS[kind];
  const api = useApi();
  const [data, setData] = useState<LearnConversation | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const listRef = useRef<HTMLOListElement>(null);
  const streaming = useRef<string | null>(null);   // the answer whose deltas are arriving
  const session = useRef(0);                       // bumps on unmount/item change: stale streams are ignored
  const unsaved = useRef(false);                   // a `done` without a saved answer: reread the history
  const abort = useRef<AbortController | null>(null);   // closes this page's streams when it goes away

  const handler = useCallback((token: number) => (event: LearnEvent) => {
    if (token !== session.current) return;
    if (event.type === "started" && event.answer) streaming.current = event.answer.id;
    setData((current) => {
      if (!current) return current;
      let messages = current.messages;
      if (event.type === "started") {
        if (event.question) messages = upsert(messages, event.question);
        if (event.answer) messages = upsert(messages, event.answer);
      } else if (event.type === "delta" && event.text) {
        const target = streaming.current;
        messages = messages.map((m) => (m.id === target ? { ...m, content: m.content + event.text } : m));
      } else if (event.type === "done" && event.answer) {
        messages = upsert(messages, event.answer);
      }
      return { ...current, messages, budget: event.type === "done" && event.budget ? event.budget : current.budget };
    });
    if (event.type === "done") {
      if (!event.answer) unsaved.current = true;
      const state = event.answer?.state;
      setNotice(state === "complete" ? { tone: "ok", text: "Answer ready." }
        : { tone: "warn", text: REASONS[event.answer?.reason ?? ""] ?? "The answer did not finish." });
    }
  }, []);

  const reload = useCallback(async (token: number) => {
    if (!api) return null;
    try {
      const fresh = await api.getLearn(item.id);
      if (token === session.current) { setData(fresh); setLoadFailed(false); }
      return fresh;
    } catch {
      if (token === session.current) setLoadFailed(true);
      return null;
    }
  }, [api, item.id]);

  /**
   * Follows a running answer until its `done` arrives, then rereads the history. A long answer can outlast one
   * proxied request (120 s), so the stream is reopened as often as needed within a fixed bound.
   */
  const follow = useCallback(async (answerId: string, token: number) => {
    if (!api) return;
    for (let attempt = 0; attempt < 10 && token === session.current; attempt++) {
      try {
        if (await api.followLearnAnswer(answerId, handler(token), abort.current?.signal)) {
          if (!unsaved.current) return;
          break;
        }
      } catch {
        break;
      }
    }
    unsaved.current = false;
    if (token === session.current) await reload(token);
  }, [api, handler, reload]);

  useEffect(() => {
    const token = ++session.current;
    const controller = new AbortController();
    abort.current = controller;
    void reload(token).then((fresh) => {
      const running = fresh?.messages.find((m) => m.state === "streaming");
      if (running && token === session.current) {
        setBusy(true);
        void follow(running.id, token).finally(() => { if (token === session.current) setBusy(false); });
      }
    });
    const invalidate = session;   // a counter, not a DOM node: ending this effect makes its streams stale
    return () => { invalidate.current = token + 1; controller.abort(); };
  }, [reload, follow]);

  useEffect(() => {
    const list = listRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [data?.messages]);

  /** Runs one answer stream (a new question or a continuation) to its end, reattaching if the connection drops. */
  async function run(start: (onEvent: (event: LearnEvent) => void, signal?: AbortSignal) => Promise<boolean>,
    status: string, restore?: string) {
    if (!api || busy) return;
    const token = session.current;
    setBusy(true);
    setNotice({ tone: "ok", text: status });
    streaming.current = null;
    unsaved.current = false;
    try {
      const finished = await start(handler(token), abort.current?.signal);
      if (token !== session.current) return;
      if (!finished && streaming.current) await follow(streaming.current, token);
      else if (unsaved.current) { unsaved.current = false; await reload(token); }
    } catch (failure) {
      const error = asApiError(failure);
      if (restore !== undefined) setDraft(restore);   // nothing was sent: keep the question for another try
      setNotice({ tone: "error", text: REFUSALS[error.code] ?? "Not sent. Try again." });
      if (error.code.startsWith("learn_") || ["budget_exhausted", "invalid_state", "stale_input"].includes(error.code)) {
        await reload(token);
      }
    } finally {
      if (token === session.current) setBusy(false);
    }
  }

  async function send(text: string) {
    const question = text.trim();
    if (!api || busy || !question) return;
    setDraft("");
    await run((onEvent, signal) => api.askLearn(item.id, question, onEvent, signal), "Thinking…", question);
  }

  async function continueAnswer(answerId: string) {
    if (!api) return;
    await run((onEvent, signal) => api.continueLearn(answerId, onEvent, signal), "Continuing…");
  }

  async function stop() {
    const running = data?.messages.find((m) => m.state === "streaming");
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
    await reload(session.current);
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

  const messages = data?.messages ?? [];
  const running = messages.find((m) => m.state === "streaming");
  const lastAnswer = messages.map((m) => m.role).lastIndexOf("assistant");   // only the last answer can be continued
  const setup = data?.setup;
  const budget = data?.budget;

  return (
    <Card id="learn" aria-labelledby="learn-heading" className="flex flex-col gap-4" data-learn-state={running ? "streaming" : busy ? "busy" : "idle"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionTitle id="learn-heading">Learn</SectionTitle>
        {messages.length && !running ? <Button variant="ghost" onClick={() => setConfirmClear(true)}>Clear conversation…</Button> : null}
      </div>
      {!data ? (loadFailed ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">Learn could not be loaded.</p>
          <Button onClick={() => void reload(session.current)}>Try again</Button>
        </div>
      ) : <Skeleton className="h-24" />) : (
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
              {messages.map((m, index) => (
                <li key={m.id} data-role={m.role} data-state={m.state}
                  className={m.role === "user" ? "self-end rounded-lg bg-accent-soft px-4 py-2 text-base text-ink sm:max-w-xl" : "flex flex-col gap-2 rounded-lg border border-line p-4"}>
                  {m.role === "user" ? (
                    <p dir="auto" className="bidi-isolate whitespace-pre-wrap wrap-anywhere">{m.content}</p>
                  ) : (
                    <AnswerView message={m} currentRevision={data.current_revision_id} busy={busy} words={words} repoUrl={repoUrl}
                      question={messages[index - 1]?.role === "user" ? messages[index - 1]!.content : null}
                      continuable={index === lastAnswer && (m.state === "interrupted" || m.state === "failed") && !!m.content.trim()
                        && m.revision_id === data.current_revision_id}
                      onRetry={(q) => void send(q)} onContinue={() => void continueAnswer(m.id)} />
                  )}
                </li>
              ))}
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

function AnswerView({ message: m, currentRevision, question, busy, continuable, onRetry, onContinue, words, repoUrl }: {
  message: LearnMessage; currentRevision: string | null; question: string | null; busy: boolean; continuable: boolean;
  onRetry: (question: string) => void; onContinue: () => void; words: (typeof WORDS)[Kind]; repoUrl?: string;
}) {
  const tokens = m.input_tokens !== null && m.output_tokens !== null ? `${m.input_tokens + m.output_tokens} tokens` : null;
  const parts = m.calls && m.calls > 1 ? ` · ${m.calls} parts` : "";
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
        <span className="font-semibold text-ink">Sarvam</span>
        {m.state === "streaming" ? <Badge tone="accent">{m.content ? "Answering…" : "Thinking…"}</Badge> : null}
        {m.state === "failed" ? <Badge tone="danger">Failed</Badge> : null}
        {m.state === "interrupted" ? <Badge tone="warn">Incomplete</Badge> : null}
        {m.revision_id && currentRevision && m.revision_id !== currentRevision ? <Badge tone="warn">{words.earlier}</Badge> : null}
        {m.unverified_quotes ? <Badge tone="warn">{m.unverified_quotes === 1 ? "1 quote" : `${m.unverified_quotes} quotes`} {words.quotes}</Badge> : null}
      </div>
      {m.content ? <MarkdownText text={m.content} /> : m.state === "streaming" ? <Skeleton className="h-6 w-2/3" /> : null}
      <Sources sources={m.sources ?? []} repoUrl={repoUrl} />
      {m.state === "failed" || m.state === "interrupted" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-warn">{REASONS[m.reason ?? ""] ?? "This answer did not finish."}{m.content && m.reason !== "budget_exhausted" ? " Only the part shown arrived." : ""}</p>
          {continuable ? <Button variant="secondary" busy={busy} onClick={onContinue}>Continue</Button> : null}
          {question ? <Button variant="ghost" busy={busy} onClick={() => onRetry(question)}>Ask again</Button> : null}
        </div>
      ) : null}
      {m.state !== "streaming" && m.cost_micros !== null ? (
        <p className="text-sm text-ink-3">
          {m.model}{tokens ? ` · ${tokens}` : ""}{parts} · {rupees(m.cost_micros)}
          {m.usage_source === "worst_case" ? " (charged at the maximum: actual usage unknown)" : m.usage_source === "not_sent" ? " (not charged)" : ""}
        </p>
      ) : null}
    </>
  );
}
