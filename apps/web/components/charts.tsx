"use client";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useState, type ReactNode } from "react";
import { rupees, pct } from "@/lib/format";

const axis = { stroke: "var(--fg-2)", fontSize: 11, tickLine: false, axisLine: false } as const;
const grid = <CartesianGrid stroke="var(--line)" strokeDasharray="2 6" vertical={false} />;
const anim = { isAnimationActive: true, animationDuration: 1400, animationEasing: "ease-out" as const };
const cursorLine = { stroke: "var(--fg-2)", strokeOpacity: 0.4, strokeDasharray: "3 3" };
const activeDot = { r: 5, strokeWidth: 2, stroke: "var(--bg)", fill: "var(--accent)", style: { filter: "drop-shadow(0 0 6px var(--accent))" } };

/** Click a legend item to hide/show that series. */
function useToggle() {
  const [off, setOff] = useState<Record<string, boolean>>({});
  const onClick = (e: { dataKey?: unknown }) => { const k = String(e.dataKey); setOff((o) => ({ ...o, [k]: !o[k] })); };
  const legend = (
    <Legend iconType="circle" iconSize={8} onClick={onClick as never} wrapperStyle={{ fontSize: 12, color: "var(--fg-2)", cursor: "pointer", paddingTop: 8 }}
      formatter={(v: string, e: { dataKey?: unknown }) => <span style={{ opacity: off[String(e.dataKey)] ? 0.35 : 1 }}>{v}</span>} />
  );
  return { off, legend };
}

function Tip({ active, payload, label, fmt, labelFmt }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string | number; fmt: (n: number) => string; labelFmt?: (l: string | number) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-2xl border border-white/10 bg-black/70 px-3.5 py-2.5 text-[12px] text-white shadow-[0_20px_40px_-12px_rgb(0_0_0/0.8)] backdrop-blur-xl">
      <div className="mb-1 font-medium">{labelFmt ? labelFmt(label ?? "") : label}</div>
      {payload.filter((p) => p.value != null).map((p) => (
        <div key={p.name} className="num flex items-center gap-2 text-white/60">
          <span className="size-2 rounded-full shadow-[0_0_8px_currentColor]" style={{ background: p.color, color: p.color }} />
          {p.name}: <span className="font-medium text-white">{fmt(p.value)}</span>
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
            <stop offset="0" stopColor="var(--accent)" stopOpacity={0.4} />
            <stop offset="1" stopColor="var(--accent)" stopOpacity={0} />
          </linearGradient>
        </defs>
        {grid}
        <XAxis dataKey="label" {...axis} interval="preserveStartEnd" minTickGap={16} />
        <YAxis {...axis} tickFormatter={rupeeTick} width={52} />
        <Tooltip cursor={cursorLine} content={<Tip fmt={(n) => rupees(n)} />} />
        <Line type="monotone" dataKey="expected" name={labels.expected} stroke="var(--fg-2)" strokeDasharray="4 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
        <Area type="monotone" dataKey="actual" name={labels.actual} stroke="var(--accent)" strokeWidth={2.5} fill="url(#pulse-fill)" connectNulls={false} activeDot={activeDot} {...anim} style={{ filter: "drop-shadow(0 0 10px var(--accent-soft))" }} />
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
        <Tooltip cursor={cursorLine} content={<Tip fmt={(n) => rupees(n)} />} />
        <Area dataKey="band" stroke="none" fill="var(--accent)" fillOpacity={0.08} isAnimationActive={false} name="p10–p90" />
        <Line type="monotone" dataKey="expected" name={labels.expected} stroke="var(--fg-2)" strokeWidth={1} dot={false} strokeDasharray="3 3" />
        <Line type="monotone" dataKey="actual" name={labels.actual} stroke="var(--accent)" strokeWidth={1.75} dot={false} activeDot={activeDot} {...anim} />
      </ComposedChart>
    </ChartBox>
  );
}

export function GroupedBars({ data, xKey, bars, height = 240, fmt = (n: number) => rupees(n, { compact: true }), refY }: { data: Record<string, unknown>[]; xKey: string; bars: { key: string; name: string; muted?: boolean }[]; height?: number; fmt?: (n: number) => string; refY?: number }) {
  const { off, legend } = useToggle();
  return (
    <ChartBox height={height}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -8, bottom: 0 }} barGap={3}>
        {grid}
        <XAxis dataKey={xKey} {...axis} />
        <YAxis {...axis} tickFormatter={fmt} width={56} />
        <defs>
          <linearGradient id="bar-hot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--accent)" /><stop offset="1" stopColor="var(--accent)" stopOpacity={0.35} /></linearGradient>
          <linearGradient id="bar-metal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--metal-a)" stopOpacity={0.55} /><stop offset="1" stopColor="var(--metal-b)" stopOpacity={0.15} /></linearGradient>
        </defs>
        <Tooltip cursor={{ fill: "var(--line)", radius: 8 } as never} content={<Tip fmt={fmt} />} />
        {legend}
        {refY != null && <ReferenceLine y={refY} stroke="var(--danger)" strokeDasharray="4 4" />}
        {bars.map((b) => (
          <Bar key={b.key} dataKey={b.key} name={b.name} hide={off[b.key]} fill={b.muted ? "url(#bar-metal)" : "url(#bar-hot)"} radius={[8, 8, 2, 2]} maxBarSize={28} {...anim} />
        ))}
      </BarChart>
    </ChartBox>
  );
}

export function TwoLines({ data, xKey, lines, height = 240, fmt = (n: number) => pct(n), xFmt }: { data: Record<string, unknown>[]; xKey: string; lines: { key: string; name: string; muted?: boolean }[]; height?: number; fmt?: (n: number) => string; xFmt?: (v: number) => string }) {
  const { off, legend } = useToggle();
  return (
    <ChartBox height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        {grid}
        <XAxis dataKey={xKey} {...axis} tickFormatter={xFmt} />
        <YAxis {...axis} tickFormatter={fmt} width={48} />
        <Tooltip cursor={cursorLine} content={<Tip fmt={fmt} labelFmt={(l) => (xFmt ? xFmt(Number(l)) : String(l))} />} />
        {legend}
        {lines.map((l) => (
          <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} hide={off[l.key]} stroke={l.muted ? "var(--fg-2)" : "var(--accent)"} strokeDasharray={l.muted ? "4 4" : undefined} strokeWidth={2.25} dot={false} activeDot={activeDot} {...anim} />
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
