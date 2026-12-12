"use client";
import { useLocale, useTranslations } from "next-intl";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Link2, Loader2, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { apiFetch, post, useApi, type ApiError } from "@/lib/api";
import { rupees, pct, num } from "@/lib/format";
import type { History, Policy, Quote } from "@/lib/types";
import { Button, ButtonLink, Card, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { CountUp, spring } from "@/components/motion";
import { HistoryChart } from "@/components/charts";
import { useSession } from "@/components/session";
import { cn } from "@/components/cn";
import { useMe } from "../shell";

export default function Onboard() {
  const t = useTranslations("onboard");
  const me = useMe();
  const [step, setStep] = useState(0);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [policy, setPolicy] = useState<Policy | null>(me.active_policy);


  return (
    <div className="p-4 pb-10">
      <div className="mb-5 flex gap-1.5" aria-label={t("progress", { step: step + 1 })}>
        {[0, 1, 2].map((i) => (
          <div key={i} className="relative h-1 flex-1 overflow-hidden rounded-full bg-surface-2">
            {i <= step && <motion.div layoutId={i === step ? "ob-active" : undefined} className="absolute inset-0 rounded-full bg-accent" transition={spring} />}
          </div>
        ))}
      </div>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={step} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={spring}>
          {policy && step < 2 ? (
            <Done policy={policy} />
          ) : step === 0 ? (
            <StepStudy merchantId={me.merchant!.id} onNext={() => setStep(1)} />
          ) : step === 1 ? (
            <StepQuote merchantId={me.merchant!.id} quote={quote} setQuote={setQuote} onNext={() => setStep(2)} />
          ) : (
            <StepAccept quote={quote!} policy={policy} setPolicy={setPolicy} />
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

function StepStudy({ merchantId, onNext }: { merchantId: string; onNext: () => void }) {
  const t = useTranslations("onboard");
  const tm = useTranslations("merchant");
  const { data, error, loading, reload } = useApi<History>(`/v1/merchants/${merchantId}/history?days=180`);
  const chart = useMemo(
    () => data?.days.map((d) => ({ date: d.date, actual: d.actual_paise, expected: d.expected_paise, band: d.p10_paise != null && d.p90_paise != null ? ([d.p10_paise, d.p90_paise] as [number, number]) : null })) ?? [],
    [data],
  );
  const disrupted = data?.days.filter((d) => d.disrupted).length ?? 0;
  return (
    <>
      <div className="flex items-center gap-2 text-[13px] font-medium text-accent"><Sparkles className="size-4" /> {t("step1Eyebrow")}</div>
      <h1 className="mt-2 text-[28px] font-semibold leading-tight tracking-tight">{t("step1Title")}</h1>
      <Card className="mt-5 p-5">
        <div className="flex justify-end"><SimulatedBadge show={data?.simulated} /></div>
        <div className="h-[200px]">
          {loading ? <Skeleton className="h-full" /> : error ? <ErrorState error={error} onRetry={reload} className="py-6" /> : <HistoryChart data={chart} labels={{ expected: tm("expected"), actual: tm("actual") }} />}
        </div>
        {data && (
          <div className="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-4 text-[13px]">
            <div><div className="text-fg-2">{t("median")}</div><div className="num text-[17px] font-semibold"><CountUp value={data.summary.median_paise} format={(n) => rupees(n)} /></div></div>
            <div><div className="text-fg-2">{t("days")}</div><div className="num text-[17px] font-semibold">{num(data.days.length)}</div></div>
            <div><div className="text-fg-2">{t("disrupted")}</div><div className="num text-[17px] font-semibold">{num(disrupted)}</div></div>
          </div>
        )}
      </Card>
      <Button size="lg" className="mt-6 w-full" onClick={onNext} disabled={!data}>{t("seeCover")}</Button>
    </>
  );
}

function StepQuote({ merchantId, quote, setQuote, onNext }: { merchantId: string; quote: Quote | null; setQuote: (q: Quote) => void; onNext: () => void }) {
  const t = useTranslations("onboard");
  const locale = useLocale();
  const [error, setError] = useState<ApiError | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (quote) return;
    setError(null);
    post<Quote>("/v1/quotes", { merchant_id: merchantId }).then(setQuote).catch(setError);
  }, [merchantId, quote, setQuote, tick]);
  return (
    <>
      <div className="text-[13px] font-medium text-accent">{t("step2Eyebrow")}</div>
      <h1 className="mt-2 text-[28px] font-semibold leading-tight tracking-tight">{t("step2Title")}</h1>
      <Card className="mt-5 p-6">
        {error ? <ErrorState error={error} onRetry={() => setTick((x) => x + 1)} /> : !quote ? (
          <div className="space-y-4"><Skeleton className="h-14 w-2/3" /><Skeleton className="h-16" /><Skeleton className="h-20" /></div>
        ) : (
          <>
            <div className="flex items-start justify-between gap-2">
              <div className="text-[13px] text-fg-2">{t("coverPerDay")}</div>
              <SimulatedBadge show={quote.simulated} />
            </div>
            <div className="text-[48px] font-semibold leading-none tracking-tight"><CountUp value={quote.daily_cover_paise} format={(n) => rupees(n)} /></div>
            <div className="mt-6 grid grid-cols-2 gap-3">
              <Tile label={t("daysPerYear")} value={num(quote.max_days)} />
              <Tile label={t("pricePerDay")} value={rupees(quote.premium_daily_paise)} accent />
              <Tile label={t("baseline")} value={rupees(quote.baseline_paise)} />
              <Tile label={t("lambda")} value={num(quote.lambda_per_year, 1)} />
            </div>
            <div className="mt-5 rounded-2xl bg-accent-soft p-4">
              <div className="flex items-center gap-1.5 text-[12px] font-medium text-accent"><Sparkles className="size-3.5" /> {t("aiExplains")}</div>
              <p lang={locale === "en" ? "en" : "hi"} className="mt-1.5 text-[15px] leading-relaxed">{locale === "en" ? quote.explanation_en : quote.explanation_hi || quote.explanation_en}</p>
            </div>
          </>
        )}
      </Card>
      <Button size="lg" className="mt-6 w-full" disabled={!quote} onClick={onNext}>{t("continue")}</Button>
    </>
  );
}

function Tile({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="rounded-2xl bg-surface-2 p-3.5">
      <div className="text-[12px] text-fg-2">{label}</div>
      <div className={cn("num mt-0.5 text-[20px] font-semibold tracking-tight", accent && "text-accent")}>{value}</div>
    </div>
  );
}

function StepAccept({ quote, policy, setPolicy }: { quote: Quote; policy: Policy | null; setPolicy: (p: Policy) => void }) {
  const t = useTranslations("onboard");
  const { reload } = useSession();
  const [consent, setConsent] = useState(false);
  const [emiFirst, setEmiFirst] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const idem = useRef(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Date.now()));

  const accept = async () => {
    setBusy(true);
    setError(null);
    try {
      const p = await apiFetch<Policy>("/v1/policies", {
        method: "POST",
        body: JSON.stringify({ quote_id: quote.id, consent: true, emi_first: emiFirst }),
        headers: { "Idempotency-Key": idem.current },
      });
      setPolicy(p);
      reload();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  if (policy) return <Done policy={policy} />;
  return (
    <>
      <div className="text-[13px] font-medium text-accent">{t("step3Eyebrow")}</div>
      <h1 className="mt-2 text-[28px] font-semibold leading-tight tracking-tight">{t("step3Title")}</h1>
      <Card className="mt-5 space-y-1 p-5">
        <div className="flex items-baseline justify-between py-2"><span className="text-fg-2">{t("coverPerDay")}</span><span className="num font-semibold">{rupees(quote.daily_cover_paise)}</span></div>
        <div className="flex items-baseline justify-between py-2"><span className="text-fg-2">{t("pricePerDay")}</span><span className="num font-semibold">{rupees(quote.premium_daily_paise)}</span></div>
        <div className="flex items-baseline justify-between py-2"><span className="text-fg-2">{t("daysPerYear")}</span><span className="num font-semibold">{quote.max_days}</span></div>
      </Card>
      <label className="mt-5 flex cursor-pointer items-start gap-3 rounded-2xl p-1">
        <input type="checkbox" checked={emiFirst} onChange={(e) => setEmiFirst(e.target.checked)} className="mt-1 size-5 accent-[var(--accent)]" />
        <span className="text-[15px]">{t("emiFirst")}</span>
      </label>
      <label className="mt-3 flex cursor-pointer items-start gap-3 rounded-2xl p-1">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 size-5 accent-[var(--accent)]" />
        <span className="text-[15px]">{t("consent")}</span>
      </label>
      {error && <ErrorState error={error} className="py-4" />}
      <Button size="lg" className="mt-6 w-full" disabled={!consent || busy} onClick={accept}>
        {busy ? <Loader2 className="size-5 animate-spin" /> : null} {t("accept")}
      </Button>
    </>
  );
}

function Done({ policy }: { policy: Policy }) {
  const t = useTranslations("onboard");
  const c = policy.chain;
  return (
    <div className="flex flex-col items-center py-8 text-center">
      <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 260, damping: 18 }} className="grid size-20 place-items-center rounded-full bg-success text-white">
        <motion.span initial={{ pathLength: 0 }} animate={{ pathLength: 1 }}><Check className="size-10" strokeWidth={3} /></motion.span>
      </motion.div>
      <h1 className="mt-6 text-[28px] font-semibold tracking-tight">{t("doneTitle")}</h1>
      <p className="mt-2 text-[15px] text-fg-2">{t("doneBody", { cover: rupees(policy.daily_cover_paise) })}</p>
      <div className={cn("mt-5 inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-[13px] font-medium", c.status === "recorded" ? "bg-success/12 text-success" : c.status === "pending" ? "bg-warning/15 text-warning" : "bg-surface-2 text-fg-2")}>
        <Link2 className="size-4" /> {t(`chain.${c.status}`)}
      </div>
      <div className="mt-8 flex w-full flex-col gap-3">
        <ButtonLink href="/m" size="lg">{t("goHome")}</ButtonLink>
        <Link href={`/proof/policy/${policy.id}`} className="text-[15px] font-medium text-accent">{t("viewProof")}</Link>
      </div>
    </div>
  );
}
