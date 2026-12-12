"use client";
import { useTranslations } from "next-intl";
import { useApi } from "@/lib/api";
import { rupees, num, pct, istDate } from "@/lib/format";
import type { Backtest } from "@/lib/types";
import { Badge, Card, ErrorState, PageHeader, SimulatedBadge, Skeleton } from "@/components/ui";
import { GroupedBars } from "@/components/charts";
import { Kpi } from "@/components/kpi";

export default function BacktestPage() {
  const t = useTranslations("backtest");
  const { data, error, loading, reload } = useApi<Backtest>("/v1/ops/backtest");
  if (error) return <><PageHeader title={t("title")} /><Card><ErrorState error={error} onRetry={reload} /></Card></>;
  const d = data;
  return (
    <>
      <PageHeader
        title={t("title")}
        subtitle={d ? t("sub", { start: istDate(d.period.start), end: istDate(d.period.end) }) : t("subLoading")}
        right={d && <><Badge>{d.model_version}</Badge><SimulatedBadge show={d.simulated_sales} /></>}
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label={t("wape")} value={d?.forecaster.wape} fmt={(n) => pct(n, 1)} loading={loading} hint={d && t("holdout", { n: d.forecaster.holdout_days })} />
        <Kpi label={t("precision")} value={d?.area_signal.precision} fmt={(n) => pct(n)} loading={loading} hint={d && `TP ${d.area_signal.tp} · FP ${d.area_signal.fp}`} />
        <Kpi label={t("recall")} value={d?.area_signal.recall} fmt={(n) => pct(n)} loading={loading} hint={d && `FN ${d.area_signal.fn} · F1 ${num(d.area_signal.f1, 2)}`} />
        <Kpi label={t("lossRatio")} value={d?.portfolio.loss_ratio} fmt={(n) => pct(n)} loading={loading} hint={d && `${rupees(d.portfolio.payouts_paise, { compact: true })} / ${rupees(d.portfolio.premiums_paise, { compact: true })}`} />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="text-[17px] font-semibold tracking-tight">{t("triggerDays")}</h2>
          <p className="text-[13px] text-fg-2">{t("triggerDaysSub")}</p>
          <div className="mt-4">{loading || !d ? <Skeleton className="h-[260px]" /> : <GroupedBars data={d.wards.map((w) => ({ name: w.name, actual: w.trigger_days_per_year, era5: w.lambda_era5 }))} xKey="name" bars={[{ key: "era5", name: t("lambda"), muted: true }, { key: "actual", name: t("perYear") }]} fmt={(n) => num(n, 1)} height={260} />}</div>
        </Card>
        <Card className="p-6">
          <h2 className="text-[17px] font-semibold tracking-tight">{t("premVsPay")}</h2>
          <p className="text-[13px] text-fg-2">{t("premVsPaySub")}</p>
          <div className="mt-4">{loading || !d ? <Skeleton className="h-[260px]" /> : <GroupedBars data={d.wards.map((w) => ({ name: w.name, premiums: w.premiums_paise, payouts: w.payouts_paise }))} xKey="name" bars={[{ key: "premiums", name: t("premiums"), muted: true }, { key: "payouts", name: t("payouts") }]} height={260} />}</div>
        </Card>
      </div>

      <Card className="mt-6 overflow-hidden">
        <h2 className="p-6 pb-2 text-[17px] font-semibold tracking-tight">{t("byWard")}</h2>
        <div className="overflow-x-auto">
          <table className="num w-full min-w-[720px] text-[14px]">
            <thead className="text-left text-[12px] text-fg-2"><tr>{[t("ward"), t("days"), t("perYear"), t("lambda"), t("precision"), t("recall"), t("lossRatio")].map((h) => <th key={h} className="px-6 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {loading || !d ? <tr><td colSpan={7} className="px-6 py-4"><Skeleton className="h-24" /></td></tr> : d.wards.map((w) => (
                <tr key={w.ward_code} className="border-t border-line">
                  <td className="px-6 py-3 font-medium">{w.name}</td>
                  <td className="px-6 py-3">{num(w.trigger_days)}</td>
                  <td className="px-6 py-3">{num(w.trigger_days_per_year, 1)}</td>
                  <td className="px-6 py-3">{num(w.lambda_era5, 1)}</td>
                  <td className="px-6 py-3">{pct(w.precision)}</td>
                  <td className="px-6 py-3">{pct(w.recall)}</td>
                  <td className="px-6 py-3">{pct(w.loss_ratio)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {d && d.trigger_days.length > 0 && (
        <Card className="mt-6 overflow-hidden">
          <h2 className="p-6 pb-2 text-[17px] font-semibold tracking-tight">{t("events")}</h2>
          <div className="max-h-[420px] overflow-auto">
            <table className="num w-full min-w-[640px] text-[14px]">
              <thead className="sticky top-0 bg-surface text-left text-[12px] text-fg-2"><tr>{[t("date"), t("ward"), t("rain"), t("alrActual"), t("alrPred"), t("areaSignal")].map((h) => <th key={h} className="px-6 py-2 font-medium">{h}</th>)}</tr></thead>
              <tbody>
                {d.trigger_days.map((x, i) => (
                  <tr key={i} className="border-t border-line">
                    <td className="px-6 py-2.5">{istDate(x.date)}</td>
                    <td className="px-6 py-2.5">{x.ward_code}</td>
                    <td className="px-6 py-2.5">{num(x.precip_mm, 1)} mm</td>
                    <td className="px-6 py-2.5">{pct(x.alr_actual)}</td>
                    <td className="px-6 py-2.5">{pct(x.alr_pred)}</td>
                    <td className="px-6 py-2.5">{x.area_fired ? <Badge tone="danger">{t("fired")}</Badge> : <Badge>{t("quiet")}</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
