"use client";
import { useEffect, useState } from "react";
import { getSupabase } from "@/lib/supabase/client";

/**
 * Calls `onChange` whenever a row in one of `tables` changes (Supabase Realtime).
 * Returns "realtime" when subscribed, "polling" when Realtime isn't configured,
 * so callers can fall back to polling the API.
 */
export function useTableChanges(tables: string[], onChange: () => void, enabled = true): "realtime" | "polling" | "connecting" {
  const sb = getSupabase();
  const [mode, setMode] = useState<"realtime" | "polling" | "connecting">(sb ? "connecting" : "polling");
  const key = tables.join(",");
  useEffect(() => {
    if (!enabled) return;
    if (!sb) {
      setMode("polling");
      return;
    }
    let ch = sb.channel(`dk-${key}-${Math.random().toString(36).slice(2)}`);
    for (const t of key.split(",")) ch = ch.on("postgres_changes", { event: "*", schema: "public", table: t }, () => onChange());
    ch.subscribe((status) => setMode(status === "SUBSCRIBED" ? "realtime" : status === "CHANNEL_ERROR" || status === "TIMED_OUT" ? "polling" : "connecting"));
    return () => {
      sb.removeChannel(ch);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled]);
  return mode;
}
