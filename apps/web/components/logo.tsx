import { useId } from "react";
import { cn } from "./cn";

/**
 * Dukaan Kavach mark: a brushed-chrome shield ("kavach") whose negative space carves a "K",
 * the K's lower leg sweeping out of the shield like a shop shutter lifting.
 */
export function ShieldGlyph({ className }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="0 0 40 40" className={cn("size-7", className)} aria-hidden>
      <defs>
        <linearGradient id={`m${id}`} x1="0.15" y1="0" x2="0.85" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.38" stopColor="#c9ccd4" />
          <stop offset="0.55" stopColor="#7c7f88" />
          <stop offset="0.78" stopColor="#e6e8ee" />
          <stop offset="1" stopColor="#9a9ea8" />
        </linearGradient>
        <linearGradient id={`h${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0.9" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <mask id={`k${id}`}>
          <path d="M20 2.5c5 2.6 10.2 3.9 15.5 4v12.2c0 9.3-6.3 16.2-15.5 18.8C10.8 34.9 4.5 28 4.5 18.7V6.5C9.8 6.4 15 5.1 20 2.5Z" fill="#fff" />
          {/* negative-space K */}
          <path d="M14.2 11.2v16.4" stroke="#000" strokeWidth="3.6" strokeLinecap="round" />
          <path d="M26.6 10.8 16.6 19.6l11.2 9.6" fill="none" stroke="#000" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
        </mask>
      </defs>
      <rect width="40" height="40" fill={`url(#m${id})`} mask={`url(#k${id})`} />
      <path d="M20 4.3c4.6 2.3 9.3 3.5 14 3.7" fill="none" stroke={`url(#h${id})`} strokeWidth="0.9" strokeLinecap="round" />
    </svg>
  );
}

/** Stacked wordmark: DUKAAN (tracked caps) over Kavach (chrome). */
export function Wordmark({ className, compact }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <ShieldGlyph />
      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="text-[9px] font-semibold uppercase tracking-[0.42em] text-fg-2">Dukaan</span>
          <span className="text-metal -mt-[1px] text-[19px] font-semibold tracking-[-0.03em]">Kavach</span>
        </span>
      )}
    </span>
  );
}
