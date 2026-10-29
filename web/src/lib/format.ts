// Deterministic formatting: fixed locale and UTC, independent of the browser's settings.
const DATE = new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
const DATE_TIME = new Intl.DateTimeFormat("en-US", {
  year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC", hour12: false,
});
const NUMBER = new Intl.NumberFormat("en-US");

export function formatDate(value: string | null | undefined): string {
  return value ? DATE.format(new Date(value)) : "Unknown date";
}

export function formatDateTime(value: string | null | undefined): string {
  return value ? `${DATE_TIME.format(new Date(value))} UTC` : "Not yet";
}

export function formatCount(value: number | null | undefined): string {
  return value === null || value === undefined ? "unknown" : NUMBER.format(value);
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${NUMBER.format(count)} ${count === 1 ? one : many}`;
}

export const INTENT_LABELS: Record<string, string> = {
  learn: "Learn", research: "Research", try: "Try", opportunity: "Opportunity", reference: "Reference",
};

export const WORKFLOW_LABELS: Record<string, string> = {
  inbox: "Inbox", in_progress: "In progress", archived: "Archived",
};

/** The six stable category identities (migration 0003a); the server's list carries the same labels. */
export const CATEGORY_LABELS: Record<string, string> = {
  technology: "Technology", science: "Science", business_economics: "Business & Economics",
  politics_policy: "Politics & Policy", career_learning: "Career & Learning", other: "Other",
};
export const CATEGORY_IDS = ["technology", "science", "business_economics", "politics_policy", "career_learning", "other"] as const;

/** Where a label came from. Generated labels are suggestions, never facts. */
export const ORIGIN_LABELS: Record<string, string> = { manual: "Your choice", suggested: "AI suggestion" };

/** Claim labels say what kind of statement a claim is; none of them means the claim was checked. */
export const CLAIM_LABELS: Record<string, string> = {
  source_report: "Source report", inference: "Inference", recommendation: "Recommendation", unknown: "Unknown basis",
};
export const CLAIM_HINTS: Record<string, string> = {
  source_report: "What the saved post says. It has not been independently checked.",
  inference: "An interpretation drawn from the post, not stated in it.",
  recommendation: "A suggested next step, not a fact.",
  unknown: "The basis for this statement is unclear.",
};

export const LIMITATION_LABELS: Record<string, string> = {
  metadata_only: "No source text", truncated_source: "Source may be truncated", ambiguous_source: "Ambiguous source",
  non_english: "Not in English", insufficient_context: "Not enough context",
};

/** Lesson section labels: only source-supported sections restate a selected source, and none is a checked fact. */
export const SECTION_LABELS: Record<string, string> = {
  source_supported: "From your sources", explanatory: "General explanation", user_interpretation: "Your interpretation",
};
export const SECTION_HINTS: Record<string, string> = {
  source_supported: "Restates a source you selected. It has not been independently checked.",
  explanatory: "General explanation or example. It makes no claim about your sources.",
  user_interpretation: "Written by you. It is your interpretation, not evidence.",
};
export const DEPTH_LABELS: Record<string, string> = { intro: "Introductory", standard: "Standard", deep: "In depth" };
export const SECTION_KIND_LABELS: Record<string, string> = {
  overview: "Overview", explanation: "Explanation", example: "Example", analogy: "Analogy", exercise: "Exercise", summary: "Summary",
};
export const PROGRESS_LABELS: Record<string, string> = { opened: "Opened", in_progress: "In progress", completed: "Completed (marked by you)" };
export const TUTOR_ACTION_LABELS: Record<string, string> = {
  ask: "Ask", explain_simply: "Explain simply", show_example: "Show example", go_deeper: "Go deeper", practice: "Practice", answer: "Answer",
};

/** What a queued lesson or tutor run's state means, stated without implying success. */
export const RUN_STATE_TEXT: Record<string, string> = {
  queued: "Queued. It is made only while the learning worker is running.",
  leased: "Being generated now.",
  retry_wait: "Waiting to retry after an attempt that was not sent.",
  approval_paused: "Paused: learning needs an active policy.",
  budget_paused: "Paused: a spending cap was reached. Nothing more is sent until the cap allows it.",
  uncertain: "The outcome is unknown. It is not retried automatically.",
  failed: "The attempt failed. Nothing was saved.",
  completed: "Done.",
  completed_limited: "Done, with limited context.",
  cancelled: "Cancelled before anything was made.",
  superseded: "Replaced by newer work.",
};

export const MEMORY_KIND_LABELS: Record<string, string> = { interest: "Interest", preference: "Preference", recurring_goal: "Recurring goal" };
export const MEMORY_STATE_LABELS: Record<string, string> = { inferred: "Inferred", confirmed: "Confirmed by you", disabled: "Turned off" };

/** Research permissions, worded as exactly what each one allows. */
export const PERMISSION_LABELS: Record<string, string> = {
  disclose_search_query: "Use the question as a search query",
  fetch_exact_url: "Fetch this exact URL",
  disclose_evidence_to_model: "Send this page's saved text to the model",
  save_evidence: "Save this page's text as evidence",
  save_report: "Save report versions",
};
/** Assessment labels describe how cited evidence bears on a claim; none of them is a verdict beyond that evidence. */
export const ASSESSMENT_LABELS: Record<string, string> = {
  supported: "Supported", qualified: "Qualified", contradicted: "Contradicted", insufficient: "Insufficient evidence",
};
export const FETCH_OUTCOME_LABELS: Record<string, string> = {
  dispatching: "In progress", completed: "Fetched", redirect: "Redirected", refused: "Refused", failed: "Failed", uncertain: "Outcome unknown",
};
export const PLAN_STATE_LABELS: Record<string, string> = { active: "Active", paused: "Paused", abandoned: "Abandoned" };
export const STEP_STATUS_LABELS: Record<string, string> = { todo: "To do", doing: "Doing", done: "Done", skipped: "Skipped" };
export const PROPOSAL_STATE_LABELS: Record<string, string> = { proposed: "Proposed", adopted: "Adopted", dismissed: "Dismissed" };
export const DRAFT_KIND_NAMES: Record<string, string> = { research_draft: "report", brainstorm: "brainstorm", plan: "plan" };

/** Draft run states: a queued draft is made only by the owner's explicit CLI worker run, never by the page. */
export const DRAFT_STATE_TEXT: Record<string, string> = {
  ...RUN_STATE_TEXT,
  queued: "Queued. It is made only when you run “chitragupta learning-run --work drafts” yourself.",
  leased: "Being made by the worker now.",
  completed: "Made. Review the proposal below.",
  cancelled: "Cancelled before anything was made.",
};

/** Looks up a server-provided key without ever resolving through the object prototype. */
export function labelFor(map: Record<string, string>, key: string): string {
  return Object.hasOwn(map, key) ? map[key]! : key.replaceAll("_", " ");
}

/** Integer micro-units (one millionth of the currency unit) for display; never floating-point money math. */
export function formatMicros(micros: number, currency: string | null | undefined): string {
  const units = Math.trunc(micros / 1_000_000);
  const fraction = String(micros % 1_000_000).padStart(6, "0").replace(/0{1,4}$/, "").padEnd(2, "0");
  return `${NUMBER.format(units)}.${fraction}${currency ? ` ${currency}` : ""}`;
}

/** Parses a non-negative decimal amount (up to 6 places) into integer micro-units, or null. */
export function parseMicros(value: string): number | null {
  const match = /^\s*(\d{1,9})(?:\.(\d{1,6}))?\s*$/.exec(value);
  if (!match) return null;
  return Number(match[1]) * 1_000_000 + Number((match[2] ?? "").padEnd(6, "0"));
}

/** Very long URLs are shortened in the middle for display; the full URL stays the link target. */
export function displayUrl(url: string, max = 120): string {
  return url.length <= max ? url : `${url.slice(0, max - 31)}…${url.slice(-30)}`;
}

/** Outbound links are rendered only for http(s); anything else stays inert text. */
export function safeHref(url: string): string | null {
  return /^https?:\/\//i.test(url) ? url : null;
}
