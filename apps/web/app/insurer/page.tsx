"use client";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowUpRight, CloudRain, Landmark, Layers, ShieldCheck, TrendingUp, Zap } from "lucide-react";
import { useState } from "react";
import { useApi } from "@/lib/api";
import { rupees, num } from "@/lib/format";
import { Badge, Card, ErrorState, PageHeader, SimulatedBadge, Skeleton } from "@/components/ui";
import { CountUp, Reveal } from "@/components/motion";
import { GroupedBars } from "@/components/charts";
import { Segmented } from "@/components/segmented";
import { cn } from "@/components/cn";

type Ward = { ward_code: string; ward_name: string; policies: number; event_exposure_paise: number; annual_exposure_paise: number; premiums_paise: number;
  payouts_paise: number; payouts: number; loss_ratio: number | null; cap_paise: number; cap_used: number | null; tomorrow_rain_prob: number;
  expected_loss_tomorrow_paise: number; flood_risk: number | null; trigger_freq_per_year: number | null };
type Overview = {
  portfolio: { policies: number; event_exposure_paise: number; annual_exposure_paise: number; premiums_paise: number; payouts_paise: number; reserve_paise: number;
    loss_ratio: number | null; premium_per_day_paise: number; expected_loss_tomorrow_paise: number; emi_covered_paise: number; per_event_ward_cap_paise: number;
    pilot_merchants: number; pilot_scale: number; stress_test_payouts: number; stress_test_paise: number; stress_test_events: number };
  wards: Ward[]; scenarios: { name: string; wards: number; loss_paise: number; pilot_loss_paise: number }[];
  worst_real_days: { date: string; wards: string[]; loss_paise: number; pilot_loss_paise: number }[];
  monthly: { month: string; premiums_paise: number; payouts_paise: number }[];
  recent_payouts: { id: string; amount_paise: number; emi_covered_paise: number; date: string; ward_code: string; display_name: string; on_chain: boolean; live: boolean }[];
  simulated: boolean;
};

