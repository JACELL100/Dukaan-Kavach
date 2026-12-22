"use client";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, CheckCircle2, CircleSlash, Loader2, Phone, PhoneCall, PhoneOff, Radio, ShieldCheck, Smartphone, Wifi } from "lucide-react";
import { useEffect, useState } from "react";
import { post, useApi } from "@/lib/api";
import { authHeaders } from "@/lib/auth";
import { env } from "@/lib/env";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { Segmented } from "@/components/segmented";
import { cn } from "@/components/cn";

type Call = { id: string; merchant_id: string; display_name: string; ward_code: string; purpose: string; status: string; lang: string; to_number: string | null;
  attempts: number; error: string | null; outcome: { summary?: string; choice?: string; note?: string; actions?: string[] }; created_at: string; answered_at: string | null; ended_at: string | null; created_by: string | null;
  turns?: { role: string; text: string; at: string }[] };
type Status = { online: boolean; last_seen_s?: number; reason?: string | null; gateway_online?: boolean; phone_connected?: boolean; audio_ready?: boolean;
  device?: { name?: string } | null; health?: { battery?: number; signal?: number; carrier?: string } | null; active_call_id?: string | null };
type Shop = { id: string; display_name: string; ward_code: string; phone: string | null; call_consent_at: string | null; policies: number };

