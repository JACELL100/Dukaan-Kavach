"use client";
import { useTranslations } from "next-intl";
import { useMemo } from "react";
import { useApi } from "@/lib/api";
import { useTableChanges } from "@/lib/realtime";
import { rupees, istDate } from "@/lib/format";
import type { EmiEntry, Loans } from "@/lib/types";
import { Card, EmptyState, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";
import { CountUp } from "@/components/motion";
import { cn } from "@/components/cn";
import { useMe } from "../shell";
import { KavachOffer } from "@/components/kavach-offer";

export default function LoanPage() {
  const t = useTranslations("loan");
  const me = useMe();
  const { data, error, loading, reload } = useApi<Loans>(`/v1/loans?merchant_id=${me.merchant!.id}`);
  useTableChanges(["emi_ledger"], reload);
  const loan = data?.items.find((l) => l.status === "active") ?? data?.items[0];

  return (
    <div className="space-y-4 p-4 pb-8">
      <div className="flex items-center justify-between">
        <h1 className="text-[28px] font-semibold tracking-tight">{t("title")}</h1>
        <SimulatedBadge show={data?.simulated} />
      </div>
      {loading ? (
        <><Skeleton className="h-44 rounded-[24px]" /><Skeleton className="h-72 rounded-[24px]" /></>
      ) : error ? (
        <Card><ErrorState error={error} onRetry={reload} /></Card>
      ) : !loan ? (
        <Card><EmptyState title={t("none")} body={t("noneBody")} /></Card>
      ) : (
        <>
          <Card className="overflow-hidden bg-gradient-to-br from-[#30333c] via-[#15161b] to-[#050506] p-6 text-white ring-1 ring-white/10">
            <div className="text-[13px] opacity-80">{loan.lender}</div>
            <div className="mt-4 text-[13px] opacity-80">{t("outstanding")}</div>
            <div className="text-[36px] font-semibold leading-tight tracking-tight"><CountUp value={loan.outstanding_paise} format={(n) => rupees(n)} /></div>
            <div className="mt-4 grid grid-cols-2 gap-3 text-[13px]">
              <div><div className="opacity-80">{t("principal")}</div><div className="num text-[17px] font-semibold">{rupees(loan.principal_paise)}</div></div>
              <div><div className="opacity-80">{t("dailyEmi")}</div><div className="num text-[17px] font-semibold">{rupees(loan.daily_emi_paise)}</div></div>
            </div>
          </Card>
          <KavachOffer loanId={loan.id} />
          <EmiCalendar ledger={loan.emi_ledger} />
        </>
      )}
    </div>
  );
}

function EmiCalendar({ ledger }: { ledger: EmiEntry[] }) {
  const t = useTranslations("loan");
  const days = useMemo(() => [...ledger].sort((a, b) => a.date.localeCompare(b.date)).slice(-35), [ledger]);
  const covered = days.filter((d) => d.status === "covered_by_kavach");
  const counts = { paid: 0, bounced: 0, covered_by_kavach: 0 };
  days.forEach((d) => counts[d.status]++);
  const lead = days.length ? (new Date(days[0].date + "T00:00:00+05:30").getDay() + 6) % 7 : 0;
  return (
    <Card className="p-5">
      <h2 className="text-[17px] font-semibold tracking-tight">{t("calendar")}</h2>
      {days.length === 0 ? (
        <EmptyState title={t("noEmi")} className="py-6" />
      ) : (
        <>
          <div className="mt-4 grid grid-cols-7 gap-1.5 text-center text-[11px] text-fg-2">
            {["M", "T", "W", "T", "F", "S", "S"].map((d, i) => <div key={i}>{d}</div>)}
            {Array.from({ length: lead }, (_, i) => <div key={`l${i}`} />)}
            {days.map((d) => (
              <div
                key={d.date}
                title={`${istDate(d.date)} · ${t(`status.${d.status}`)}`}
                className={cn(
                  "num grid aspect-square place-items-center rounded-xl text-[13px] font-medium",
                  d.status === "paid" && "bg-surface-2 text-fg",
                  d.status === "bounced" && "bg-danger/12 text-danger",
                  d.status === "covered_by_kavach" && "bg-accent text-accent-fg shadow-[0_4px_12px_-4px_var(--accent)]",
                )}
              >
                {Number(d.date.slice(8))}
              </div>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-fg-2">
            <Legend cls="bg-surface-2" label={`${t("status.paid")} · ${counts.paid}`} />
            <Legend cls="bg-accent" label={`${t("status.covered_by_kavach")} · ${counts.covered_by_kavach}`} />
            <Legend cls="bg-danger/40" label={`${t("status.bounced")} · ${counts.bounced}`} />
          </div>
          {covered.length > 0 && (
            <div className="mt-4 rounded-2xl bg-accent-soft p-4 text-[15px] font-medium text-accent">
              {t("kavachPaid", { date: istDate(covered[covered.length - 1].date) })}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function Legend({ cls, label }: { cls: string; label: string }) {
  return <span className="flex items-center gap-1.5"><span className={cn("size-2.5 rounded-full", cls)} />{label}</span>;
}
