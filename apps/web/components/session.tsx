"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { getDevUser } from "@/lib/auth";
import { getSupabase } from "@/lib/supabase/client";
import type { Me } from "@/lib/types";

type Session = {
  ready: boolean;
  signedIn: boolean;
  me: Me | null;
  error: ApiError | null;
  reload: () => void;
};

const Ctx = createContext<Session>({ ready: false, signedIn: false, me: null, error: null, reload: () => {} });

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Omit<Session, "reload">>({ ready: false, signedIn: false, me: null, error: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    let alive = true;
    (async () => {
      const dev = getDevUser();
      const sb = getSupabase();
      const hasSession = sb ? Boolean((await sb.auth.getSession()).data.session) : false;
      if (!dev && !hasSession) {
        alive && setState({ ready: true, signedIn: false, me: null, error: null });
        return;
      }
      try {
        const me = await apiFetch<Me>("/v1/me");
        alive && setState({ ready: true, signedIn: true, me, error: null });
      } catch (e) {
        alive && setState({ ready: true, signedIn: true, me: null, error: e as ApiError });
      }
    })();
    return () => {
      alive = false;
    };
  }, [tick]);

  useEffect(() => {
    const on = () => setTick((t) => t + 1);
    window.addEventListener("dk-auth", on);
    const sub = getSupabase()?.auth.onAuthStateChange((ev) => {
      if (ev === "SIGNED_IN" || ev === "SIGNED_OUT") on();
    });
    return () => {
      window.removeEventListener("dk-auth", on);
      sub?.data.subscription.unsubscribe();
    };
  }, []);

  return <Ctx.Provider value={{ ...state, reload }}>{children}</Ctx.Provider>;
}

export const useSession = () => useContext(Ctx);
