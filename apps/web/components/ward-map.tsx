"use client";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useMemo, useState } from "react";
import type { KEvent, OpsMap } from "@/lib/types";

/**
 * Ward map drawn as SVG straight from the ward GeoJSON (no WebGL, no workers, no tile server),
 * so it renders identically in every browser. Fill = flood/rain risk; pulsing dots = live events.
 */
type Pt = [number, number];
const W = 1000;

function rings(geom: { type: string; coordinates: unknown }): Pt[][] {
  if (geom.type === "Polygon") return geom.coordinates as Pt[][];
  if (geom.type === "MultiPolygon") return (geom.coordinates as Pt[][][]).flat();
  return [];
}

function riskColor(r: number) {
  // ice blue -> blue -> amber -> red
  const stops: [number, [number, number, number]][] = [[0, [138, 180, 255]], [0.4, [64, 120, 255]], [0.7, [255, 159, 10]], [1, [255, 69, 58]]];
  const x = Math.max(0, Math.min(1, r || 0));
  let i = 0;
  while (i < stops.length - 2 && x > stops[i + 1][0]) i++;
  const [a, ca] = stops[i], [b, cb] = stops[i + 1];
  const t = (x - a) / (b - a || 1);
  return `rgb(${ca.map((c, k) => Math.round(c + (cb[k] - c) * t)).join(" ")})`;
}

