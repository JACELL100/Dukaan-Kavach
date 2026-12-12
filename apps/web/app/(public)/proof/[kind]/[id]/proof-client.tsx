"use client";
import { useLocale, useTranslations } from "next-intl";
import { motion } from "framer-motion";
import { CheckCircle2, XCircle, ExternalLink, Loader2, CircleDashed, ChevronDown } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useApi } from "@/lib/api";
import { canonicalJson, sha256Hex } from "@/lib/hash";
import { explorerUrl, readOnChainHash, type ChainRead, type ProofKind } from "@/lib/solana";
import { short } from "@/lib/format";
import type { Proof } from "@/lib/types";
import { Badge, Card, ErrorState, KV, Skeleton } from "@/components/ui";
import { spring } from "@/components/motion";
import { cn } from "@/components/cn";

type Step = "wait" | "ok" | "fail" | "skip";

export default function ProofClient({ kind, id }: { kind: ProofKind; id: string }) {
  const t = useTranslations("proof");
  const locale = useLocale();
  const { data, error, loading, reload } = useApi<Proof>(`/v1/proof/${kind}/${id}`);
  const [browserHash, setBrowserHash] = useState<string | null>(null);
  const [rawHash, setRawHash] = useState<string | null>(null);
  const [chain, setChain] = useState<ChainRead | null>(null);
  const [showJson, setShowJson] = useState(false);

  useEffect(() => {
    if (!data) return;
    let alive = true;
    (async () => {
      const [a, b] = await Promise.all([sha256Hex(canonicalJson(data.record)), sha256Hex(data.canonical_json)]);
      if (!alive) return;
      setBrowserHash(a);
      setRawHash(b);
      const c = await readOnChainHash(kind, id, data.chain?.pda);
      if (alive) setChain(c);
    })();
    return () => {
      alive = false;
    };
  }, [data, kind, id]);

  const recomputeOk: Step = !browserHash ? "wait" : browserHash === data?.hash && rawHash === data?.hash ? "ok" : "fail";
  const storedOk: Step = !data ? "wait" : data.stored_hash === data.hash ? "ok" : "fail";
  const chainOk: Step = !chain ? "wait" : chain.status === "found" ? (chain.hash === browserHash ? "ok" : "fail") : "skip";
  const allOk = recomputeOk === "ok" && storedOk === "ok" && (chainOk === "ok" || chainOk === "skip");
  const explanation = data && (locale === "en" ? data.explanation_en : data.explanation_hi || data.explanation_en);
  const sig = data?.chain?.signature;

  return (
    <div className="mx-auto max-w-3xl px-5 py-12 sm:py-16">
      <div className="mb-2 text-[13px] font-medium capitalize text-accent">{t(`kind.${kind}`)}</div>
      <h1 className="text-[36px] font-semibold leading-tight tracking-tight sm:text-[44px]">{t("title")}</h1>
      <p className="mt-2 font-mono text-[13px] text-fg-2 break-all">{id}</p>

      {error ? (
        <Card className="mt-8"><ErrorState error={error} onRetry={reload} /></Card>
      ) : (
        <>
          <Card className="mt-8 overflow-hidden">
            <div className="flex items-center gap-5 p-7 sm:p-8">
              <motion.div
                key={String(allOk) + recomputeOk}
                initial={{ scale: 0.6, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={spring}
                className={cn("grid size-16 shrink-0 place-items-center rounded-full", loading || recomputeOk === "wait" ? "bg-surface-2" : allOk ? "bg-success/12 text-success" : "bg-danger/10 text-danger")}
              >
                {loading || recomputeOk === "wait" ? <Loader2 className="size-7 animate-spin text-fg-2" /> : allOk ? <CheckCircle2 className="size-8" /> : <XCircle className="size-8" />}
              </motion.div>
              <div className="min-w-0">
                <div className="text-[22px] font-semibold tracking-tight">
                  {loading || recomputeOk === "wait" ? t("checking") : allOk ? t("verified") : t("mismatch")}
                </div>
                <p className="mt-1 text-[15px] text-fg-2">{allOk ? t("verifiedBody") : loading ? "" : t("mismatchBody")}</p>
              </div>
            </div>
            <div className="border-t border-line px-7 py-2 sm:px-8">
              <Row step={recomputeOk} label={t("stepRecompute")} detail={browserHash ? short(browserHash, 10) : undefined} />
              <Row step={storedOk} label={t("stepStored")} detail={data ? short(data.stored_hash, 10) : undefined} />
              <Row
                step={chainOk}
                label={t("stepChain")}
                detail={
                  !chain ? undefined : chain.status === "found" ? short(chain.hash, 10) : chain.status === "no-program" ? t("noProgram") : chain.status === "missing" ? (data?.chain.status === "pending" ? t("pending") : t("notOnChain")) : t("chainError")
                }
              />
            </div>
          </Card>

          {explanation && (
            <Card className="mt-5 p-7 sm:p-8">
              <div className="text-[13px] font-medium text-fg-2">{t("plain")}</div>
              <p className="mt-2 text-[19px] leading-relaxed">{explanation}</p>
            </Card>
          )}

          <Card className="mt-5 p-7 sm:p-8">
            {loading || !data ? (
              <div className="space-y-3">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-6" />)}</div>
            ) : (
              <>
                <KV k={t("hash")} v={short(data.hash, 12)} mono />
                <KV k={t("chainStatus")} v={<Badge tone={data.chain.status === "recorded" ? "success" : data.chain.status === "pending" ? "warning" : "neutral"}>{t(`chain.${data.chain.status}`)}</Badge>} />
                <KV k="PDA" v={data.chain.pda ? short(data.chain.pda, 8) : chain?.status === "missing" ? short(chain.pda, 8) : "—"} mono />
                <KV k={t("signature")} v={sig ? short(sig, 8) : "—"} mono />
                <div className="mt-5 flex flex-wrap gap-2">
                  {sig && <ExtLink href={data.chain.explorer_url || explorerUrl("tx", sig)}>{t("explorerTx")}</ExtLink>}
                  {(data.chain.pda || (chain && "pda" in chain)) && (
                    <ExtLink href={explorerUrl("address", data.chain.pda || (chain as { pda: string }).pda)}>{t("explorerAccount")}</ExtLink>
                  )}
                </div>
                <button onClick={() => setShowJson((s) => !s)} aria-expanded={showJson} className="mt-6 flex items-center gap-1 text-[13px] font-medium text-accent">
                  {t("showJson")} <ChevronDown className={cn("size-4 transition-transform", showJson && "rotate-180")} />
                </button>
                {showJson && (
                  <pre className="mt-3 max-h-80 overflow-auto rounded-xl bg-surface-2 p-4 font-mono text-[12px] leading-relaxed break-all whitespace-pre-wrap">{canonicalJson(data.record)}</pre>
                )}
              </>
            )}
          </Card>
        </>
      )}
    </div>
  );
}

function Row({ step, label, detail }: { step: Step; label: string; detail?: string }) {
  const icon: Record<Step, ReactNode> = {
    wait: <Loader2 className="size-4 animate-spin text-fg-2" />,
    ok: <CheckCircle2 className="size-4 text-success" />,
    fail: <XCircle className="size-4 text-danger" />,
    skip: <CircleDashed className="size-4 text-fg-2" />,
  };
  return (
    <div className="flex items-center gap-3 border-b border-line py-3 last:border-0">
      {icon[step]}
      <span className="flex-1 text-[15px]">{label}</span>
      <span className="num truncate font-mono text-[12px] text-fg-2">{detail ?? ""}</span>
    </div>
  );
}

function ExtLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft px-3.5 text-[13px] font-medium text-accent hover:bg-accent/15">
      {children} <ExternalLink className="size-3.5" />
    </a>
  );
}
