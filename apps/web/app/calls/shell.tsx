"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { RoleGate } from "@/components/gate";
import { AuthButton, DevRoleSwitcher, Footer, GlassBar } from "@/components/nav";
import { ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/logo";
import { Skeleton } from "@/components/ui";

/** Ops + insurer only (RoleGate "insurer" also admits ops). Merchants never see this page. */
export function CallsShell({ children }: { children: ReactNode }) {
  return (
    <>
      <GlassBar>
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-5">
          <Link href="/" className="flex shrink-0 items-center gap-2 text-[17px]"><Wordmark /> <span className="hidden text-fg-2 sm:inline">· Calls</span></Link>
          <div className="flex items-center gap-2">
            <Link href="/ops" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg sm:flex">Ops</Link>
            <Link href="/insurer" className="hidden h-8 items-center rounded-full px-3 text-[13px] text-fg-2 hover:text-fg sm:flex">Insurer</Link>
            <div className="hidden md:block"><DevRoleSwitcher /></div>
            <ThemeToggle />
            <AuthButton />
          </div>
        </div>
      </GlassBar>
      <main id="main" className="mx-auto min-h-[70vh] max-w-7xl px-5 py-10">
        <RoleGate role="insurer" fallback={<Skeleton className="h-96 rounded-[24px]" />}>{() => children}</RoleGate>
      </main>
      <Footer />
    </>
  );
}
