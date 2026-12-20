"use client";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { ShieldCheck } from "lucide-react";
import { useApi } from "@/lib/api";
import { rupees, istDate, short } from "@/lib/format";
import type { Policy } from "@/lib/types";
import { ButtonLink, Card, EmptyState, ErrorState, KV, Skeleton } from "@/components/ui";
import { LocaleSwitcher } from "@/components/nav";
import { useMe } from "../shell";
import { PremiumLedger } from "@/components/premium-ledger";

const sections = ["what", "when", "how", "emi", "wait", "notCovered", "data", "chain"] as const;

export default function PolicyPage() {
  const t = useTranslations("policy");
  const me = useMe();
  const id = me.active_policy?.id;
  const { data, error, loading, reload } = useApi<Policy>(id ? `/v1/policies/${id}` : null);

  return (
    <div className="space-y-4 p-4 pb-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-[28px] font-semibold tracking-tight">{t("title")}</h1>
        <LocaleSwitcher />
      </div>
      {!id ? (
        <Card><EmptyState title={t("none")} action={<ButtonLink href="/m/onboard">{t("getCovered")}</ButtonLink>} /></Card>
      ) : loading ? (
        <Skeleton className="h-64 rounded-[24px]" />
      ) : error || !data ? (
        <Card><ErrorState error={error} onRetry={reload} /></Card>
      ) : (
        <Card className="p-5">
          <KV k={t("cover")} v={rupees(data.daily_cover_paise)} />
          <KV k={t("premium")} v={rupees(data.premium_daily_paise)} />
          <KV k={t("days")} v={`${data.days_used} / ${data.max_days}`} />
          <KV k={t("period")} v={`${istDate(data.start_date)} – ${istDate(data.end_date)}`} />
          <KV k={t("waitingUntil")} v={istDate(data.waiting_until)} />
          <KV k={t("hash")} v={short(data.terms_hash, 8)} mono />
          <Link href={`/proof/policy/${data.id}`} className="mt-3 inline-flex items-center gap-1 text-[14px] font-medium text-accent"><ShieldCheck className="size-4" /> {t("proof")}</Link>
        </Card>
      )}
      {id && <PremiumLedger policyId={id} onChange={reload} />}
      <Card className="p-5">
        {sections.map((s) => (
          <section key={s} className="border-b border-line py-4 first:pt-0 last:border-0 last:pb-0">
            <h2 className="text-[17px] font-semibold tracking-tight">{t(`s.${s}.h`)}</h2>
            <p className="mt-1 text-[15px] leading-relaxed text-fg-2">{t(`s.${s}.b`)}</p>
          </section>
        ))}
      </Card>
    </div>
  );
}
