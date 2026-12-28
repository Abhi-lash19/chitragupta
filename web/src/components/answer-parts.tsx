"use client";
// What Learn and Ask My Library answers share: fixed texts for every server reason and refusal code, the context
// chips (saved things an answer was given, cited as [L1]…), and one answer's header, text, state and details. A chip
// brought in through a knowledge-graph link says so ("linked: builds on (you)"); a complete answer that cites saved
// context shows Prism's citation check per cited sentence, apart from the answer text (D-78).
import { useEffect, useRef, type ReactNode } from "react";
import { useResource } from "@/lib/api/provider";
import type { AnswerFeature, CitationCheck, CitationChecks, LearnContextRef, LearnMessage } from "@/lib/api/types";
import { formatMicros } from "@/lib/format";
import { viaText } from "./knowledge-parts";
import { RichText, type Citation } from "./rich-text-lazy";
import { Badge, Button, Skeleton } from "./ui";

/** Why an answer is not complete. Every reason is a fixed server code. */
export const REASONS: Record<string, string> = {
  output_limit: "This answer reached its maximum length for now. Continue to get the rest.",
  budget_exhausted: "The Sarvam allowance ran out while answering. The part shown arrived.",
  feature_budget_exhausted: "The spending limit you set for this feature was reached while answering. The part shown arrived.",
  run_budget_exhausted: "The spending limit for one answer was reached. The part shown arrived.",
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

/** Setup problems: nothing is sent to Sarvam while any applies (docs/learn.md, one-time setup). */
export const SETUP: Record<string, string> = {
  learn_disabled: "Sarvam is turned off on this server. Start it without “--learn disabled”.",
  learn_key_missing: "Add your Sarvam API key to the local key file (see docs/learn.md). No restart is needed.",
  learn_retention_unconfirmed: "In Sarvam's dashboard, set data retention to “No retention” for Model APIs. Then add SARVAM_DATA_RETENTION=none to the local key file (see docs/learn.md).",
  learn_training_unconfirmed: "Confirm that your Sarvam workspace has opted out of training on your data: add the line SARVAM_TRAINING=opted_out to the local key file (docs/learn.md, setup step 2). No restart is needed.",
  learn_key_file_invalid: "The local key file could not be read. Check its format (see docs/learn.md).",
};

/** Refusals before anything was sent. */
export const REFUSALS: Record<string, string> = {
  ...SETUP,
  budget_exhausted: "Not sent: this month's shared Sarvam allowance (₹100 or 400 requests) is used up. It resets on the 1st.",
  feature_budget_exhausted: "Not sent: the spending limit you set for this feature is reached. Change it on the AI spending page.",
  run_budget_exhausted: "Not sent: this would cross the limit for one answer or run. Change it on the AI spending page.",
  search_unavailable: "Not sent: the relevance check of your library could not run right now, so Chitragupta cannot tell what you saved about this. Try again later.",
  nothing_relevant: "Nothing saved in your library covers this.",
  ai_provider_failed: "Sarvam failed while doing this. Anything it charged is recorded in the allowance. Try again later.",
  invalid_state: "Only the last unfinished answer can be continued.",
  stale_input: "The post changed since this answer. Ask again to use the current version.",
  answer_in_progress: "Not sent: wait for the current answer to finish, or stop it first.",
  context_too_large: "Not sent: this conversation is too long. Start a new one.",
  invalid_request: "Not sent: write a question of up to 2,000 characters.",
  not_found: "This is no longer available.",
  rate_limited: "Not sent: too many requests in a minute. Wait a moment.",
};

export type Notice = { tone: "ok" | "warn" | "error"; text: string };
export const TONE = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

export function rupees(micros: number): string {
  return `₹${formatMicros(micros, null)}`;
}

/** Where a cited context entry opens: its post, its repository (README), or its research session. */
export function contextHref(ref: LearnContextRef): string | null {
  const id = (value: string | null) => (value && /^[0-9a-f]{32}$/.test(value) ? value : null);
  if ((ref.kind === "post" || ref.kind === "learn_answer" || ref.kind === "library_answer") && id(ref.item_id)) return `/items/${ref.item_id}`;
  if (ref.kind === "readme" && id(ref.item_id)) return `/github/${ref.item_id}`;
  if ((ref.kind === "evidence" || ref.kind === "report") && id(ref.session_id)) return `/research/${ref.session_id}`;
  return null;   // unknown kinds and missing ids stay plain `[L1]` text
}

/** Saved things the answer was given, cited as `[L1]`…. Older answers have none. */
export function answerCitations(context: LearnContextRef[] | undefined): Record<string, Citation> | undefined {
  const citations: Record<string, Citation> = {};
  for (const ref of Array.isArray(context) ? context : []) {
    const href = contextHref(ref);
    if (href) citations[ref.label] = { href, title: ref.title?.trim() || ref.label };
  }
  return Object.keys(citations).length ? citations : undefined;
}

export type AnswerFields = Pick<LearnMessage, "content" | "state" | "reason" | "model" | "input_tokens" | "output_tokens" | "calls"
  | "cost_micros" | "usage_source" | "unverified_quotes" | "context">;

/**
 * Keeps a conversation list scrolled to its newest content: on every message change, and when something appears
 * after an answer finished (its citation check), unless the reader has scrolled up meanwhile.
 */
export function useConversationScroll<T extends HTMLElement>(messages: unknown) {
  const list = useRef<T>(null);
  useEffect(() => {
    const element = list.current;
    if (!element) return;
    element.scrollTop = element.scrollHeight;
    // Judged against the height before the growth: the scroll event of our own scrolling may arrive after it.
    let last = element.scrollHeight;
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => {
      if (element.scrollTop + element.clientHeight >= last - 48) element.scrollTop = element.scrollHeight;
      last = element.scrollHeight;
    });
    for (const child of Array.from(element.children)) observer?.observe(child);
    return () => observer?.disconnect();
  }, [messages]);
  return list;
}

