"use client";
// Native modal dialog: the browser makes the rest of the page inert and traps focus; Escape closes.
// Focus moves to `initialFocus` on open and returns to the opener on close (plan section 9).
import { useEffect, useRef, type ReactNode, type RefObject } from "react";
import { CloseIcon } from "./icons";

export function Dialog({ open, onClose, title, description, children, initialFocus, variant = "center" }: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  initialFocus?: RefObject<HTMLElement | null>;
  variant?: "center" | "sheet";
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      opener.current = document.activeElement as HTMLElement | null;
      dialog.showModal();
      (initialFocus?.current ?? dialog.querySelector<HTMLElement>("[data-autofocus]"))?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
      opener.current?.focus();
    }
  }, [open, initialFocus]);

  const placement = variant === "sheet"
    ? "mt-auto mb-0 w-full max-w-none rounded-t-lg md:my-auto md:mr-0 md:h-dvh md:max-h-dvh md:w-96 md:rounded-none md:rounded-l-lg"
    : "m-auto w-full max-w-lg rounded-lg";

  return (
    <dialog
      ref={ref}
      aria-labelledby="dialog-title"
      aria-describedby={description ? "dialog-description" : undefined}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      className={`max-h-dvh overflow-y-auto border border-line bg-surface p-0 text-ink shadow-lg ${placement}`}
    >
      <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
        <div className="flex flex-col gap-1">
          <h2 id="dialog-title" className="text-xl font-semibold">{title}</h2>
          {description ? <p id="dialog-description" className="text-base text-ink-2">{description}</p> : null}
        </div>
        <button type="button" onClick={onClose} aria-label="Close"
          className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-subtle">
          <CloseIcon />
        </button>
      </div>
      <div className="px-5 py-5">{children}</div>
    </dialog>
  );
}
