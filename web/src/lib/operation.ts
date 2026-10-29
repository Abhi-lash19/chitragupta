"use client";
// Idempotency keys for explicit user actions (lesson creation, regeneration, tutor turns). A key is reused
// only while the same request is retried after an unknown outcome, so a lost response never duplicates work;
// any definitive answer, or a changed request, starts a fresh key.
import { useCallback, useRef } from "react";
import type { ApiError } from "./api/client";
import { newOperationId } from "./citations";

/** Errors after which the server may or may not have saved the request. */
export function outcomeUnknown(error: ApiError): boolean {
  return error.code === "database_unavailable" || error.code === "internal_error" || error.code === "operation_uncertain";
}

export function useOperationKey(length = 32): { keyFor: (request: string) => string; settle: () => void } {
  const pending = useRef<{ request: string; key: string } | null>(null);
  const keyFor = useCallback((request: string) => {
    if (pending.current?.request !== request) pending.current = { request, key: newOperationId().slice(0, length) };
    return pending.current.key;
  }, [length]);
  const settle = useCallback(() => { pending.current = null; }, []);
  return { keyFor, settle };
}
