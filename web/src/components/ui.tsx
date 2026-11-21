// Application-owned primitives. Every interactive control is at least 44 x 44 CSS px (V4).
// Ledger (v2): ink outlines; primary and danger actions carry a hard ink offset and press into it.
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { useId } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "paid";

const PRESS = "active:translate-x-0.5 active:translate-y-0.5 active:shadow-none";
const VARIANTS: Record<Variant, string> = {
  primary: `border border-edge bg-block text-on-block shadow-sm hover:bg-accent-strong hover:text-on-accent ${PRESS}`,
  secondary: "border border-edge bg-surface text-ink hover:bg-accent-soft",
  ghost: "bg-transparent text-ink-2 hover:bg-accent-soft hover:text-ink",
  danger: `border border-edge bg-danger text-on-accent shadow-sm hover:bg-ink ${PRESS}`,
  // A paid action (one provider call): marigold-dashed so a cost is never a surprise.
  paid: "border border-dashed border-warn bg-warn-soft text-ink hover:bg-surface",
};

/** Shared class string for links styled as buttons (Link elements cannot use <Button>). */
export function buttonClass(variant: Variant = "secondary", extra = "") {
  return `inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-md px-4 text-base font-medium ${VARIANTS[variant]} ${extra}`;
}

/**
 * `busy` blocks activation while work is in flight without `disabled`: browsers drop keyboard focus from a
 * focused control that becomes disabled, so a busy button stays focusable and reports aria-disabled.
 */
export function Button({ variant = "secondary", className = "", busy = false, onClick, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button
      type="button"
      {...props}
      aria-disabled={busy || undefined}
      onClick={(event) => {
        if (busy) { event.preventDefault(); return; }
        onClick?.(event);
      }}
      className={`${buttonClass(variant, className)} disabled:cursor-not-allowed disabled:opacity-50 aria-disabled:cursor-wait aria-disabled:opacity-50`}
    />
  );
}

export type Tone = "neutral" | "accent" | "warn" | "danger" | "success";

