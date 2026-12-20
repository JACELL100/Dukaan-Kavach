"use client";
import { AnimatePresence, motion } from "framer-motion";
import { BellRing, CloudRain, Loader2, Play, Sun, Volume2 } from "lucide-react";
import { useState } from "react";
import { post, useApi } from "@/lib/api";
import { speak } from "@/lib/speech";
import { Badge, Button, Card } from "./ui";
import { cn } from "./cn";

export type Warning = { id: string; ward_code: string; as_of: string; for_date: string; peril: "rain" | "heat"; prob: number; lift: number;
  level: "high" | "watch"; message_en: string; message_hi: string; demo: boolean; telegram_sent: boolean; created_at: string };

/** Merchant home: the latest AI early warning for the shop's ward (if any in the last 3 days). */
export function EarlyWarningCard({ ward }: { ward: string }) {
  const { data } = useApi<{ items: Warning[] }>(`/v1/early-warnings?ward_code=${ward}`, { refreshMs: 60000 });
  const w = data?.items[0];
  if (!w) return null;
  const Icon = w.peril === "rain" ? CloudRain : Sun;
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
      <Card className={cn("p-5 ring-1 ring-inset", w.level === "high" ? "ring-warning/50" : "ring-accent/40")}>
        <div className="relative z-[2] flex items-start gap-4">
          <div className={cn("grid size-11 shrink-0 place-items-center rounded-2xl", w.level === "high" ? "bg-warning/15 text-warning" : "bg-accent-soft text-accent")}>
            <Icon className="size-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[15px] font-semibold">AI early warning · {w.for_date}</span>
              <Badge tone={w.level === "high" ? "warning" : "accent"}>{w.level === "high" ? "High" : "Watch"} · {(w.prob * 100).toFixed(1)}%</Badge>
              {w.demo && <Badge tone="neutral">backtest</Badge>}
            </div>
            <p className="mt-1.5 text-[14px] leading-relaxed text-fg-2">{w.message_en}</p>
            <p lang="hi" className="mt-1.5 text-[14px] leading-relaxed">{w.message_hi}</p>
          </div>
          <Button size="sm" variant="secondary" onClick={() => speak(w.message_hi, "hi-IN")} aria-label="Listen"><Volume2 className="size-4" /></Button>
        </div>
      </Card>
    </motion.div>
  );
}

type Run = { as_of: string; for_date: string; demo: boolean; warnings: Warning[]; scored: { ward_code: string; ward_name: string; peril: string; prob: number; lift: number; level: string | null }[] };

/** Ops: run the Hugging Face nowcasters across wards, now or "as of" a past evening (backtest). */
export function EarlyWarningPanel() {
  const [asOf, setAsOf] = useState("2026-07-04");
  const [busy, setBusy] = useState<string | null>(null);
  const [res, setRes] = useState<Run | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = async (date?: string) => {
    setBusy(date ? "past" : "now"); setErr(null);
    try { setRes(await post<Run>("/v1/ops/early-warning/run", date ? { as_of: date } : {})); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(null); }
  };
  return (
    <Card className="mt-6 p-6">
      <div className="relative z-[2] flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2"><BellRing className="size-4 text-warning" /><h2 className="text-[19px] font-semibold tracking-tight">AI early warning</h2></div>
          <p className="mt-1 max-w-2xl text-[13px] text-fg-2">Rain and heat nowcasters (Hugging Face) score every ward for tomorrow. Alerts go to Telegram, the merchant app and the Soundbox. A heads-up only: payouts still need the official threshold.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="secondary" disabled={busy !== null} onClick={() => run()}>{busy === "now" ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />} Run for tomorrow</Button>
          <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="num h-8 rounded-full bg-surface-2 px-3 text-[13px] ring-1 ring-inset ring-line outline-none" />
          <Button size="sm" disabled={busy !== null || !asOf} onClick={() => run(asOf)}>{busy === "past" ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />} Backtest that evening</Button>
        </div>
      </div>
      {err && <p className="relative z-[2] mt-3 text-[13px] text-danger">{err}</p>}
      <AnimatePresence>
        {res && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} className="relative z-[2] mt-5 overflow-hidden">
            <div className="text-[13px] text-fg-2">As of <span className="num text-fg">{res.as_of}</span> for <span className="num text-fg">{res.for_date}</span> · {res.warnings.length} warning{res.warnings.length === 1 ? "" : "s"} issued{res.demo ? " (backtest)" : ""}</div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {res.scored.slice(0, 9).map((s, i) => (
                <motion.div key={s.ward_code + s.peril} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}
                  className={cn("flex items-center justify-between rounded-2xl px-4 py-3 ring-1 ring-inset", s.level === "high" ? "bg-warning/10 ring-warning/40" : s.level ? "bg-accent-soft ring-accent/30" : "bg-surface-2 ring-line")}>
                  <div><div className="text-[14px] font-medium">{s.ward_name}</div><div className="text-[12px] capitalize text-fg-2">{s.peril}{s.level ? ` · ${s.level}` : ""}</div></div>
                  <div className="text-right"><div className="num text-[15px] font-semibold">{(s.prob * 100).toFixed(s.prob < 0.01 ? 2 : 1)}%</div><div className="num text-[11px] text-fg-2">{s.lift.toFixed(1)}x normal</div></div>
                </motion.div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  );
}
