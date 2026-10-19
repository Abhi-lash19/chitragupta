"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, type ApiClient } from "./client";
import { createApiClient } from "./create-client";

const ApiContext = createContext<ApiClient | null>(null);

export function ApiProvider({ children }: { children: ReactNode }) {
  const [client, setClient] = useState<ApiClient | null>(null);
  useEffect(() => {
    let active = true;
    void createApiClient().then((created) => { if (active) setClient(created); });
    return () => { active = false; };
  }, []);
  return <ApiContext.Provider value={client}>{children}</ApiContext.Provider>;
}

export function useApi(): ApiClient | null {
  return useContext(ApiContext);
}

export type Resource<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "error"; error: ApiError };

/**
 * Loads private data in the browser only (never SSR, prefetch or storage). Results are keyed by
 * request, so a new request reads as "loading" without resetting state inside the effect.
 */
export function useResource<T>(load: ((client: ApiClient) => Promise<T>) | null, deps: readonly (string | number | null | undefined)[]): [Resource<T>, () => void] {
  const client = useApi();
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ key: string; value: Resource<T> } | null>(null);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  const key = JSON.stringify([attempt, ...deps]);
  const enabled = load !== null;
  const loader = useRef(load);
  useEffect(() => { loader.current = load; });
  useEffect(() => {
    const run = loader.current;
    if (!client || !run) return;
    let active = true;
    run(client).then(
      (data) => { if (active) setResult({ key, value: { status: "ready", data } }); },
      (error: unknown) => { if (active) setResult({ key, value: { status: "error", error: asApiError(error) } }); },
    );
    return () => { active = false; };
  }, [client, key, enabled]);
  return [result && result.key === key ? result.value : { status: "loading" }, reload];
}

export function asApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError("internal_error", 500);
}
