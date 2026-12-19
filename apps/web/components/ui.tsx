"use client";
import Link from "next/link";
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { AlertTriangle, Inbox, RotateCw } from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "./cn";
import type { ApiError } from "@/lib/api";

export function Card({ className, children, as: As = "div", ...rest }: { className?: string; children: ReactNode; as?: "div" | "section" | "article" } & React.HTMLAttributes<HTMLElement>) {
  return (
    <As className={cn("spot rounded-[24px] bg-surface shadow-card", className)} {...rest}>
      {children}
    </As>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; size?: "sm" | "md" | "lg" };
const btnCls = (variant: BtnProps["variant"] = "primary", size: BtnProps["size"] = "md") =>
  cn(
    "inline-flex items-center justify-center gap-2 rounded-full font-medium transition-[background,transform,opacity] duration-200 active:scale-[0.98] disabled:opacity-40 disabled:pointer-events-none select-none whitespace-nowrap",
    size === "sm" && "h-8 px-3.5 text-[13px]",
    size === "md" && "h-10 px-5 text-[15px]",
    size === "lg" && "h-12 px-7 text-[17px]",
    variant === "primary" && "btn-metal hover:brightness-105",
    variant === "secondary" && "bg-surface-2 text-fg ring-1 ring-inset ring-line backdrop-blur-xl hover:bg-fg/10",
    variant === "ghost" && "text-fg hover:bg-surface-2",
    variant === "danger" && "bg-danger/10 text-danger hover:bg-danger/15",
  );

export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button({ variant, size, className, ...rest }, ref) {
  return <button ref={ref} className={cn(btnCls(variant, size), className)} {...rest} />;
});

export function ButtonLink({ href, variant, size, className, children }: { href: string; children: ReactNode; className?: string } & Pick<BtnProps, "variant" | "size">) {
  return (
    <Link href={href} className={cn(btnCls(variant, size), className)}>
      {children}
    </Link>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("skeleton rounded-xl", className)} />;
}

export function Badge({ children, tone = "neutral", className }: { children: ReactNode; tone?: "neutral" | "accent" | "success" | "warning" | "danger"; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-medium leading-5 whitespace-nowrap",
        tone === "neutral" && "bg-surface-2 text-fg-2",
        tone === "accent" && "bg-accent-soft text-accent",
        tone === "success" && "bg-success/12 text-[#248a3d] dark:text-success",
        tone === "warning" && "bg-warning/15 text-[#c93400] dark:text-warning",
        tone === "danger" && "bg-danger/10 text-danger",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Rendered only when the API marks data as simulated. */
export function SimulatedBadge({ show = true }: { show?: boolean | null }) {
  const t = useTranslations("common");
  if (!show) return null;
  return (
    <Badge tone="warning" className="uppercase tracking-wide text-[10.5px]">
      {t("simulated")}
    </Badge>
  );
}

export function EmptyState({ title, body, action, className }: { title: string; body?: string; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 px-6 py-12 text-center", className)}>
      <Inbox className="size-7 text-fg-2/60" strokeWidth={1.5} />
      <p className="text-[17px] font-medium">{title}</p>
      {body && <p className="max-w-sm text-[15px] text-fg-2">{body}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error?: ApiError | Error; onRetry?: () => void; className?: string }) {
  const t = useTranslations("common");
  const status = (error as ApiError | undefined)?.status;
  const msg =
    status === 0 ? t("errNetwork") : status === 401 || status === 403 ? t("errAuth") : status === 404 ? t("errNotFound") : error?.message || t("errGeneric");
  return (
    <div role="alert" className={cn("flex flex-col items-center justify-center gap-2 px-6 py-12 text-center", className)}>
      <AlertTriangle className="size-7 text-warning" strokeWidth={1.5} />
      <p className="text-[17px] font-medium">{t("errTitle")}</p>
      <p className="max-w-md text-[15px] text-fg-2 break-words">{msg}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>
          <RotateCw className="size-3.5" /> {t("retry")}
        </Button>
      )}
    </div>
  );
}

export function PageHeader({ title, subtitle, right, eyebrow }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <div className="mb-2 text-[13px] font-medium text-accent">{eyebrow}</div>}
        <h1 className="text-metal text-[34px] font-semibold leading-[1.06] tracking-[-0.03em] sm:text-[48px]">{title}</h1>
        {subtitle && <p className="mt-2 text-[17px] text-fg-2">{subtitle}</p>}
      </div>
      {right && <div className="flex shrink-0 flex-wrap items-center gap-2">{right}</div>}
    </header>
  );
}

export function Label({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("text-[13px] font-medium text-fg-2", className)}>{children}</div>;
}

export function KV({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line py-2.5 last:border-0">
      <span className="text-[15px] text-fg-2">{k}</span>
      <span className={cn("num min-w-0 truncate text-right text-[15px] font-medium", mono && "font-mono text-[13px]")}>{v}</span>
    </div>
  );
}
