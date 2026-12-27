"use client";
// Ask My Library (S5): one question across everything saved (posts, starred repositories, research evidence and
// accepted reports, earlier answers). The answer streams in like Learn's and cites the saved things it used as chips.
// When nothing saved covers the question, the answer says so at ₹0 and offers a general answer, which is labelled
// as general knowledge and never presented as library content. Conversations are kept on the server.
import { useSearchParams } from "next/navigation";
import { useCallback, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { AskEvent, AskHome, AskMessage } from "@/lib/api/types";
import { useAnswerStream } from "@/lib/answer-stream";
import { formatDateTime } from "@/lib/format";
import { AnswerView, REASONS, REFUSALS, SETUP, TONE, rupees, useConversationScroll, type Notice } from "./answer-parts";
import { Dialog } from "./dialog";
import { ErrorState } from "./states";
import { Badge, Coin, Button, Card, LiveStatus, PageHeader, SectionTitle, Skeleton } from "./ui";

const STARTERS = ["What have I saved about caching?", "Which of my saved items disagree with each other?", "Summarise what I saved on databases"];

/** The fixed no-match answer: complete, no model call, no context (docs/ask.md step 3). */
export function isNoMatch(m: AskMessage): boolean {
  return m.role === "assistant" && m.state === "complete" && m.mode === "library" && m.calls === 0 && !m.provider && !m.context.length;
}

export function AskView() {
  const api = useApi();
  const [resource, reloadHome] = useResource<AskHome>((c) => c.getAsk(), []);
  const [fresh, setFresh] = useState<AskHome | null>(null);
  const home = fresh ?? (resource.status === "ready" ? resource.data : null);
  // `view` changes only when the person picks a conversation or starts a new one; a new conversation's id learned
  // from its first event is kept in `active` without reloading the view (which would close its stream).
  const [view, setView] = useState("new:0");
  const [active, setActive] = useState<string | null>(null);
  const activeRef = useRef<string | null>(null);
  // Search hands its words over in ?q=; they only prefill the question. Nothing is sent until the owner asks.
  const params = useSearchParams();
  const [draft, setDraft] = useState(() => (params.get("q") ?? "").slice(0, 2000));
  const [notice, setNotice] = useState<Notice | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  const refreshHome = useCallback(async () => {
    if (!api) return;
    try { setFresh(await api.getAsk()); } catch { /* the list stays as it was; the next action rereads it */ }
  }, [api]);

  const load = useCallback(async (): Promise<AskMessage[]> => {
    if (!api) throw new Error("no client");
    return view.startsWith("new:") ? [] : (await api.getAskConversation(view)).messages;
  }, [api, view]);
  const stream = useAnswerStream<AskMessage, AskEvent>({
    view: api ? view : null,
    load,
    followAnswer: (answerId) => (onEvent, signal) => api!.followAskAnswer(answerId, onEvent, signal),
    onEvent: (event) => {
      if (event.conversation_id && !activeRef.current) {
        activeRef.current = event.conversation_id;
        setActive(event.conversation_id);
      }
      if (event.type !== "done") return;
      if (event.budget) setFresh((current) => (current ? { ...current, budget: event.budget! } : current));
      const answer = event.answer;
      setNotice(!answer || answer.state === "complete"
        ? { tone: "ok", text: answer && isNoMatch(answer) ? "Nothing saved matched. Nothing was charged." : "Answer ready." }
        : { tone: "warn", text: REASONS[answer.reason ?? ""] ?? "The answer did not finish." });
    },
  });
  const { busy } = stream;
  const messages = stream.messages ?? [];

  const listRef = useConversationScroll<HTMLOListElement>(stream.messages);

  function open(id: string | null) {
    activeRef.current = id;
    setActive(id);
    setNotice(null);
    setView((current) => id ?? `new:${Number(current.startsWith("new:") ? current.slice(4) : 0) + 1}`);
  }

  async function send(text: string, general = false) {
    const question = text.trim();
    if (!api || busy || !question) return;
    if (!general) setDraft("");
    setNotice({ tone: "ok", text: general ? "Answering from general knowledge…" : "Searching your library…" });
    const error = await stream.run((onEvent, signal) =>
      api.askLibrary({ text: question, conversation_id: activeRef.current, general }, onEvent, signal));
    if (error) {
      if (!general) setDraft(question);   // nothing was sent: keep the question for another try
      setNotice({ tone: "error", text: REFUSALS[error.code] ?? `Not sent. Try again. (${error.code})` });
    }
    await refreshHome();
  }

  async function continueAnswer(answerId: string) {
    if (!api || busy) return;
    setNotice({ tone: "ok", text: "Continuing…" });
    const error = await stream.run((onEvent, signal) => api.continueAsk(answerId, onEvent, signal));
    if (error) setNotice({ tone: "error", text: REFUSALS[error.code] ?? "Not continued. Try again." });
  }

  async function stop() {
    const running = messages.find((m) => m.state === "streaming");
    if (!api || !running) return;
    try {
      await api.stopAskAnswer(running.id);
    } catch {
      setNotice({ tone: "error", text: "Could not stop the answer. It will finish on its own." });
    }
  }

  async function remove() {
    if (!api || !deleting) return;
    const id = deleting;
    setDeleting(null);
    try {
      await api.deleteAskConversation(id);
      if (id === active) open(null);
      setNotice({ tone: "ok", text: "Conversation deleted, with its answers. Charges already made stay in the allowance." });
    } catch (failure) {
      setNotice({ tone: "error", text: REFUSALS[asApiError(failure).code] ?? "The conversation was not deleted. Try again." });
    }
    await refreshHome();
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

  const uiState = resource.status === "error" && !fresh ? "error" : home ? "ready" : "loading";
  const running = messages.find((m) => m.state === "streaming");
  const lastAnswer = messages.map((m) => m.role).lastIndexOf("assistant");
  const conversations = home?.conversations ?? [];
  const deletingTitle = conversations.find((c) => c.id === deleting)?.title ?? "this conversation";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <PageHeader title="Ask my library" description={
        "One question across everything you saved: posts, starred repositories, research evidence and accepted reports, and earlier answers. "
        + "The answer cites what it used as chips. When nothing you saved covers the question, it says so instead of guessing."} />
      {uiState === "error" && resource.status === "error" ? <ErrorState error={resource.error} onRetry={reloadHome} />
        : !home ? (
          <>
            <LiveStatus>Loading Ask…</LiveStatus>
            <Skeleton className="h-72" />
          </>
        ) : (
          <div className="grid gap-8 xl:grid-cols-3">
            <Card aria-labelledby="ask-heading" className="flex min-w-0 flex-col gap-4 xl:col-span-2" data-ask-state={running ? "streaming" : busy ? "busy" : "idle"}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <SectionTitle id="ask-heading">{active ? conversations.find((c) => c.id === active)?.title ?? "Conversation" : "New question"}</SectionTitle>
                {active && !running ? <Button variant="ghost" onClick={() => open(null)}>New question</Button> : null}
              </div>
              <p className="text-sm text-ink-2">
                Your question, this conversation&apos;s earlier turns and the excerpts a relevance check keeps (with your note on each item, up to 500 characters) go to Sarvam in India.
                Typed titles, topics and anything not kept are never sent. Model: {home.setup.model}.
              </p>
              {!home.setup.ready ? (
                <div role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink" data-testid="ask-setup">
                  <p className="font-semibold">Ask is not set up yet. Nothing will be sent.</p>
                  <p>{SETUP[home.setup.issue ?? ""] ?? "Ask is unavailable."}</p>
                </div>
              ) : null}
              {!stream.messages ? (stream.loadFailed ? (
                <div className="flex flex-wrap items-center gap-3">
                  <p className="text-base text-danger">This conversation could not be loaded.</p>
                  <Button onClick={() => void stream.reload()}>Try again</Button>
                </div>
              ) : <Skeleton className="h-40" />) : messages.length ? (
                <ol ref={listRef} aria-label="Ask conversation" className="flex max-h-144 flex-col gap-3 overflow-y-auto pr-1">
                  {messages.map((m, index) => {
                    const question = messages[index - 1]?.role === "user" ? messages[index - 1]!.content : null;
                    return (
                      <li key={m.id} data-role={m.role} data-state={m.state} data-mode={m.mode ?? undefined}
                        className={m.role === "user" ? "self-end rounded-lg bg-accent-soft px-4 py-2 text-base text-ink sm:max-w-xl" : "flex flex-col gap-2 rounded-lg border border-line p-4"}>
                        {m.role === "user" ? (
                          <p dir="auto" className="bidi-isolate whitespace-pre-wrap wrap-anywhere">{m.content}</p>
                        ) : (
                          <AnswerView message={m} busy={busy} quotes="not found in the excerpts it was given" question={question}
                            checks={{ feature: "ask", messageId: m.id }}
                            badges={<>
                              {m.mode === "general" ? <Badge tone="accent">General knowledge, not from your library</Badge> : null}
                              {isNoMatch(m) ? <Badge>Nothing saved matched · ₹0</Badge> : null}
                              {m.unknown_citations ? <Badge tone="warn">{m.unknown_citations === 1 ? "1 citation" : `${m.unknown_citations} citations`} removed: named nothing it was given</Badge> : null}
                            </>}
                            continuable={index === lastAnswer && (m.state === "interrupted" || m.state === "failed") && !!m.content.trim()}
                            onRetry={(q) => void send(q)} onContinue={() => void continueAnswer(m.id)}>
                            {isNoMatch(m) && index === lastAnswer && question && !running ? (
                              <Button className="self-start" busy={busy} onClick={() => void send(question, true)}>Answer from general knowledge</Button>
                            ) : null}
                          </AnswerView>
                        )}
                      </li>
                    );
                  })}
                </ol>
              ) : home.setup.ready ? (
                <div className="flex flex-wrap gap-2" role="group" aria-label="Example questions">
                  {STARTERS.map((starter) => <Button key={starter} busy={busy} onClick={() => void send(starter)}>{starter}</Button>)}
                </div>
              ) : null}
              <form onSubmit={submit} className="flex flex-col gap-2">
                <label htmlFor="ask-question" className="text-base font-medium text-ink">Your question</label>
                <textarea id="ask-question" value={draft} maxLength={2000} rows={3} onChange={(e) => setDraft(e.target.value)} onKeyDown={keyDown}
                  placeholder={messages.length ? "Ask a follow-up…" : "Ask anything about what you saved…"}
                  className="w-full rounded-md border border-control bg-surface px-3 py-2 text-base text-ink placeholder:text-ink-3" />
                <div className="flex flex-wrap items-center gap-3">
                  <Button type="submit" variant="paid" busy={busy || !!running}><Coin />Ask</Button>
                  {running ? <Button onClick={() => void stop()}>Stop answer</Button> : null}
                  <span className="text-sm text-ink-3">Enter sends · Shift+Enter adds a line</span>
                </div>
              </form>
              <p className="text-sm text-ink-3" data-testid="ask-budget">
                Sarvam allowance this month (shared with Learn and Research): {rupees(home.budget.spent_micros + home.budget.reserved_micros)} of {rupees(home.budget.cap_micros)} used · {home.budget.requests} of {home.budget.request_cap} requests
              </p>
              <div role="status" aria-live="polite">
                {notice ? <p className={`text-base ${TONE[notice.tone]}`}>{notice.text}</p> : null}
              </div>
            </Card>
            <Card as="aside" aria-labelledby="ask-history-heading" className="flex min-w-0 flex-col gap-3">
              <SectionTitle id="ask-history-heading">Earlier questions</SectionTitle>
              {conversations.length ? (
                <ul className="flex flex-col gap-2" aria-label="Ask conversations">
                  {conversations.map((c) => (
                    <li key={c.id} className="flex items-start justify-between gap-2" data-current={c.id === active || undefined}>
                      <button type="button" onClick={() => open(c.id)} aria-current={c.id === active ? "true" : undefined}
                        className={`flex min-h-11 min-w-0 flex-1 flex-col items-start justify-center rounded-md px-3 py-1 text-left hover:bg-subtle ${c.id === active ? "bg-accent-soft" : ""}`}>
                        <span dir="auto" className="bidi-isolate text-base font-medium text-ink wrap-anywhere">{c.title}</span>
                        <span className="text-sm text-ink-3">{formatDateTime(c.updated_at)}</span>
                      </button>
                      <Button variant="ghost" aria-label={`Delete conversation: ${c.title}`} onClick={() => setDeleting(c.id)}>Delete…</Button>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-base text-ink-2">No conversations yet.</p>}
            </Card>
          </div>
        )}
      <Dialog open={deleting !== null} onClose={() => setDeleting(null)} title="Delete this conversation?"
        description={`“${deletingTitle}”: its questions, answers and the context they recorded are deleted. Charges already made stay in the allowance.`}>
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" onClick={() => void remove()}>Delete conversation</Button>
          <Button data-autofocus onClick={() => setDeleting(null)}>Keep it</Button>
        </div>
      </Dialog>
    </div>
  );
}
