import { cn } from "./cn";

export function ShieldGlyph({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6", className)} aria-hidden>
      <defs>
        <linearGradient id="dk-g" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--accent)" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0.75" />
        </linearGradient>
      </defs>
      <path d="M12 2.2 4.5 5v6.1c0 4.7 3.2 8.9 7.5 10.7 4.3-1.8 7.5-6 7.5-10.7V5L12 2.2Z" fill="url(#dk-g)" />
      <path d="m8.6 12.2 2.4 2.4 4.6-4.9" fill="none" stroke="#fff" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
      <ShieldGlyph />
      <span>Dukaan Kavach</span>
    </span>
  );
}
