"use client";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { ArrowRight, CloudRain, Landmark, ShieldCheck, Volume2 } from "lucide-react";
import { useRef, useState } from "react";
import { post, useApi } from "@/lib/api";
import { rupees, num } from "@/lib/format";
import { env } from "@/lib/env";
import { setDevUser } from "@/lib/auth";
import type { Merchant, PublicStats } from "@/lib/types";
import { CountUp, Reveal, spring } from "@/components/motion";
import { Badge, Button, ButtonLink, Card, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { useIsDark } from "@/components/theme";
import { useSession } from "@/components/session";

const Hero3D = dynamic(() => import("@/components/hero3d"), { ssr: false, loading: () => <HeroPoster /> });

function HeroPoster() {
  return (
    <div className="grid size-full place-items-center">
      <div className="size-40 rounded-[40%] bg-gradient-to-b from-accent/25 to-accent/5 blur-2xl" />
    </div>
  );
}

export default function Landing() {
  const t = useTranslations("landing");
  const reduce = useReducedMotion() ?? false;
  const dark = useIsDark();
  const heroRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: heroRef, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [0, reduce ? 0 : 120]);
  const opacity = useTransform(scrollYProgress, [0, 0.8], [1, reduce ? 1 : 0]);

  return (
    <>
      <section ref={heroRef} className="relative overflow-hidden">
        <div className="mx-auto grid max-w-6xl items-center gap-6 px-5 pt-14 pb-10 md:grid-cols-[1.1fr_1fr] md:pt-24 md:pb-20">
          <motion.div style={{ y, opacity }}>
            <motion.p initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={spring} className="mb-4 text-[15px] font-medium text-accent">
              {t("eyebrow")}
            </motion.p>
            <motion.h1
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ ...spring, delay: 0.05 }}
              className="text-[44px] font-semibold leading-[1.03] tracking-[-0.035em] sm:text-[64px] lg:text-[80px]"
            >
              {t("hero")}
            </motion.h1>
            <motion.p initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: 0.1 }} className="mt-6 max-w-xl text-[19px] leading-relaxed text-fg-2 sm:text-[21px]">
              {t("sub")}
            </motion.p>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: 0.15 }} className="mt-8 flex flex-wrap gap-3">
              <ButtonLink href="#live" size="lg">
                {t("seeLive")} <ArrowRight className="size-4" />
              </ButtonLink>
              <ButtonLink href="/soundbox" size="lg" variant="secondary">
                <Volume2 className="size-4" /> {t("hearSoundbox")}
              </ButtonLink>
            </motion.div>
          </motion.div>
          <div className="relative h-[340px] sm:h-[440px] md:h-[520px]" aria-hidden>
            <Hero3D accent={dark ? "#2997ff" : "#0071e3"} reduced={reduce} />
          </div>
        </div>
      </section>

      <LiveCounter />
      <Steps />
      <Personas />
    </>
  );
}

function LiveCounter() {
  const t = useTranslations("landing");
  const { data, error, loading, reload } = useApi<PublicStats>("/v1/public/stats", { refreshMs: 30000 });
  return (
    <section className="mx-auto max-w-6xl px-5 py-10">
      <Card className="overflow-hidden p-8 sm:p-12">
        {error ? (
          <ErrorState error={error} onRetry={reload} className="py-6" />
        ) : (
          <div className="grid gap-10 md:grid-cols-[1.4fr_1fr_1fr_1fr] md:items-end">
            <div>
              <div className="flex items-center gap-2 text-[15px] text-fg-2">
                <span className="relative flex size-2">
                  <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" />
                  <span className="relative inline-flex size-2 rounded-full bg-success" />
                </span>
                {t("protectedToday")}
                <SimulatedBadge show={data?.simulated} />
              </div>
              <div className="mt-3 h-[64px] text-[48px] font-semibold leading-none tracking-tight sm:text-[60px]">
                {loading || !data ? <Skeleton className="h-full w-72" /> : <CountUp value={data.protected_today_paise} format={(n) => rupees(n)} />}
              </div>
            </div>
            <Mini label={t("activePolicies")} value={data?.active_policies} loading={loading} fmt={(n) => num(n)} />
            <Mini label={t("merchants")} value={data?.merchants} loading={loading} fmt={(n) => num(n)} />
            <Mini label={t("paid30d")} value={data?.payouts_paise_30d} loading={loading} fmt={(n) => rupees(n, { compact: true })} />
          </div>
        )}
      </Card>
    </section>
  );
}

