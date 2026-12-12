export const locales = ["en", "hi", "mr"] as const;
export type Locale = (typeof locales)[number];
export const LOCALE_COOKIE = "NEXT_LOCALE";
export const localeNames: Record<Locale, string> = { en: "English", hi: "हिन्दी", mr: "मराठी" };
export const speechLang: Record<Locale, string> = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };
