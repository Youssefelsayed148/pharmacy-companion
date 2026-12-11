import type { ReactNode } from "react";
import { StatusChip, type Tone } from "./StatusChip";

export interface InsightAction { label: string; onClick: () => void; primary?: boolean; disabled?: boolean }
interface Props { tag: string; tone: Tone; impact?: string; title: string; why: ReactNode; actions: InsightAction[] }

/** Every insight shows what is wrong (title), why (why) and at least one action. */
export function InsightCard({ tag, tone, impact, title, why, actions }: Props) {
  return (
    <article className="fade-up rounded-[18px] border border-line bg-surface p-5 shadow-card">
      <div className="flex flex-wrap items-center gap-2.5">
        <StatusChip tone={tone}>{tag}</StatusChip>
        {impact ? <span className="text-[13px] font-semibold text-muted">{impact}</span> : null}
      </div>
      <h3 className="mt-2.5 text-[17px] font-bold">{title}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-muted">{why}</p>
      <div className="mt-3.5 flex flex-wrap gap-2">
        {actions.map((a) => (
          <button
            key={a.label} type="button" onClick={a.onClick} disabled={a.disabled}
            className={a.primary
              ? "rounded-[10px] border-0 bg-brand px-4 py-2.5 text-[13px] font-bold text-onbrand disabled:opacity-60"
              : "rounded-[10px] border border-line bg-transparent px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2 disabled:opacity-60"}
          >{a.label}</button>
        ))}
      </div>
    </article>
  );
}
