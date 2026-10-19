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

/** Very long URLs are shortened in the middle for display; the full URL stays the link target. */
export function displayUrl(url: string, max = 120): string {
  return url.length <= max ? url : `${url.slice(0, max - 31)}…${url.slice(-30)}`;
}

/** Outbound links are rendered only for http(s); anything else stays inert text. */
export function safeHref(url: string): string | null {
  return /^https?:\/\//i.test(url) ? url : null;
}
