import { s } from "../strings/en";

/** Money: plain number until a currency is set in settings (never an assumed currency). */
export function money(value: string | number | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined || value === "") return s.noValue;
  const n = Number(value);
  const text = n.toLocaleString(undefined, { maximumFractionDigits: Math.abs(n) >= 1000 ? 0 : 2 });
  return currency ? `${text} ${currency}` : text;
}

export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined) return s.noValue;
  return `${value > 0 ? "+" : ""}${Math.round(value)}%`;
}

export function shortDate(iso: string): string {
  return new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function weekdayInitial(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString(undefined, { weekday: "narrow" });
}

export function agoText(seconds: number | null): string {
  if (seconds === null) return s.noValue;
  if (seconds < 60) return s.sync.agoSeconds(Math.max(0, Math.round(seconds)));
  if (seconds < 3600) return s.sync.agoMinutes(Math.round(seconds / 60));
  return s.sync.agoHours(Math.round(seconds / 3600));
}
