"use client";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "./cn";

/** A realistic speaker-box rendered in CSS/SVG. Brand-neutral. */
export function SoundboxDevice({ display, speaking, online, className }: { display: string; speaking: boolean; online: boolean; className?: string }) {
  const holes = [];
  for (let r = 0; r < 9; r++) {
    for (let c = 0; c < 9; c++) {
      const x = c * 14 + (r % 2 ? 7 : 0) + 10;
      const y = r * 12 + 10;
      const dx = x - 66;
      const dy = y - 58;
      if (dx * dx + dy * dy < 56 * 56) holes.push(<circle key={`${r}-${c}`} cx={x} cy={y} r={2.6} />);
    }
  }
  return (
    <div className={cn("relative mx-auto w-[280px] select-none", className)} aria-hidden>
      {/* body */}
      <div className="relative rounded-[44px] bg-gradient-to-b from-[#2b2b2e] via-[#1a1a1c] to-[#0d0d0f] p-5 shadow-[0_40px_80px_-30px_rgb(0_0_0/.6),inset_0_1px_0_rgb(255_255_255/.12),inset_0_-2px_0_rgb(0_0_0/.6)]">
        {/* top bevel highlight */}
        <div className="pointer-events-none absolute inset-x-8 top-1.5 h-6 rounded-full bg-gradient-to-b from-white/12 to-transparent blur-[2px]" />
        {/* display */}
        <div className="relative rounded-2xl bg-[#0a1410] p-3 shadow-[inset_0_2px_8px_rgb(0_0_0/.8)]">
          <div className="flex items-center justify-between text-[10px] font-medium tracking-widest text-[#5bf0a5]/60">
            <span>KAVACH</span>
            <span className="flex items-center gap-1">
              <span className={cn("size-1.5 rounded-full", online ? "bg-[#5bf0a5]" : "bg-[#ff5f57]")} />
              {online ? "LIVE" : "OFF"}
            </span>
          </div>
          <div className="num mt-1 h-10 overflow-hidden text-right font-mono text-[30px] leading-10 tracking-tight text-[#5bf0a5] [text-shadow:0_0_12px_rgb(91_240_165/.55)]">
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.div key={display} initial={{ y: 30, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -30, opacity: 0 }} transition={{ type: "spring", stiffness: 300, damping: 30 }}>
                {display}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
        {/* grille */}
        <div className="relative mx-auto mt-5 grid size-[148px] place-items-center rounded-full bg-[#141416] shadow-[inset_0_3px_10px_rgb(0_0_0/.9),0_1px_0_rgb(255_255_255/.06)]">
          <motion.svg viewBox="0 0 132 116" className="w-[120px] fill-[#050506]" animate={speaking ? { scale: [1, 1.035, 1] } : { scale: 1 }} transition={speaking ? { repeat: Infinity, duration: 0.35 } : undefined}>
            {holes}
          </motion.svg>
          {speaking && (
            <motion.span className="absolute inset-0 rounded-full border border-[#5bf0a5]/40" initial={{ scale: 1, opacity: 0.7 }} animate={{ scale: 1.25, opacity: 0 }} transition={{ repeat: Infinity, duration: 1.2 }} />
          )}
        </div>
        {/* buttons */}
        <div className="mt-5 flex items-center justify-center gap-3">
          {["−", "●", "+"].map((s) => (
            <span key={s} className="grid h-7 w-11 place-items-center rounded-full bg-gradient-to-b from-[#3a3a3d] to-[#222224] text-[12px] text-white/50 shadow-[inset_0_1px_0_rgb(255_255_255/.1),0_2px_4px_rgb(0_0_0/.5)]">
              {s}
            </span>
          ))}
        </div>
      </div>
      {/* base shadow */}
      <div className="mx-auto mt-3 h-4 w-48 rounded-[50%] bg-black/25 blur-md dark:bg-black/60" />
    </div>
  );
}
