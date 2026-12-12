"use client";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { ReactNode } from "react";
import { rupees, pct } from "@/lib/format";

const axis = { stroke: "var(--fg-2)", fontSize: 11, tickLine: false, axisLine: false } as const;
const grid = <CartesianGrid stroke="var(--line)" vertical={false} />;

function Tip({ active, payload, label, fmt, labelFmt }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string | number; fmt: (n: number) => string; labelFmt?: (l: string | number) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl bg-surface px-3 py-2 text-[12px] shadow-card">
      <div className="mb-1 font-medium">{labelFmt ? labelFmt(label ?? "") : label}</div>
      {payload.filter((p) => p.value != null).map((p) => (
        <div key={p.name} className="num flex items-center gap-2 text-fg-2">
          <span className="size-2 rounded-full" style={{ background: p.color }} />
          {p.name}: <span className="text-fg">{fmt(p.value)}</span>
        </div>
      ))}
    </div>
  );
}

export function ChartBox({ height, children }: { height: number; children: ReactNode }) {
  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">{children as React.ReactElement}</ResponsiveContainer>
    </div>
  );
}

const rupeeTick = (v: number) => rupees(v, { compact: true });

/** Expected vs actual (cumulative) for a day. */
export function PulseChart({ data, labels, height = 200 }: { data: { label: string; expected: number; actual: number | null }[]; labels: { expected: string; actual: string }; height?: number }) {
  return (
    <ChartBox height={height}>
      <ComposedChart data={data} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
        <defs>
          <linearGradient id="pulse-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--accent)" stopOpacity={0.25} />
            <stop offset="1" stopColor="var(--accent)" stopOpacity={0} />
          </linearGradient>
        </defs>
        {grid}
        <XAxis dataKey="label" {...axis} interval="preserveStartEnd" minTickGap={16} />
        <YAxis {...axis} tickFormatter={rupeeTick} width={52} />
        <Tooltip content={<Tip fmt={(n) => rupees(n)} />} />
        <Line type="monotone" dataKey="expected" name={labels.expected} stroke="var(--fg-2)" strokeDasharray="4 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
        <Area type="monotone" dataKey="actual" name={labels.actual} stroke="var(--accent)" strokeWidth={2.25} fill="url(#pulse-fill)" connectNulls={false} />
      </ComposedChart>
    </ChartBox>
  );
}

/** Daily sales history with forecast band. */
export function HistoryChart({ data, labels, height = 200 }: { data: { date: string; actual: number; expected: number | null; band: [number, number] | null }[]; labels: { expected: string; actual: string }; height?: number }) {
  return (
    <ChartBox height={height}>
      <ComposedChart data={data} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
        {grid}
        <XAxis dataKey="date" {...axis} minTickGap={40} tickFormatter={(d: string) => d.slice(5)} />
        <YAxis {...axis} tickFormatter={rupeeTick} width={52} />
        <Tooltip content={<Tip fmt={(n) => rupees(n)} />} />
        <Area dataKey="band" stroke="none" fill="var(--accent)" fillOpacity={0.08} isAnimationActive={false} name="p10–p90" />
        <Line type="monotone" dataKey="expected" name={labels.expected} stroke="var(--fg-2)" strokeWidth={1} dot={false} strokeDasharray="3 3" />
        <Line type="monotone" dataKey="actual" name={labels.actual} stroke="var(--accent)" strokeWidth={1.75} dot={false} />
      </ComposedChart>
    </ChartBox>
  );
}

export function GroupedBars({ data, xKey, bars, height = 240, fmt = (n: number) => rupees(n, { compact: true }), refY }: { data: Record<string, unknown>[]; xKey: string; bars: { key: string; name: string; muted?: boolean }[]; height?: number; fmt?: (n: number) => string; refY?: number }) {
  return (
    <ChartBox height={height}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -8, bottom: 0 }} barGap={3}>
        {grid}
        <XAxis dataKey={xKey} {...axis} />
        <YAxis {...axis} tickFormatter={fmt} width={56} />
        <Tooltip cursor={{ fill: "var(--line)" }} content={<Tip fmt={fmt} />} />
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: "var(--fg-2)" }} />
        {refY != null && <ReferenceLine y={refY} stroke="var(--danger)" strokeDasharray="4 4" />}
        {bars.map((b) => (
          <Bar key={b.key} dataKey={b.key} name={b.name} fill={b.muted ? "var(--fg-2)" : "var(--accent)"} fillOpacity={b.muted ? 0.35 : 1} radius={[6, 6, 0, 0]} maxBarSize={28} />
        ))}
      </BarChart>
    </ChartBox>
  );
}

export function TwoLines({ data, xKey, lines, height = 240, fmt = (n: number) => pct(n), xFmt }: { data: Record<string, unknown>[]; xKey: string; lines: { key: string; name: string; muted?: boolean }[]; height?: number; fmt?: (n: number) => string; xFmt?: (v: number) => string }) {
  return (
    <ChartBox height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        {grid}
        <XAxis dataKey={xKey} {...axis} tickFormatter={xFmt} />
        <YAxis {...axis} tickFormatter={fmt} width={48} />
        <Tooltip content={<Tip fmt={fmt} labelFmt={(l) => (xFmt ? xFmt(Number(l)) : String(l))} />} />
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: "var(--fg-2)" }} />
        {lines.map((l) => (
          <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} stroke={l.muted ? "var(--fg-2)" : "var(--accent)"} strokeDasharray={l.muted ? "4 4" : undefined} strokeWidth={2} dot={false} />
        ))}
      </LineChart>
    </ChartBox>
  );
}

export function Sparkbars({ data, height = 64 }: { data: { label: string; value: number; hot?: boolean }[]; height?: number }) {
  return (
    <ChartBox height={height}>
      <BarChart data={data} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
        <Bar dataKey="value" radius={[3, 3, 0, 0]} isAnimationActive={false} fill="var(--accent)" />
      </BarChart>
    </ChartBox>
  );
}

export { AreaChart };
