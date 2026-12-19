"use client";
import { useLocale, useTranslations } from "next-intl";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, Mic, Volume2, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { post, type ApiError } from "@/lib/api";
import { speak, unlockSpeech } from "@/lib/speech";
import { speechLang, type Locale } from "@/i18n/config";
import { spring } from "@/components/motion";
import { cn } from "@/components/cn";

type Msg = { id: number; role: "user" | "bot"; text: string; lang?: string; error?: boolean };
type ChatRes = { answer: string; lang: string; source: string };
type VoiceRes = ChatRes & { transcript: string };

export default function Assistant() {
  const t = useTranslations("assistant");
  const locale = useLocale() as Locale;
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [speakOn, setSpeakOn] = useState(true);
  const rec = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const endRef = useRef<HTMLDivElement>(null);
  const idRef = useRef(0);

  useEffect(() => {
    // Braces matter: returning scrollIntoView()'s result would make React treat it as a cleanup function and crash.
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, busy]);

  const add = (m: Omit<Msg, "id">) => setMsgs((x) => [...x, { ...m, id: ++idRef.current }]);
  const answer = (r: ChatRes) => {
    add({ role: "bot", text: r.answer, lang: r.lang });
    if (speakOn) speak(r.answer, speechLang[(r.lang as Locale) in speechLang ? (r.lang as Locale) : locale]);
  };
  const fail = (e: unknown) => add({ role: "bot", text: (e as ApiError).message || t("error"), error: true });

  const send = async (q: string) => {
    if (!q.trim() || busy) return;
    unlockSpeech();
    add({ role: "user", text: q });
    setText("");
    setBusy(true);
    try {
      answer(await post<ChatRes>("/v1/assistant/chat", { message: q, lang: locale }));
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const start = async () => {
    if (busy || recording) return;
    unlockSpeech();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const r = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      r.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunks.current, { type: r.mimeType || "audio/webm" });
        if (blob.size < 1200) return;
        const fd = new FormData();
        fd.append("audio", blob, "voice.webm");
        fd.append("lang", locale);
        setBusy(true);
        try {
          const res = await post<VoiceRes>("/v1/assistant/voice", fd);
          add({ role: "user", text: res.transcript });
          answer(res);
        } catch (e) {
          fail(e);
        } finally {
          setBusy(false);
        }
      };
      r.start();
      rec.current = r;
      setRecording(true);
    } catch {
      add({ role: "bot", text: t("micDenied"), error: true });
    }
  };
  const stop = () => {
    if (rec.current?.state === "recording") rec.current.stop();
    setRecording(false);
  };

  const suggestions = [t("q1"), t("q2"), t("q3")];

  return (
    <div className="flex min-h-[calc(100dvh-7.5rem)] flex-col lg:min-h-full">
      <div className="flex-1 space-y-3 p-4">
        {msgs.length === 0 && (
          <div className="pt-6 text-center">
            <h1 className="text-[28px] font-semibold tracking-tight">{t("title")}</h1>
            <p className="mt-1 text-[15px] text-fg-2">{t("sub")}</p>
            <div className="mt-6 flex flex-col gap-2">
              {suggestions.map((s) => (
                <button key={s} onClick={() => send(s)} className="rounded-2xl bg-surface px-4 py-3 text-left text-[15px] shadow-card transition-transform active:scale-[0.99]">{s}</button>
              ))}
            </div>
          </div>
        )}
        <AnimatePresence initial={false}>
          {msgs.map((m) => (
            <motion.div key={m.id} layout initial={{ opacity: 0, y: 12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={spring} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
              <div className={cn("max-w-[85%] rounded-[20px] px-4 py-2.5 text-[15px] leading-relaxed", m.role === "user" ? "rounded-br-md bg-accent text-accent-fg" : m.error ? "rounded-bl-md bg-danger/10 text-danger" : "rounded-bl-md bg-surface shadow-card")}>
                {m.text}
                {m.role === "bot" && !m.error && (
                  <button onClick={() => speak(m.text, speechLang[(m.lang as Locale) in speechLang ? (m.lang as Locale) : locale])} aria-label={t("readAloud")} className="ml-2 inline-grid size-6 place-items-center rounded-full align-middle text-fg-2 hover:bg-surface-2">
                    <Volume2 className="size-3.5" />
                  </button>
                )}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
        {busy && (
          <div className="flex gap-1 px-2 py-3" aria-live="polite" aria-label={t("thinking")}>
            {[0, 1, 2].map((i) => <motion.span key={i} className="size-2 rounded-full bg-fg-2" animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: i * 0.15 }} />)}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="sticky bottom-14 border-t border-line bg-glass p-3 backdrop-blur-xl lg:bottom-[68px]">
        <div className="mb-2 flex items-center justify-between px-1 text-[12px] text-fg-2">
          <span>{recording ? t("listening") : t("holdHint")}</span>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={speakOn} onChange={(e) => setSpeakOn(e.target.checked)} className="accent-[var(--accent)]" /> {t("speakAnswers")}</label>
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="flex items-center gap-2">
          <motion.button
            type="button"
            aria-label={t("hold")}
            onPointerDown={(e) => { e.preventDefault(); start(); }}
            onPointerUp={stop}
            onPointerLeave={stop}
            onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); start(); } }}
            onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") stop(); }}
            animate={recording ? { scale: 1.12 } : { scale: 1 }}
            transition={spring}
            className={cn("relative grid size-11 shrink-0 touch-none place-items-center rounded-full", recording ? "bg-danger text-white" : "bg-accent-soft text-accent")}
          >
            {recording && <motion.span className="absolute inset-0 rounded-full bg-danger" animate={{ scale: [1, 1.6], opacity: [0.5, 0] }} transition={{ repeat: Infinity, duration: 1 }} />}
            <Mic className="relative size-5" />
          </motion.button>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder={t("placeholder")} className="h-11 min-w-0 flex-1 rounded-full bg-surface-2 px-4 text-[15px] outline-none placeholder:text-fg-2 focus-visible:ring-2 focus-visible:ring-accent" />
          <button type="submit" disabled={!text.trim() || busy} aria-label={t("send")} className="grid size-11 shrink-0 place-items-center rounded-full bg-accent text-accent-fg disabled:opacity-40">
            {busy ? <Loader2 className="size-5 animate-spin" /> : <ArrowUp className="size-5" />}
          </button>
        </form>
      </div>
    </div>
  );
}
