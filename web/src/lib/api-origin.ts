// D-57: the only API target the Next transport proxy may contact. The value must already be the
// canonical origin `http://127.0.0.1:<port>` (port 1–65535, no leading zero, no path), so a mistyped
// value fails the build and start instead of failing, or logging request URLs, on each request.
export function isLoopbackOrigin(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" && url.hostname === "127.0.0.1" && url.port !== "" && url.origin === value;
  } catch {
    return false;
  }
}
