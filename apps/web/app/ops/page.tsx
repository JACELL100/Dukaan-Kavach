"use client";
import { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { ArrowRight } from "lucide-react";
import { useApi } from "@/lib/api";
import { EarlyWarningPanel } from "@/components/early-warning";
import { Segmented } from "@/components/segmented";
import { useTableChanges } from "@/lib/realtime";
import { rupees, num, pct, istDate } from "@/lib/format";
import type { Kpis, OpsMap } from "@/lib/types";
import { Badge, Card, ErrorState, PageHeader, SimulatedBadge, Skeleton } from "@/components/ui";
import { Kpi } from "@/components/kpi";
import { perilIcon } from "@/components/peril";

const WardMap = dynamic(() => import("@/components/ward-map"), { ssr: false, loading: () => <Skeleton className="h-[520px] rounded-[24px]" /> });

export default function OpsOverview() {
  const t = useTranslations("ops");
  const kpis = useApi<Kpis>("/v1/ops/kpis", { refreshMs: 30000 });
  const map = useApi<OpsMap>("/v1/ops/map", { refreshMs: 60000 });
  useTableChanges(["events", "triggers", "payouts"], () => { kpis.reload(); map.reload(); });
  const k = kpis.data;
  const [city, setCity] = useState("Mumbai");
  const cities = Array.from(new Set((map.data?.features ?? []).map((f) => f.properties.city || "Mumbai")));
  const md = map.data && (() => {
    const fs = map.data.features.filter((f) => (f.properties.city || "Mumbai") === city);
    const codes = new Set(fs.map((f) => f.properties.code));
    return { ...map.data, features: fs, events: map.data.events.filter((e) => codes.has(e.ward_code)) };
  })();

  return (
    <>
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("title")}
        right={k && <>{cities.length > 1 && <Segmented id="city" value={city} onChange={setCity} options={cities.map((c) => ({ value: c, label: c === "Nagpur" ? "Nagpur · heat" : `${c} · rain` }))} />}<Badge tone="accent">{t("mode")}: {k.trigger_mode}</Badge><SimulatedBadge show={k.simulated} /></>}
      />
      {kpis.error ? <Card><ErrorState error={kpis.error} onRetry={kpis.reload} /></Card> : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
          <Kpi label={t("kpi.policies")} value={k?.active_policies} fmt={(n) => num(Math.round(n))} loading={kpis.loading} hint={k && t("kpi.merchants", { n: num(k.merchants) })} />
          <Kpi label={t("kpi.premium")} value={k?.premium_written_paise} fmt={(n) => rupees(n, { compact: true })} loading={kpis.loading} />
          <Kpi label={t("kpi.payouts")} value={k?.payouts_paise} fmt={(n) => rupees(n, { compact: true })} loading={kpis.loading} hint={k && t("kpi.count", { n: num(k.payouts_count) })} />
          <Kpi label={t("kpi.lossRatio")} value={k?.loss_ratio} fmt={(n) => pct(n)} loading={kpis.loading} />
          <Kpi label={t("kpi.emis")} value={k?.failed_emis_avoided} fmt={(n) => num(Math.round(n))} loading={kpis.loading} hint={k && rupees(k.emi_covered_paise)} />
        </div>
      )}

      <div className="mt-8 grid gap-6 xl:grid-cols-[1fr_340px]">
        <div>
          {map.error ? <Card><ErrorState error={map.error} onRetry={map.reload} /></Card> : md ? <WardMap key={city} data={md} /> : <Skeleton className="h-[520px] rounded-[24px]" />}
        </div>
        <Card className="flex max-h-[520px] flex-col p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-[17px] font-semibold tracking-tight">{t("liveEvents")}</h2>
            {k && k.open_review_items > 0 && <Link href="/ops/events" className="text-[13px] font-medium text-accent">{t("review", { n: k.open_review_items })}</Link>}
          </div>
          <ul className="mt-3 flex-1 space-y-1 overflow-y-auto">
            {map.loading && Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="my-2 h-12" />)}
            {map.data?.events.length === 0 && <li className="py-10 text-center text-[15px] text-fg-2">{t("noEvents")}</li>}
            {map.data?.events.slice(0, 20).map((e) => {
              const Icon = perilIcon[e.peril] ?? perilIcon.other;
              return (
                <li key={e.id} className="flex items-start gap-3 rounded-xl p-2 hover:bg-surface-2">
                  <Icon className="mt-0.5 size-4 shrink-0 text-accent" />
                  <div className="min-w-0">
                    <div className="truncate text-[14px] font-medium">{(e.details?.title as string) || `${e.peril} · ${e.ward_code}`}</div>
                    <div className="text-[12px] text-fg-2">{e.ward_code} · {e.source} · {istDate(e.starts_at, true)}</div>
                  </div>
                </li>
              );
            })}
          </ul>
          <Link href="/ops/events" className="mt-3 flex items-center gap-1 text-[13px] font-medium text-accent">{t("allEvents")} <ArrowRight className="size-3.5" /></Link>
        </Card>
      </div>

      <EarlyWarningPanel />
      {map.data && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {md!.features.map(({ properties: w }) => (
            <Card key={w.code} className="p-5">
              <div className="flex items-center justify-between">
                <div className="text-[17px] font-semibold tracking-tight">{w.name}</div>
                <Badge tone={w.risk_level === "high" ? "danger" : w.risk_level === "medium" ? "warning" : "success"}>{t(`risk.${w.risk_level}`)}</Badge>
              </div>
              <div className="num mt-3 grid grid-cols-3 gap-2 text-[13px]">
                <div><div className="text-fg-2">{t("w.rain")}</div><div className="font-medium">{num(w.today_precip_mm, 1)} mm</div></div>
                <div><div className="text-fg-2">{t("w.policies")}</div><div className="font-medium">{num(w.active_policies)}</div></div>
                <div><div className="text-fg-2">{t("w.freq")}</div><div className="font-medium">{num(w.trigger_freq_per_year, 1)}/yr</div></div>
              </div>
              {w.tomorrow_rain_trigger_prob != null && (
                <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-[12px] text-fg-2">
                  <span>Tomorrow (ML nowcast)</span>
                  <span className="num font-medium text-fg">rain {(Number(w.tomorrow_rain_trigger_prob) * 100).toFixed(1)}% · heat {(Number(w.tomorrow_heat_prob ?? 0) * 100).toFixed(0)}%</span>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