/** Context entries a knowledge-graph link brought in, with that link ("L2 · linked: builds on (you)"). */
function ContextVia({ context }: { context: LearnContextRef[] | undefined }) {
  const linked = (Array.isArray(context) ? context : []).filter((ref) => ref.via);
  if (!linked.length) return null;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-ink-3" data-testid="context-via">
      {linked.map((ref) => <Badge key={ref.label}>{ref.label} · {viaText(ref.via!)}</Badge>)}
    </p>
  );
}

const VERDICT: Record<NonNullable<CitationCheck["verdict"]> | "none", { text: (label: string) => string; tone: "success" | "danger" | "warn" | "neutral" }> = {
  supported: { text: (label) => `Supported by ${label}`, tone: "success" },
  contradicted: { text: (label) => `Contradicted by ${label}`, tone: "danger" },
  insufficient: { text: (label) => `Unclear: ${label} does not say`, tone: "warn" },
  none: { text: () => "Not judged", tone: "neutral" },
};

/** Prism's judgement of each cited sentence against the excerpt it cites. Nothing shows until a check exists. */
function CitationCheckPanel({ feature, messageId }: { feature: AnswerFeature; messageId: string }) {
  const [resource] = useResource<CitationChecks>((c) => c.getCitationChecks(feature, messageId), [feature, messageId]);
  if (resource.status !== "ready" || !resource.data.checks.length) return null;
  const { checks, summary } = resource.data;
  const parts = [summary.supported && `${summary.supported} supported`, summary.insufficient && `${summary.insufficient} unclear`,
    summary.contradicted && `${summary.contradicted} contradicted`].filter(Boolean).join(" · ");
  return (
    <details className="rounded-md border border-line bg-canvas px-3 text-sm text-ink-2" data-testid="citation-checks">
      <summary className="w-fit cursor-pointer py-3 font-medium text-ink-2">Citation check: {parts || "no verdicts"} (model judgement)</summary>
      <div className="flex flex-col gap-3 pb-3">
        <p className="text-ink-3">Prism compared each sentence that cites saved context with the excerpt it cites. A model judgement, not proof.</p>
        <ul className="flex flex-col gap-3" aria-label="Checked sentences">
          {checks.map((check, n) => {
            const verdict = VERDICT[check.verdict ?? "none"];
            return (
              <li key={n} className="flex flex-col gap-1" data-verdict={check.verdict ?? "none"}>
                <span className="flex flex-wrap items-center gap-2">
                  <Badge tone={verdict.tone}>{verdict.text(check.label)}</Badge>
                  {check.confidence !== null ? <span>{Math.round(check.confidence * 100)}% confidence</span> : null}
                </span>
                <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere"><span className="text-ink-3">Answer sentence:</span> {check.sentence}</p>
              </li>
            );
          })}
        </ul>
      </div>
    </details>
  );
}

/** One answer: header with its state, the text with chips, why it stopped (Continue, Ask again) and its cost. */
export function AnswerView({ message: m, badges, quotes, question, busy, continuable, onRetry, onContinue, checks, children }: {
  message: AnswerFields; badges?: ReactNode; quotes: string; question: string | null; busy: boolean; continuable: boolean;
  onRetry: (question: string) => void; onContinue: () => void; checks?: { feature: AnswerFeature; messageId: string }; children?: ReactNode;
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
        {badges}
        {m.unverified_quotes ? <Badge tone="warn">{m.unverified_quotes === 1 ? "1 quote" : `${m.unverified_quotes} quotes`} {quotes}</Badge> : null}
      </div>
      {m.content ? <RichText text={m.content} citations={answerCitations(m.context)} /> : m.state === "streaming" ? <Skeleton className="h-6 w-2/3" /> : null}
      <ContextVia context={m.context} />
      {checks && m.state === "complete" && m.context?.length ? <CitationCheckPanel key={checks.messageId} feature={checks.feature} messageId={checks.messageId} /> : null}
      {children}
      {m.state === "failed" || m.state === "interrupted" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-warn">{REASONS[m.reason ?? ""] ?? "This answer did not finish."}{m.content && m.reason !== "budget_exhausted" ? " Only the part shown arrived." : ""}</p>
          {continuable ? <Button variant="secondary" busy={busy} onClick={onContinue}>Continue</Button> : null}
          {question ? <Button variant="ghost" busy={busy} onClick={() => onRetry(question)}>Ask again</Button> : null}
        </div>
      ) : null}
      {m.state !== "streaming" && m.cost_micros !== null ? (
        <details className="text-sm text-ink-3" data-testid="answer-details">
          <summary className="w-fit cursor-pointer py-3 font-medium text-ink-2">Details</summary>
          <p>
            {m.model ?? "No model call"}{tokens ? ` · ${tokens}` : ""}{parts} · {rupees(m.cost_micros)}
            {m.usage_source === "worst_case" ? " (charged at the maximum: actual usage unknown)" : m.usage_source === "not_sent" ? " (not charged)" : ""}
          </p>
        </details>
      ) : null}
    </>
  );
}