const TONES: Record<Tone, string> = {
  neutral: "bg-subtle text-ink-2",
  accent: "bg-accent-soft text-accent-strong",
  warn: "bg-warn-soft text-warn",
  danger: "bg-danger-soft text-danger",
  success: "bg-success-soft text-success",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-sm font-medium ${TONES[tone]}`}>{children}</span>;
}

export function Card({ children, className = "", as: Tag = "section", ...rest }: { children: ReactNode; className?: string; as?: "section" | "div" | "article" | "aside" } & Record<string, unknown>) {
  return <Tag {...rest} className={`rounded-lg border border-line bg-surface p-5 ${className}`}>{children}</Tag>;
}

/** A bento tile: ink outline and the hard offset. `tone` picks the tile's own surface. */
/** A bento tile (prototype .tile): ink outline, hard offset, 14 px padding on phones and 18 px from 768 px; `flush` drops it. */
export function Tile({ children, className = "", tone = "surface", flush = false, ...rest }: {
  children: ReactNode; className?: string; tone?: "surface" | "block" | "inverse" | "review" | "graph"; flush?: boolean;
} & Record<string, unknown>) {
  const surface = { surface: "bg-surface text-ink", block: "bg-block text-on-block", inverse: "bg-inverse text-on-inverse",
    review: "bg-review text-on-review", graph: "bg-graph text-ink" }[tone];
  return (
    <section {...rest} className={`relative flex min-w-0 flex-col gap-2.5 overflow-hidden rounded-lg border-2 border-edge shadow-md ${flush ? "" : "p-3.5 md:p-4.5"} ${surface} ${className}`}>
      {children}
    </section>
  );
}

export function SectionTitle({ children, id }: { children: ReactNode; id?: string }) {
  return <h2 id={id} className="font-serif text-xl font-semibold text-ink">{children}</h2>;
}

const FIELD = "min-h-11 w-full rounded-md border border-control bg-surface px-3 text-base text-ink placeholder:text-ink-3";

export function TextField({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink-2">{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...props} className={FIELD} />
      {hint ? <p id={`${id}-hint`} className="text-sm text-ink-3">{hint}</p> : null}
    </div>
  );
}

export function SelectField({ label, options, ...props }: SelectHTMLAttributes<HTMLSelectElement> & { label: string; options: [string, string][] }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink-2">{label}</label>
      <select id={id} {...props} className={`${FIELD} pr-8`}>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </div>
  );
}

export function TextAreaField({ label, hint, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; hint?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink-2">{label}</label>
      <textarea id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...props} className={`${FIELD} min-h-28 py-2.5`} />
      {hint ? <p id={`${id}-hint`} className="text-sm text-ink-3">{hint}</p> : null}
    </div>
  );
}

export function CheckboxField({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-1 text-base text-ink">
      <input type="checkbox" {...props} className="size-5 shrink-0 accent-accent" />
      <span>{label}</span>
    </label>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" data-skeleton="" className={`rounded-md bg-subtle ${className}`} />;
}

export function LiveStatus({ children }: { children: ReactNode }) {
  return <p role="status" aria-live="polite" className="text-sm text-ink-2">{children}</p>;
}

export function StatePanel({ title, children, action, tone = "neutral", icon }: {
  title: string; children?: ReactNode; action?: ReactNode; tone?: Tone; icon?: ReactNode;
}) {
  const ring = tone === "danger" ? "bg-danger-soft text-danger" : tone === "warn" ? "bg-warn-soft text-warn" : "bg-accent-soft text-accent-strong";
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-3 px-4 py-12 text-center">
      {icon ? <div className={`flex size-12 items-center justify-center rounded-full ${ring}`}>{icon}</div> : null}
      <h2 className="font-serif text-xl font-semibold text-ink">{title}</h2>
      {children ? <div className="text-base text-ink-2">{children}</div> : null}
      {action ? <div className="mt-2 flex flex-wrap justify-center gap-3">{action}</div> : null}
    </div>
  );
}

/** Prototype sub-header: the title, with the page's views (`aside`) on the same row from 768 px; a short description below. */
export function PageHeader({ title, description, aside, children }: { title: string; description?: ReactNode; aside?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex flex-col gap-2 pb-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h1 className="font-serif text-2xl font-semibold text-ink lg:text-3xl">{title}</h1>
        {aside}
      </div>
      {description ? <div className="reading-measure text-base text-ink-2">{description}</div> : null}
      {children}
    </header>
  );
}

/**
 * Workspace views (tabs): a segmented control with roving keyboard focus (arrow keys, Home/End). Each tab names its
 * panel; the caller renders only the selected panel with `role="tabpanel"` and `aria-labelledby={tabId(key)}`.
 */
export function Tabs<K extends string>({ label, items, value, onChange, idPrefix, className = "", variant = "pill" }: {
  label: string; items: { key: K; label: ReactNode; count?: number; reserveCount?: boolean }[]; value: K; onChange: (key: K) => void;
  idPrefix: string; className?: string; variant?: "pill" | "underline";
}) {
  function onKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    const index = items.findIndex((i) => i.key === value);
    const next = event.key === "ArrowRight" ? index + 1 : event.key === "ArrowLeft" ? index - 1
      : event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : null;
    if (next === null) return;
    event.preventDefault();
    const target = items[(next + items.length) % items.length]!;
    onChange(target.key);
    requestAnimationFrame(() => document.getElementById(`${idPrefix}-tab-${target.key}`)?.focus());
  }
  const underline = variant === "underline";
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKeyDown}
      className={underline ? `flex min-w-0 shrink-0 gap-2 overflow-x-auto border-b border-line scrollbar-none ${className}`
        : `flex min-w-0 flex-wrap gap-2 rounded-lg border border-edge bg-surface p-1 ${className}`}>
      {items.map((item) => {
        const selected = item.key === value;
        if (underline) {
          return (
            <button key={item.key} type="button" role="tab" id={`${idPrefix}-tab-${item.key}`} aria-selected={selected}
              aria-controls={`${idPrefix}-panel`} tabIndex={selected ? 0 : -1} onClick={() => onChange(item.key)}
              className="subtab -mb-px inline-flex min-h-11 shrink-0 items-center whitespace-nowrap border-b-2 border-transparent px-2.5 text-sm font-semibold text-ink-3 hover:text-ink">
              {item.label}
            </button>
          );
        }
        return (
          <button key={item.key} type="button" role="tab" id={`${idPrefix}-tab-${item.key}`} aria-selected={selected}
            aria-controls={`${idPrefix}-panel`} tabIndex={selected ? 0 : -1} onClick={() => onChange(item.key)}
            className={`inline-flex min-h-11 grow items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-3 text-sm font-medium sm:grow-0 sm:px-4 sm:text-base ${selected ? "bg-inverse text-on-inverse" : "text-ink-2 hover:bg-accent-soft hover:text-ink"}`}>
            {item.label}
            {item.count || item.reserveCount ? <span aria-hidden={!item.count || undefined}
              className={`rounded-full bg-review px-1.5 text-sm font-medium text-on-review ${item.reserveCount ? "w-12 shrink-0 text-center tabular-nums" : ""} ${!item.count ? "invisible" : ""}`}>{item.count || "000"}</span> : null}
          </button>
        );
      })}
    </div>
  );
}

export function tabPanelProps(idPrefix: string, key: string) {
  return { role: "tabpanel", id: `${idPrefix}-panel`, "aria-labelledby": `${idPrefix}-tab-${key}`, tabIndex: -1 } as const;
}

/** A marigold coin that marks a cost; the text beside it always says what it costs. */
export function Coin() {
  return <span aria-hidden="true" className="inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-gold text-sm font-semibold text-on-gold">₹</span>;
}
