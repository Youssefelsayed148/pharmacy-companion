import type { InputHTMLAttributes, ReactNode } from "react";

/** A labeled input. The label is a real <label>, the optional hint is linked with aria-describedby. */
export function Field({ label, hint, id, ...rest }: { label: string; hint?: string; id: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[13px] font-semibold">{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined}
        className="min-h-11 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[15px] tabular-nums placeholder:text-muted" {...rest} />
      {hint ? <p id={`${id}-hint`} className="text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

export const primaryBtn = "min-h-11 rounded-xl border-0 bg-brand px-[18px] py-2.5 text-sm font-bold text-onbrand shadow-card disabled:opacity-60";
export const ghostBtn = "min-h-11 rounded-xl border border-line bg-transparent px-4 py-2.5 text-sm font-semibold hover:bg-surface2 disabled:opacity-60";

export function Card({ children, label }: { children: ReactNode; label?: string }) {
  return <section aria-label={label} className="fade-up rounded-[18px] border border-line bg-surface p-5 shadow-card">{children}</section>;
}

export function ErrorBox({ message, onRetry, retryLabel }: { message: string; onRetry: () => void; retryLabel: string }) {
  return (
    <div role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">
      <p>{message}</p>
      <button type="button" onClick={onRetry} className="mt-2 rounded-[10px] border border-line bg-surface px-3.5 py-2 text-[13px] font-semibold text-text">{retryLabel}</button>
    </div>
  );
}

/** Void asks first: the first click shows the question, the second confirms. Nothing is deleted, the row stays marked as voided. */
export function VoidButton({ label, ask, yes, keep, voidText, onConfirm, pending, confirming, setConfirming }: {
  label: string; ask: string; yes: string; keep: string; voidText: string; onConfirm: () => void; pending: boolean;
  confirming: boolean; setConfirming: (v: boolean) => void;
}) {
  if (!confirming) {
    return <button type="button" aria-label={label} onClick={() => setConfirming(true)} className="rounded-lg border border-line px-2.5 py-1.5 text-xs font-semibold hover:bg-surface2">{voidText}</button>;
  }
  return (
    <div role="group" aria-label={label} className="mt-2 rounded-xl bg-danger-bg p-3 text-[13px] text-danger">
      <p>{ask}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" disabled={pending} onClick={onConfirm} className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-bold text-danger disabled:opacity-60">{yes}</button>
        <button type="button" onClick={() => setConfirming(false)} className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-semibold text-text">{keep}</button>
      </div>
    </div>
  );
}