export default function WardMap({ data, height = 520, focusWard, onWardClick }: { data: OpsMap; height?: number; focusWard?: string; onWardClick?: (code: string) => void }) {
  const reduce = useReducedMotion();
  const [hover, setHover] = useState<string | null>(null);

  const geo = useMemo(() => {
    const all = data.features.flatMap((f) => rings(f.geometry as never).flat());
    if (!all.length) return null;
    const lons = all.map((p) => p[0]), lats = all.map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...lons), Math.max(...lons), Math.min(...lats), Math.max(...lats)];
    const k = Math.cos(((y0 + y1) / 2) * (Math.PI / 180)); // keep shapes true to scale
    const pad = 0.04;
    const spanX = (x1 - x0) * k, spanY = y1 - y0;
    const H = Math.round((W * spanY) / spanX);
    const s = (W * (1 - 2 * pad)) / spanX;
    const ox = W * pad, oy = H * pad;
    const h2 = H * (1 + 2 * pad);
    const proj = ([lon, lat]: Pt): Pt => [ox + (lon - x0) * k * s, oy + (y1 - lat) * s];
    const wards = data.features.map((f) => {
      const p = f.properties as Record<string, unknown> & { code: string; name: string; centroid: Pt };
      const d = rings(f.geometry as never).map((r) => "M" + r.map((pt) => proj(pt).map((v) => v.toFixed(1)).join(",")).join("L") + "Z").join("");
      return { p, d, c: proj(p.centroid) };
    });
    return { wards, H: h2, proj, u: Math.max(h2, W) / 100 };
  }, [data]);

  if (!geo) return <div className="grid w-full place-items-center rounded-[24px] bg-surface-2 text-[13px] text-fg-2" style={{ height }}>No ward boundaries</div>;

  const byCode = Object.fromEntries(geo.wards.map((w) => [w.p.code, w]));
  const focus = focusWard ? byCode[focusWard] : null;
  const zoom = focus ? 1.9 : 1;
  const tx = focus ? W / 2 - focus.c[0] * zoom : 0;
  const ty = focus ? geo.H / 2 - focus.c[1] * zoom : 0;
  const events = data.events.filter((e: KEvent) => e.status !== "rejected" && byCode[e.ward_code]);
  const hv = hover ? byCode[hover] : null;

  return (
    <div className="spot relative w-full overflow-hidden rounded-[24px] bg-surface shadow-card" style={{ height }}>
      {/* backdrop: sea glow + fine grid */}
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(90%_70%_at_30%_40%,rgb(64_120_255/0.10),transparent_70%)]" />
      <div className="pointer-events-none absolute inset-0 opacity-60 [background-image:linear-gradient(var(--line)_1px,transparent_1px),linear-gradient(90deg,var(--line)_1px,transparent_1px)] [background-size:40px_40px] [mask-image:radial-gradient(closest-side,#000,transparent)]" />
      <div className="pointer-events-none absolute left-5 top-1/2 -translate-y-1/2 -rotate-90 text-[10px] uppercase tracking-[0.5em] text-fg-2/50">Arabian Sea</div>

      <svg viewBox={`0 0 ${W} ${geo.H}`} preserveAspectRatio="xMidYMid meet" className="absolute inset-0 size-full">
        <defs>
          <filter id="wm-glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation={0.8 * geo.u} /></filter>
        </defs>
        <motion.g animate={{ x: tx, y: ty, scale: zoom }} transition={{ type: "spring", stiffness: 80, damping: 20 }} style={{ originX: 0, originY: 0 }}>
          {geo.wards.map((w, i) => {
            const risk = Number(w.p.risk ?? 0);
            const col = riskColor(risk);
            const on = hover === w.p.code || focusWard === w.p.code;
            return (
              <g key={w.p.code} className="cursor-pointer" onPointerEnter={() => setHover(w.p.code)} onPointerLeave={() => setHover(null)} onClick={() => onWardClick?.(w.p.code)}>
                <path d={w.d} fill={col} opacity={on ? 0.5 : 0.22} filter="url(#wm-glow)" />
                <motion.path d={w.d} fill={col} fillOpacity={on ? 0.42 : 0.2} stroke={col} strokeWidth={(on ? 0.32 : 0.18) * geo.u} strokeLinejoin="round"
                  initial={reduce ? false : { pathLength: 0, fillOpacity: 0 }} animate={{ pathLength: 1, fillOpacity: on ? 0.42 : 0.2 }}
                  transition={{ pathLength: { duration: 1.6, ease: [0.16, 1, 0.3, 1], delay: i * 0.12 }, fillOpacity: { duration: 0.4 } }} />
                <text x={w.c[0]} y={w.c[1]} textAnchor="middle" dominantBaseline="middle" className="pointer-events-none select-none fill-fg font-semibold" style={{ fontSize: 2.1 * geo.u, paintOrder: "stroke", stroke: "var(--bg)", strokeWidth: 0.5 * geo.u, strokeOpacity: 0.7 }}>
                  {String(w.p.name)}
                </text>
              </g>
            );
          })}
          {events.map((e, i) => {
            const [cx, cy] = byCode[e.ward_code].c;
            const u = geo.u;
            const x = cx + ((i % 3) - 1) * 1.6 * u, y = cy + 2.6 * u + (Math.floor(i / 3) % 3) * 1.3 * u;
            const col = e.peril === "heat" ? "var(--warning)" : e.peril === "rain" || e.peril === "flood" ? "var(--accent)" : "var(--danger)";
            return (
              <g key={e.id ?? i} className="pointer-events-none">
                {!reduce && <circle cx={x} cy={y} r={0.6 * u} fill="none" stroke={col} strokeWidth={0.2 * u}><animate attributeName="r" values={`${0.6 * u};${2.2 * u}`} dur="1.8s" repeatCount="indefinite" /><animate attributeName="opacity" values="0.9;0" dur="1.8s" repeatCount="indefinite" /></circle>}
                <circle cx={x} cy={y} r={0.6 * u} fill={col} stroke="var(--bg)" strokeWidth={0.2 * u} />
              </g>
            );
          })}
        </motion.g>
      </svg>

      {/* legend */}
      <div className="absolute bottom-4 left-4 flex items-center gap-2 rounded-full bg-glass px-3 py-1.5 text-[11px] text-fg-2 ring-1 ring-inset ring-line backdrop-blur-xl">
        Risk <span className="h-1.5 w-24 rounded-full bg-[linear-gradient(90deg,rgb(138_180_255),rgb(64_120_255),rgb(255_159_10),rgb(255_69_58))]" /> High
      </div>

      {/* hover card */}
      <AnimatePresence>
        {hv && (
          <motion.div key={hv.p.code} initial={{ opacity: 0, y: 8, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 4 }}
            className="pointer-events-none absolute right-4 top-4 w-60 rounded-2xl border border-white/10 bg-black/75 p-4 text-[12px] text-white shadow-[0_20px_40px_-12px_rgb(0_0_0/0.8)] backdrop-blur-xl">
            <div className="text-[15px] font-semibold">{String(hv.p.name)}</div>
            <div className="mt-2 grid grid-cols-2 gap-y-1.5 text-white/60">
              <span>Risk</span><span className="text-right capitalize text-white">{String(hv.p.risk_level ?? "—")}</span>
              <span>Shops</span><span className="text-right text-white">{String(hv.p.merchants ?? "—")}</span>
              <span>Policies</span><span className="text-right text-white">{String(hv.p.active_policies ?? "—")}</span>
              <span>Rain today</span><span className="text-right text-white">{hv.p.today_precip_mm != null ? `${hv.p.today_precip_mm} mm` : "—"}</span>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      <div className="absolute bottom-4 right-4 text-[10px] text-fg-2/60">Ward boundaries © OpenStreetMap contributors</div>
    </div>
  );
}
