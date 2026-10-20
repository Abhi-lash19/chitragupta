// D-55 image hygiene for every browser test. The e2e build allowlists the reserved test host
// media.example.net; requests to it are answered locally (never sent to a network) and recorded so tests
// can assert HTTPS GET with no Referer. URLs ending "-3.jpg" answer 404 to exercise the fallback.
import type { BrowserContext } from "@playwright/test";

export const TEST_IMAGE_ORIGIN = "https://media.example.net/";

export type ImageRequest = { url: string; method: string; referer: string | undefined; destination: string | undefined };

const PALETTES = [["#0e5c58", "#e1eee9"], ["#854a08", "#f8ecd5"], ["#4a453d", "#efe8da"]] as const;

function svg(url: string): string {
  const n = Array.from(url).reduce((sum, ch) => (sum + ch.charCodeAt(0)) % 997, 0);
  const [ink, paper] = PALETTES[n % PALETTES.length]!;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400">`
    + `<rect width="640" height="400" fill="${paper}"/><circle cx="${160 + (n % 7) * 40}" cy="170" r="70" fill="${ink}" opacity="0.85"/>`
    + `<rect x="60" y="300" width="${300 + (n % 5) * 40}" height="22" rx="11" fill="${ink}" opacity="0.5"/></svg>`;
}

export async function routeTestImages(context: BrowserContext, requests: ImageRequest[]) {
  await context.route(`${TEST_IMAGE_ORIGIN}**`, async (route) => {
    const request = route.request();
    const headers = await request.allHeaders();
    requests.push({ url: request.url(), method: request.method(), referer: headers["referer"], destination: request.resourceType() });
    if (request.url().endsWith("-3.jpg")) return route.fulfill({ status: 404, contentType: "text/plain", body: "missing" });
    return route.fulfill({ status: 200, contentType: "image/svg+xml", body: svg(request.url()) });
  });
}

/** Expected browser console noise for the deliberate 404 image, and nothing else. */
export function isExpectedImageFailure(text: string, url: string | undefined): boolean {
  return Boolean(url?.startsWith(TEST_IMAGE_ORIGIN)) && /Failed to load resource/.test(text);
}
