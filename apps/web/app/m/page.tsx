"use client";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { ShieldCheck, ShieldAlert, Clock, ChevronRight, CloudRain, Sun, Cloud } from "lucide-react";
import { useApi, type ApiState } from "@/lib/api";
import { useTableChanges } from "@/lib/realtime";
import { rupees, istDate, istHour } from "@/lib/format";
import type { Payouts, Pulse, Weather } from "@/lib/types";
import { Badge, ButtonLink, Card, EmptyState, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { CountUp, FadeIn } from "@/components/motion";
import { PulseChart } from "@/components/charts";
import { cn } from "@/components/cn";
import { useMe } from "./shell";
import { EarlyWarningCard } from "@/components/early-warning";

export default function MerchantHome() {
  const me = useMe();
  const t = useTranslations("merchant");
  const m = me.merchant!;
  const policy = me.active_policy;
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const waiting = policy && policy.waiting_until > today;
  const weather = useApi<Weather>(`/v1/weather/${m.ward_code}`);
  const risk = weather.data?.rain_risk;

  return (
    <FadeIn className="space-y-4 p-4 pb-8">
      <Card className="overflow-hidden p-6">
        <div className="flex items-start justify-between gap-3">
          <div className={cn("grid size-12 place-items-center rounded-2xl", policy ? (waiting ? "bg-warning/15 text-warning" : "bg-success/12 text-success") : "bg-surface-2 text-fg-2")}>
            {policy ? waiting ? <Clock className="size-6" /> : <ShieldCheck className="size-6" /> : <ShieldAlert className="size-6" />}
          </div>
          <Badge tone="neutral">{m.ward_name}</Badge>
        </div>
        <h1 className="mt-5 text-[28px] font-semibold leading-tight tracking-tight">
          {policy ? (policy.status === "paused" ? "Cover paused" : waiting ? t("waiting") : t("protected")) : t("notProtected")}
        </h1>
        <p className="mt-1 text-[15px] text-fg-2">
          {m.display_name}
          {risk && <> · {t("rainRisk")}: <span className={cn(risk === "high" ? "text-danger" : risk === "medium" ? "text-warning" : "text-success")}>{t(`risk.${risk}`)}</span></>}
        </p>
        {policy ? (
          <div className="mt-5 grid grid-cols-3 gap-3 border-t border-line pt-4">
            <Stat label={t("coverDay")} value={<CountUp value={policy.daily_cover_paise} format={(n) => rupees(n)} />} />
            <Stat label={t("daysLeft")} value={<span className="num">{policy.max_days - policy.days_used}/{policy.max_days}</span>} />
            <Stat label={t("premium")} value={<span className="num">{rupees(policy.premium_daily_paise)}{t("perDay")}</span>} />
          </div>
        ) : (
          <ButtonLink href="/m/onboard" className="mt-5 w-full" size="lg">{t("getCovered")}</ButtonLink>
        )}
        {waiting && <p className="mt-3 text-[13px] text-fg-2">{t("waitingUntil", { date: istDate(policy!.waiting_until) })}</p>}
      </Card>

      <EarlyWarningCard ward={m.ward_code} />
      <ShopPulse merchantId={m.id} />
      <LatestPayout merchantId={m.id} />
      <WeatherStrip state={weather} />
    </FadeIn>
  );
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="truncate text-[12px] text-fg-2">{label}</div>
      <div className="mt-0.5 truncate text-[17px] font-semibold tracking-tight">{value}</div>
    </div>
  );
}

function ShopPulse({ merchantId }: { merchantId: string }) {
  const t = useTranslations("merchant");
  const { data, error, loading, reload } = useApi<Pulse>(`/v1/merchants/${merchantId}/pulse`, { refreshMs: 60000 });
  useTableChanges(["hourly_sales"], reload);
  const chart = data?.hours.map((h) => ({ label: istHour(h.ts), expected: h.cum_expected_paise, actual: h.cum_actual_paise })) ?? [];
  const ratio = data?.totals.ratio;
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[17px] font-semibold tracking-tight">{t("pulse")}</h2>
        <SimulatedBadge show={data?.simulated} />
      </div>
      <p className="text-[13px] text-fg-2">{data ? `${t("pulseSub")} · ${istDate(data.date)}` : t("pulseSub")}</p>
      <div className="mt-4 h-[200px]">
        {loading ? <Skeleton className="h-full" /> : error ? <ErrorState error={error} onRetry={reload} className="py-6" /> : chart.length ? (
          <PulseChart data={chart} labels={{ expected: t("expected"), actual: t("actual") }} />
        ) : <EmptyState title={t("noPulse")} className="py-8" />}
      </div>
      {data && (
        <div className="mt-3 grid grid-cols-3 gap-2 text-[13px]">
          <div><div className="text-fg-2">{t("expected")}</div><div className="num font-semibold">{rupees(data.totals.expected_paise)}</div></div>
          <div><div className="text-fg-2">{t("actual")}</div><div className="num font-semibold">{rupees(data.totals.actual_paise)}</div></div>
          <div><div className="text-fg-2">{t("ratio")}</div><div className="num font-semibold">{ratio == null ? "—" : `${Math.round(ratio * 100)}%`}</div></div>
        </div>
      )}
    </Card>
  );
}

