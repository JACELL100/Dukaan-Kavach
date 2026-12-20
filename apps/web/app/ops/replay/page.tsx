"use client";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { AnimatePresence, motion } from "framer-motion";
import { Play, Square, CloudRain, Zap, ReceiptIndianRupee, CheckCircle2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { post, useApi } from "@/lib/api";
import { env } from "@/lib/env";
import { getDevUser } from "@/lib/auth";
import { getSupabase } from "@/lib/supabase/client";
import { rupees, num, pct, istDate, istHour } from "@/lib/format";
import type { KEvent, OpsMap, Payout, Trigger } from "@/lib/types";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { PulseChart } from "@/components/charts";
import { CountUp, spring } from "@/components/motion";
import { Segmented } from "@/components/segmented";
import { cn } from "@/components/cn";

type Hour = { hour: number; ts: string; precip_mm: number; cum_precip_mm: number; temp_c: number; expected_paise: number; actual_paise: number; cum_expected_paise: number; cum_actual_paise: number; alr: number };
type Start = { replay_id: string; date: string; ward_code: string; n_merchants: number; threshold: number; mode: string };
type Done = { trigger_id: string; payouts: number; total_paise: number };
type Log = { id: string; kind: "event" | "trigger" | "payout"; data: KEvent | Trigger | Payout };

const SPEEDS = ["1800", "3600", "7200"] as const;

async function streamAuthQuery(): Promise<string> {
  const dev = getDevUser();
  if (dev) return `dev_user=${dev}`;
  const tok = (await getSupabase()?.auth.getSession())?.data.session?.access_token;
  return tok ? `access_token=${encodeURIComponent(tok)}` : "";
}

export default function ReplayPage() {
  const t = useTranslations("replay");
  const wards = useApi<OpsMap>("/v1/ops/map");
  const [ward, setWard] = useState<string>("");
  const [date, setDate] = useState<string>("");
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>("3600");
  const days = useApi<{ ward_code: string; peril?: "rain" | "heat"; items: { date: string; precip_mm: number; apparent_tmax_c: number; tmax_c?: number }[] }>(ward ? `/v1/ops/replay/days?ward_code=${ward}` : null);

  const [running, setRunning] = useState(false);
  const [start, setStart] = useState<Start | null>(null);
  const [hours, setHours] = useState<Hour[]>([]);
  const [log, setLog] = useState<Log[]>([]);
  const [done, setDone] = useState<Done | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const es = useRef<EventSource | null>(null);

  useEffect(() => { if (!ward && wards.data?.features.length) setWard(wards.data.features[0].properties.code); }, [wards.data, ward]);
  useEffect(() => { setDate(days.data?.items[0]?.date ?? ""); }, [days.data]);
  useEffect(() => () => es.current?.close(), []);

  const stop = () => { es.current?.close(); es.current = null; setRunning(false); };

  const run = async () => {
    stop();
    setStart(null); setHours([]); setLog([]); setDone(null); setErr(null);
    setRunning(true);
    try {
      const r = await post<{ replay_id: string; stream_url: string }>("/v1/ops/replay", { date, ward_code: ward, speed: Number(speed) });
      const auth = await streamAuthQuery();
      const url = `${env.apiUrl}${r.stream_url}${r.stream_url.includes("?") ? "&" : "?"}${auth}`;
      const src = new EventSource(url);
      es.current = src;
      const parse = (e: MessageEvent) => JSON.parse(e.data);
      src.addEventListener("start", (e) => setStart(parse(e as MessageEvent)));
      src.addEventListener("hour", (e) => setHours((h) => [...h, parse(e as MessageEvent)]));
      for (const k of ["event", "trigger", "payout"] as const)
        src.addEventListener(k, (e) => { const d = parse(e as MessageEvent); setLog((l) => [{ id: `${k}-${d.id}-${l.length}`, kind: k, data: d }, ...l]); });
      src.addEventListener("done", (e) => { setDone(parse(e as MessageEvent)); stop(); });
      src.addEventListener("error", (e) => {
        const me = e as MessageEvent;
        if (me.data) { try { setErr(JSON.parse(me.data).message); } catch { setErr(String(me.data)); } }
        else if (src.readyState === EventSource.CLOSED) setErr(t("streamClosed"));
        stop();
      });
    } catch (e) {
      setErr((e as Error).message);
      setRunning(false);
    }
  };

  const last = hours[hours.length - 1];
  const chart = hours.map((h) => ({ label: istHour(h.ts), expected: h.cum_expected_paise, actual: h.cum_actual_paise }));
  const threshold = start?.threshold;
  const heat = days.data?.peril === "heat";
  const peakTemp = hours.reduce((m, h) => Math.max(m, h.temp_c), 0);

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("sub")} />
      <Card className="p-6">
        {wards.error ? <ErrorState error={wards.error} onRetry={wards.reload} /> : (
          <div className="grid gap-5 lg:grid-cols-[auto_1fr_auto] lg:items-end">
            <div>
              <div className="mb-2 text-[13px] font-medium text-fg-2">{t("ward")}</div>
              {wards.loading ? <Skeleton className="h-10 w-72" /> : (
                <Segmented id="ward" value={ward} onChange={setWard} options={(wards.data?.features ?? []).map((f) => ({ value: f.properties.code, label: f.properties.name }))} />
              )}
            </div>
            <div className="min-w-0">
              <div className="mb-2 text-[13px] font-medium text-fg-2">{t("day")}</div>
              {days.loading ? <Skeleton className="h-10" /> : days.error ? <span className="text-[13px] text-danger">{days.error.message}</span> : days.data?.items.length === 0 ? <span className="text-[13px] text-fg-2">{t("noDays")}</span> : (
                <select value={date} onChange={(e) => setDate(e.target.value)} className="num h-10 w-full rounded-xl bg-surface-2 px-3 text-[15px] outline-none focus-visible:ring-2 focus-visible:ring-accent">
                  {days.data?.items.map((d) => <option key={d.date} value={d.date}>{istDate(d.date)} — {days.data?.peril === "heat" ? `${num(d.tmax_c ?? d.apparent_tmax_c, 1)} °C` : `${num(d.precip_mm, 1)} mm`}</option>)}
                </select>
              )}
            </div>
            <div className="flex items-end gap-3">
              <div>
                <div className="mb-2 text-[13px] font-medium text-fg-2">{t("speed")}</div>
                <Segmented id="speed" value={speed} onChange={setSpeed} options={SPEEDS.map((s) => ({ value: s, label: `${Number(s) / 3600}h/s` }))} />
              </div>
              {running ? <Button size="lg" variant="danger" onClick={stop}><Square className="size-4" /> {t("stop")}</Button> : <Button size="lg" onClick={run} disabled={!date || !ward}><Play className="size-4" /> {t("run")}</Button>}
            </div>
          </div>
        )}
      </Card>
      {err && <Card className="mt-4"><ErrorState error={new Error(err)} onRetry={run} className="py-6" /></Card>}

      <div className="mt-6 grid gap-4 md:grid-cols-4">
        <Metric label={t("hour")} value={last ? `${String(last.hour).padStart(2, "0")}:00` : "—"} />
        {heat ? (
          <Metric label="Feels like, peak so far" value={last ? <CountUp value={peakTemp} format={(n) => `${n.toFixed(1)} °C`} /> : "—"} sub={threshold ? `Heat threshold ${num(threshold, 1)} °C (air temp)` : undefined} hot={peakTemp >= 45} />
        ) : (
          <Metric label={t("rain")} value={last ? <CountUp value={last.cum_precip_mm} format={(n) => `${n.toFixed(1)} mm`} /> : "—"} sub={threshold ? `${t("threshold")} ${num(threshold, 1)} mm` : undefined} hot={Boolean(last && threshold && last.cum_precip_mm >= threshold)} />
        )}
        <Metric label="ALR" value={last ? pct(last.alr) : "—"} sub={start ? t("merchants", { n: start.n_merchants }) : undefined} hot={Boolean(last && last.alr >= 0.3)} />
        <Metric label={t("paidOut")} value={done ? rupees(done.total_paise) : rupees(log.filter((l) => l.kind === "payout").reduce((s, l) => s + (l.data as Payout).amount_paise, 0))} sub={done ? t("payouts", { n: done.payouts }) : undefined} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[1.5fr_1fr]">
        <Card className="p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-[17px] font-semibold tracking-tight">{t("areaSales")}</h2>
            {start && <Badge tone="warning">{t("simulatedSales")}</Badge>}
          </div>
          <div className="mt-4 h-[300px]">
            {chart.length ? <PulseChart data={chart} labels={{ expected: t("expected"), actual: t("actual") }} height={300} /> : <EmptyState title={running ? t("starting") : t("idle")} />}
          </div>
        </Card>
        <Card className="flex max-h-[400px] flex-col p-6">
          <h2 className="text-[17px] font-semibold tracking-tight">{t("feed")}</h2>
          <ul className="mt-3 flex-1 space-y-2 overflow-y-auto">
            {log.length === 0 && <li className="py-10 text-center text-[14px] text-fg-2">{t("feedEmpty")}</li>}
            <AnimatePresence initial={false}>
              {log.map((l) => <FeedItem key={l.id} l={l} />)}
            </AnimatePresence>
          </ul>
          {done && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={spring} className="mt-3 flex items-center justify-between rounded-2xl bg-success/12 p-3 text-[14px]">
              <span className="flex items-center gap-2 font-medium text-success"><CheckCircle2 className="size-4" /> {t("done")}</span>
              <Link className="font-medium text-accent" href={`/ops/triggers/${done.trigger_id}`}>{t("openDecision")}</Link>
            </motion.div>
          )}
        </Card>
      </div>
    </>
  );
}

