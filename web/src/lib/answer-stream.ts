"use client";
// Streamed answers shared by Learn (one saved post) and Ask My Library (S5). The server keeps answering if the page
// closes; this hook shows one view's messages, follows an answer that is still running when the view opens, and
// runs a new question or continuation to its end, reattaching when one proxied request ends before `done`.
// Streams of a view that was left (another conversation, another item, unmount) are ignored and closed.
import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiError } from "./api/client";
import { asApiError } from "./api/provider";

export type AnswerState = "complete" | "streaming" | "failed" | "interrupted";
export interface StreamMessage { id: string; role: "user" | "assistant"; state: AnswerState; content: string }
export interface StreamEvent<M> { type: "started" | "delta" | "ping" | "done"; text: string | null; question: M | null; answer: M | null }
export type Listen<E> = (onEvent: (event: E) => void, signal?: AbortSignal) => Promise<boolean>;

export function upsert<M extends { id: string }>(messages: M[], message: M): M[] {
  return messages.some((m) => m.id === message.id) ? messages.map((m) => (m.id === message.id ? message : m)) : [...messages, message];
}

export function useAnswerStream<M extends StreamMessage, E extends StreamEvent<M>>({ view, load, followAnswer, onEvent }: {
  /** What is shown (an item, a conversation); changing it ends this page's streams for the previous one. */
  view: string | null;
  /** Rereads the view's messages (the caller may keep anything else it returns); rejects when it failed. */
  load: () => Promise<M[]>;
  followAnswer: (answerId: string) => Listen<E>;
  /** Every event of the current view, after its messages were updated. */
  onEvent?: (event: E) => void;
}) {
  // Keyed by view, so a new view reads as loading without resetting state inside the effect.
  const [shown, setShown] = useState<{ view: string | null; messages: M[] | null; failed: boolean }>({ view: null, messages: null, failed: false });
  const current = useRef<string | null>(null);
  const [busyView, setBusyView] = useState<string | null>(null);   // the view whose answer is in flight
  const latest = useRef({ load, followAnswer, onEvent });
  useEffect(() => { latest.current = { load, followAnswer, onEvent }; });
  const streaming = useRef<string | null>(null);   // the answer whose deltas are arriving
  const session = useRef(0);                       // bumps when the view changes: stale streams are ignored
  const unsaved = useRef(false);                   // a `done` without a saved answer: reread the history
  const abort = useRef<AbortController | null>(null);

  const handler = useCallback((token: number) => (event: E) => {
    if (token !== session.current) return;
    if (event.type === "started" && event.answer) streaming.current = event.answer.id;
    setShown((state) => {
      if (!state.messages) return state;
      let next = state.messages;
      if (event.type === "started") {
        if (event.question) next = upsert(next, event.question);
        if (event.answer) next = upsert(next, event.answer);
      } else if (event.type === "delta" && event.text) {
        const target = streaming.current;
        next = next.map((m) => (m.id === target ? { ...m, content: m.content + event.text } : m));
      } else if (event.type === "done" && event.answer) {
        next = upsert(next, event.answer);
      }
      return { ...state, messages: next };
    });
    if (event.type === "done" && !event.answer) unsaved.current = true;
    latest.current.onEvent?.(event);
  }, []);

  const reload = useCallback(async (token: number) => {
    try {
      const fresh = await latest.current.load();
      if (token === session.current) setShown({ view: current.current, messages: fresh, failed: false });
      return fresh;
    } catch {
      if (token === session.current) setShown((state) => ({ view: current.current, messages: state.view === current.current ? state.messages : null, failed: true }));
      return null;
    }
  }, []);

  /** Follows a running answer until its `done` arrives (reopening within a fixed bound), then rereads the history. */
  const follow = useCallback(async (answerId: string, token: number) => {
    for (let attempt = 0; attempt < 10 && token === session.current; attempt++) {
      try {
        if (await latest.current.followAnswer(answerId)(handler(token), abort.current?.signal)) {
          if (!unsaved.current) return;
          break;
        }
      } catch {
        break;
      }
    }
    unsaved.current = false;
    if (token === session.current) await reload(token);
  }, [handler, reload]);

  useEffect(() => {
    if (view === null) return;
    const token = ++session.current;
    const controller = new AbortController();
    abort.current = controller;
    current.current = view;
    void reload(token).then((fresh) => {
      const running = fresh?.find((m) => m.state === "streaming");
      if (running && token === session.current) {
        setBusyView(view);
        void follow(running.id, token).finally(() => setBusyView((v) => (v === view ? null : v)));
      }
    });
    const invalidate = session;   // a counter, not a DOM node: ending this effect makes its streams stale
    return () => { invalidate.current = token + 1; controller.abort(); };
  }, [view, reload, follow]);

  /**
   * Runs one answer stream (a new question or a continuation) to its end. Resolves null when it ran, or the
   * ApiError when the server refused before anything was sent.
   */
  const run = useCallback(async (start: Listen<E>): Promise<ApiError | null> => {
    const token = session.current;
    const mine = current.current;
    setBusyView(mine);
    streaming.current = null;
    unsaved.current = false;
    try {
      const finished = await start(handler(token), abort.current?.signal);
      if (token !== session.current) return null;
      if (!finished && streaming.current) await follow(streaming.current, token);
      else if (unsaved.current) { unsaved.current = false; await reload(token); }
      return null;
    } catch (failure) {
      return asApiError(failure);
    } finally {
      setBusyView((v) => (v === mine ? null : v));
    }
  }, [handler, follow, reload]);

  const mine = shown.view === view;
  return { messages: mine ? shown.messages : null, loadFailed: mine && shown.failed, busy: busyView !== null && busyView === view, run, reload: useCallback(() => reload(session.current), [reload]) };
}
