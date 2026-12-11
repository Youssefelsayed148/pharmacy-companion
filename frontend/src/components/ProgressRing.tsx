export function ProgressRing({ pct, size = 84, label }: { pct: number; size?: number; label: string }) {
  const r = 42, c = 2 * Math.PI * r, shown = Math.min(100, Math.max(0, pct));
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label={label} className="-rotate-90">
      <circle cx="50" cy="50" r={r} fill="none" strokeWidth="10" className="ring-track" />
      <circle cx="50" cy="50" r={r} fill="none" strokeWidth="10" strokeLinecap="round" className="ring-value"
        strokeDasharray={c} strokeDashoffset={c - (c * shown) / 100} style={{ transition: "stroke-dashoffset .8s ease" }} />
    </svg>
  );
}
