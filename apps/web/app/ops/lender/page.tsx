"use client";
import { useTranslations } from "next-intl";
import { useApi } from "@/lib/api";
import { pct } from "@/lib/format";
import type { LenderSim } from "@/lib/types";
import { Badge, Card, EmptyState, ErrorState, PageHeader, SimulatedBadge, Skeleton } from "@/components/ui";
import { GroupedBars, TwoLines } from "@/components/charts";
import { CountUp } from "@/components/motion";

export default function LenderPage() {
  const t = useTranslations("lender");
  const { data, error, loading, reload } = useApi<LenderSim>("/v1/ops/lender-sim");
  const flood = data?.wards.filter((w) => w.flood_prone) ?? [];
  const avg = (f: (w: LenderSim["wards"][number]) => number) => (flood.length ? flood.reduce((s, w) => s + f(w), 0) / flood.length : null);
  const aWith = avg((w) => w.with_kavach.approval_rate);
  const aWithout = avg((w) => w.without_kavach.approval_rate);
  const lWith = avg((w) => w.with_kavach.expected_loss_rate);
  const lWithout = avg((w) => w.without_kavach.expected_loss_rate);

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("sub")} right={<SimulatedBadge show={data?.simulated ?? true} />} />
      {error ? <Card><ErrorState error={error} onRetry={reload} /></Card> : (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <Card className="p-8">
              <div className="text-[13px] text-fg-2">{t("approvalFlood")}</div>
              {loading || aWith == null || aWithout == null ? <Skeleton className="mt-3 h-14 w-64" /> : (
                <div className="mt-2 flex items-baseline gap-4">
                  <span className="text-[56px] font-semibold leading-none tracking-tight text-accent"><CountUp value={aWith} format={(n) => pct(n)} /></span>
                  <span className="num text-[20px] text-fg-2 line-through decoration-1">{pct(aWithout)}</span>
                </div>
              )}
              <div className="mt-2 text-[13px] text-fg-2">{t("withVsWithout")}</div>
            </Card>
            <Card className="p-8">
              <div className="text-[13px] text-fg-2">{t("lossFlood")}</div>
              {loading || lWith == null || lWithout == null ? <Skeleton className="mt-3 h-14 w-64" /> : (
                <div className="mt-2 flex items-baseline gap-4">
                  <span className="text-[56px] font-semibold leading-none tracking-tight text-accent"><CountUp value={lWith} format={(n) => pct(n, 1)} /></span>
                  <span className="num text-[20px] text-fg-2 line-through decoration-1">{pct(lWithout, 1)}</span>
                </div>
              )}
              <div className="mt-2 text-[13px] text-fg-2">{t("withVsWithout")}</div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card className="p-6">
              <h2 className="text-[17px] font-semibold tracking-tight">{t("byWard")}</h2>
              <div className="mt-4">{loading || !data ? <Skeleton className="h-[260px]" /> : (
                <GroupedBars data={data.wards.map((w) => ({ name: w.name, without: w.without_kavach.approval_rate, with: w.with_kavach.approval_rate }))} xKey="name" bars={[{ key: "without", name: t("without"), muted: true }, { key: "with", name: t("with") }]} fmt={(n) => pct(n)} height={260} />
              )}</div>
            </Card>
            <Card className="p-6">
              <h2 className="text-[17px] font-semibold tracking-tight">{t("curve")}</h2>
              <div className="mt-4">{loading || !data ? <Skeleton className="h-[260px]" /> : data.curve.length ? (
                <TwoLines data={data.curve} xKey="score_cutoff" lines={[{ key: "approval_without", name: t("without"), muted: true }, { key: "approval_with", name: t("with") }]} xFmt={(v) => v.toFixed(2)} height={260} />
              ) : <EmptyState title={t("noCurve")} />}</div>
            </Card>
          </div>

          <Card className="mt-4 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="num w-full min-w-[680px] text-[14px]">
                <thead className="text-left text-[12px] text-fg-2"><tr>{[t("ward"), t("approval"), t("loss"), t("bounce")].map((h) => <th key={h} className="px-6 py-3 font-medium">{h}</th>)}</tr></thead>
                <tbody>
                  {data?.wards.map((w) => (
                    <tr key={w.ward_code} className="border-t border-line">
                      <td className="px-6 py-3 font-medium">{w.name} {w.flood_prone && <Badge tone="accent" className="ml-1">{t("floodProne")}</Badge>}</td>
                      <td className="px-6 py-3">{pct(w.without_kavach.approval_rate)} → <b>{pct(w.with_kavach.approval_rate)}</b></td>
                      <td className="px-6 py-3">{pct(w.without_kavach.expected_loss_rate, 1)} → <b>{pct(w.with_kavach.expected_loss_rate, 1)}</b></td>
                      <td className="px-6 py-3">{pct(w.without_kavach.bounce_rate, 1)} → <b>{pct(w.with_kavach.bounce_rate, 1)}</b></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          {data?.assumptions.length ? (
            <Card className="mt-4 p-6">
              <h2 className="text-[15px] font-semibold">{t("assumptions")}</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[14px] text-fg-2">{data.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
            </Card>
          ) : null}
        </>
      )}
    </>
  );
}
