"use client";
import Link from "next/link";
import { use } from "react";
import { useLocale, useTranslations } from "next-intl";
import { motion } from "framer-motion";
import { ExternalLink, ShieldCheck, Sparkles } from "lucide-react";
import { useApi } from "@/lib/api";
import { rupees, num, pct, istDate, short } from "@/lib/format";
import type { TriggerDetail } from "@/lib/types";
import { Badge, Card, EmptyState, ErrorState, KV, PageHeader, SimulatedBadge, Skeleton } from "@/components/ui";
import { GroupedBars } from "@/components/charts";
import { CountUp, spring } from "@/components/motion";

export default function TriggerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const t = useTranslations("trigger");
  const locale = useLocale();
  const { data, error, loading, reload } = useApi<TriggerDetail>(`/v1/triggers/${id}`);

  if (loading) return <div className="space-y-6"><Skeleton className="h-16 w-1/2" /><div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-[24px]" />)}</div><Skeleton className="h-80 rounded-[24px]" /></div>;
  if (error || !data) return <Card><ErrorState error={error} onRetry={reload} /></Card>;
  const { trigger: tr, payouts, merchants } = data;
  const fill = Math.min(1, tr.threshold ? tr.index_value / tr.threshold : 0);
  const expl = locale === "en" ? data.explanation_en : data.explanation_hi || data.explanation_en;
  const chart = merchants.slice(0, 16).map((m) => ({ name: m.display_name.split("·")[1]?.trim() || m.display_name.slice(0, 8), expected: m.expected_paise, actual: m.actual_paise }));

  return (
    <>
      <PageHeader
        eyebrow={`${tr.ward_code} · ${istDate(tr.date)}`}
        title={tr.fired ? t("fired") : tr.shadow ? t("shadow") : t("notFired")}
        right={<><Badge tone="accent">{tr.mode}</Badge><SimulatedBadge show={data.simulated} /></>}
      />
      <div className="grid gap-4 md:grid-cols-3">
        <Card className="p-6">
          <div className="text-[13px] text-fg-2">{t("index")} · {tr.index_name}</div>
          <div className="mt-2 text-[40px] font-semibold leading-none tracking-tight"><CountUp value={tr.index_value} format={(n) => num(n, 1)} /></div>
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-surface-2">
            <motion.div initial={{ width: 0 }} animate={{ width: `${fill * 100}%` }} transition={{ ...spring, delay: 0.1 }} className={`h-full rounded-full ${tr.index_value >= tr.threshold ? "bg-danger" : "bg-accent"}`} />
          </div>
          <div className="num mt-2 text-[13px] text-fg-2">{t("threshold")}: {num(tr.threshold, 1)}</div>
        </Card>
        <Card className="p-6">
          <div className="text-[13px] text-fg-2">{t("alr")}</div>
          <div className="mt-2 text-[40px] font-semibold leading-none tracking-tight">{tr.area_loss_ratio == null ? "—" : <CountUp value={tr.area_loss_ratio * 100} format={(n) => `${n.toFixed(0)}%`} />}</div>
          <div className="num mt-4 space-y-0.5 text-[13px] text-fg-2">
            <div>z = {num(tr.area_z, 1)} · n = {num(tr.n_merchants)}</div>
            <div>{t("areaSignal")}: <span className={tr.area_fired ? "text-danger" : ""}>{tr.area_fired ? t("yes") : t("no")}</span></div>
          </div>
        </Card>
        <Card className="p-6">
          <div className="text-[13px] text-fg-2">{t("areaSales")}</div>
          <div className="mt-2 text-[28px] font-semibold leading-tight tracking-tight">{rupees(tr.area_actual_paise, { compact: true })}</div>
          <div className="num text-[13px] text-fg-2">{t("vsExpected", { v: rupees(tr.area_expected_paise, { compact: true }) })}</div>
          <div className="num mt-3 text-[13px]">{t("paid", { n: payouts.length, v: rupees(payouts.reduce((s, p) => s + p.amount_paise, 0)) })}</div>
        </Card>
      </div>

      {expl && (
        <Card className="mt-4 p-6">
          <div className="flex items-center gap-1.5 text-[13px] font-medium text-accent"><Sparkles className="size-4" /> {t("explanation")}</div>
          <p className="mt-2 text-[17px] leading-relaxed">{expl}</p>
        </Card>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Card className="p-6">
          <h2 className="text-[17px] font-semibold tracking-tight">{t("merchantsChart")}</h2>
          <div className="mt-4">{chart.length ? <GroupedBars data={chart} xKey="name" bars={[{ key: "expected", name: t("expected"), muted: true }, { key: "actual", name: t("actual") }]} height={280} /> : <EmptyState title={t("noMerchants")} />}</div>
        </Card>
        <Card className="p-6">
          <h2 className="text-[17px] font-semibold tracking-tight">{t("chain")}</h2>
          <div className="mt-3">
            <KV k={t("status")} v={<Badge tone={tr.chain.status === "recorded" ? "success" : tr.chain.status === "pending" ? "warning" : "neutral"}>{tr.chain.status}</Badge>} />
            <KV k={t("evidenceHash")} v={short(tr.evidence_hash, 8)} mono />
            <KV k="PDA" v={short(tr.chain.pda, 6)} mono />
            <KV k={t("signature")} v={short(tr.chain.signature, 6)} mono />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href={`/proof/trigger/${tr.id}`} className="inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft px-3.5 text-[13px] font-medium text-accent"><ShieldCheck className="size-3.5" /> {t("proof")}</Link>
            {tr.chain.explorer_url && <a href={tr.chain.explorer_url} target="_blank" rel="noreferrer" className="inline-flex h-8 items-center gap-1.5 rounded-full bg-surface-2 px-3.5 text-[13px] font-medium">Explorer <ExternalLink className="size-3.5" /></a>}
          </div>
        </Card>
      </div>

      <Card className="mt-4 overflow-hidden">
        <h2 className="p-6 pb-2 text-[17px] font-semibold tracking-tight">{t("payouts")}</h2>
        {payouts.length === 0 ? <EmptyState title={t("noPayouts")} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-[14px]">
              <thead className="text-left text-[12px] text-fg-2">
                <tr>{[t("merchant"), t("baseline"), "ALR", t("amount"), "EMI", t("net"), ""].map((h, i) => <th key={i} className="px-6 py-2 font-medium">{h}</th>)}</tr>
              </thead>
              <tbody className="num">
                {payouts.map((p) => (
                  <tr key={p.id} className="border-t border-line">
                    <td className="px-6 py-3 font-mono text-[12px]">{merchants.find((m) => m.merchant_id === p.merchant_id)?.display_name ?? short(p.merchant_id, 4)}</td>
                    <td className="px-6 py-3">{rupees(p.baseline_paise)}</td>
                    <td className="px-6 py-3">{pct(p.area_loss_ratio)}</td>
                    <td className="px-6 py-3 font-semibold">{rupees(p.amount_paise)}</td>
                    <td className="px-6 py-3">{rupees(p.emi_covered_paise)}</td>
                    <td className="px-6 py-3">{rupees(p.net_to_merchant_paise)}</td>
                    <td className="px-6 py-3 text-right"><Link className="text-accent" href={`/proof/payout/${p.id}`}>{t("proof")}</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
