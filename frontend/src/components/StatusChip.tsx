import type { ReactNode } from "react";

export type Tone = "ok" | "warn" | "danger" | "brand" | "neutral";
const TONES: Record<Tone, string> = {
  ok: "bg-ok-bg text-ok",
  warn: "bg-warn-bg text-warn",
  danger: "bg-danger-bg text-danger",
  brand: "bg-brand-soft text-brand",
  neutral: "bg-surface2 text-muted",
};

/** Color is never the only signal: a chip always carries text. */
export function StatusChip({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`inline-flex items-center rounded-md px-2 py-1 text-xs font-semibold ${TONES[tone]}`}>{children}</span>;
}
