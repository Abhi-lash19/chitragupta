"use client";
// Displays eligible saved-post images directly from their allowlisted HTTPS origin (D-55): lazy,
// async-decoded, no referrer and no credentials beyond the browser's own policy. Each box has a fixed
// aspect ratio, so loading, failure and opt-out never shift the layout. Nothing is downloaded by the server.
import { useState } from "react";
import type { Media } from "@/lib/api/types";
import { eligibleImage, usePostImages } from "@/lib/images";
import { ImageIcon } from "./icons";

// Media kinds come from untrusted exports: look them up as own keys only, never through the prototype.
const KIND_LABELS = new Map([["video", "Video"], ["animated_gif", "GIF"]]);

export function kindLabel(kind: string | null): string | undefined {
  return kind === null ? undefined : KIND_LABELS.get(kind);
}

export type ShownImage = { src: string; kind: string | null };

export function displayableImages(media: readonly Media[], max = 4): ShownImage[] {
  const shown: ShownImage[] = [];
  for (const entry of media) {
    const src = eligibleImage(entry.url);
    if (src && !shown.some((image) => image.src === src)) shown.push({ src, kind: entry.kind });
    if (shown.length === max) break;
  }
  return shown;
}

function Picture({ image, alt, className }: { image: ShownImage; alt: string; className: string }) {
  const [failed, setFailed] = useState(false);
  const label = kindLabel(image.kind);
  return (
    <div className={`relative overflow-hidden rounded-md bg-subtle ${className}`}>
      {failed ? (
        <div className="flex size-full flex-col items-center justify-center gap-1 p-2 text-center text-sm text-ink-3">
          <ImageIcon />
          <span>Image unavailable</span>
        </div>
      ) : (
        // A plain img keeps the request in the browser: no optimizer, proxy or server download.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={image.src} alt={alt} loading="lazy" decoding="async" fetchPriority="low" referrerPolicy="no-referrer"
          draggable={false} onError={() => setFailed(true)} className="size-full object-cover" />
      )}
      {label && !failed ? (
        <span className="absolute bottom-2 left-2 rounded-sm bg-ink px-1.5 text-sm font-medium text-on-accent">{label}</span>
      ) : null}
    </div>
  );
}

/** Library card strip: decorative, because the whole card is already one labelled link. */
export function CardImages({ media }: { media: readonly Media[] }) {
  const enabled = usePostImages();
  const images = enabled ? displayableImages(media) : [];
  if (!images.length) return null;
  if (images.length === 1) return <Picture image={images[0]!} alt="" className="aspect-video w-full" />;
  return (
    <div className="grid grid-cols-2 gap-1.5">
      {images.map((image) => <Picture key={image.src} image={image} alt="" className="aspect-4/3 w-full" />)}
    </div>
  );
}

/** Reading-first detail gallery with numbered, labelled images. */
export function DetailImages({ media }: { media: readonly Media[] }) {
  const enabled = usePostImages();
  const images = enabled ? displayableImages(media) : [];
  if (!images.length) return null;
  const alt = (index: number, image: ShownImage) => {
    const label = kindLabel(image.kind);
    return `Post image ${index + 1} of ${images.length}${label ? ` (${label.toLowerCase()} preview)` : ""}`;
  };
  return (
    <div className={images.length === 1 ? "flex" : "grid grid-cols-2 gap-2"}>
      {images.map((image, index) => (
        <Picture key={image.src} image={image} alt={alt(index, image)}
          className={images.length === 1 ? "aspect-video w-full" : "aspect-square w-full"} />
      ))}
    </div>
  );
}
