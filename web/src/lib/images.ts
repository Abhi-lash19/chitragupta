// Saved-post images (D-55). The browser loads eligible images directly: lazy, no referrer, HTTPS only,
// exact allowlisted hosts. The server never fetches, proxies or stores media. The allowlist is fixed at
// build time in next.config.ts and mirrored by the Content-Security-Policy img-src directive.
import { useSyncExternalStore } from "react";

export const IMAGE_HOSTS: readonly string[] = (process.env.CHITRAGUPTA_IMAGE_HOSTS ?? "")
  .split(",").map((host) => host.trim()).filter(Boolean);

/** Returns the normalized URL when the browser may display it, otherwise null. */
export function eligibleImage(url: string, hosts: readonly string[] = IMAGE_HOSTS): string | null {
  if (typeof url !== "string" || url.length > 2048) return null;
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.port) return null;
  if (!hosts.includes(parsed.hostname)) return null;
  return parsed.href;
}

// The only browser-storage key the app writes: a non-private on/off preference, written only when the
// user changes it. Private library data never reaches browser storage.
export const IMAGE_PREFERENCE_KEY = "chitragupta.post-images";
const CHANGED = "chitragupta:post-images";
let unsaved: boolean | null = null;   // used only when browser storage is unavailable

function read(): boolean {
  if (unsaved !== null) return unsaved;
  try {
    return window.localStorage.getItem(IMAGE_PREFERENCE_KEY) !== "off";
  } catch {
    return true;
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function setPostImages(enabled: boolean) {
  try {
    if (enabled) window.localStorage.removeItem(IMAGE_PREFERENCE_KEY);
    else window.localStorage.setItem(IMAGE_PREFERENCE_KEY, "off");
    unsaved = null;
  } catch {
    unsaved = enabled;   // storage is blocked: the choice lasts only for this page
  }
  window.dispatchEvent(new Event(CHANGED));
}

/** Images are on by default; the server snapshot renders no images at all. */
export function usePostImages(): boolean {
  return useSyncExternalStore(subscribe, read, () => false);
}
