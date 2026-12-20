"use client";
import { useTranslations } from "next-intl";
import { Volume2, VolumeX, RotateCcw, Radio } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useApi } from "@/lib/api";
import { env } from "@/lib/env";
import { getDevUser } from "@/lib/auth";
import { rupees, istDate } from "@/lib/format";
import { useTableChanges } from "@/lib/realtime";
import { speak, unlockSpeech } from "@/lib/speech";
import type { Warning } from "@/components/early-warning";
import type { Payout, Payouts } from "@/lib/types";
import { RoleGate } from "@/components/gate";
import dynamic from "next/dynamic";
import type { Merchant } from "@/lib/types";
import { Move3d } from "lucide-react";

const Soundbox3D = dynamic(() => import("@/components/soundbox3d"), { ssr: false, loading: () => <Skeleton className="size-full rounded-[32px]" /> });
import { Badge, Button, Card, EmptyState, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";

export default function SoundboxClient() {
  return (
    <div className="mx-auto max-w-7xl px-5 py-12 sm:py-16">
      <RoleGate role="merchant" allowOps>{(me) => me.merchant ? <SoundboxInner merchantId={me.merchant.id} name={me.merchant.display_name} ward={me.merchant.ward_code} /> : <PickShop fallbackId={env.demoMerchantId} />}</RoleGate>
    </div>
  );
}

/** Ops / users without a shop: listen to any demo shop (defaults to the main demo merchant's shop). */
function PickShop({ fallbackId }: { fallbackId: string }) {
  const { data } = useApi<{ items: Merchant[] }>("/v1/public/demo-merchants");
  const items = data?.items ?? [];
  const [id, setId] = useState<string | null>(null);
  const def = items.find((m) => m.display_name.includes("M-1253")) ?? items[0];
  const sel = id ?? def?.id ?? fallbackId;
  const m = items.find((x) => x.id === sel);
  return (
    <div>
      <div className="mb-8 flex flex-wrap items-center gap-3 text-[13px] text-fg-2">
        Listening to shop
        <select value={sel || ""} onChange={(e) => setId(e.target.value)} className="h-9 rounded-full bg-surface-2 px-3 text-[13px] text-fg ring-1 ring-inset ring-line outline-none">
          {items.map((x) => <option key={x.id} value={x.id}>{x.display_name}</option>)}
        </select>
      </div>
      {sel ? <SoundboxInner key={sel} merchantId={sel} name={m?.display_name} ward={m?.ward_code} /> : <Skeleton className="h-[520px] rounded-[32px]" />}
    </div>
  );
}

function SoundboxInner({ merchantId, name, ward }: { merchantId: string; name?: string; ward?: string }) {
  const warn = useApi<{ items: Warning[] }>(ward ? `/v1/early-warnings?ward_code=${ward}` : null, { refreshMs: 10000 });
  const seenW = useRef<Set<string> | null>(null);
  const [alert, setAlert] = useState<Warning | null>(null);
  const t = useTranslations("soundbox");
  const [enabled, setEnabled] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [current, setCurrent] = useState<Payout | null>(null);
  const seen = useRef<Set<string> | null>(null);
  const queue = useRef<Payout[]>([]);
  const path = merchantId ? `/v1/payouts?merchant_id=${merchantId}` : null;
  const { data, error, loading, reload } = useApi<Payouts>(path);
  const mode = useTableChanges(["payouts"], reload, Boolean(merchantId));

  useEffect(() => {
    if (!path) return;
    // Realtime needs a Supabase JWT (RLS); dev-auth users and non-Realtime setups poll quickly.
    const id = setInterval(reload, mode === "realtime" && !getDevUser() ? 15000 : 5000);
    return () => clearInterval(id);
  }, [mode, path, reload]);

  const announce = useCallback(
    (p: Payout) => {
      setCurrent(p);
      if (!enabled) return;
      // Animate the speaker even when the browser has no Hindi voice (or can't speak at all).
      setSpeaking(true);
      const t0 = Date.now();
      const stop = setTimeout(() => setSpeaking(false), 7000);
      speak(p.soundbox_text_hi || p.explanation_hi, "hi-IN", {
        onEnd: () => { if (Date.now() - t0 > 2500) { clearTimeout(stop); setSpeaking(false); } }, // ignore instant failures
      });
    },
    [enabled],
  );

  useEffect(() => {
    if (!data) return;
    const items = [...data.items].sort((a, b) => (a.announced_at || a.date).localeCompare(b.announced_at || b.date));
    if (!seen.current) {
      seen.current = new Set(items.map((p) => p.id));
      if (items.length) setCurrent(items[items.length - 1]);
      return;
    }
    const fresh = items.filter((p) => !seen.current!.has(p.id));
    fresh.forEach((p) => seen.current!.add(p.id));
    if (fresh.length) {
      queue.current.push(...fresh);
      announce(queue.current.shift()!);
    }
  }, [data, announce]);

  useEffect(() => {
    if (!speaking && queue.current.length) announce(queue.current.shift()!);
  }, [speaking, announce]);

  useEffect(() => {
    const items = warn.data?.items ?? [];
    if (!seenW.current) { seenW.current = new Set(items.map((w) => w.id)); return; }
    const fresh = items.find((w) => !seenW.current!.has(w.id));
    if (!fresh) return;
    items.forEach((w) => seenW.current!.add(w.id));
    setAlert(fresh);
    if (!enabled) return;
    setSpeaking(true);
    const stop = setTimeout(() => setSpeaking(false), 9000);
    speak(fresh.message_hi, "hi-IN", { onEnd: () => { clearTimeout(stop); setSpeaking(false); } });
  }, [warn.data, enabled]);

  const enable = () => {
    unlockSpeech();
    setEnabled(true);
  };

  if (!merchantId) return <EmptyState title={t("noMerchant")} body={t("noMerchantBody")} />;

  return (
    <div className="grid items-center gap-12 md:grid-cols-[1fr_1.15fr]">
      <div className="order-2 md:order-1">
        <Badge tone="accent">
          <Radio className="size-3" /> {mode === "realtime" ? t("realtime") : t("polling")}
        </Badge>
        <h1 className="mt-4 text-[40px] font-semibold leading-[1.05] tracking-tight sm:text-[48px]">{t("title")}</h1>
        <p className="mt-3 text-[17px] text-fg-2">{name ? t("listening", { name }) : t("sub")}</p>

        <div className="mt-8 flex flex-wrap gap-3">
          {!enabled ? (
            <Button size="lg" onClick={enable}>
              <Volume2 className="size-5" /> {t("enable")}
            </Button>
          ) : (
            <Button size="lg" variant="secondary" onClick={() => { window.speechSynthesis.cancel(); setEnabled(false); }}>
              <VolumeX className="size-5" /> {t("mute")}
            </Button>
          )}
          {current && enabled && (
            <Button size="lg" variant="ghost" onClick={() => announce(current)}>
              <RotateCcw className="size-4" /> {t("replay")}
            </Button>
          )}
        </div>

        {alert && (
          <Card className="mt-8 p-5 ring-1 ring-inset ring-warning/50">
            <div className="relative z-[2] text-[13px] font-medium text-warning">AI early warning · {alert.for_date} · {(alert.prob * 100).toFixed(1)}%</div>
            <p lang="hi" className="relative z-[2] mt-1.5 text-[17px] leading-snug">{alert.message_hi}</p>
          </Card>
        )}
        <Card className="mt-8 min-h-[148px] p-6">
          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-6 w-3/4" />
              <Skeleton className="h-4 w-1/2" />
            </div>
          ) : error ? (
            <ErrorState error={error} onRetry={reload} className="py-4" />
          ) : current ? (
            <div>
              <div className="flex items-center gap-2 text-[13px] text-fg-2">
                {t("last")} · {istDate(current.announced_at || current.date, Boolean(current.announced_at))} <SimulatedBadge show={data?.simulated} />
              </div>
              <p lang="hi" className="mt-2 text-[19px] leading-snug">{current.soundbox_text_hi || current.explanation_hi}</p>
            </div>
          ) : (
            <EmptyState title={t("waiting")} body={t("waitingBody")} className="py-4" />
          )}
        </Card>
      </div>
      <div className="order-1 md:order-2">
        <div className="spot relative h-[460px] overflow-hidden rounded-[32px] bg-surface shadow-card sm:h-[560px]">
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_45%,rgb(138_180_255/0.16),transparent_70%)]" />
          <Soundbox3D display={alert && (!current || alert.created_at > (current.announced_at || "")) ? "ALERT" : current ? rupees(current.amount_paise).replace("₹", "₹ ") : "₹ 0"} speaking={speaking} online={!error} />
          <div className="pointer-events-none absolute bottom-4 left-1/2 flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-glass px-3 py-1 text-[11px] text-fg-2 ring-1 ring-inset ring-line backdrop-blur-xl">
            <Move3d className="size-3.5" /> Drag to rotate · right-drag to move · scroll to zoom
          </div>
        </div>
      </div>
    </div>
  );
}
