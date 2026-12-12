export const rupees = (paise: number | null | undefined, opts: { compact?: boolean; decimals?: number } = {}) => {
  if (paise == null || Number.isNaN(paise)) return "—";
  const r = paise / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    notation: opts.compact ? "compact" : "standard",
    maximumFractionDigits: opts.decimals ?? (opts.compact ? 1 : 0),
  }).format(r);
};

export const num = (n: number | null | undefined, digits = 0) =>
  n == null || Number.isNaN(n) ? "—" : new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(n);

export const pct = (ratio: number | null | undefined, digits = 0) =>
  ratio == null || Number.isNaN(ratio) ? "—" : `${(ratio * 100).toFixed(digits)}%`;

export const istDate = (iso: string | null | undefined, withTime = false) => {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00+05:30` : iso);
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: withTime ? undefined : "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(d);
};

export const istHour = (iso: string) =>
  new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", hour12: false }).format(new Date(iso));

export const short = (s: string | null | undefined, n = 6) => (!s ? "—" : s.length <= n * 2 + 1 ? s : `${s.slice(0, n)}…${s.slice(-n)}`);
