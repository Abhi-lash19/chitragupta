// Application-owned primitives. Every interactive control is at least 44 x 44 CSS px (V4).
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { useId } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-on-accent hover:bg-accent-strong shadow-sm",
  secondary: "bg-surface text-ink border border-control hover:bg-subtle",
  ghost: "bg-transparent text-ink-2 hover:bg-subtle hover:text-ink",
  danger: "bg-danger text-on-accent hover:bg-ink shadow-sm",
};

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
      className={`inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-md px-4 text-base font-medium disabled:cursor-not-allowed disabled:opacity-50 aria-disabled:cursor-wait aria-disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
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
  return <Tag {...rest} className={`rounded-lg border border-line bg-surface p-5 shadow-sm ${className}`}>{children}</Tag>;
}

export function SectionTitle({ children, id }: { children: ReactNode; id?: string }) {
  return <h2 id={id} className="font-serif text-lg font-semibold text-ink">{children}</h2>;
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

export function PageHeader({ title, description, children }: { title: string; description?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex flex-col gap-2 pb-5">
      <h1 className="font-serif text-2xl font-semibold text-ink lg:text-3xl">{title}</h1>
      {description ? <div className="text-base text-ink-2">{description}</div> : null}
      {children}
    </header>
  );
}
