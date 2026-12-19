"use client";
import { motion, useMotionValue, useReducedMotion, useSpring, useTransform, type MotionValue } from "framer-motion";
import { useEffect, useState, type ReactNode } from "react";
import { cn } from "./cn";

/** Pointer-driven 3D tilt wrapper (springy, Apple-style). */
export function Tilt({ children, className, max = 10 }: { children: ReactNode; className?: string; max?: number }) {
  const reduce = useReducedMotion();
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const rx = useSpring(useTransform(y, [-0.5, 0.5], [max, -max]), { stiffness: 160, damping: 18 });
  const ry = useSpring(useTransform(x, [-0.5, 0.5], [-max, max]), { stiffness: 160, damping: 18 });
  return (
    <motion.div
      className={cn("preserve-3d", className)}
      style={reduce ? undefined : { rotateX: rx, rotateY: ry, transformPerspective: 1200 }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        x.set((e.clientX - r.left) / r.width - 0.5);
        y.set((e.clientY - r.top) / r.height - 0.5);
      }}
      onPointerLeave={() => { x.set(0); y.set(0); }}
    >
      {children}
    </motion.div>
  );
}

/** Titanium phone frame. */
export function Phone({ children, className, style }: { children: ReactNode; className?: string; style?: Record<string, MotionValue<number> | number | string> }) {
  return (
    <motion.div className={cn("bezel-phone relative w-[280px] shrink-0", className)} style={style}>
      <div className="relative aspect-[9/19.3] overflow-hidden rounded-[44px] bg-black">
        <div className="absolute left-1/2 top-3 z-20 h-[26px] w-[92px] -translate-x-1/2 rounded-full bg-black ring-1 ring-white/5" />
        {children}
        <div className="screen-glare" />
      </div>
    </motion.div>
  );
}

/** Aluminium laptop frame. */
export function Laptop({ children, className, style }: { children: ReactNode; className?: string; style?: Record<string, MotionValue<number> | number | string> }) {
  return (
    <motion.div className={cn("relative w-full max-w-[860px]", className)} style={{ transformOrigin: "50% 100%", ...style }}>
      <div className="bezel-laptop">
        <div className="relative aspect-[16/10] overflow-hidden rounded-[6px] bg-[#050506]">
          {children}
          <div className="screen-glare" />
        </div>
      </div>
      <div className="laptop-base" />
    </motion.div>
  );
}

/* ---------------- screen contents (live-looking, self-animating) ---------------- */

function useTicker(ms: number) {
  const [n, setN] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setN((v) => v + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
  return n;
}

export function PhoneScreen() {
  const n = useTicker(4200);
  const paid = n % 2 === 1;
  return (
    <div className="flex h-full flex-col gap-3 bg-[radial-gradient(120%_60%_at_50%_0%,#1b2333_0%,#000_60%)] px-4 pt-12 pb-4 text-white">
      <div className="flex items-center justify-between text-[10px] text-white/50"><span>Kavach</span><span>Kurla W</span></div>
      <div className="rounded-3xl border border-white/10 bg-white/[0.06] p-4 backdrop-blur">
        <div className="grid size-9 place-items-center rounded-xl bg-[#30d158]/15 text-[#30d158]">
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 3l7 3v6c0 4.5-3 7.6-7 9-4-1.4-7-4.5-7-9V6l7-3z" /><path d="M8.5 12l2.5 2.5L15.5 10" /></svg>
        </div>
        <div className="mt-3 text-[19px] font-semibold tracking-tight">Protected today</div>
        <div className="mt-3 grid grid-cols-3 gap-2 border-t border-white/10 pt-3 text-[10px] text-white/50">
          <div>Cover/day<div className="mt-0.5 text-[13px] font-semibold text-white">₹2,000</div></div>
          <div>Days left<div className="mt-0.5 text-[13px] font-semibold text-white">5/5</div></div>
          <div>Price<div className="mt-0.5 text-[13px] font-semibold text-white">₹3/day</div></div>
        </div>
      </div>
      <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-4">
        <div className="text-[10px] text-white/50">Shop pulse · expected vs actual</div>
        <svg viewBox="0 0 200 70" className="mt-2 h-[70px] w-full">
          <defs><linearGradient id="ph-g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#8ab4ff" stopOpacity=".5" /><stop offset="1" stopColor="#8ab4ff" stopOpacity="0" /></linearGradient></defs>
          <path d="M0 60 C40 52 60 30 100 26 S160 12 200 8" fill="none" stroke="#ffffff55" strokeDasharray="3 3" />
          <motion.path key={n} d="M0 62 C40 58 60 50 100 48 S150 44 200 42" fill="none" stroke="#8ab4ff" strokeWidth="2.5" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.6, ease: [0.16, 1, 0.3, 1] }} />
          <path d="M0 62 C40 58 60 50 100 48 S150 44 200 42 V70 H0Z" fill="url(#ph-g)" />
        </svg>
      </div>
      <motion.div
        animate={paid ? { y: 0, opacity: 1, scale: 1 } : { y: 24, opacity: 0, scale: 0.96 }}
        transition={{ type: "spring", stiffness: 260, damping: 22 }}
        className="mt-auto rounded-3xl border border-white/15 bg-gradient-to-b from-white/15 to-white/5 p-4 backdrop-blur-xl"
      >
        <div className="text-[10px] uppercase tracking-wider text-white/50">Payout · just now</div>
        <div className="mt-1 text-[22px] font-semibold">₹2,000</div>
        <div className="text-[11px] text-white/60">Rain 136.9 mm · EMI ₹650 paid first</div>
      </motion.div>
    </div>
  );
}