function LatestPayout({ merchantId }: { merchantId: string }) {
  const t = useTranslations("merchant");
  const locale = useLocale();
  const { data, error, loading, reload } = useApi<Payouts>(`/v1/payouts?merchant_id=${merchantId}`);
  useTableChanges(["payouts"], reload);
  const p = data?.items[0];
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-[17px] font-semibold tracking-tight">{t("latestPayout")}</h2>
        <Link href="/m/payouts" className="flex items-center text-[13px] font-medium text-accent">{t("all")} <ChevronRight className="size-4" /></Link>
      </div>
      <div className="mt-3 min-h-[72px]">
        {loading ? <Skeleton className="h-[72px]" /> : error ? <ErrorState error={error} onRetry={reload} className="py-4" /> : p ? (
          <div>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-[28px] font-semibold tracking-tight"><CountUp value={p.amount_paise} format={(n) => rupees(n)} /></span>
              <span className="text-[13px] text-fg-2">{istDate(p.date)}</span>
            </div>
            <p className="mt-1 line-clamp-2 text-[14px] text-fg-2">{locale === "en" ? p.explanation_en : p.explanation_hi || p.explanation_en}</p>
          </div>
        ) : <p className="py-4 text-[15px] text-fg-2">{t("noPayouts")}</p>}
      </div>
    </Card>
  );
}

function WeatherStrip({ state }: { state: ApiState<Weather> }) {
  const t = useTranslations("merchant");
  const { data, error, loading, reload } = state;
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-[17px] font-semibold tracking-tight">{t("weather")}</h2>
        {data && <span className="text-[11px] text-fg-2">Open-Meteo</span>}
      </div>
      {data?.nowcast?.rain_trigger_prob != null && (
        <a href={`https://huggingface.co/${data.nowcast.repo}`} target="_blank" rel="noreferrer"
          className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-surface-2 px-4 py-3 ring-1 ring-inset ring-line">
          <div>
            <div className="text-[12px] text-fg-2">Tomorrow · AI nowcast</div>
            <div className="text-[15px] font-medium">Payout-day chance <span className="num">{(data.nowcast.rain_trigger_prob * 100).toFixed(1)}%</span>
              {data.nowcast.heat_prob != null && <span className="text-fg-2"> · heat <span className="num">{(data.nowcast.heat_prob * 100).toFixed(0)}%</span></span>}</div>
          </div>
          <span className="shrink-0 rounded-full bg-accent-soft px-2.5 py-1 text-[11px] font-medium text-accent">ML model</span>
        </a>
      )}
      <div className="mt-3 min-h-[96px]">
        {loading ? <Skeleton className="h-[96px]" /> : error ? <ErrorState error={error} onRetry={reload} className="py-4" /> : data?.daily.length ? (
          <ul className="no-scrollbar -mx-1 flex gap-1 overflow-x-auto">
            {data.daily.slice(0, 7).map((d) => {
              const Icon = d.precip_mm >= 10 ? CloudRain : d.precip_mm > 0.5 ? Cloud : Sun;
              return (
                <li key={d.date} className="flex min-w-[52px] flex-1 flex-col items-center gap-1 rounded-2xl px-1 py-2 text-center">
                  <span className="text-[11px] text-fg-2">{new Date(d.date + "T00:00:00+05:30").toLocaleDateString("en-IN", { weekday: "short", timeZone: "Asia/Kolkata" })}</span>
                  <Icon className={cn("size-5", d.risk === "high" ? "text-danger" : d.risk === "medium" ? "text-warning" : "text-accent")} />
                  <span className="num text-[13px] font-medium">{Math.round(d.tmax_c)}°</span>
                  <span className="num text-[11px] text-fg-2">{d.precip_mm.toFixed(0)}mm</span>
                </li>
              );
            })}
          </ul>
        ) : <p className="text-[15px] text-fg-2">{t("noWeather")}</p>}
      </div>
    </Card>
  );
}
