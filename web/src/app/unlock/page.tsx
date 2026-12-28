"use client";
// Session bootstrap (O1, D-83): the owner's passphrase (works any time, sessions survive restarts) or the
// one-time launch token that `chitragupta serve` printed in its terminal. Either goes only to
// POST /api/v1/session; it is never put in a URL, storage or logs.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { KeyIcon } from "@/components/icons";
import { Button, Card, PageHeader } from "@/components/ui";
import { asApiError, useApi } from "@/lib/api/provider";

type Mode = "passphrase" | "token";

const MODES: Record<Mode, { option: string; label: string; min: number; max: number; heading: string; hint: string }> = {
  passphrase: {
    option: "Use passphrase", label: "Passphrase", min: 12, max: 512, heading: "Enter your passphrase",
    hint: "Set it once with chitragupta set-passphrase. It works any time, and you stay signed in when the server restarts.",
  },
  token: {
    option: "Use launch token", label: "Launch token", min: 16, max: 128, heading: "Paste the launch token",
    hint: "The terminal running chitragupta serve shows it once. It cannot be reused.",
  },
};

const MESSAGES: Record<Mode, Record<string, string>> = {
  passphrase: {
    unauthenticated: "That passphrase was not accepted. Check it and try again, or set a new one with chitragupta set-passphrase.",
    rate_limited: "Too many attempts. Wait a minute, then try again.",
    invalid_request: "A passphrase has at least 12 characters.",
  },
  token: {
    unauthenticated: "That token was not accepted. Each launch token works once: copy the current one from the terminal, or restart the server to get a new one.",
    rate_limited: "Too many attempts. Wait a minute, then try again.",
    invalid_request: "That does not look like a launch token. Paste the whole token from the terminal.",
  },
};

export default function UnlockPage() {
  const api = useApi();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("passphrase");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const current = MODES[mode];

  function choose(next: Mode) {
    setMode(next);
    setSecret("");
    setMessage(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    // A launch token is pasted (trim stray whitespace); a passphrase is used exactly as typed.
    const value = mode === "token" ? secret.trim() : secret;
    if (value.length < current.min || value.length > current.max) {
      setMessage(MESSAGES[mode].invalid_request!);
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.createSession(mode === "token" ? { launch_token: value } : { passphrase: value });
      setSecret("");
      router.replace("/");
    } catch (failure) {
      const code = asApiError(failure).code;
      setMessage(MESSAGES[mode][code] ?? "The service could not start a session. Check that it is running, then try again.");
      setBusy(false);
    }
  }

  return (
    <div data-ui-state={!api ? "loading" : message ? "error" : "ready"} className="mx-auto flex w-full max-w-xl flex-col gap-6">
      <PageHeader title="Unlock your library" description="Sign in with your passphrase, or with the one-time launch token from the terminal." />
      <Card className="flex flex-col gap-5" aria-labelledby="unlock-heading">
        <div className="flex items-start gap-4">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong"><KeyIcon /></div>
          <div className="flex flex-col gap-1">
            <h2 id="unlock-heading" className="font-serif text-xl font-semibold">{current.heading}</h2>
            <p className="text-base text-ink-2">{current.hint}</p>
          </div>
        </div>
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          <fieldset className="flex flex-col gap-1.5">
            <legend className="pb-1.5 text-sm font-medium text-ink-2">Sign in with</legend>
            <div className="grid grid-cols-2 gap-2 rounded-md bg-subtle p-1">
              {(Object.keys(MODES) as Mode[]).map((value) => (
                <label key={value} className={`flex min-h-11 cursor-pointer items-center justify-center rounded-sm px-2 text-center text-sm font-medium has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus ${mode === value ? "bg-accent text-on-accent shadow-sm" : "text-ink-2 hover:bg-surface hover:text-ink"}`}>
                  <input type="radio" name="unlock-mode" value={value} checked={mode === value} onChange={() => choose(value)} className="sr-only" />
                  {MODES[value].option}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="unlock-secret" className="text-sm font-medium text-ink-2">{current.label}</label>
            <input id="unlock-secret" type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoFocus
              autoComplete={mode === "passphrase" ? "current-password" : "off"} spellCheck={false} maxLength={current.max}
              aria-describedby="unlock-message"
              className="min-h-11 w-full rounded-md border border-control bg-surface px-3 font-mono text-base text-ink" />
          </div>
          <div id="unlock-message" role="status" aria-live="polite" className="min-h-6">
            {message ? <p className="text-base text-danger">{message}</p> : null}
          </div>
          <Button type="submit" variant="primary" disabled={!api || !secret.trim()} busy={busy} className="self-start">{busy ? "Unlocking…" : "Unlock"}</Button>
        </form>
      </Card>
      <p className="text-sm text-ink-3">
        Already unlocked? <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">Go to Home</Link>
      </p>
    </div>
  );
}
