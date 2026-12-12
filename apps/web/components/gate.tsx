"use client";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { env, supabaseConfigured } from "@/lib/env";
import { setDevUser, signInWithGoogle, type Role } from "@/lib/auth";
import { usePathname } from "next/navigation";
import { useSession } from "./session";
import { Button, ErrorState, Skeleton } from "./ui";
import { ShieldGlyph } from "./logo";
import type { Me } from "@/lib/types";

export function SignInPanel({ role }: { role: Role }) {
  const t = useTranslations("auth");
  const path = usePathname();
  return (
    <div className="mx-auto flex max-w-sm flex-col items-center gap-4 px-6 py-16 text-center">
      <ShieldGlyph className="size-12" />
      <h2 className="text-[28px] font-semibold tracking-tight">{t(role === "ops" ? "opsTitle" : "merchantTitle")}</h2>
      <p className="text-[15px] text-fg-2">{t("body")}</p>
      {supabaseConfigured && (
        <Button size="lg" className="w-full" onClick={() => signInWithGoogle(path)}>
          <GoogleG /> {t("google")}
        </Button>
      )}
      {env.devAuth && (
        <Button size="lg" variant="secondary" className="w-full" onClick={() => setDevUser(role)}>
          {t("dev", { role })}
        </Button>
      )}
      {!supabaseConfigured && !env.devAuth && <p className="text-[13px] text-warning">{t("notConfigured")}</p>}
    </div>
  );
}

function GoogleG() {
  return (
    <svg viewBox="0 0 24 24" className="size-4" aria-hidden>
      <path fill="#fff" d="M21.6 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.4a4.6 4.6 0 0 1-2 3v2.5h3.2c1.9-1.7 3-4.3 3-7.3Z" />
      <path fill="#fff" opacity=".85" d="M12 22c2.7 0 5-.9 6.6-2.4l-3.2-2.5c-.9.6-2 1-3.4 1-2.6 0-4.8-1.8-5.6-4.1H3.1v2.6A10 10 0 0 0 12 22Z" />
      <path fill="#fff" opacity=".7" d="M6.4 14c-.2-.6-.3-1.3-.3-2s.1-1.4.3-2V7.4H3.1a10 10 0 0 0 0 9.2L6.4 14Z" />
      <path fill="#fff" opacity=".55" d="M12 6c1.5 0 2.8.5 3.8 1.5l2.9-2.9A10 10 0 0 0 3.1 7.4L6.4 10C7.2 7.7 9.4 6 12 6Z" />
    </svg>
  );
}

/** Client-side role gate. Renders children with `me` once the backend confirms the role. */
export function RoleGate({ role, children, fallback, allowOps }: { role: Role; children: (me: Me) => ReactNode; fallback?: ReactNode; allowOps?: boolean }) {
  const t = useTranslations("auth");
  const { ready, signedIn, me, error, reload } = useSession();
  if (!ready) return <>{fallback ?? <Skeleton className="m-6 h-40" />}</>;
  if (!signedIn) return <SignInPanel role={role} />;
  if (error || !me) return <ErrorState error={error ?? undefined} onRetry={reload} />;
  if (me.user.role !== role && !(role === "merchant" && me.user.role === "ops" && (me.merchant || allowOps)))
    return (
      <div className="mx-auto max-w-sm px-6 py-16 text-center">
        <h2 className="text-[22px] font-semibold tracking-tight">{t("wrongRole")}</h2>
        <p className="mt-2 text-[15px] text-fg-2">{t("wrongRoleBody", { role: me.user.role, need: role })}</p>
        {env.devAuth && (
          <Button className="mt-5" variant="secondary" onClick={() => setDevUser(role)}>
            {t("dev", { role })}
          </Button>
        )}
      </div>
    );
  return <>{children(me)}</>;
}
