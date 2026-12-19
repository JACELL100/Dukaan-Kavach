"use client";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { AnimatePresence, motion, useReducedMotion, useScroll, useSpring, useTransform } from "framer-motion";
import { ArrowRight, ArrowUpRight, BrainCircuit, CloudRain, Fingerprint, Landmark, Radar, ShieldCheck, Volume2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Area, Bar, ComposedChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { post, useApi } from "@/lib/api";
import { rupees, num } from "@/lib/format";
import { env } from "@/lib/env";
import { setDevUser } from "@/lib/auth";
import type { Merchant, PublicStats } from "@/lib/types";
import { CountUp, Reveal } from "@/components/motion";
import { Badge, Button, ButtonLink, Card, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { Laptop, LaptopScreen, Phone, PhoneScreen, Tilt } from "@/components/devices";
import { Segmented } from "@/components/segmented";
import { useSession } from "@/components/session";
import { useIsDark } from "@/components/theme";
import { cn } from "@/components/cn";

const Hero3D = dynamic(() => import("@/components/hero3d"), { ssr: false, loading: () => <div className="size-full" /> });
const ease = [0.16, 1, 0.3, 1] as const;

export default function Landing() {
  return (
    <>
      <Hero />
      <Marquee />
      <LiveCounter />
      <DeviceStage />
      <Steps />
      <RainDay />
      <Numbers />
      <Proof />
      <Personas />
      <FinalCta />
    </>
  );
}

/* ---------------------------------- hero ---------------------------------- */

function Words({ text, delay = 0, className }: { text: string; delay?: number; className?: string }) {
  const reduce = useReducedMotion();
  return (
    <span className={className}>
      {text.split(" ").map((w, i) => (
        <span key={i} className="inline-block overflow-hidden pb-[0.08em] align-bottom">
          <motion.span
            className="inline-block"
            initial={reduce ? false : { y: "105%" }}
            animate={{ y: "0%" }}
            transition={{ duration: 0.75, ease, delay: delay + i * 0.045 }}
          >
            {w}&nbsp;
          </motion.span>
        </span>
      ))}
    </span>
  );
}

function Hero() {
  const t = useTranslations("landing");
  const reduce = useReducedMotion() ?? false;
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [0, reduce ? 0 : 160]);
  const scale = useTransform(scrollYProgress, [0, 1], [1, reduce ? 1 : 0.9]);
  const opacity = useTransform(scrollYProgress, [0, 0.75], [1, 0]);
  // Let the headline paint and animate first; start the WebGL scene once the main thread is free.
  const [show3d, setShow3d] = useState(false);
  const dark = useIsDark();
  useEffect(() => {
    const w = window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number };
    const go = () => setShow3d(true);
    if (w.requestIdleCallback) w.requestIdleCallback(go, { timeout: 900 }); else setTimeout(go, 400);
  }, []);

  return (
    <section ref={ref} className="relative min-h-[92vh] overflow-hidden">
      <motion.div style={{ y, scale, opacity }} className="mx-auto grid max-w-7xl items-center gap-4 px-5 pt-16 pb-10 md:grid-cols-[1.15fr_1fr] md:pt-28">
        <div>
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}
            className="spot mb-7 inline-flex items-center gap-2 rounded-full bg-surface px-3.5 py-1.5 text-[13px] text-fg-2">
            <span className="relative flex size-1.5"><span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-70" /><span className="relative size-1.5 rounded-full bg-success" /></span>
            {t("eyebrow")}
          </motion.div>
          <h1 className="text-metal text-[46px] font-semibold leading-[0.98] tracking-[-0.045em] [perspective:800px] sm:text-[72px] lg:text-[92px]">
            <Words text={t("hero")} delay={0} />
          </h1>
          <motion.p initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease, delay: 0.25 }}
            className="mt-7 max-w-xl text-[19px] leading-relaxed text-fg-2 sm:text-[21px]">
            {t("sub")}
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease, delay: 0.35 }} className="mt-9 flex flex-wrap gap-3">
            <ButtonLink href="#live" size="lg">{t("seeLive")} <ArrowRight className="size-4" /></ButtonLink>
            <ButtonLink href="/soundbox" size="lg" variant="secondary"><Volume2 className="size-4" /> {t("hearSoundbox")}</ButtonLink>
          </motion.div>
        </div>
        <div className="relative h-[360px] sm:h-[480px] md:h-[600px]" aria-hidden>
          <div className="absolute inset-[12%] rounded-full bg-[radial-gradient(circle,rgb(180_195_230/0.18),transparent_65%)] blur-2xl" />
          {/* oversized canvas with soft radial edges: no visible box around the 3D scene */}
          <motion.div initial={{ opacity: 0, scale: 0.92 }} animate={show3d ? { opacity: 1, scale: 1 } : undefined} transition={{ duration: 1.4, ease }}
            className="absolute -inset-[18%] [mask-image:radial-gradient(closest-side,#000_62%,transparent_100%)]">
            {show3d && <Hero3D accent="#8ab4ff" reduced={reduce} dark={dark} />}
          </motion.div>
        </div>
      </motion.div>
      <motion.div style={{ opacity }} className="pointer-events-none absolute bottom-6 left-1/2 hidden -translate-x-1/2 flex-col items-center gap-2 text-[11px] uppercase tracking-[0.3em] text-fg-2 md:flex">
        Scroll
        <motion.span className="h-10 w-px bg-gradient-to-b from-fg-2 to-transparent" animate={{ scaleY: [0.3, 1, 0.3], originY: 0 }} transition={{ duration: 2.2, repeat: Infinity }} />
      </motion.div>
    </section>
  );
}

