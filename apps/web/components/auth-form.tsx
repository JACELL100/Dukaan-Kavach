"use client";
import { AnimatePresence, motion } from "framer-motion";
import { Eye, EyeOff, Loader2, Mail } from "lucide-react";
import { useState } from "react";
import { signInWithGoogle, signInWithPassword, signUpWithPassword } from "@/lib/auth";
import { supabaseConfigured } from "@/lib/env";
import { useSession } from "./session";
import { Segmented } from "./segmented";
import { Button } from "./ui";
import { cn } from "./cn";

const field = "h-12 w-full rounded-2xl bg-surface-2 px-4 text-[15px] text-fg ring-1 ring-inset ring-line outline-none transition focus:ring-2 focus:ring-accent placeholder:text-fg-2/70";

/** Email + password (sign in / create account) with Google as an alternative. */
export function AuthForm({ next = "/m", onDone }: { next?: string; onDone?: () => void }) {
  const { reload } = useSession();
  const [mode, setMode] = useState<"in" | "up">("in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "error" | "ok"; text: string } | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || pw.length < 6) return setMsg({ tone: "error", text: "Enter your email and a password of at least 6 characters." });
    setBusy(true); setMsg(null);
    if (mode === "in") {
      const err = await signInWithPassword(email, pw);
      if (err) setMsg({ tone: "error", text: err === "Invalid login credentials" ? "That email and password don't match." : err });
      else { reload(); onDone?.(); }
    } else {
      const r = await signUpWithPassword(email, pw, name);
      if (r.error) setMsg({ tone: "error", text: r.error });
      else if (r.needsConfirm) setMsg({ tone: "ok", text: "Check your inbox to confirm your email, then sign in." });
      else { reload(); onDone?.(); }
    }
    setBusy(false);
  };

  if (!supabaseConfigured) return <p className="text-[13px] text-warning">Sign-in is not configured.</p>;
  return (
    <div className="w-full text-left">
      <div className="flex justify-center">
        <Segmented id="auth-mode" value={mode} onChange={(v) => { setMode(v as "in" | "up"); setMsg(null); }} options={[{ value: "in", label: "Sign in" }, { value: "up", label: "Create account" }]} />
      </div>
      <form onSubmit={submit} className="mt-6 space-y-3">
        <AnimatePresence initial={false}>
          {mode === "up" && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
              <input className={field} placeholder="Your name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
            </motion.div>
          )}
        </AnimatePresence>
        <input className={field} type="email" placeholder="Email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <div className="relative">
          <input className={cn(field, "pr-12")} type={show ? "text" : "password"} placeholder="Password" autoComplete={mode === "in" ? "current-password" : "new-password"} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"} className="absolute right-3 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-full text-fg-2 hover:text-fg">
            {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
          </button>
        </div>
        {msg && <p role="alert" className={cn("text-[13px]", msg.tone === "error" ? "text-danger" : "text-success")}>{msg.text}</p>}
        <Button type="submit" size="lg" className="w-full" disabled={busy}>
          {busy ? <Loader2 className="size-4 animate-spin" /> : <Mail className="size-4" />} {mode === "in" ? "Sign in with email" : "Create account"}
        </Button>
      </form>
      <div className="my-5 flex items-center gap-3 text-[12px] uppercase tracking-[0.2em] text-fg-2"><span className="h-px flex-1 bg-line" />or<span className="h-px flex-1 bg-line" /></div>
      <Button size="lg" variant="secondary" className="w-full" onClick={() => signInWithGoogle(next)}>
        <svg viewBox="0 0 24 24" className="size-4" aria-hidden><path fill="#4285F4" d="M21.6 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.4a4.6 4.6 0 0 1-2 3v2.5h3.2c1.9-1.7 3-4.3 3-7.3Z" /><path fill="#34A853" d="M12 22c2.7 0 5-.9 6.6-2.4l-3.2-2.5c-.9.6-2 1-3.4 1-2.6 0-4.8-1.8-5.6-4.1H3.1v2.6A10 10 0 0 0 12 22Z" /><path fill="#FBBC05" d="M6.4 14c-.2-.6-.3-1.3-.3-2s.1-1.4.3-2V7.4H3.1a10 10 0 0 0 0 9.2L6.4 14Z" /><path fill="#EA4335" d="M12 6c1.5 0 2.8.5 3.8 1.5l2.8-2.8A10 10 0 0 0 3.1 7.4L6.4 10C7.2 7.7 9.4 6 12 6Z" /></svg>
        Continue with Google
      </Button>
    </div>
  );
}
