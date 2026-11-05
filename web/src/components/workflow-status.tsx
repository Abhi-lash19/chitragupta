"use client";
// Shared action feedback for research, connections and AI spending. A failure always names
// the API's fixed error code; a stale version (412) is reported as a change made elsewhere, never overwritten.
import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api/client";
import { outcomeUnknown } from "@/lib/operation";
import { Button } from "./ui";

export type Message = { tone: "ok" | "warn" | "error"; text: string; stale?: boolean };
const TONE_CLASS = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

const CODE_TEXT: Record<string, string> = {
  permission_required: "Not allowed: grant the matching permission first.",
  session_closed: "This research session is closed.",
  research_fetch_disabled: "Fetching is turned off on this server. Nothing was fetched.",
  too_many_resources: "This session already holds the most resources it can.",
  url_invalid: "That is not a usable web address.",
  url_port_refused: "That address uses a port that is not allowed.",
  resource_not_in_item: "That address is not one of the item's links.",
  citation_mismatch: "A quote does not match the evidence text exactly.",
  budget_exhausted: "Nothing was queued: a spending cap was reached.",
  context_too_large: "The material is too long to send. Nothing is ever cut short.",
  invalid_state: "Not possible in the current state.",
  not_found: "It no longer exists.",
  invalid_request: "Check the fields and try again.",
  idempotency_conflict: "This request changed while it was being sent. Try again.",
  run_in_progress: "A Sarvam step is already running for this research. Wait for it to finish.",
  too_many_runs: "Two Sarvam research steps are already running. Try again when one finishes.",
  no_shareable_evidence: "Nothing to send yet: save a page's text and allow sending it to Sarvam first.",
  research_ai_unavailable: "Research with Sarvam is not available on this server.",
  learn_disabled: "Sarvam is turned off on this server. Start it with Learn enabled.",
  learn_key_missing: "Add your Sarvam API key to the local key file (see docs/learn.md). Nothing was sent.",
  learn_retention_unconfirmed: "In Sarvam's dashboard, set data retention to “No retention”, then add SARVAM_DATA_RETENTION=none to the local key file (see docs/learn.md). Nothing was sent.",
  learn_key_file_invalid: "The local key file could not be read. Check its format (see docs/learn.md). Nothing was sent.",
  provider_error: "Sarvam returned an error. Nothing was saved; the call was charged as reported.",
  learn_training_unconfirmed: "Confirm that your Sarvam workspace has opted out of training on your data: add SARVAM_TRAINING=opted_out to the local key file (docs/learn.md, setup step 2). Nothing was sent.",
  feature_budget_exhausted: "Not sent: the spending limit you set for this feature is reached. Change it on the AI spending page.",
  run_budget_exhausted: "Not sent: this would cross the spending limit for one run. Lower the ₹ cap or change it on the AI spending page.",
  search_unavailable: "The relevance check could not run right now. Nothing was claimed about your library. Try again later.",
  nothing_relevant: "Nothing saved in your library covers this.",
  ai_provider_failed: "Sarvam failed while doing this. Anything it charged is recorded in the allowance. Try again later.",};

const STALE_TEXT = "This changed since you looked — review and retry. Nothing was overwritten.";

/** The message for a failed action; `what` says what did not happen, e.g. "Nothing was saved." */
export function failure(error: ApiError, what: string): Message {
  if (error.code === "version_mismatch") return { tone: "warn", text: STALE_TEXT, stale: true };
  if (outcomeUnknown(error)) return { tone: "warn", text: `We could not confirm the result. Reload before trying again. (${error.code})` };
  return { tone: "error", text: `${CODE_TEXT[error.code] ?? what} (${error.code})` };
}

export function Status({ message, onReload, reloadLabel = "Reload", children }: {
  message: Message | null; onReload?: () => void; reloadLabel?: string; children?: ReactNode;
}) {
  return (
    <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
      {message ? <p className={`text-base ${TONE_CLASS[message.tone]}`}>{message.text}</p> : null}
      {message?.stale && onReload ? <Button onClick={onReload}>{reloadLabel}</Button> : null}
      {children}
    </div>
  );
}
