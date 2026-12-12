"use client";
import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";

export const themeScript = `(function(){try{var t=localStorage.getItem('dk-theme');var d=t?t==='dark':matchMedia('(prefers-color-scheme: dark)').matches;document.documentElement.classList.toggle('dark',d)}catch(e){}})()`;

export function ThemeToggle() {
  const t = useTranslations("common");
  const [dark, setDark] = useState<boolean | null>(null);
  useEffect(() => setDark(document.documentElement.classList.contains("dark")), []);
  const toggle = () => {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("dk-theme", next ? "dark" : "light");
    setDark(next);
    window.dispatchEvent(new Event("dk-theme"));
  };
  return (
    <button onClick={toggle} aria-label={t("toggleTheme")} className="grid size-9 place-items-center rounded-full text-fg-2 transition-colors hover:bg-surface-2 hover:text-fg">
      {dark ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
    </button>
  );
}

export function useIsDark() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    const read = () => setDark(document.documentElement.classList.contains("dark"));
    read();
    window.addEventListener("dk-theme", read);
    return () => window.removeEventListener("dk-theme", read);
  }, []);
  return dark;
}