const PURPOSE: Record<string, string> = { warning: "Storm warning", payout: "Payout follow-up", premium: "Failed premium", renewal: "Renewal", assist: "General help", test: "Test call" };
const LIVE = ["queued", "dialing", "ringing", "in_call"];
const tone = (s: string) => (s === "completed" ? "success" : s === "in_call" ? "accent" : ["failed", "no_answer"].includes(s) ? "danger" : s === "cancelled" ? "neutral" : "warning") as "success" | "accent" | "danger" | "neutral" | "warning";
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export default function CallsPage() {
  const list = useApi<{ items: Call[]; can_place: boolean }>("/v1/calls", { refreshMs: 3000 });
  const status = useApi<Status>("/v1/calls/status", { refreshMs: 5000 });
  const [sel, setSel] = useState<string | null>(null);
  const canPlace = list.data?.can_place ?? false;
  const selected = sel ?? list.data?.items[0]?.id ?? null;
  return (
    <>
      <PageHeader eyebrow="Helper around the product" title="AI calling agent"
        subtitle="Calls shopkeepers in Hindi over a real SIM to warn, explain and remind. Never part of getting paid: payouts stay automatic, with no claim."
        right={<LineStatus s={status.data} />} />
      <Rules />
      <div className="mt-6 grid gap-6 lg:grid-cols-[380px_1fr]">
        <div className="space-y-6">
          {canPlace && <PairPhone connected={!!status.data?.phone_connected} />}
          {canPlace ? <PlaceCall onPlaced={(id) => { setSel(id); list.reload(); }} /> : (
            <Card className="p-5"><p className="relative z-[2] text-[14px] text-fg-2">Insurer view: read-only. Calls are placed by the ops team or triggered automatically.</p></Card>
          )}
          <Card className="p-2">
            <div className="relative z-[2] px-3 pt-3 pb-2 text-[13px] font-medium text-fg-2">Recent calls</div>
            {list.error ? <ErrorState error={list.error} onRetry={list.reload} /> : !list.data ? <Skeleton className="m-3 h-40" /> : list.data.items.length === 0 ? (
              <EmptyState title="No calls yet" body="Place one, or let the agent call after a storm warning or payout." />
            ) : (
              <ul className="relative z-[2] max-h-[560px] overflow-y-auto">
                {list.data.items.map((c) => (
                  <li key={c.id}>
                    <button onClick={() => setSel(c.id)} className={cn("flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left transition-colors", selected === c.id ? "bg-surface-2 ring-1 ring-inset ring-line" : "hover:bg-surface-2/60")}>
                      <div className={cn("grid size-9 shrink-0 place-items-center rounded-full", LIVE.includes(c.status) ? "bg-accent-soft text-accent" : "bg-surface-2 text-fg-2")}>
                        {c.status === "in_call" ? <PhoneCall className="size-4" /> : LIVE.includes(c.status) ? <Phone className="size-4" /> : c.status === "completed" ? <CheckCircle2 className="size-4" /> : <CircleSlash className="size-4" />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[14px] font-medium">{c.display_name}</div>
                        <div className="text-[12px] text-fg-2">{PURPOSE[c.purpose] ?? c.purpose} · {when(c.created_at)}</div>
                      </div>
                      <Badge tone={tone(c.status)}>{c.status.replace("_", " ")}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        {selected ? <CallDetail id={selected} canAct={canPlace} /> : <Card className="grid min-h-[300px] place-items-center p-8 text-fg-2">Select a call</Card>}
      </div>
    </>
  );
}

function LineStatus({ s }: { s?: Status }) {
  if (!s) return <Badge tone="neutral">Checking phone line…</Badge>;
  const items = [
    { ok: s.online, label: s.online ? "Worker online" : "Worker offline", icon: Radio },
    { ok: !!s.phone_connected, label: s.phone_connected ? (s.device?.name || "Phone connected") : "Phone not connected", icon: Smartphone },
    { ok: !!s.audio_ready, label: s.audio_ready ? "Call audio ready" : "Call audio not ready", icon: Wifi },
  ];
  return (
    <div className="flex flex-wrap gap-2">
      {items.map(({ ok, label, icon: Icon }) => (
        <span key={label} className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium ring-1 ring-inset", ok ? "bg-success/10 text-success ring-success/30" : "bg-surface-2 text-fg-2 ring-line")}>
          <Icon className="size-3.5" /> {label}
        </span>
      ))}
    </div>
  );
}

function PairPhone({ connected }: { connected: boolean }) {
  const [qr, setQr] = useState<{ qr_svg: string; expires_at: string; public_url: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (connected) setQr(null); }, [connected]);
  const open = async () => {
    setBusy(true); setErr(null);
    try { setQr(await post("/v1/calls/pairing", {})); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const until = qr ? new Date(qr.expires_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "";
  return (
    <Card className="p-5">
      <div className="relative z-[2]">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-[15px] font-semibold">Calling phone</div>
            <p className="mt-0.5 text-[13px] text-fg-2">{connected ? "Paired and online. Pairing survives restarts." : "Pair once with the OpenLine app on the SIM phone."}</p>
          </div>
          <Button variant="secondary" onClick={open} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" /> : <Smartphone className="size-4" />} {connected ? "Re-pair" : "Pair phone"}
          </Button>
        </div>
        {err && <p className="mt-3 text-[13px] text-danger">{err}</p>}
        {qr && (
          <div className="mt-4 text-center">
            {/* SVG generated by our own gateway */}
            <div className="mx-auto w-[240px] rounded-2xl bg-white p-3 [&_svg]:h-auto [&_svg]:w-full" dangerouslySetInnerHTML={{ __html: qr.qr_svg }} />
            <p className="mt-2 text-[12px] text-fg-2">Scan in the OpenLine app · one-time code · expires {until}</p>
          </div>
        )}
      </div>
    </Card>
  );
}

function Rules() {
  const r = ["Says it's an AI in the first sentence", "Never asks for OTP, PIN, card or bank details", "Can't change or start a payout",
    "Only shops that opted in, 09:00–20:00, max 2 attempts", "Every call logged with transcript and outcome"];
  return (
    <div className="flex flex-wrap gap-2">
      {r.map((x) => <span key={x} className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1 text-[12px] text-fg-2 ring-1 ring-inset ring-line"><ShieldCheck className="size-3.5 text-success" />{x}</span>)}
    </div>
  );
}

function PlaceCall({ onPlaced }: { onPlaced: (id: string) => void }) {
  const shops = useApi<{ items: Shop[] }>("/v1/calls/shops");
  const [shopId, setShopId] = useState("");
  const [purpose, setPurpose] = useState("payout");
  const [lang, setLang] = useState("hi");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);
  const shop = shops.data?.items.find((s) => s.id === shopId);
  useEffect(() => { if (!shopId && shops.data?.items.length) setShopId((shops.data.items.find((s) => s.phone) ?? shops.data.items[0]).id); }, [shops.data, shopId]);
  useEffect(() => { setPhone(shop?.phone ?? ""); }, [shop?.id, shop?.phone]);
  const ready = !!(shop?.phone && shop.call_consent_at);
  const savePhone = async () => {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch(`${env.apiUrl}/v1/calls/shops/${shopId}`, { method: "PUT", headers: { "Content-Type": "application/json", ...(await authHeaders()) }, body: JSON.stringify({ phone, consent: true }) });
      if (!r.ok) throw new Error((await r.json()).error?.message || "Could not save");
      shops.reload(); setMsg({ ok: true, t: "Phone and consent saved." });
    } catch (e) { setMsg({ ok: false, t: (e as Error).message }); } finally { setBusy(false); }
  };
  const place = async () => {
    setBusy(true); setMsg(null);
    try {
      const r = await post<{ id: string; to_number?: string }>("/v1/calls", { merchant_id: shopId, purpose, lang, to_number: phone.trim() || null });
      onPlaced(r.id); setMsg({ ok: true, t: `Calling ${r.to_number ?? phone}: the phone will ring in a few seconds.` });
    }
    catch (e) { setMsg({ ok: false, t: (e as Error).message }); } finally { setBusy(false); }
  };
  return (
    <Card className="p-5">
      <div className="relative z-[2] flex items-center gap-2"><Bot className="size-4 text-accent" /><h2 className="text-[17px] font-semibold tracking-tight">Place a call</h2></div>
      <div className="relative z-[2] mt-4 space-y-3">
        <select value={shopId} onChange={(e) => setShopId(e.target.value)} className="h-10 w-full rounded-xl bg-surface-2 px-3 text-[14px] ring-1 ring-inset ring-line outline-none">
          {shops.data?.items.map((s) => <option key={s.id} value={s.id}>{s.display_name}{s.phone ? " · phone saved" : ""}</option>)}
        </select>
        <div className="flex gap-2">
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Shop's mobile number" className="num h-10 min-w-0 flex-1 rounded-xl bg-surface-2 px-3 text-[14px] ring-1 ring-inset ring-line outline-none" />
          <Button size="sm" variant="secondary" disabled={busy || phone.replace(/\D/g, "").length < 10} onClick={savePhone}>{ready && phone === shop?.phone ? "Saved" : "Save + consent"}</Button>
        </div>
        <p className="text-[11px] text-fg-2">Call now dials the number in this box. Save + consent stores it on the shop with an opt-in timestamp, which automatic calls require.</p>
        <select value={purpose} onChange={(e) => setPurpose(e.target.value)} className="h-10 w-full rounded-xl bg-surface-2 px-3 text-[14px] ring-1 ring-inset ring-line outline-none">
          {Object.entries(PURPOSE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Segmented id="lang" value={lang} onChange={setLang} options={[{ value: "hi", label: "Hindi" }, { value: "en", label: "English" }]} />
        <Button className="w-full" onClick={place} disabled={busy || phone.replace(/\D/g, "").length < 10}>{busy ? <Loader2 className="size-4 animate-spin" /> : <PhoneCall className="size-4" />} Call now</Button>
        {msg && <p className={cn("text-[13px]", msg.ok ? "text-success" : "text-danger")}>{msg.t}</p>}
      </div>
    </Card>
  );
}

function CallDetail({ id, canAct }: { id: string; canAct: boolean }) {
  const { data, error, reload } = useApi<Call>(`/v1/calls/${id}`, { refreshMs: 1500 });
  const [busy, setBusy] = useState(false);
  if (error) return <Card><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data) return <Skeleton className="h-96 rounded-[24px]" />;
  const live = LIVE.includes(data.status);
  return (
    <Card className="flex min-h-[520px] flex-col p-6">
      <div className="relative z-[2] flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[22px] font-semibold tracking-tight">{data.display_name}</h2>
            <Badge tone={tone(data.status)}>{data.status.replace("_", " ")}</Badge>
          </div>
          <div className="mt-1 text-[13px] text-fg-2">{PURPOSE[data.purpose] ?? data.purpose} · {data.lang === "hi" ? "Hindi" : "English"} · {data.to_number ?? "—"} · attempt {data.attempts || 0} · {data.created_by === "system" ? "automatic" : `by ${data.created_by}`}</div>
          {data.error && <div className="mt-1 text-[13px] text-warning">{data.error}</div>}
        </div>
        {canAct && live && (
          <Button size="sm" variant="danger" disabled={busy} onClick={async () => { setBusy(true); try { await post(`/v1/calls/${id}/hangup`, {}); reload(); } finally { setBusy(false); } }}>
            <PhoneOff className="size-4" /> {data.status === "queued" ? "Cancel" : "End call"}
          </Button>
        )}
      </div>
      {data.outcome?.summary && (
        <div className="relative z-[2] mt-4 rounded-2xl bg-surface-2 px-4 py-3 text-[14px] ring-1 ring-inset ring-line"><span className="text-fg-2">Outcome · </span>{data.outcome.summary}</div>
      )}
      <div className="relative z-[2] mt-5 flex-1 space-y-2.5 overflow-y-auto pr-1">
        {(data.turns ?? []).length === 0 && <p className="text-[14px] text-fg-2">{live ? "Waiting for the call to connect… the transcript appears here live." : "No conversation was recorded."}</p>}
        <AnimatePresence initial={false}>
          {(data.turns ?? []).map((t, i) => (
            <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={cn("flex", t.role === "agent" || t.role === "assistant" ? "justify-start" : "justify-end")}>
              <div className={cn("max-w-[80%] rounded-[18px] px-4 py-2.5 text-[15px] leading-relaxed", t.role === "agent" || t.role === "assistant" ? "rounded-bl-md bg-surface-2 ring-1 ring-inset ring-line" : "rounded-br-md bg-accent text-accent-fg")}>
                <div className="mb-0.5 text-[11px] opacity-60">{t.role === "agent" || t.role === "assistant" ? "AI agent" : "Shopkeeper"}</div>
                <span lang="hi">{t.text}</span>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
      {data.outcome?.actions && data.outcome.actions.length > 0 && (
        <div className="relative z-[2] mt-4 flex flex-wrap gap-2">{data.outcome.actions.map((a) => <Badge key={a} tone="neutral">{a}</Badge>)}</div>
      )}
    </Card>
  );
}
