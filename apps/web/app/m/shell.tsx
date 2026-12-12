"use client";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { motion } from "framer-motion";
import { Home, ReceiptIndianRupee, Landmark, MessageCircle, FileText, ArrowLeft } from "lucide-react";
import { createContext, useContext, useState, type ReactNode } from "react";
import { post } from "@/lib/api";
import type { Me } from "@/lib/types";
import { RoleGate } from "@/components/gate";
import { DevRoleSwitcher, LocaleSwitcher, useActive } from "@/components/nav";
import { ThemeToggle } from "@/components/theme";
import { ShieldGlyph } from "@/components/logo";
import { Button, EmptyState, Skeleton } from "@/components/ui";
import { useSession } from "@/components/session";
import { spring } from "@/components/motion";
import { cn } from "@/components/cn";

const MeCtx = createContext<Me | null>(null);
export const useMe = () => useContext(MeCtx)!;

export function MerchantShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-dvh lg:grid lg:place-items-center lg:bg-[radial-gradient(ellipse_at_top,var(--accent-soft),transparent_60%)] lg:py-10">
      <div className="hidden lg:fixed lg:top-6 lg:left-8 lg:flex lg:items-center lg:gap-3">
        <Link href="/" className="flex items-center gap-1.5 text-[13px] text-fg-2 hover:text-fg"><ArrowLeft className="size-4" /> Dukaan Kavach</Link>
      </div>
      <div className="hidden lg:fixed lg:top-5 lg:right-8 lg:flex lg:items-center lg:gap-2">
        <DevRoleSwitcher />
        <ThemeToggle />
      </div>
      {/* phone frame on desktop, full-bleed on mobile */}
      <div className="relative lg:h-[860px] lg:w-[400px] lg:rounded-[60px] lg:bg-[#1d1d1f] lg:p-[12px] lg:shadow-[0_50px_100px_-30px_rgb(0_0_0/.45),inset_0_0_0_2px_#3a3a3c] dark:lg:bg-[#2c2c2e]">
        <div className="pointer-events-none absolute top-[24px] left-1/2 z-50 hidden h-[30px] w-[110px] -translate-x-1/2 rounded-full bg-black lg:block" />
        <div className="relative flex min-h-dvh flex-col bg-bg lg:h-full lg:min-h-0 lg:overflow-hidden lg:rounded-[48px]">
          <TopBar />
          <main id="main" className="flex-1 lg:overflow-y-auto lg:no-scrollbar">
            <RoleGate role="merchant" fallback={<ShellSkeleton />}>
              {(me) => <MeCtx.Provider value={me}>{me.merchant ? children : <ClaimDemo />}</MeCtx.Provider>}
            </RoleGate>
          </main>
          <TabBar />
        </div>
      </div>
    </div>
  );
}

function TopBar() {
  return (
    <div className="sticky top-0 z-30 border-b border-line bg-glass backdrop-blur-xl lg:pt-9">
      <div className="flex h-12 items-center justify-between px-4">
        <Link href="/m" className="flex items-center gap-1.5 text-[15px] font-semibold tracking-tight">
          <ShieldGlyph className="size-5" /> Kavach
        </Link>
        <div className="flex items-center gap-1">
          <LocaleSwitcher />
          <div className="lg:hidden"><ThemeToggle /></div>
        </div>
      </div>
      <div className="flex justify-end px-4 pb-2 lg:hidden empty:hidden"><DevRoleSwitcher /></div>
    </div>
  );
}

function TabBar() {
  const t = useTranslations("mnav");
  const active = useActive();
  const tabs = [
    { href: "/m", icon: Home, k: "home", exact: true },
    { href: "/m/payouts", icon: ReceiptIndianRupee, k: "payouts" },
    { href: "/m/loan", icon: Landmark, k: "loan" },
    { href: "/m/assistant", icon: MessageCircle, k: "assistant" },
    { href: "/m/policy", icon: FileText, k: "policy" },
  ] as const;
  return (
    <nav className="sticky bottom-0 z-30 border-t border-line bg-glass pb-[env(safe-area-inset-bottom)] backdrop-blur-xl lg:pb-3">
      <ul className="grid grid-cols-5">
        {tabs.map(({ href, icon: Icon, k, ...r }) => {
          const on = active(href, "exact" in r);
          return (
            <li key={href}>
              <Link href={href} aria-current={on ? "page" : undefined} className={cn("relative flex h-14 flex-col items-center justify-center gap-0.5 text-[10.5px] font-medium", on ? "text-accent" : "text-fg-2")}>
                {on && <motion.span layoutId="mtab" transition={spring} className="absolute top-0 h-0.5 w-8 rounded-full bg-accent" />}
                <Icon className="size-[22px]" strokeWidth={on ? 2.2 : 1.8} />
                {t(k)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function ShellSkeleton() {
  return (
    <div className="space-y-4 p-4">
      <Skeleton className="h-40 rounded-[24px]" />
      <Skeleton className="h-56 rounded-[24px]" />
      <Skeleton className="h-24 rounded-[24px]" />
    </div>
  );
}

function ClaimDemo() {
  const t = useTranslations("merchant");
  const { reload } = useSession();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <EmptyState
      title={t("noShop")}
      body={err ?? t("noShopBody")}
      action={
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await post("/v1/merchants/claim-demo", {});
              reload();
            } catch (e) {
              setErr((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          {t("claim")}
        </Button>
      }
      className="py-24"
    />
  );
}
