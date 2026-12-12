"use client";
import type { ReactNode } from "react";
import { Card, Skeleton } from "./ui";
import { CountUp } from "./motion";

export function Kpi({ label, value, fmt, loading, hint }: { label: string; value?: number | null; fmt: (n: number) => string; loading?: boolean; hint?: ReactNode }) {
  return (
    <Card className="p-5">
      <div className="truncate text-[13px] text-fg-2">{label}</div>
      <div className="mt-2 h-9 text-[30px] font-semibold leading-9 tracking-tight">
        {loading ? <Skeleton className="h-full w-24" /> : value == null ? "—" : <CountUp value={value} format={fmt} />}
      </div>
      <div className="mt-1 h-4 truncate text-[12px] text-fg-2">{hint}</div>
    </Card>
  );
}
