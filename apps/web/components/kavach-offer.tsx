"use client";
import { motion } from "framer-motion";
import { BadgePercent, CheckCircle2, TrendingDown } from "lucide-react";
import { useState } from "react";
import { useApi } from "@/lib/api";
import { rupees } from "@/lib/format";
import { Badge, Button, ButtonLink, Card, SimulatedBadge } from "./ui";

type Offer = { eligible: boolean; has_policy: boolean; emi_first: boolean; base_apr: number; kavach_apr: number; rate_cut_bps: number;
  outstanding_paise: number; yearly_saving_paise: number; emis_total: number; emis_covered_by_kavach: number; emis_missed: number;
  lender_case: { default_prob_without: number; default_prob_with: number; lgd: number; expected_loss_cut_bps: number }; why: string; simulated: boolean };

/** Lender loop: Kavach (EMI-first) lowers the lender's expected loss, so the merchant gets a lower rate. */
export function KavachOffer({ loanId }: { loanId: string }) {
  const { data } = useApi<Offer>(`/v1/loans/${loanId}/kavach-offer`);
  const [applied, setApplied] = useState(false);
  if (!data) return null;
  const pct = (x: number) => `${(x * 100).toFixed(1)}%`;
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
      <Card className="p-5 ring-1 ring-inset ring-success/30">
        <div className="relative z-[2] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2"><BadgePercent className="size-5 text-success" /><h2 className="text-[19px] font-semibold tracking-tight">Lower interest with Kavach</h2></div>
          <SimulatedBadge show={data.simulated} />
        </div>
        {data.eligible ? (
          <>
            <div className="relative z-[2] mt-4 flex items-end gap-4">
              <div><div className="text-[12px] text-fg-2">Your rate today</div><div className="num text-[22px] font-semibold text-fg-2 line-through">{pct(data.base_apr)}</div></div>
              <TrendingDown className="mb-2 size-5 text-success" />
              <div><div className="text-[12px] text-fg-2">With Kavach</div><div className="text-metal num text-[34px] font-semibold leading-none">{pct(data.kavach_apr)}</div></div>
              <Badge tone="success" className="mb-1">−{(data.rate_cut_bps / 100).toFixed(1)} pts</Badge>
            </div>
            <p className="relative z-[2] mt-3 text-[14px]">You save about <b>{rupees(data.yearly_saving_paise)}</b> a year on {rupees(data.outstanding_paise)} outstanding.</p>
            <div className="relative z-[2] mt-4 grid grid-cols-3 gap-2 text-center text-[12px]">
              <div className="rounded-2xl bg-surface-2 p-3 ring-1 ring-inset ring-line"><div className="num text-[17px] font-semibold">{data.emis_covered_by_kavach}</div>EMIs paid by Kavach</div>
              <div className="rounded-2xl bg-surface-2 p-3 ring-1 ring-inset ring-line"><div className="num text-[17px] font-semibold">{pct(data.lender_case.default_prob_without)} → {pct(data.lender_case.default_prob_with)}</div>lender default risk</div>
              <div className="rounded-2xl bg-surface-2 p-3 ring-1 ring-inset ring-line"><div className="num text-[17px] font-semibold">−{(data.lender_case.expected_loss_cut_bps / 100).toFixed(1)}%</div>lender expected loss</div>
            </div>
            <p className="relative z-[2] mt-3 text-[12px] leading-relaxed text-fg-2">{data.why}</p>
            <div className="relative z-[2] mt-4">
              {applied ? <div className="flex items-center gap-2 text-[14px] text-success"><CheckCircle2 className="size-4" /> Request sent to your lender (simulated).</div>
                : <Button size="sm" onClick={() => setApplied(true)}>Request the lower rate</Button>}
            </div>
          </>
        ) : (
          <div className="relative z-[2] mt-3">
            <p className="text-[14px] text-fg-2">Turn on Kavach with "EMI first" and your lender can cut your rate by about 2.5 points, because bad-weather days stop bouncing your EMI.</p>
            <ButtonLink href="/m/onboard" size="sm" className="mt-3">Get covered</ButtonLink>
          </div>
        )}
      </Card>
    </motion.div>
  );
}
