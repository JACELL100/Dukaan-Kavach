"use client";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { CircleDot, ShieldCheck } from "lucide-react";
import { perilIcon } from "@/components/peril";
import { useApi } from "@/lib/api";
import { useTableChanges } from "@/lib/realtime";
import { rupees, istDate, pct, num } from "@/lib/format";
import type { Payouts } from "@/lib/types";
import { Badge, Card, EmptyState, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { Reveal } from "@/components/motion";
import { useMe } from "../shell";


export default function PayoutsPage() {
  const t = useTranslations("payouts");
  const locale = useLocale();
  const me = useMe();
  const { data, error, loading, reload } = useApi<Payouts>(`/v1/payouts?merchant_id=${me.merchant!.id}`);
  useTableChanges(["payouts"], reload);
  const total = data?.items.reduce((s, p) => s + p.amount_paise, 0) ?? 0;

  return (
    <div className="p-4 pb-8">
      <div className="flex items-center justify-between">
        <h1 className="text-[28px] font-semibold tracking-tight">{t("title")}</h1>
        <SimulatedBadge show={data?.simulated} />
      </div>
      <p className="text-[15px] text-fg-2">{data ? t("total", { amount: rupees(total), n: data.items.length }) : "\u00a0"}</p>
      <div className="mt-5 space-y-3">
        {loading && Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-36 rounded-[24px]" />)}
        {error && <Card><ErrorState error={error} onRetry={reload} /></Card>}
        {data?.items.length === 0 && <Card><EmptyState title={t("empty")} body={t("emptyBody")} /></Card>}
        {data?.items.map((p, i) => {
          const Icon = perilIcon[p.peril] ?? CircleDot;
          return (
            <Reveal key={p.id} delay={Math.min(i, 5) * 0.04}>
              <Card className="p-5">
                <div className="flex items-start gap-3">
                  <div className="grid size-10 shrink-0 place-items-center rounded-2xl bg-accent-soft text-accent"><Icon className="size-5" /></div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="num text-[22px] font-semibold tracking-tight">{rupees(p.amount_paise)}</span>
                      <span className="shrink-0 text-[13px] text-fg-2">{istDate(p.date)}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      <Badge>{t(`peril.${p.peril}`)} · {num(p.index_value, 1)} / {num(p.threshold, 1)}</Badge>
                      <Badge>ALR {pct(p.area_loss_ratio)}</Badge>
                      {p.emi_covered_paise > 0 && <Badge tone="success">{t("emi", { amount: rupees(p.emi_covered_paise) })}</Badge>}
                    </div>
                  </div>
                </div>
                <p className="mt-3 text-[15px] leading-relaxed">{locale === "en" ? p.explanation_en : p.explanation_hi || p.explanation_en}</p>
                <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-[13px]">
                  <span className="text-fg-2">{t("net")}: <span className="num font-medium text-fg">{rupees(p.net_to_merchant_paise)}</span></span>
                  <Link href={`/proof/payout/${p.id}`} className="inline-flex items-center gap-1 font-medium text-accent"><ShieldCheck className="size-4" /> {t("proof")}</Link>
                </div>
              </Card>
            </Reveal>
          );
        })}
      </div>
    </div>
  );
}
