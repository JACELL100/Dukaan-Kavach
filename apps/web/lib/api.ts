"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { authHeaders } from "@/lib/auth";
import { env } from "@/lib/env";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...(await authHeaders()) };
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${env.apiUrl}${path}`, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } });
  } catch {
    throw new ApiError(0, "network");
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = j?.error?.message || (typeof j.detail === "string" ? j.detail : j.message) || msg;
    } catch {}
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const post = <T,>(path: string, body?: unknown) =>
  apiFetch<T>(path, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) });

export type ApiState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
  reload: () => void;
};

/** Minimal data hook. Pass null to skip. Optional polling interval (ms). */
export function useApi<T>(path: string | null, opts: { refreshMs?: number } = {}): ApiState<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [loading, setLoading] = useState(Boolean(path));
  const [tick, setTick] = useState(0);
  const first = useRef(true);

  useEffect(() => {
    first.current = true;
    setData(undefined);
  }, [path]);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    let alive = true;
    if (first.current) setLoading(true);
    apiFetch<T>(path)
      .then((d) => alive && (setData(d), setError(undefined)))
      .catch((e: ApiError) => alive && setError(e))
      .finally(() => {
        if (!alive) return;
        first.current = false;
        setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [path, tick]);

  useEffect(() => {
    if (!path || !opts.refreshMs) return;
    const id = setInterval(() => setTick((t) => t + 1), opts.refreshMs);
    return () => clearInterval(id);
  }, [path, opts.refreshMs]);

  useEffect(() => {
    const on = () => setTick((t) => t + 1);
    window.addEventListener("dk-auth", on);
    return () => window.removeEventListener("dk-auth", on);
  }, []);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}