function Metric({ label, value, sub, hot }: { label: string; value: React.ReactNode; sub?: string; hot?: boolean }) {
  return (
    <Card className="p-5">
      <div className="text-[13px] text-fg-2">{label}</div>
      <div className={cn("num mt-1 h-9 text-[28px] font-semibold tracking-tight transition-colors", hot && "text-danger")}>{value}</div>
      <div className="h-4 text-[12px] text-fg-2">{sub}</div>
    </Card>
  );
}

function FeedItem({ l }: { l: Log }) {
  const t = useTranslations("replay");
  const Icon = l.kind === "event" ? CloudRain : l.kind === "trigger" ? Zap : ReceiptIndianRupee;
  let title = "";
  let sub = "";
  if (l.kind === "event") { const e = l.data as KEvent; title = (e.details?.title as string) || `${e.peril} · ${e.ward_code}`; sub = `${e.source} · ${pct(e.confidence)}`; }
  if (l.kind === "trigger") { const x = l.data as Trigger; title = `${x.fired ? t("fired") : t("notFired")} · ${num(x.index_value, 1)} / ${num(x.threshold, 1)}`; sub = `ALR ${pct(x.area_loss_ratio)} · ${x.mode}`; }
  if (l.kind === "payout") { const p = l.data as Payout; title = rupees(p.amount_paise); sub = `EMI ${rupees(p.emi_covered_paise)} · ${p.status}`; }
  return (
    <motion.li layout initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={spring} className="flex items-start gap-3 rounded-xl bg-surface-2/60 p-3">
      <Icon className={cn("mt-0.5 size-4 shrink-0", l.kind === "trigger" ? "text-danger" : "text-accent")} />
      <div className="min-w-0">
        <div className="truncate text-[14px] font-medium">{title}</div>
        <div className="num text-[12px] text-fg-2">{sub}</div>
      </div>
    </motion.li>
  );
}
