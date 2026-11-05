// Links in rendered answers, reports and READMEs: an internal route (same origin) or an https URL without
// credentials. Everything else (javascript:, data:, http:, protocol-relative, relative paths, anchors) is dropped.

const BASE = "https://internal.invalid";

/** The normalised href, or null when the URL is not allowed. */
export function safeHref(url: string): string | null {
  // Browsers strip tabs and newlines and treat `\` as `/`, so `/\t/host` or `/\host` would leave the origin.
  if (/[\x00-\x20\x7f\\]/.test(url)) return null;
  let parsed: URL;
  try { parsed = new URL(url, BASE); } catch { return null; }
  if (url.startsWith("/") && !url.startsWith("//")) return parsed.origin === BASE ? `${parsed.pathname}${parsed.search}${parsed.hash}` : null;
  if (/^https:\/\//i.test(url) && parsed.protocol === "https:" && !parsed.username && !parsed.password) return parsed.href;
  return null;
}
