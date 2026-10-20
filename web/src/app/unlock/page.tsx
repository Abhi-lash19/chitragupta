"use client";
// O1 session bootstrap: the user pastes the one-time launch token that `chitragupta serve` printed in its
// terminal. The token goes only to POST /api/v1/session; it is never put in a URL, storage or logs.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { KeyIcon } from "@/components/icons";
import { Button, Card, PageHeader } from "@/components/ui";
import { asApiError, useApi } from "@/lib/api/provider";

const MESSAGES: Record<string, string> = {
  unauthenticated: "That token was not accepted. Each launch token works once: copy the current one from the terminal, or restart the server to get a new one.",
  rate_limited: "Too many attempts. Wait a minute, then try again.",
  invalid_request: "That does not look like a launch token. Paste the whole token from the terminal.",
};

export default function UnlockPage() {
  const api = useApi();
  const router = useRouter();
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const value = token.trim();
    if (value.length < 16 || value.length > 128) {
      setMessage(MESSAGES.invalid_request!);
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.createSession({ launch_token: value });
      setToken("");
      router.replace("/");
    } catch (failure) {
      const code = asApiError(failure).code;
      setMessage(MESSAGES[code] ?? "The local service could not start a session. Check that it is running, then try again.");
      setBusy(false);
    }
  }

  return (
    <div data-ui-state={!api ? "loading" : message ? "error" : "ready"} className="mx-auto flex w-full max-w-xl flex-col gap-6">
      <PageHeader title="Unlock your library" description="Chitragupta runs only on this computer. Start it from a terminal to get a one-time launch token." />
      <Card className="flex flex-col gap-5" aria-labelledby="unlock-heading">
        <div className="flex items-start gap-4">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong"><KeyIcon /></div>
          <div className="flex flex-col gap-1">
            <h2 id="unlock-heading" className="font-serif text-xl font-semibold">Paste the launch token</h2>
            <p className="text-base text-ink-2">The terminal running <code className="font-mono text-sm">chitragupta serve</code> shows it once. It cannot be reused.</p>
          </div>
        </div>
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="launch-token" className="text-sm font-medium text-ink-2">Launch token</label>
            <input id="launch-token" type="password" value={token} onChange={(e) => setToken(e.target.value)} autoFocus
              autoComplete="off" spellCheck={false} maxLength={128} aria-describedby="unlock-message"
              className="min-h-11 w-full rounded-md border border-control bg-surface px-3 font-mono text-base text-ink" />
          </div>
          <div id="unlock-message" role="status" aria-live="polite" className="min-h-6">
            {message ? <p className="text-base text-danger">{message}</p> : null}
          </div>
          <Button type="submit" variant="primary" disabled={!api || !token.trim()} busy={busy} className="self-start">{busy ? "Unlocking…" : "Unlock"}</Button>
        </form>
      </Card>
      <p className="text-sm text-ink-3">
        Already unlocked? <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">Go to the library</Link>
      </p>
    </div>
  );
}
