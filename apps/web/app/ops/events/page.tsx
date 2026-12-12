"use client";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { AnimatePresence, motion } from "framer-motion";
import { Check, X, ExternalLink, ChevronRight } from "lucide-react";
import { useState } from "react";
import { post, useApi } from "@/lib/api";
import { useTableChanges } from "@/lib/realtime";
import { istDate, num, pct } from "@/lib/format";
import type { KEvent, Trigger } from "@/lib/types";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { Segmented } from "@/components/segmented";
import { perilIcon } from "@/components/peril";
import { spring } from "@/components/motion";

type Filter = "all" | "review" | "confirmed" | "rejected";

export default function EventsPage() {
  const t = useTranslations("events");
  const [filter, setFilter] = useState<Filter>("all");
  const q = filter === "all" ? "" : `status=${filter}&`;
  const ev = useApi<{ items: KEvent[] }>(`/v1/events?${q}limit=50`, { refreshMs: 30000 });
  const tr = useApi<{ items: Trigger[] }>("/v1/triggers?limit=20", { refreshMs: 30000 });
  useTableChanges(["events", "triggers"], () => { ev.reload(); tr.reload(); });

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("sub")} />
      <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
        <section>
          <Segmented id="ev" value={filter} onChange={setFilter} options={(["all", "review", "confirmed", "rejected"] as Filter[]).map((v) => ({ value: v, label: t(`f.${v}`) }))} />
          <div className="mt-5 space-y-3">
            {ev.loading && Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-28 rounded-[24px]" />)}
            {ev.error && <Card><ErrorState error={ev.error} onRetry={ev.reload} /></Card>}
            {ev.data?.items.length === 0 && <Card><EmptyState title={t("empty")} /></Card>}
            <AnimatePresence initial={false}>
              {ev.data?.items.map((e) => <EventCard key={e.id} e={e} onDone={() => { ev.reload(); }} />)}
            </AnimatePresence>
          </div>
        </section>
        <section>
          <h2 className="mb-4 text-[20px] font-semibold tracking-tight">{t("triggers")}</h2>
          <Card className="p-2">
            {tr.loading ? <div className="space-y-2 p-2">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div> : tr.error ? <ErrorState error={tr.error} onRetry={tr.reload} /> : tr.data?.items.length === 0 ? <EmptyState title={t("noTriggers")} /> : (
              <ul>
                {tr.data?.items.map((x) => (
                  <li key={x.id}>
                    <Link href={`/ops/triggers/${x.id}`} className="flex items-center gap-3 rounded-2xl p-3 hover:bg-surface-2">
                      <span className={`size-2 shrink-0 rounded-full ${x.fired ? "bg-danger" : "bg-fg-2/40"}`} />
                      <div className="min-w-0 flex-1">
                        <div className="text-[14px] font-medium">{x.ward_code} · {istDate(x.date)}</div>
                        <div className="num text-[12px] text-fg-2">{x.index_name} {num(x.index_value, 1)} / {num(x.threshold, 1)} · ALR {pct(x.area_loss_ratio)}</div>
                      </div>
                      <Badge tone={x.fired ? "danger" : "neutral"}>{x.fired ? t("fired") : x.shadow ? t("shadow") : t("notFired")}</Badge>
                      <ChevronRight className="size-4 text-fg-2" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </section>
      </div>
    </>
  );
}

function EventCard({ e, onDone }: { e: KEvent; onDone: () => void }) {
  const t = useTranslations("events");
  const locale = useLocale();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const Icon = perilIcon[e.peril] ?? perilIcon.other;
  const review = async (action: "confirm" | "reject") => {
    setBusy(action);
    setErr(null);
    try {
      await post(`/v1/events/${e.id}/review`, { action });
      onDone();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(null);
    }
  };
  const expl = locale === "en" ? e.explanation_en : e.explanation_hi || e.explanation_en;
  return (
    <motion.div layout initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.98 }} transition={spring}>
      <Card className="p-5">
        <div className="flex items-start gap-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-2xl bg-accent-soft text-accent"><Icon className="size-5" /></div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={e.status === "confirmed" ? "success" : e.status === "rejected" ? "neutral" : "warning"}>{t(`s.${e.status}`)}</Badge>
              <Badge>{e.ward_code}</Badge>
              <Badge>{e.source}</Badge>
              <Badge tone="accent">{t("conf")} {pct(e.confidence)}</Badge>
            </div>
            <div className="mt-2 text-[16px] font-medium leading-snug">{(e.details?.title as string) || `${t(`peril.${e.peril}`)} · ${e.ward_code}`}</div>
            {(e.details?.evidence || expl) && <p className="mt-1 text-[14px] text-fg-2">{(e.details?.evidence as string) || expl}</p>}
            <div className="mt-2 flex flex-wrap items-center gap-3 text-[12px] text-fg-2">
              <span>{istDate(e.starts_at, true)}</span>
              {e.details?.url && <a href={e.details.url as string} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent">{t("source")} <ExternalLink className="size-3" /></a>}
            </div>
          </div>
        </div>
        {e.needs_review && e.status === "detected" && (
          <div className="mt-4 flex justify-end gap-2 border-t border-line pt-4">
            {err && <span className="mr-auto self-center text-[12px] text-danger">{err}</span>}
            <Button size="sm" variant="danger" disabled={busy !== null} onClick={() => review("reject")}><X className="size-3.5" /> {t("reject")}</Button>
            <Button size="sm" disabled={busy !== null} onClick={() => review("confirm")}><Check className="size-3.5" /> {t("confirm")}</Button>
          </div>
        )}
      </Card>
    </motion.div>
  );
}