function Marquee() {
  const items = ["Open-Meteo rainfall", "IMD thresholds", "GDELT news", "OpenStreetMap shops", "LightGBM forecaster", "Llama on Groq", "Whisper voice", "Supabase realtime", "Solana devnet proofs", "Paytm Soundbox"];
  return (
    <div className="relative overflow-hidden border-y border-line py-5 [mask-image:linear-gradient(90deg,transparent,#000_12%,#000_88%,transparent)]">
      <div className="marquee flex w-max gap-12 whitespace-nowrap text-[13px] uppercase tracking-[0.22em] text-fg-2">
        {[...items, ...items].map((x, i) => (
          <span key={i} className="flex items-center gap-12">{x}<span className="size-1 rounded-full bg-fg-2/40" /></span>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------ live counter ------------------------------ */

function LiveCounter() {
  const t = useTranslations("landing");
  const { data, error, loading, reload } = useApi<PublicStats>("/v1/public/stats", { refreshMs: 30000 });
  return (
    <section className="mx-auto max-w-7xl px-5 py-16">
      <Reveal>
        <Card className="overflow-hidden p-8 sm:p-12">
          {error ? <ErrorState error={error} onRetry={reload} className="py-6" /> : (
            <div className="relative grid gap-10 md:grid-cols-[1.5fr_1fr_1fr_1fr] md:items-end">
              <div>
                <div className="flex items-center gap-2 text-[15px] text-fg-2">
                  <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" /><span className="relative inline-flex size-2 rounded-full bg-success" /></span>
                  {t("protectedToday")} <SimulatedBadge show={data?.simulated} />
                </div>
                <div className="text-metal mt-3 h-[76px] text-[56px] font-semibold leading-none tracking-[-0.04em] sm:text-[72px]">
                  {loading || !data ? <Skeleton className="h-full w-72" /> : <CountUp value={data.protected_today_paise} format={(n) => rupees(n)} />}
                </div>
              </div>
              <Mini label={t("activePolicies")} value={data?.active_policies} loading={loading} fmt={(n) => num(n)} />
              <Mini label={t("merchants")} value={data?.merchants} loading={loading} fmt={(n) => num(n)} />
              <Mini label={t("paid30d")} value={data?.payouts_paise_30d} loading={loading} fmt={(n) => rupees(n, { compact: true })} />
            </div>
          )}
        </Card>
      </Reveal>
    </section>
  );
}

function Mini({ label, value, loading, fmt }: { label: string; value?: number; loading: boolean; fmt: (n: number) => string }) {
  return (
    <div>
      <div className="text-[13px] text-fg-2">{label}</div>
      <div className="mt-1 h-10 text-[32px] font-semibold tracking-tight">
        {loading || value == null ? <Skeleton className="h-full w-24" /> : <CountUp value={value} format={(n) => fmt(Math.round(n))} />}
      </div>
    </div>
  );
}

/* --------------------------- 3D device showcase --------------------------- */

function DeviceStage() {
  const reduce = useReducedMotion() ?? false;
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] });
  const p = useSpring(scrollYProgress, { stiffness: 90, damping: 24 });
  const lapRot = useTransform(p, [0, 0.45], [reduce ? 0 : 58, 0]);
  const lapScale = useTransform(p, [0, 0.45], [0.82, 1]);
  const phoneX = useTransform(p, [0.1, 0.5], [reduce ? 0 : 260, 0]);
  const phoneRot = useTransform(p, [0.1, 0.5, 1], [reduce ? 0 : -28, -8, 6]);
  const phoneY = useTransform(p, [0.3, 1], [0, reduce ? 0 : -60]);

  return (
    <section ref={ref} className="relative mx-auto max-w-7xl px-5 py-24">
      <Reveal className="mx-auto max-w-3xl text-center">
        <p className="text-[13px] uppercase tracking-[0.25em] text-fg-2">One product · two screens</p>
        <h2 className="text-metal mt-4 text-[38px] font-semibold leading-[1.04] tracking-[-0.035em] sm:text-[60px]">The shopkeeper sees calm. The insurer sees everything.</h2>
        <p className="mx-auto mt-5 max-w-2xl text-[18px] text-fg-2">A Hindi-first merchant app on the phone. A live ops console for the insurer, with the trigger, the payout and the proof, on the laptop.</p>
      </Reveal>
      <div className="device-stage relative mt-16 flex items-end justify-center">
        <Laptop style={{ rotateX: lapRot, scale: lapScale }}>
          <LaptopScreen />
        </Laptop>
        <Phone className="absolute -right-2 bottom-[-6%] hidden scale-[0.82] md:block lg:right-[2%] lg:scale-100" style={{ x: phoneX, y: phoneY, rotateY: phoneRot }}>
          <PhoneScreen />
        </Phone>
      </div>
      <div className="mt-10 flex justify-center md:hidden"><Phone><PhoneScreen /></Phone></div>
    </section>
  );
}

/* ---------------------------------- steps --------------------------------- */

function Steps() {
  const t = useTranslations("landing");
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 80%", "end 60%"] });
  const line = useSpring(scrollYProgress, { stiffness: 80, damping: 20 });
  const steps = [
    { icon: BrainCircuit, k: "price", tag: "LightGBM · 8.4% error" },
    { icon: Radar, k: "detect", tag: "Rain · heat · news · area signal" },
    { icon: Landmark, k: "pay", tag: "Same day · EMI first" },
  ] as const;
  return (
    <section ref={ref} className="mx-auto max-w-7xl px-5 py-24">
      <Reveal>
        <p className="text-[13px] uppercase tracking-[0.25em] text-fg-2">How it works</p>
        <h2 className="text-metal mt-4 max-w-3xl text-[36px] font-semibold leading-[1.05] tracking-[-0.035em] sm:text-[56px]">{t("stepsTitle")}</h2>
      </Reveal>
      <div className="relative mt-16">
        <div className="absolute left-0 right-0 top-[34px] hidden h-px bg-line md:block" />
        <motion.div className="absolute left-0 right-0 top-[34px] hidden h-px origin-left bg-gradient-to-r from-transparent via-accent to-fg md:block" style={{ scaleX: line }} />
        <div className="grid gap-6 md:grid-cols-3">
          {steps.map(({ icon: Icon, k, tag }, i) => (
            <Reveal key={k} delay={i * 0.12}>
              <Tilt max={8}>
                <Card className="h-full p-8">
                  <div className="relative z-[2] flex items-center gap-3">
                    <div className="grid size-[68px] place-items-center rounded-[22px] bg-gradient-to-b from-white/15 to-white/[0.02] ring-1 ring-inset ring-white/15 shadow-[0_10px_30px_-10px_rgb(0_0_0/0.8)]">
                      <Icon className="size-7 text-fg" strokeWidth={1.5} />
                    </div>
                    <span className="text-metal text-[44px] font-semibold tracking-tight">0{i + 1}</span>
                  </div>
                  <h3 className="relative z-[2] mt-8 text-[26px] font-semibold tracking-tight">{t(`${k}Title`)}</h3>
                  <p className="relative z-[2] mt-3 text-[16px] leading-relaxed text-fg-2">{t(`${k}Body`)}</p>
                  <div className="relative z-[2] mt-6 inline-flex rounded-full bg-surface-2 px-3 py-1 text-[12px] text-fg-2 ring-1 ring-inset ring-line">{tag}</div>
                </Card>
              </Tilt>
            </Reveal>
          ))}
        </div>
      </div>
      <Reveal delay={0.1}><p className="mt-10 max-w-3xl text-[15px] text-fg-2">{t("honesty")}</p></Reveal>
    </section>
  );
}

/* ------------------------- interactive rain-day graph ------------------------ */

function RainDay() {
  const [mode, setMode] = useState<"without" | "with">("with");
  const data = useMemo(() => {
    // Illustrative hour-by-hour shape of a real very-heavy-rain day (Kurla, 5 Jul 2026: 136.9 mm).
    const rain = [0, 0, 1, 2, 4, 6, 9, 12, 15, 14, 12, 11, 9, 8, 7, 6, 5, 5, 4, 3, 2, 1, 0.5, 0];
    const shape = [0, 0, 0, 0, 0, 0, 2, 5, 8, 9, 9, 8, 9, 9, 8, 7, 7, 8, 9, 8, 6, 4, 2, 1];
    let e = 0, a = 0, cum = 0;
    return rain.map((r, h) => {
      cum += r;
      e += shape[h] * 70;
      a += shape[h] * 70 * (cum > 40 ? 0.38 : 0.95);
      const payout = h >= 18 ? 200000 : 0;
      return { h: `${String(h).padStart(2, "0")}:00`, rain: r, cum, expected: e * 100, actual: (a + (mode === "with" ? payout / 100 : 0)) * 100 };
    });
  }, [mode]);
  return (
    <section className="mx-auto max-w-7xl px-5 py-24">
      <div className="grid gap-10 lg:grid-cols-[1fr_1.5fr] lg:items-center">
        <Reveal>
          <p className="text-[13px] uppercase tracking-[0.25em] text-fg-2">A real rain day</p>
          <h2 className="text-metal mt-4 text-[36px] font-semibold leading-[1.05] tracking-[-0.035em] sm:text-[52px]">136.9 mm in Kurla. Sales fell 60%. The money still came.</h2>
          <p className="mt-5 text-[17px] leading-relaxed text-fg-2">Rain crosses the IMD very-heavy threshold of 115.6 mm, the whole ward goes quiet, and the trigger fires. Switch the view to see the shop's day with and without Kavach.</p>
          <div className="mt-7"><Segmented id="rd" value={mode} onChange={(v) => setMode(v as "with" | "without")} options={[{ value: "without", label: "Without Kavach" }, { value: "with", label: "With Kavach" }]} /></div>
          <p className="mt-3 text-[12px] text-fg-2">Rainfall shape is real. Sales are simulated for illustration.</p>
        </Reveal>
        <Reveal delay={0.1}>
          <Card className="p-5 sm:p-7">
            <div className="relative z-[2] flex items-center justify-between text-[13px] text-fg-2">
              <span>Cumulative sales vs expected · hourly rain</span>
              <AnimatePresence mode="wait">
                <motion.span key={mode} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                  className={cn("rounded-full px-2.5 py-0.5 text-[12px] font-medium", mode === "with" ? "bg-success/15 text-success" : "bg-danger/15 text-danger")}>
                  {mode === "with" ? "+₹2,000 payout · EMI covered" : "−₹3,900 lost · EMI missed"}
                </motion.span>
              </AnimatePresence>
            </div>
            <div className="relative z-[2] mt-4 h-[340px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data} margin={{ top: 10, right: 6, left: -6, bottom: 0 }}>
                  <defs>
                    <linearGradient id="rd-a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--accent)" stopOpacity={0.45} /><stop offset="1" stopColor="var(--accent)" stopOpacity={0} /></linearGradient>
                    <linearGradient id="rd-r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--metal-a)" stopOpacity={0.5} /><stop offset="1" stopColor="var(--metal-b)" stopOpacity={0.05} /></linearGradient>
                  </defs>
                  <XAxis dataKey="h" stroke="var(--fg-2)" fontSize={11} tickLine={false} axisLine={false} interval={3} />
                  <YAxis yAxisId="s" stroke="var(--fg-2)" fontSize={11} tickLine={false} axisLine={false} width={52} tickFormatter={(v: number) => rupees(v, { compact: true })} />
                  <YAxis yAxisId="r" orientation="right" hide domain={[0, 40]} />
                  <Tooltip cursor={{ stroke: "var(--fg-2)", strokeOpacity: 0.4, strokeDasharray: "3 3" }}
                    content={({ active, payload, label }) => active && payload?.length ? (
                      <div className="rounded-2xl border border-white/10 bg-black/75 px-3.5 py-2.5 text-[12px] text-white backdrop-blur-xl">
                        <div className="mb-1 font-medium">{label}</div>
                        <div className="text-white/60">Rain so far <span className="text-white">{Number(payload[0]?.payload?.cum).toFixed(1)} mm</span></div>
                        <div className="text-white/60">Expected <span className="text-white">{rupees(Number(payload[0]?.payload?.expected))}</span></div>
                        <div className="text-white/60">Actual <span className="text-white">{rupees(Number(payload[0]?.payload?.actual))}</span></div>
                      </div>) : null} />
                  <Bar yAxisId="r" dataKey="rain" fill="url(#rd-r)" radius={[4, 4, 0, 0]} maxBarSize={14} />
                  <Area yAxisId="s" type="monotone" dataKey="expected" stroke="var(--fg-2)" strokeDasharray="4 4" fill="none" strokeWidth={1.5} />
                  <Area yAxisId="s" type="monotone" dataKey="actual" stroke="var(--accent)" strokeWidth={2.75} fill="url(#rd-a)" animationDuration={1200}
                    activeDot={{ r: 5, stroke: "var(--bg)", strokeWidth: 2, fill: "var(--accent)" }} style={{ filter: "drop-shadow(0 0 12px var(--accent-soft))" }} />
                  <ReferenceLine yAxisId="s" x="18:00" stroke="var(--success)" strokeDasharray="3 3" label={{ value: mode === "with" ? "Payout" : "", fill: "var(--success)", fontSize: 11, position: "insideTopRight" }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </Reveal>
      </div>
    </section>
  );
}

/* --------------------------------- numbers -------------------------------- */

function Numbers() {
  const items = [
    { v: 8.4, f: (n: number) => `${n.toFixed(1)}%`, k: "Forecast error (WAPE)", s: "vs 12.6% naive baseline" },
    { v: 1, f: (n: number) => n.toFixed(2), k: "Area-signal precision", s: "recall 0.81 on real rain days" },
    { v: 366, f: (n: number) => `${Math.round(n)}`, k: "Real shop locations", s: "OpenStreetMap, 6 Mumbai wards" },
    { v: 69, f: (n: number) => `${Math.round(n)}`, k: "Automated tests", s: "API, engines and proofs" },
  ];
  return (
    <section className="mx-auto max-w-7xl px-5 py-16">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((x, i) => (
          <Reveal key={x.k} delay={i * 0.08}>
            <Tilt max={6}>
              <Card className="p-7">
                <div className="text-metal relative z-[2] text-[52px] font-semibold leading-none tracking-[-0.04em]"><CountUp value={x.v} format={x.f} /></div>
                <div className="relative z-[2] mt-4 text-[15px] font-medium">{x.k}</div>
                <div className="relative z-[2] mt-1 text-[13px] text-fg-2">{x.s}</div>
              </Card>
            </Tilt>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

/* ---------------------------------- proof --------------------------------- */

function Scramble({ text }: { text: string }) {
  const reduce = useReducedMotion();
  const [out, setOut] = useState(text);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (reduce || !ref.current) return;
    const hex = "0123456789abcdef";
    let frame = 0, raf = 0, started = false;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting || started) return;
      started = true;
      const run = () => {
        frame++;
        setOut(text.split("").map((c, i) => (i < frame / 1.5 ? c : hex[(Math.random() * 16) | 0])).join(""));
        if (frame / 1.5 < text.length) raf = requestAnimationFrame(run);
      };
      run();
    });
    io.observe(ref.current);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [text, reduce]);
  return <span ref={ref}>{out}</span>;
}

function Proof() {
  return (
    <section className="mx-auto max-w-7xl px-5 py-24">
      <div className="grid gap-10 lg:grid-cols-2 lg:items-center">
        <Reveal>
          <p className="text-[13px] uppercase tracking-[0.25em] text-fg-2">Proof, not promises</p>
          <h2 className="text-metal mt-4 text-[36px] font-semibold leading-[1.05] tracking-[-0.035em] sm:text-[52px]">Every payout is fingerprinted on Solana.</h2>
          <p className="mt-5 text-[17px] leading-relaxed text-fg-2">The policy terms, the trigger evidence and the payout calculation are hashed and written once to a public ledger. Anyone can recompute the hash in the browser and check it. No tokens, no crypto payouts, no personal data.</p>
        </Reveal>
        <Reveal delay={0.1}>
          <Tilt max={7}>
            <Card className="p-7 font-mono text-[13px]">
              {[
                ["Policy", "3e1b9c0d7a54f2e8b61c0a9d4f7e2b18"],
                ["Trigger", "33f3af64929e87b2c1d8e04a6b9f5c21"],
                ["Payout", "059c5a87e5c2d8d9be8d636d9a1f4e73"],
              ].map(([k, h], i) => (
                <div key={k} className="relative z-[2] flex items-center justify-between gap-4 border-b border-line py-4 last:border-0">
                  <div className="flex items-center gap-3 font-sans text-[15px]">
                    <div className="grid size-9 place-items-center rounded-xl bg-surface-2 ring-1 ring-inset ring-line">
                      {i === 0 ? <ShieldCheck className="size-4" /> : i === 1 ? <CloudRain className="size-4" /> : <Fingerprint className="size-4" />}
                    </div>
                    {k}
                  </div>
                  <span className="truncate text-fg-2"><Scramble text={h} /></span>
                  <Badge tone="success">Verified</Badge>
                </div>
              ))}
              <a href="https://explorer.solana.com/address/2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ?cluster=devnet" target="_blank" rel="noreferrer"
                className="relative z-[2] mt-5 inline-flex items-center gap-1 font-sans text-[14px] font-medium text-accent">
                View the program on Solana devnet <ArrowUpRight className="size-4" />
              </a>
            </Card>
          </Tilt>
        </Reveal>
      </div>
    </section>
  );
}

/* -------------------------------- personas -------------------------------- */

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
    <section id="live" className="mx-auto max-w-7xl scroll-mt-20 px-5 pt-10 pb-20">
      <Reveal>
        <p className="text-[13px] uppercase tracking-[0.25em] text-fg-2">Try it</p>
        <h2 className="text-metal mt-4 text-[36px] font-semibold tracking-[-0.035em] sm:text-[52px]">{t("liveTitle")}</h2>
        <p className="mt-3 max-w-2xl text-[17px] text-fg-2">{t("liveSub")}</p>
      </Reveal>
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {loading && Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-[140px] rounded-[24px]" />)}
        {error && <Card className="sm:col-span-2 lg:col-span-3"><ErrorState error={error} onRetry={reload} /></Card>}
        {data?.items.length === 0 && <Card className="p-8 text-center text-fg-2 sm:col-span-2 lg:col-span-3">{t("noPersonas")}</Card>}
        {data?.items.slice(0, 6).map((m, i) => (
          <Reveal key={m.id} delay={i * 0.05}>
            <Tilt max={6}>
              <button onClick={() => open(m)} disabled={busy !== null} className="group block w-full text-left">
                <Card className="flex h-[140px] flex-col justify-between p-6">
                  <div className="relative z-[2] flex items-center justify-between gap-3">
                    <Badge tone="accent">{m.ward_name}</Badge>
                    <span className="grid size-8 place-items-center rounded-full bg-surface-2 ring-1 ring-inset ring-line transition-transform duration-500 group-hover:translate-x-1 group-hover:-rotate-45">
                      <ArrowRight className="size-4" />
                    </span>
                  </div>
                  <div className="relative z-[2]">
                    <div className="truncate text-[17px] font-medium">{m.display_name}</div>
                    <div className="text-[13px] capitalize text-fg-2">{busy === m.id ? t("opening") : m.category}</div>
                  </div>
                </Card>
              </button>
            </Tilt>
          </Reveal>
        ))}
      </div>
      {err && <p className="mt-4 text-[13px] text-danger">{err}</p>}
      <div className="mt-8">
        <Button variant="secondary" onClick={() => { if (env.devAuth) setDevUser("ops"); router.push("/ops"); }}>
          {t("openOps")} <ArrowRight className="size-4" />
        </Button>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="mx-auto max-w-7xl px-5 pb-28">
      <Reveal>
        <Card className="overflow-hidden px-8 py-16 text-center sm:py-24">
          <div className="pointer-events-none absolute inset-x-0 -top-1/2 mx-auto h-[140%] w-[70%] rounded-full bg-[radial-gradient(circle,rgb(170_190_240/0.22),transparent_60%)] blur-2xl" />
          <h2 className="text-sheen relative z-[2] mx-auto max-w-4xl text-[40px] font-semibold leading-[1.02] tracking-[-0.04em] sm:text-[72px]">Insurance that switches on by default.</h2>
          <p className="relative z-[2] mx-auto mt-5 max-w-xl text-[18px] text-fg-2">For 1.57 crore Paytm device merchants. A few rupees a day, paid automatically when the area shuts.</p>
          <div className="relative z-[2] mt-9 flex flex-wrap justify-center gap-3">
            <ButtonLink href="#live" size="lg">Open a demo shop <ArrowRight className="size-4" /></ButtonLink>
            <ButtonLink href="/soundbox" size="lg" variant="secondary"><Volume2 className="size-4" /> Hear the Soundbox</ButtonLink>
          </div>
        </Card>
      </Reveal>
    </section>
  );
}
