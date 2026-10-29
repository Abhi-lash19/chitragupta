"use client";
// Bounded status polling (plan M2 "UI", invariant I10): at most every 5 s while the page is visible and work
// is active, doubling the wait after each failed read (up to 60 s), and stopping for good after 5 minutes
// without user interaction until the person resumes it. Inactivity is measured by the scheduled waits
// themselves, so it never depends on the wall clock.
import { useCallback, useEffect, useRef, useState } from "react";

export const POLL_MS = 5_000;
export const MAX_BACKOFF_MS = 60_000;
export const IDLE_LIMIT_MS = 5 * 60_000;

export type PollPhase = "off" | "live" | "backoff" | "hidden" | "idle";
export type PollState = { phase: PollPhase; delay: number; refreshes: number };

const INTERACTIONS = ["pointerdown", "keydown", "wheel", "touchstart"] as const;

/**
 * Calls `tick` while `active`. `tick` resolves true after a successful read and false after a failed one;
 * a terminal condition (finished work, ended session) must turn `active` off.
 */
export function usePolling(active: boolean, tick: () => Promise<boolean>): { state: PollState; resume: () => void } {
  const [state, setState] = useState<PollState>({ phase: "off", delay: POLL_MS, refreshes: 0 });
  const [generation, setGeneration] = useState(0);
  const tickRef = useRef(tick);
  useEffect(() => { tickRef.current = tick; });
  const idle = useRef(0);

  useEffect(() => {
    const reset = () => { idle.current = 0; };
    for (const name of INTERACTIONS) window.addEventListener(name, reset, { passive: true });
    return () => { for (const name of INTERACTIONS) window.removeEventListener(name, reset); };
  }, []);

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let timer: number | undefined;
    let failures = 0;
    idle.current = 0;

    const schedule = (delay: number) => {
      if (stopped) return;
      if (idle.current + delay > IDLE_LIMIT_MS) {
        setState((s) => ({ ...s, phase: "idle", delay }));
        return;
      }
      idle.current += delay;
      setState((s) => ({ ...s, phase: failures ? "backoff" : "live", delay }));
      timer = window.setTimeout(run, delay);
    };
    const run = async () => {
      if (stopped) return;
      if (document.visibilityState === "hidden") {
        setState((s) => ({ ...s, phase: "hidden" }));
        return;   // resumes from the visibilitychange listener
      }
      const ok = await tickRef.current().catch(() => false);
      if (stopped) return;
      failures = ok ? 0 : failures + 1;
      if (ok) setState((s) => ({ ...s, refreshes: s.refreshes + 1 }));
      schedule(failures ? Math.min(POLL_MS * 2 ** failures, MAX_BACKOFF_MS) : POLL_MS);
    };
    const visible = () => {
      if (document.visibilityState === "visible" && !stopped) {
        window.clearTimeout(timer);
        void run();
      }
    };
    document.addEventListener("visibilitychange", visible);
    schedule(POLL_MS);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [active, generation]);

  const resume = useCallback(() => setGeneration((n) => n + 1), []);
  return { state: active ? state : { ...state, phase: "off" }, resume };
}