const pct = (v: number | null | undefined, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`);

export default function InsurerPage() {
  const { data, error, loading, reload } = useApi<Overview>("/v1/insurer/overview", { refreshMs: 60000 });
  const [view, setView] = useState<"book" | "pilot">("book");
  if (error) return <Card><ErrorState error={error} onRetry={reload} /></Card>;
  const p = data?.portfolio;
  const k = view === "pilot" ? p?.pilot_scale ?? 1 : 1;
  return (
    <>
      <PageHeader eyebrow="Partner insurer · read-only" title="Portfolio & exposure"
        subtitle="What the insurance company sees: premiums, reserves, exposure per ward and worst-case events."
        right={<><Segmented id="iview" value={view} onChange={(v) => setView(v as "book" | "pilot")} options={[{ value: "book", label: "Current book" }, { value: "pilot", label: `Pilot · ${num(p?.pilot_merchants ?? 2000)} shops` }]} /><SimulatedBadge show={data?.simulated} /></>} />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { icon: ShieldCheck, label: "Active policies", v: (p?.policies ?? 0) * k, f: (n: number) => num(Math.round(n)) },
          { icon: Layers, label: "One-event exposure", v: (p?.event_exposure_paise ?? 0) * k, f: (n: number) => rupees(n, { compact: true }) },
          { icon: Landmark, label: "Premiums collected", v: p?.premiums_paise ?? 0, f: (n: number) => rupees(n, { compact: true }), sub: `${rupees((p?.premium_per_day_paise ?? 0) * k, { compact: true })}/day` },
          { icon: TrendingUp, label: "Claims reserve", v: p?.reserve_paise ?? 0, f: (n: number) => rupees(n, { compact: true }), sub: `Live loss ratio ${pct(p?.loss_ratio)}` },
          { icon: CloudRain, label: "Expected loss tomorrow", v: (p?.expected_loss_tomorrow_paise ?? 0) * k, f: (n: number) => rupees(n), sub: "From the rain nowcaster" },
        ].map(({ icon: Icon, label, v, f, sub }, i) => (
          <Reveal key={label} delay={i * 0.05}>
            <Card className="h-full p-5">
              <div className="relative z-[2] flex items-center gap-2 text-[13px] text-fg-2"><Icon className="size-4" />{label}</div>
              <div className="text-metal relative z-[2] mt-3 h-9 text-[30px] font-semibold tracking-tight">{loading || !p ? <Skeleton className="h-full w-24" /> : <CountUp value={v} format={f} />}</div>
              {sub && <div className="relative z-[2] mt-1 text-[12px] text-fg-2">{sub}</div>}
            </Card>
          </Reveal>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Reveal>
          <Card className="p-6">
            <div className="relative z-[2] flex items-center justify-between">
              <h2 className="text-[19px] font-semibold tracking-tight">Exposure by ward</h2>
              <span className="text-[12px] text-fg-2">Per-event cap {rupees(p?.per_event_ward_cap_paise ?? 0, { compact: true })} / ward</span>
            </div>
            <div className="relative z-[2] mt-4 overflow-x-auto">
              <table className="num w-full min-w-[640px] text-[13px]">
                <thead className="text-left text-fg-2"><tr className="border-b border-line">
                  <th className="py-2 font-medium">Ward</th><th className="font-medium">Policies</th><th className="font-medium">Event exposure</th>
                  <th className="font-medium">Premiums</th><th className="font-medium">Tomorrow</th><th className="w-[28%] font-medium">Cap used</th></tr></thead>
                <tbody>
                  {(data?.wards ?? []).map((w) => {
                    const used = Math.min(1, (w.cap_used ?? 0) * k);
                    return (
                      <tr key={w.ward_code} className="border-b border-line last:border-0">
                        <td className="py-3 font-medium">{w.ward_name}</td>
                        <td>{num(Math.round(w.policies * k))}</td>
                        <td>{rupees(w.event_exposure_paise * k, { compact: true })}</td>
                        <td>{rupees(w.premiums_paise, { compact: true })}</td>
                        <td className={cn(w.tomorrow_rain_prob >= 0.02 ? "text-danger" : w.tomorrow_rain_prob >= 0.008 ? "text-warning" : "text-fg-2")}>{pct(w.tomorrow_rain_prob, 2)}</td>
                        <td>
                          <div className="flex items-center gap-2">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
                              <motion.div className={cn("h-full rounded-full", used > 0.8 ? "bg-danger" : used > 0.5 ? "bg-warning" : "bg-accent")}
                                initial={{ width: 0 }} animate={{ width: `${Math.max(used * 100, 1)}%` }} transition={{ duration: 1.2, ease: [0.16, 1, 0.3, 1] }} />
                            </div>
                            <span className="w-12 text-right text-fg-2">{pct(used, used < 0.01 ? 2 : 0)}</span>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {loading && <tr><td colSpan={6}><Skeleton className="my-2 h-40" /></td></tr>}
                </tbody>
              </table>
            </div>
          </Card>
        </Reveal>

        <Reveal delay={0.05}>
          <Card className="h-full p-6">
            <div className="relative z-[2] flex items-center gap-2"><Zap className="size-4 text-warning" /><h2 className="text-[19px] font-semibold tracking-tight">Worst-case events</h2></div>
            <p className="relative z-[2] mt-1 text-[13px] text-fg-2">Payout if a storm crosses 115.6 mm, after the per-ward cap.</p>
            <div className="relative z-[2] mt-4 space-y-2">
              {(data?.scenarios ?? []).map((s) => (
                <div key={s.name} className="flex items-center justify-between rounded-2xl bg-surface-2 px-4 py-3 ring-1 ring-inset ring-line">
                  <span className="text-[14px]">{s.name}</span>
                  <span className="num text-[17px] font-semibold">{rupees(view === "pilot" ? s.pilot_loss_paise : s.loss_paise, { compact: true })}</span>
                </div>
              ))}
            </div>
            <div className="relative z-[2] mt-5 text-[12px] font-medium uppercase tracking-[0.18em] text-fg-2">Worst real days since 2003</div>
            <div className="relative z-[2] mt-2 space-y-2">
              {(data?.worst_real_days ?? []).map((d) => (
                <div key={d.date} className="flex items-center justify-between gap-3 text-[13px]">
                  <span className="num">{d.date}</span>
                  <span className="truncate text-fg-2">{d.wards.length} wards over threshold</span>
                  <span className="num font-medium">{rupees(view === "pilot" ? d.pilot_loss_paise : d.loss_paise, { compact: true })}</span>
                </div>
              ))}
            </div>
            <p className="relative z-[2] mt-4 text-[12px] leading-relaxed text-fg-2">Mumbai wards flood together: on the worst real days every ward crossed the threshold, so the per-event cap and reinsurance matter more than ward diversification.</p>
          </Card>
        </Reveal>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Reveal>
          <Card className="p-6">
            <div className="relative z-[2] flex items-center justify-between"><h2 className="text-[19px] font-semibold tracking-tight">Premiums vs live payouts</h2><span className="text-[12px] text-fg-2">By month</span></div>
            <div className="relative z-[2] mt-4">
              {data ? <GroupedBars data={data.monthly.map((m) => ({ ...m, month: m.month.slice(2) }))} xKey="month"
                bars={[{ key: "premiums_paise", name: "Premiums" }, { key: "payouts_paise", name: "Live payouts", muted: true }]} height={260} /> : <Skeleton className="h-[260px]" />}
            </div>
            <p className="relative z-[2] mt-3 text-[12px] text-fg-2">
              Stress tests (historical replays): {num(p?.stress_test_events ?? 0)} storms, {num(p?.stress_test_payouts ?? 0)} payouts, {rupees(p?.stress_test_paise ?? 0, { compact: true })}. Not counted as live claims.
            </p>
          </Card>
        </Reveal>
        <Reveal delay={0.05}>
          <Card className="h-full p-6">
            <h2 className="relative z-[2] text-[19px] font-semibold tracking-tight">Recent payouts</h2>
            <ul className="relative z-[2] mt-3 divide-y divide-line">
              {(data?.recent_payouts ?? []).map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 py-2.5 text-[13px]">
                  <div className="min-w-0">
                    <div className="truncate font-medium">{r.display_name}</div>
                    <div className="text-fg-2">{r.date} · {r.ward_code} {!r.live && <Badge className="ml-1" tone="neutral">replay</Badge>}</div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <span className="num font-medium">{rupees(r.amount_paise)}</span>
                    <Link href={`/proof/payout/${r.id}`} className="inline-flex items-center gap-0.5 text-accent">Proof <ArrowUpRight className="size-3.5" /></Link>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </Reveal>
      </div>
    </>
  );
}