function Mini({ label, value, loading, fmt }: { label: string; value?: number; loading: boolean; fmt: (n: number) => string }) {
  return (
    <div>
      <div className="text-[13px] text-fg-2">{label}</div>
      <div className="mt-1 h-9 text-[28px] font-semibold tracking-tight">
        {loading || value == null ? <Skeleton className="h-full w-24" /> : <CountUp value={value} format={(n) => fmt(Math.round(n))} />}
      </div>
    </div>
  );
}

function Steps() {
  const t = useTranslations("landing");
  const steps = [
    { icon: ShieldCheck, k: "price" },
    { icon: CloudRain, k: "detect" },
    { icon: Landmark, k: "pay" },
  ] as const;
  return (
    <section className="mx-auto max-w-6xl px-5 py-20">
      <Reveal>
        <h2 className="max-w-2xl text-[32px] font-semibold leading-tight tracking-tight sm:text-[40px]">{t("stepsTitle")}</h2>
      </Reveal>
      <div className="mt-12 grid gap-5 md:grid-cols-3">
        {steps.map(({ icon: Icon, k }, i) => (
          <Reveal key={k} delay={i * 0.08}>
            <Card className="h-full p-8">
              <div className="grid size-11 place-items-center rounded-2xl bg-accent-soft text-accent">
                <Icon className="size-5" />
              </div>
              <div className="mt-6 text-[13px] font-medium text-fg-2">0{i + 1}</div>
              <h3 className="mt-1 text-[22px] font-semibold tracking-tight">{t(`${k}Title`)}</h3>
              <p className="mt-2 text-[15px] leading-relaxed text-fg-2">{t(`${k}Body`)}</p>
            </Card>
          </Reveal>
        ))}
      </div>
      <Reveal delay={0.1}>
        <p className="mt-10 max-w-3xl text-[15px] text-fg-2">{t("honesty")}</p>
      </Reveal>
    </section>
  );
}

function Personas() {
  const t = useTranslations("landing");
  const router = useRouter();
  const { signedIn, me, reload: reloadSession } = useSession();
  const { data, error, loading, reload } = useApi<{ items: Merchant[] }>("/v1/public/demo-merchants");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const open = async (m: Merchant) => {
    setBusy(m.id);
    setErr(null);
    try {
      if (!signedIn && env.devAuth) setDevUser("merchant");
      if (signedIn || env.devAuth) {
        if (me?.merchant?.id !== m.id) await post("/v1/merchants/claim-demo", { merchant_id: m.id }).catch((e) => {
          if (e.status !== 409) throw e;
        });
        reloadSession();
      }
      router.push("/m");
    } catch (e) {
      setErr((e as Error).message);
      setBusy(null);
    }
  };

  return (
    <section id="live" className="mx-auto max-w-6xl scroll-mt-20 px-5 pt-6 pb-24">
      <Reveal>
        <h2 className="text-[32px] font-semibold tracking-tight sm:text-[40px]">{t("liveTitle")}</h2>
        <p className="mt-2 max-w-2xl text-[17px] text-fg-2">{t("liveSub")}</p>
      </Reveal>
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {loading &&
          Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-[132px] rounded-[24px]" />)}
        {error && (
          <Card className="sm:col-span-2 lg:col-span-3">
            <ErrorState error={error} onRetry={reload} />
          </Card>
        )}
        {data?.items.length === 0 && (
          <Card className="sm:col-span-2 lg:col-span-3 p-8 text-center text-fg-2">{t("noPersonas")}</Card>
        )}
        {data?.items.slice(0, 6).map((m, i) => (
          <Reveal key={m.id} delay={i * 0.05}>
            <button onClick={() => open(m)} disabled={busy !== null} className="group block w-full text-left">
              <Card className="flex h-[132px] flex-col justify-between p-6 transition-transform duration-300 group-hover:-translate-y-0.5">
                <div className="flex items-center justify-between gap-3">
                  <Badge tone="accent">{m.ward_name}</Badge>
                  <ArrowRight className="size-4 text-fg-2 transition-transform group-hover:translate-x-0.5" />
                </div>
                <div>
                  <div className="truncate text-[17px] font-medium">{m.display_name}</div>
                  <div className="text-[13px] capitalize text-fg-2">{busy === m.id ? t("opening") : m.category}</div>
                </div>
              </Card>
            </button>
          </Reveal>
        ))}
      </div>
      {err && <p className="mt-4 text-[13px] text-danger">{err}</p>}
      <div className="mt-8 flex flex-wrap gap-3">
        <Button variant="secondary" onClick={() => { if (env.devAuth) setDevUser("ops"); router.push("/ops"); }}>
          {t("openOps")} <ArrowRight className="size-4" />
        </Button>
      </div>
    </section>
  );
}
