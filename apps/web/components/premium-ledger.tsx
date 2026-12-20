"use client";
import { motion } from "framer-motion";
import { Loader2, Pause, Play } from "lucide-react";
import { useState } from "react";
import { post, useApi } from "@/lib/api";
import { rupees, istDate } from "@/lib/format";
import { useSession } from "./session";
import { Badge, Button, Card, SimulatedBadge, Skeleton } from "./ui";

type Ledger = { policy_id: string; status: string; premium_daily_paise: number; total_paise: number; days_paid: number; this_month_paise: number;
  payouts_received_paise: number; items: { date: string; amount_paise: number; status: string }[]; simulated: boolean };

/** Daily premiums deducted from settlement, with pause / resume. */
export function PremiumLedger({ policyId, onChange }: { policyId: string; onChange?: () => void }) {
  const { data, loading, reload } = useApi<Ledger>(`/v1/policies/${policyId}/ledger`);
  const { reload: reloadSession } = useSession();
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (loading || !data) return <Skeleton className="h-64 rounded-[24px]" />;
  const paused = data.status === "paused";
  const act = async () => {
    setBusy(true); setErr(null);
    try { await post(`/v1/policies/${policyId}/${paused ? "resume" : "pause"}`, {}); reload(); reloadSession(); onChange?.(); setConfirm(false); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  const last30 = [...data.items].slice(0, 30).reverse();
  const max = Math.max(1, ...last30.map((x) => x.amount_paise));
  return (
    <Card className="p-5">
      <div className="relative z-[2] flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[19px] font-semibold tracking-tight">Premium ledger</h2>
        <div className="flex items-center gap-2"><Badge tone={paused ? "warning" : "success"}>{paused ? "Paused" : "Active"}</Badge><SimulatedBadge show={data.simulated} /></div>
      </div>
      <p className="relative z-[2] mt-1 text-[13px] text-fg-2">{rupees(data.premium_daily_paise)} a day, deducted automatically from your Paytm settlement.</p>
      <div className="relative z-[2] mt-4 grid grid-cols-3 gap-3">
        {[["This month", data.this_month_paise], ["Paid so far", data.total_paise], ["Payouts received", data.payouts_received_paise]].map(([k, v]) => (
          <div key={k as string} className="rounded-2xl bg-surface-2 p-3 ring-1 ring-inset ring-line">
            <div className="text-[12px] text-fg-2">{k}</div><div className="num mt-0.5 text-[17px] font-semibold">{rupees(v as number)}</div>
          </div>
        ))}
      </div>
      <div className="relative z-[2] mt-4 flex h-16 items-end gap-[3px]" aria-label="Last 30 deductions">
        {last30.map((x, i) => (
          <motion.div key={x.date} title={`${istDate(x.date)} · ${rupees(x.amount_paise)}`} className="flex-1 rounded-t-[3px] bg-gradient-to-t from-accent/30 to-accent"
            initial={{ height: 0 }} animate={{ height: `${(x.amount_paise / max) * 100}%` }} transition={{ delay: i * 0.015, duration: 0.5 }} />
        ))}
      </div>
      <ul className="relative z-[2] mt-4 max-h-56 divide-y divide-line overflow-y-auto text-[14px]">
        {data.items.slice(0, 20).map((x) => (
          <li key={x.date} className="flex items-center justify-between py-2">
            <span>{istDate(x.date)}</span><span className="text-[12px] text-fg-2">Settlement deduction</span><span className="num font-medium">−{rupees(x.amount_paise)}</span>
          </li>
        ))}
      </ul>
      <div className="relative z-[2] mt-4 rounded-2xl bg-surface-2 p-4 ring-1 ring-inset ring-line">
        {!confirm ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-[13px] text-fg-2">{paused ? "Cover is paused: no deductions and no payouts." : "Short on cash? Pause the daily price any time."}</p>
            <Button size="sm" variant={paused ? "primary" : "secondary"} onClick={() => (paused ? act() : setConfirm(true))} disabled={busy}>
              {busy ? <Loader2 className="size-4 animate-spin" /> : paused ? <Play className="size-4" /> : <Pause className="size-4" />} {paused ? "Resume cover" : "Pause cover"}
            </Button>
          </div>
        ) : (
          <div>
            <p className="text-[13px]">While paused, nothing is deducted <b>and nothing is paid</b> if a storm hits. Resuming restarts the 7-day waiting period.</p>
            <div className="mt-3 flex gap-2">
              <Button size="sm" variant="danger" onClick={act} disabled={busy}>{busy ? <Loader2 className="size-4 animate-spin" /> : <Pause className="size-4" />} Pause anyway</Button>
              <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>Keep my cover</Button>
            </div>
          </div>
        )}
        {err && <p className="mt-2 text-[13px] text-danger">{err}</p>}
      </div>
    </Card>
  );
}
