import { useId } from "react";

/** Quantity stepper: labeled number input with real minus and plus buttons. */
export function QuantityStepper({ value, onChange, label, decreaseLabel, increaseLabel, min = 0 }: {
  value: number; onChange: (n: number) => void; label: string; decreaseLabel: string; increaseLabel: string; min?: number;
}) {
  const id = useId();
  const btn = "grid size-9 place-items-center rounded-lg border border-line bg-surface text-base font-bold hover:bg-surface2";
  return (
    <div className="inline-flex items-center gap-1.5">
      <label htmlFor={id} className="sr-only">{label}</label>
      <button type="button" className={btn} aria-label={decreaseLabel} onClick={() => onChange(Math.max(min, value - 1))}>-</button>
      <input
        id={id} type="number" inputMode="numeric" min={min} value={value}
        onChange={(e) => onChange(Math.max(min, Math.floor(Number(e.target.value) || 0)))}
        className="h-9 w-16 rounded-lg border border-line bg-surface2 text-center text-sm font-semibold tabular-nums"
      />
      <button type="button" className={btn} aria-label={increaseLabel} onClick={() => onChange(value + 1)}>+</button>
    </div>
  );
}
