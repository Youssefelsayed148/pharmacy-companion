import { Sparkline } from "./Sparkline";
import { StatusChip, type Tone } from "./StatusChip";

interface Props {
  label: string; value: string; delta?: string; tone?: Tone; series?: number[]; sparkLabel: string; onClick: () => void;
}

export function KpiCard({ label, value, delta, tone = "neutral", series = [], sparkLabel, onClick }: Props) {
  return (
    <button type="button" onClick={onClick} className="lift fade-up flex flex-col gap-1.5 rounded-[18px] border border-line bg-surface p-[18px] text-start shadow-card">
      <span className="flex items-center justify-between gap-2 text-[13px] font-semibold text-muted">
        {label}
        {delta ? <StatusChip tone={tone}>{delta}</StatusChip> : null}
      </span>
      <span key={value} className="fade-up text-[28px] font-extrabold tracking-tight tabular-nums">{value}</span>
      <Sparkline values={series} label={sparkLabel} />
    </button>
  );
}
