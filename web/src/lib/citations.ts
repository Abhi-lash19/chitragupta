// Citation spans are code-point offsets into one immutable source revision (plan M1 card contract). The
// server stores a SHA-256 digest of the quoted UTF-8 text; the browser re-checks it before highlighting.

/** The cited code points, or null when the span does not fit the text. */
export function spanText(text: string, start: number, end: number): string | null {
  const points = Array.from(text);
  if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end <= start || end > points.length) return null;
  return points.slice(start, end).join("");
}

/** Text split around one span, for rendering with a highlighted middle part. */
export function splitAtSpan(text: string, start: number, end: number): [string, string, string] | null {
  const points = Array.from(text);
  if (spanText(text, start, end) === null) return null;
  return [points.slice(0, start).join(""), points.slice(start, end).join(""), points.slice(end).join("")];
}

/** Lowercase hex SHA-256 of the UTF-8 quote, or null where Web Crypto is unavailable. */
export async function quoteDigest(quote: string): Promise<string | null> {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return null;
  const bytes = new Uint8Array(await subtle.digest("SHA-256", new TextEncoder().encode(quote)));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** A fresh idempotency key for one explicit user action (pattern ^[A-Za-z0-9_-]{8,64}$). */
export function newOperationId(): string {
  const bytes = new Uint8Array(16);
  globalThis.crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
