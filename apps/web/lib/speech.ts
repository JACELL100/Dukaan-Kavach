"use client";

export const speechSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;

function pickVoice(lang: string): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices();
  const base = lang.split("-")[0];
  return voices.find((v) => v.lang === lang) || voices.find((v) => v.lang.startsWith(base)) || (base === "mr" ? voices.find((v) => v.lang.startsWith("hi")) : undefined);
}

let current: HTMLAudioElement | null = null;

/** Neural MP3 from our backend (works on laptops with no Hindi voice); falls back to the browser's speech engine. */
export function speak(text: string, lang = "hi-IN", hooks: { onStart?: () => void; onEnd?: () => void } = {}) {
  if (!text) {
    hooks.onEnd?.();
    return;
  }
  serverSpeak(text, lang, hooks).catch(() => browserSpeak(text, lang, hooks));
}

async function serverSpeak(text: string, lang: string, hooks: { onStart?: () => void; onEnd?: () => void }) {
  const { env } = await import("./env");
  const { authHeaders } = await import("./auth");
  const r = await fetch(`${env.apiUrl}/v1/tts?${new URLSearchParams({ text, lang: lang.slice(0, 2) })}`, { headers: await authHeaders() });
  if (!r.ok) throw new Error(`tts ${r.status}`);
  const url = URL.createObjectURL(await r.blob());
  current?.pause();
  if (speechSupported()) window.speechSynthesis.cancel();
  const a = new Audio(url);
  current = a;
  a.onplay = () => hooks.onStart?.();
  a.onended = () => { URL.revokeObjectURL(url); hooks.onEnd?.(); };
  a.onerror = () => { URL.revokeObjectURL(url); hooks.onEnd?.(); };
  await a.play();
}

function browserSpeak(text: string, lang: string, hooks: { onStart?: () => void; onEnd?: () => void }) {
  if (!speechSupported()) {
    hooks.onEnd?.();
    return;
  }
  const synth = window.speechSynthesis;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  const v = pickVoice(lang);
  if (v) u.voice = v;
  u.rate = 0.95;
  u.onstart = () => hooks.onStart?.();
  u.onend = () => hooks.onEnd?.();
  u.onerror = () => hooks.onEnd?.();
  synth.speak(u);
}

/** Browsers block audio until a user gesture: call this from a click to unlock. */
export function unlockSpeech() {
  if (!speechSupported()) return;
  window.speechSynthesis.getVoices();
  const u = new SpeechSynthesisUtterance(" ");
  u.volume = 0;
  window.speechSynthesis.speak(u);
}
