import { dateLocale, numberLocale, s } from "../strings";

/** Money: plain number until a currency is set in settings (never an assumed currency). */
export function money(value: string | number | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined || value === "") return s.noValue;
  const n = Number(value);
  const text = n.toLocaleString(numberLocale(), { maximumFractionDigits: Math.abs(n) >= 1000 ? 0 : 2 });
  return currency ? `${text} ${currency}` : text;
}

export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined) return s.noValue;
  // The left-to-right mark keeps "-5%" and "+5%" in this order inside right-to-left text.
  return `\u200E${value > 0 ? "+" : ""}${Math.round(value)}%`;
}

export function shortDate(iso: string): string {
  return new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString(dateLocale(), { day: "numeric", month: "short" });
}

export function weekdayInitial(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString(dateLocale(), { weekday: "narrow" });
}

export function agoText(seconds: number | null): string {
  if (seconds === null) return s.noValue;
  if (seconds < 60) return s.sync.agoSeconds(Math.max(0, Math.round(seconds)));
  if (seconds < 3600) return s.sync.agoMinutes(Math.round(seconds / 60));
  return s.sync.agoHours(Math.round(seconds / 3600));
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString(dateLocale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function daysSince(iso: string): number {
  const d = new Date(iso + "T00:00:00");
  const now = new Date(); now.setHours(0, 0, 0, 0);
  return Math.round((now.getTime() - d.getTime()) / 86400000);
}

export const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
