"use client";
import { useTranslations } from "next-intl";
import { Volume2, VolumeX, RotateCcw, Radio } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useApi } from "@/lib/api";
import { env } from "@/lib/env";
import { getDevUser } from "@/lib/auth";
import { rupees, istDate } from "@/lib/format";
import { useTableChanges } from "@/lib/realtime";
import { speak, speechSupported, unlockSpeech } from "@/lib/speech";
import type { Payout, Payouts } from "@/lib/types";
import { RoleGate } from "@/components/gate";
import { SoundboxDevice } from "@/components/soundbox";
import { Badge, Button, Card, EmptyState, ErrorState, SimulatedBadge, Skeleton } from "@/components/ui";

export default function SoundboxClient() {
  return (
    <div className="mx-auto max-w-5xl px-5 py-12 sm:py-16">
      <RoleGate role="merchant" allowOps>{(me) => <SoundboxInner merchantId={me.merchant?.id || env.demoMerchantId} name={me.merchant?.display_name} />}</RoleGate>
    </div>
  );
}

function SoundboxInner({ merchantId, name }: { merchantId: string; name?: string }) {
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
      speak(p.soundbox_text_hi || p.explanation_hi, "hi-IN", { onStart: () => setSpeaking(true), onEnd: () => setSpeaking(false) });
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

  const enable = () => {
    unlockSpeech();
    setEnabled(true);
  };

  if (!merchantId) return <EmptyState title={t("noMerchant")} body={t("noMerchantBody")} />;

  return (
    <div className="grid items-center gap-12 md:grid-cols-2">
      <div className="order-2 md:order-1">
        <Badge tone="accent">
          <Radio className="size-3" /> {mode === "realtime" ? t("realtime") : t("polling")}
        </Badge>
        <h1 className="mt-4 text-[40px] font-semibold leading-[1.05] tracking-tight sm:text-[48px]">{t("title")}</h1>
        <p className="mt-3 text-[17px] text-fg-2">{name ? t("listening", { name }) : t("sub")}</p>

        <div className="mt-8 flex flex-wrap gap-3">
          {!enabled ? (
            <Button size="lg" onClick={enable} disabled={!speechSupported()}>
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
        {!speechSupported() && <p className="mt-3 text-[13px] text-warning">{t("noSpeech")}</p>}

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
        <SoundboxDevice display={current ? rupees(current.amount_paise).replace("₹", "₹ ") : "₹ 0"} speaking={speaking} online={!error} />
      </div>
    </div>
  );
}
