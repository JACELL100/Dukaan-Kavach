"use client";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { motion } from "framer-motion";
import { Home, ReceiptIndianRupee, Landmark, MessageCircle, FileText, ArrowLeft, Smartphone, Monitor } from "lucide-react";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { post } from "@/lib/api";
import type { Me } from "@/lib/types";
import { RoleGate } from "@/components/gate";
import { DevRoleSwitcher, LocaleSwitcher, useActive } from "@/components/nav";
import { ThemeToggle } from "@/components/theme";
import { ShieldGlyph, Wordmark } from "@/components/logo";
import { Button, EmptyState, Skeleton } from "@/components/ui";
import { useSession } from "@/components/session";
import { spring } from "@/components/motion";
import { cn } from "@/components/cn";

const MeCtx = createContext<Me | null>(null);
export const useMe = () => useContext(MeCtx)!;

const TABS = [
  { href: "/m", icon: Home, k: "home", exact: true },
  { href: "/m/payouts", icon: ReceiptIndianRupee, k: "payouts" },
  { href: "/m/loan", icon: Landmark, k: "loan" },
  { href: "/m/assistant", icon: MessageCircle, k: "assistant" },
  { href: "/m/policy", icon: FileText, k: "policy" },
] as const;

type View = "desktop" | "phone";
/** Desktop dashboard by default on wide screens; the merchant can switch to the phone view (remembered). */
function useView(): [View, (v: View) => void, boolean] {
  const [wide, setWide] = useState(false);
  const [view, setView] = useState<View>("desktop");
  useEffect(() => {
    const mq = matchMedia("(min-width: 1024px)");
    const read = () => setWide(mq.matches);
    read();
    mq.addEventListener("change", read);
    try { const v = localStorage.getItem("dk-mview"); if (v === "phone" || v === "desktop") setView(v); } catch {}
    return () => mq.removeEventListener("change", read);
  }, []);
  const set = (v: View) => { setView(v); try { localStorage.setItem("dk-mview", v); } catch {} };
  return [view, set, wide];
}

function Content({ children }: { children: ReactNode }) {
  return (
    <RoleGate role="merchant" fallback={<ShellSkeleton />}>
      {(me) => <MeCtx.Provider value={me}>{me.merchant ? children : <ClaimDemo />}</MeCtx.Provider>}
    </RoleGate>
  );
}

function ViewSwitch({ view, set }: { view: View; set: (v: View) => void }) {
  return (
    <button onClick={() => set(view === "desktop" ? "phone" : "desktop")}
      className="spot inline-flex h-9 items-center gap-2 rounded-full bg-surface px-3.5 text-[13px] font-medium text-fg shadow-card transition-transform active:scale-[0.97]">
      {view === "desktop" ? <><Smartphone className="size-4" /> Phone view</> : <><Monitor className="size-4" /> Desktop view</>}
    </button>
  );
}

export function MerchantShell({ children }: { children: ReactNode }) {
  const [view, setView, wide] = useView();
  if (wide && view === "desktop") return <DesktopShell setView={setView}>{children}</DesktopShell>;
  return (
    <div className="min-h-dvh lg:grid lg:place-items-center lg:py-10">
      <div className="hidden lg:fixed lg:top-6 lg:left-8 lg:flex lg:items-center lg:gap-3">
        <Link href="/" className="flex items-center gap-1.5 text-[13px] text-fg-2 hover:text-fg"><ArrowLeft className="size-4" /> Dukaan Kavach</Link>
      </div>
      <div className="hidden lg:fixed lg:top-5 lg:right-8 lg:flex lg:items-center lg:gap-2">
        <DevRoleSwitcher />
        <ThemeToggle />
        <ViewSwitch view="phone" set={setView} />
      </div>
      {/* titanium phone frame on desktop, full-bleed on real phones */}
      <motion.div initial={wide ? { opacity: 0, y: 30, rotateX: 12 } : false} animate={{ opacity: 1, y: 0, rotateX: 0 }} transition={{ type: "spring", stiffness: 120, damping: 20 }}
        className="relative lg:h-[860px] lg:w-[400px] lg:rounded-[60px] lg:p-[12px] phone-lg" style={{ transformPerspective: 1400 }}>
        <div className="pointer-events-none absolute top-[24px] left-1/2 z-50 hidden h-[30px] w-[110px] -translate-x-1/2 rounded-full bg-black lg:block" />
        <div className="relative flex min-h-dvh flex-col bg-bg lg:h-full lg:min-h-0 lg:overflow-hidden lg:rounded-[48px]">
          <TopBar />
          <main id="main" className="flex-1 lg:overflow-y-auto lg:no-scrollbar"><Content>{children}</Content></main>
          <TabBar />
        </div>
      </motion.div>
    </div>
  );
}

function DesktopShell({ children, setView }: { children: ReactNode; setView: (v: View) => void }) {
  const t = useTranslations("mnav");
  const active = useActive();
  return (
    <div className="grid min-h-dvh grid-cols-[264px_1fr]">
      <aside className="sticky top-0 flex h-dvh flex-col gap-1 border-r border-line bg-glass p-4 backdrop-blur-2xl">
        <Link href="/" className="mb-6 px-2 pt-2"><Wordmark /></Link>
        {TABS.map(({ href, icon: Icon, k, ...r }) => {
          const on = active(href, "exact" in r);
          return (
            <Link key={href} href={href} aria-current={on ? "page" : undefined}
              className={cn("relative flex h-11 items-center gap-3 rounded-xl px-3 text-[15px] font-medium transition-colors", on ? "text-fg" : "text-fg-2 hover:text-fg")}>
              {on && <motion.span layoutId="mside" transition={spring} className="spot absolute inset-0 rounded-xl bg-surface shadow-card" />}
              <Icon className="relative size-[18px]" strokeWidth={on ? 2.2 : 1.8} />
              <span className="relative">{t(k)}</span>
            </Link>
          );
        })}
        <div className="mt-auto space-y-3 px-1">
          <LocaleSwitcher />
          <div className="flex items-center gap-2"><ThemeToggle /><DevRoleSwitcher /></div>
          <Link href="/" className="flex items-center gap-1.5 text-[13px] text-fg-2 hover:text-fg"><ArrowLeft className="size-4" /> Back to site</Link>
        </div>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-glass px-8 backdrop-blur-2xl">
          <div className="text-[13px] uppercase tracking-[0.25em] text-fg-2">Merchant dashboard</div>
          <ViewSwitch view="desktop" set={setView} />
        </header>
        <main id="main" className="m-desk"><Content>{children}</Content></main>
      </div>
    </div>
  );
}

function TopBar() {
  return (
    <div className="sticky top-0 z-30 border-b border-line bg-glass backdrop-blur-xl lg:pt-9">
      <div className="flex h-12 items-center justify-between px-4">
        <Link href="/m" className="flex items-center gap-1.5 text-[15px] font-semibold tracking-tight">
          <ShieldGlyph className="size-6" /> <span className="text-metal">Kavach</span>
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
  const tabs = TABS;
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