export function LaptopScreen() {
  const n = useTicker(3000);
  const bars = [0.42, 0.58, 0.36, 0.92, 0.5, 0.66].map((v, i) => Math.max(0.15, Math.min(1, v + Math.sin(n + i) * 0.08)));
  const wards = ["Sion", "Dharavi", "Andheri E", "Kurla", "Chembur", "Malad"];
  return (
    <div className="flex h-full text-white">
      <div className="hidden w-[18%] flex-col gap-2 border-r border-white/5 bg-white/[0.02] p-3 text-[9px] text-white/40 sm:flex">
        <div className="mb-2 text-[11px] font-semibold text-white">Kavach · Ops</div>
        {["Overview", "Events", "Replay", "Backtest", "Lender", "Settings"].map((x, i) => (
          <div key={x} className={cn("rounded-md px-2 py-1", i === 0 && "bg-white/10 text-white")}>{x}</div>
        ))}
      </div>
      <div className="flex flex-1 flex-col gap-2.5 p-3 sm:p-4">
        <div className="text-[13px] font-semibold tracking-tight sm:text-[16px]">Today across the wards</div>
        <div className="grid grid-cols-4 gap-2">
          {[["Active policies", "30"], ["Premium", "₹68.2K"], ["Payouts", "₹49.2K"], ["Loss ratio", "72%"]].map(([k, v]) => (
            <div key={k} className="rounded-lg border border-white/10 bg-white/[0.04] p-2">
              <div className="text-[7px] text-white/45 sm:text-[9px]">{k}</div>
              <div className="text-[11px] font-semibold sm:text-[15px]">{v}</div>
            </div>
          ))}
        </div>
        <div className="grid flex-1 grid-cols-[1.4fr_1fr] gap-2">
          <div className="relative overflow-hidden rounded-lg border border-white/10 bg-[radial-gradient(80%_80%_at_60%_40%,#16203a_0%,#07080b_70%)]">
            <svg viewBox="0 0 200 120" className="absolute inset-0 size-full">
              {[[40, 30, 50, 36], [88, 26, 44, 40], [132, 40, 46, 34], [60, 66, 42, 30], [104, 70, 40, 32], [146, 76, 36, 28]].map(([x, y, w, h], i) => (
                <rect key={i} x={x} y={y} width={w} height={h} rx="6" fill={i === 3 ? "#ff5a5233" : "#8ab4ff18"} stroke={i === 3 ? "#ff5a52" : "#8ab4ff66"} strokeWidth=".8" />
              ))}
              <circle cx="81" cy="81" r="3" fill="#ff5a52" />
              <motion.circle cx="81" cy="81" r="3" fill="none" stroke="#ff5a52" initial={{ r: 3, opacity: 0.9 }} animate={{ r: 16, opacity: 0 }} transition={{ duration: 1.8, repeat: Infinity }} />
            </svg>
            <div className="absolute left-2 top-2 rounded-md bg-black/50 px-1.5 py-0.5 text-[7px] text-white/70 sm:text-[9px]">Kurla · 136.9 mm · fired</div>
          </div>
          <div className="flex flex-col rounded-lg border border-white/10 bg-white/[0.03] p-2">
            <div className="text-[7px] text-white/45 sm:text-[9px]">Trigger days / ward</div>
            <div className="mt-auto flex h-[70%] items-end gap-1.5">
              {bars.map((b, i) => (
                <div key={i} className="flex h-full flex-1 flex-col items-center justify-end gap-1">
                  <motion.div className="w-full rounded-t-[3px] bg-gradient-to-t from-[#8ab4ff33] to-[#8ab4ff]" animate={{ height: `${b * 100}%` }} transition={{ type: "spring", stiffness: 120, damping: 16 }} style={{ minHeight: 4 }} />
                  <span className="text-[6px] text-white/40">{wards[i].slice(0, 3)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
