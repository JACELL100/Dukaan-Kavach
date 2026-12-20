"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { motion } from "framer-motion";
import { LogIn, LogOut } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { LOCALE_COOKIE, localeNames, locales, type Locale } from "@/i18n/config";
import { env, supabaseConfigured } from "@/lib/env";
import { getDevUser, setDevUser, signOut, type Role } from "@/lib/auth";
import { useSession } from "./session";
import { ThemeToggle } from "./theme";
import { Wordmark } from "./logo";
import { cn } from "./cn";
import { spring } from "./motion";

export function LocaleSwitcher({ className }: { className?: string }) {
  const locale = useLocale() as Locale;
  const router = useRouter();
  const t = useTranslations("common");
  const set = (l: Locale) => {
    document.cookie = `${LOCALE_COOKIE}=${l}; path=/; max-age=31536000; samesite=lax`;
    router.refresh();
  };
  return (
    <div role="radiogroup" aria-label={t("language")} className={cn("flex rounded-full bg-surface-2 p-0.5", className)}>
      {locales.map((l) => (
        <button
          key={l}
          role="radio"
          aria-checked={l === locale}
          onClick={() => set(l)}
          className={cn("relative h-7 rounded-full px-2.5 text-[12px] font-medium transition-colors", l === locale ? "text-fg" : "text-fg-2 hover:text-fg")}
        >
          {l === locale && <motion.span layoutId="locale-pill" transition={spring} className="absolute inset-0 rounded-full bg-surface shadow-card" />}
          <span className="relative">{localeNames[l]}</span>
        </button>
      ))}
    </div>
  );
}

export function DevRoleSwitcher() {
  const [role, setRole] = useState<Role | null>(null);
  useEffect(() => {
    const read = () => setRole(getDevUser());
    read();
    window.addEventListener("dk-auth", read);
    return () => window.removeEventListener("dk-auth", read);
  }, []);
  if (!env.devAuth) return null;
  return (
    <div className="flex items-center gap-1 rounded-full border border-dashed border-warning/60 p-0.5 text-[12px]" title="Dev auth (X-Dev-User)">
      <span className="px-1.5 font-medium text-warning">DEV</span>
      {(["merchant", "ops", "insurer"] as Role[]).map((r) => (
        <button
          key={r}
          onClick={() => setDevUser(role === r ? null : r)}
          aria-pressed={role === r}
          className={cn("h-6 rounded-full px-2 font-medium transition-colors", role === r ? "bg-warning text-black" : "text-fg-2 hover:text-fg")}
        >
          {r}
        </button>
      ))}
    </div>
  );
}

export function AuthButton() {
  const t = useTranslations("common");
  const { signedIn, me } = useSession();
  if (!supabaseConfigured) return null;
  if (signedIn && me?.user.email)
    return (
      <button onClick={() => signOut()} className="flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] text-fg-2 hover:bg-surface-2 hover:text-fg" aria-label={t("signOut")}>
        <LogOut className="size-3.5" />
        <span className="hidden sm:inline">{t("signOut")}</span>
      </button>
    );
  return (
    <Link href="/login" className="btn-metal flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-medium">
      <LogIn className="size-3.5" /> {t("signIn")}
    </Link>
  );
}

export function GlassBar({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("sticky top-0 z-40 border-b border-line bg-glass backdrop-blur-xl backdrop-saturate-150", className)}>
      {children}
    </div>
  );
}

export function SiteNav() {
  const t = useTranslations("nav");
  return (
    <GlassBar>
      <nav className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-5">
        <Link href="/" className="text-[17px]" aria-label="Dukaan Kavach home">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-1.5 sm:gap-2">
          <Link href="/soundbox" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg md:flex">{t("soundbox")}</Link>
          <Link href="/m" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg md:flex">{t("merchant")}</Link>
          <Link href="/ops" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg md:flex">{t("ops")}</Link>
          <Link href="/insurer" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg md:flex">Insurer</Link>
          <div className="hidden lg:block"><DevRoleSwitcher /></div>
          <ThemeToggle />
          <AuthButton />
        </div>
      </nav>
    </GlassBar>
  );
}

export function useActive() {
  const path = usePathname();
  return (href: string, exact = false) => (exact ? path === href : path === href || path.startsWith(href + "/"));
}

export function Footer() {
  const t = useTranslations("footer");
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-5 py-8 text-[12px] text-fg-2 sm:flex-row sm:items-center sm:justify-between">
        <span>{t("built")}</span>
        <span>
          {t("data")}{" "}
          <a className="underline-offset-2 hover:underline" href="https://open-meteo.com" target="_blank" rel="noreferrer">Open-Meteo</a> ·{" "}
          <a className="underline-offset-2 hover:underline" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap</a> ·{" "}
          <a className="underline-offset-2 hover:underline" href="https://openfreemap.org" target="_blank" rel="noreferrer">OpenFreeMap</a> ·{" "}
          <a className="underline-offset-2 hover:underline" href="https://www.gdeltproject.org" target="_blank" rel="noreferrer">GDELT</a>
        </span>
      </div>
    </footer>
  );
}
