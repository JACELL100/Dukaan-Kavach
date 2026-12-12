"use client";
import { motion } from "framer-motion";
import { spring } from "./motion";
import { cn } from "./cn";

export function Segmented<T extends string>({ value, onChange, options, id }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; id: string }) {
  return (
    <div role="tablist" className="inline-flex max-w-full overflow-x-auto rounded-full bg-surface-2 p-1 no-scrollbar">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={o.value === value} onClick={() => onChange(o.value)} className={cn("relative h-8 shrink-0 rounded-full px-3.5 text-[13px] font-medium transition-colors", o.value === value ? "text-fg" : "text-fg-2 hover:text-fg")}>
          {o.value === value && <motion.span layoutId={`seg-${id}`} transition={spring} className="absolute inset-0 rounded-full bg-surface shadow-card" />}
          <span className="relative">{o.label}</span>
        </button>
      ))}
    </div>
  );
}
