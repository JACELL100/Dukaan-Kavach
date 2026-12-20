"use client";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { post, useApi } from "@/lib/api";
import { rupees, num } from "@/lib/format";
import type { Settings } from "@/lib/types";
import { Badge, Button, Card, ErrorState, KV, PageHeader, Skeleton } from "@/components/ui";
import { Segmented } from "@/components/segmented";

type TelegramStatus = {
  enabled: boolean;
  ops_chat_configured: boolean;
  merchant_chat_configured: boolean;
};

export default function SettingsPage() {
  const t = useTranslations("settings");
  const { data, error, loading, reload } = useApi<Settings>("/v1/ops/settings");
  const tg = useApi<TelegramStatus>("/v1/ops/telegram/status");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [tgSending, setTgSending] = useState(false);
  const [tgMsg, setTgMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const sendTelegramTest = async () => {
    setTgSending(true);
    setTgMsg(null);
    try {
      await post("/v1/ops/telegram/test", {});
      setTgMsg({ ok: true, text: "Test alert sent to Telegram." });
    } catch (e) {
      setTgMsg({ ok: false, text: (e as Error).message });
    } finally {
      setTgSending(false);
    }
  };

  const setMode = async (mode: Settings["trigger_mode"]) => {
    setSaving(true);
    setErr(null);
    try {
      await post("/v1/ops/settings", { trigger_mode: mode });
      reload();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("sub")} right={data?.read_only && <Badge tone="warning">{t("readOnly")}</Badge>} />
      {error ? <Card><ErrorState error={error} onRetry={reload} /></Card> : loading || !data ? <Skeleton className="h-96 rounded-[24px]" /> : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-6">
            <h2 className="text-[17px] font-semibold tracking-tight">{t("mode")}</h2>
            <p className="mt-1 text-[14px] text-fg-2">{t(data.trigger_mode === "dual" ? "dualBody" : "weatherBody")}</p>
            <div className={saving || data.read_only ? "pointer-events-none mt-5 opacity-60" : "mt-5"} aria-disabled={saving || data.read_only}>
              <Segmented id="mode" value={data.trigger_mode} onChange={setMode} options={[{ value: "weather_only", label: t("weather_only") }, { value: "dual", label: t("dual") }]} />
            </div>
            {err && <p className="mt-3 text-[13px] text-danger">{err}</p>}
            <div className="mt-6">
              <KV k={t("model")} v={data.model_version} mono />
              <KV k={t("waiting")} v={t("days", { n: data.waiting_days })} />
              <KV k={t("cap")} v={rupees(data.per_event_ward_cap_paise)} />
            </div>
          </Card>
          <Card className="p-6">
            <h2 className="text-[17px] font-semibold tracking-tight">{t("thresholds")}</h2>
            <div className="mt-3">
              {Object.entries(data.thresholds).map(([k, v]) => <KV key={k} k={k} v={num(v, 2)} mono />)}
            </div>
          </Card>
          <Card className="p-6 lg:col-span-2">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-[17px] font-semibold tracking-tight">Telegram Notifications</h2>
                <p className="mt-1 text-[14px] text-fg-2">
                  Sends real-time alerts for new policies, fired triggers, payouts, and disruption events needing review.
                </p>
              </div>
              <Badge tone={tg.data?.enabled && (tg.data?.ops_chat_configured || tg.data?.merchant_chat_configured) ? "success" : "warning"}>
                {tg.data?.enabled ? "Configured" : "Not configured"}
              </Badge>
            </div>
            <div className="mt-4">
              <KV k="Bot token" v={tg.data?.enabled ? "Set" : "Missing (TELEGRAM_BOT_TOKEN)"} mono />
              <KV k="Ops chat ID" v={tg.data?.ops_chat_configured ? "Set" : "Missing (TELEGRAM_OPS_CHAT_ID)"} mono />
              <KV k="Merchant chat ID" v={tg.data?.merchant_chat_configured ? "Set" : "Fallback to ops chat"} mono />
            </div>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <Button onClick={sendTelegramTest} disabled={tgSending || !tg.data?.enabled}>
                {tgSending ? "Sending…" : "Send test alert"}
              </Button>
              {tgMsg && (
                <p className={`text-[13px] ${tgMsg.ok ? "text-success" : "text-danger"}`}>{tgMsg.text}</p>
              )}
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
