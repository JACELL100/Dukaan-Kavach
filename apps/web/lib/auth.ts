"use client";
import { getSupabase } from "@/lib/supabase/client";
import { env } from "@/lib/env";

export type Role = "merchant" | "ops" | "insurer";
export const DEV_COOKIE = "dk_dev_user";

export function getDevUser(): Role | null {
  if (!env.devAuth || typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp(`(?:^|; )${DEV_COOKIE}=(merchant|ops|insurer)`));
  return (m?.[1] as Role) ?? null;
}

export function setDevUser(role: Role | null) {
  if (role) document.cookie = `${DEV_COOKIE}=${role}; path=/; max-age=2592000; samesite=lax`;
  else document.cookie = `${DEV_COOKIE}=; path=/; max-age=0`;
  window.dispatchEvent(new Event("dk-auth"));
}

export async function authHeaders(): Promise<Record<string, string>> {
  const h: Record<string, string> = {};
  const dev = getDevUser();
  if (dev) h["X-Dev-User"] = dev;
  const sb = getSupabase();
  if (sb) {
    const { data } = await sb.auth.getSession();
    const token = data.session?.access_token;
    if (token) h["Authorization"] = `Bearer ${token}`;
  }
  return h;
}

export async function signInWithGoogle(next = "/m") {
  const sb = getSupabase();
  if (!sb) return false;
  await sb.auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}` },
  });
  return true;
}

export async function signOut() {
  setDevUser(null);
  await getSupabase()?.auth.signOut();
  window.dispatchEvent(new Event("dk-auth"));
}

/** Email + password sign-in (Supabase Auth). Returns an error message or null. */
export async function signInWithPassword(email: string, password: string): Promise<string | null> {
  const sb = getSupabase();
  if (!sb) return "Sign-in is not configured.";
  setDevUser(null);
  const { error } = await sb.auth.signInWithPassword({ email: email.trim(), password });
  if (!error) window.dispatchEvent(new Event("dk-auth"));
  return error ? error.message : null;
}

/** Email + password sign-up. Returns { error } or { needsConfirm } when the project requires email confirmation. */
export async function signUpWithPassword(email: string, password: string, name: string): Promise<{ error?: string; needsConfirm?: boolean }> {
  const sb = getSupabase();
  if (!sb) return { error: "Sign-up is not configured." };
  setDevUser(null);
  const { data, error } = await sb.auth.signUp({
    email: email.trim(), password,
    options: { data: { full_name: name.trim() || undefined }, emailRedirectTo: `${window.location.origin}/auth/callback?next=/m` },
  });
  if (error) return { error: error.message };
  if (!data.session) return { needsConfirm: true };
  window.dispatchEvent(new Event("dk-auth"));
  return {};
}
