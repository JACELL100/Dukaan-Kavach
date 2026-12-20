"use client";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { RoleGate } from "@/components/gate";
import { AuthButton, DevRoleSwitcher, Footer, GlassBar, LocaleSwitcher, useActive } from "@/components/nav";
import { ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/logo";
import { Skeleton } from "@/components/ui";
import { spring } from "@/components/motion";
import { cn } from "@/components/cn";

const tabs = [
  { href: "/ops", k: "overview", exact: true },
  { href: "/ops/events", k: "events" },
  { href: "/ops/replay", k: "replay" },
  { href: "/ops/backtest", k: "backtest" },
  { href: "/ops/lender", k: "lender" },
  { href: "/ops/settings", k: "settings" },
] as const;
const extra = [{ href: "/calls", label: "AI calls" }, { href: "/insurer", label: "Insurer" }];

export function OpsShell({ children }: { children: ReactNode }) {
  const t = useTranslations("opsnav");
  const active = useActive();
  return (
    <>
      <GlassBar>
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-5">
          <Link href="/" className="flex shrink-0 items-center gap-2 text-[17px]">
            <Wordmark /> <span className="hidden text-fg-2 sm:inline">· {t("console")}</span>
          </Link>
          <div className="flex items-center gap-2">
            <div className="hidden md:block"><DevRoleSwitcher /></div>
            <div className="hidden sm:block"><LocaleSwitcher /></div>
            <ThemeToggle />
            <AuthButton />
          </div>
        </div>
        <nav className="no-scrollbar mx-auto flex max-w-7xl gap-1 overflow-x-auto px-3" aria-label="Ops">
          {tabs.map(({ href, k, ...r }) => {
            const on = active(href, "exact" in r) || (k === "events" && active("/ops/triggers"));
            return (
              <Link key={href} href={href} aria-current={on ? "page" : undefined} className={cn("relative shrink-0 px-3 pt-1 pb-3 text-[14px] font-medium transition-colors", on ? "text-fg" : "text-fg-2 hover:text-fg")}>
                {t(k)}
                {on && <motion.span layoutId="ops-tab" transition={spring} className="absolute inset-x-3 bottom-0 h-0.5 rounded-full bg-accent" />}
              </Link>
            );
          })}
          {extra.map((x) => <Link key={x.href} href={x.href} className="relative shrink-0 px-3 pt-1 pb-3 text-[14px] font-medium text-fg-2 transition-colors hover:text-fg">{x.label}</Link>)}
        </nav>
      </GlassBar>
      <div className="mx-auto max-w-7xl px-5 pt-3 md:hidden"><DevRoleSwitcher /></div>
      <main id="main" className="mx-auto min-h-[70vh] max-w-7xl px-5 py-10">
        <RoleGate role="ops" fallback={<Skeleton className="h-96 rounded-[24px]" />}>{() => children}</RoleGate>
      </main>
      <Footer />
    </>
  );
}
