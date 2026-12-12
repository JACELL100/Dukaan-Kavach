"use client";

export const speechSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;

function pickVoice(lang: string): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices();
  const base = lang.split("-")[0];
  return voices.find((v) => v.lang === lang) || voices.find((v) => v.lang.startsWith(base)) || (base === "mr" ? voices.find((v) => v.lang.startsWith("hi")) : undefined);
}

export function speak(text: string, lang = "hi-IN", hooks: { onStart?: () => void; onEnd?: () => void } = {}) {
  if (!speechSupported() || !text) {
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
