import { useState, type FormEvent } from "react";
import { Card, ErrorBox, Field, ghostBtn, primaryBtn } from "../components/Field";
import { StatusChip } from "../components/StatusChip";
import { useAuth } from "../lib/auth";
import { dateTime, money } from "../lib/format";
import { useFinancePost, useSettings, useShiftCurrent, useShifts } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { Shift } from "../lib/types";
import { s } from "../strings";

function Difference({ shift, currency }: { shift: Shift; currency: string | null }) {
  const d = Number(shift.difference);
  const abs = money(Math.abs(d), currency);
  if (d === 0) return <StatusChip tone="ok">{s.closing.balanced}</StatusChip>;
  return d > 0 ? <StatusChip tone="warn">{s.closing.over(abs)}</StatusChip> : <StatusChip tone="danger">{s.closing.short(abs)}</StatusChip>;
}

function OpenForm() {
  const toast = useToast();
  const [float, setFloat] = useState("");
  const open = useFinancePost<{ opening_float: string }>("/shifts/open");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    open.mutate({ opening_float: float || "0" }, { onSuccess: () => toast(s.closing.openedToast), onError: () => toast(s.closing.openFailed) });
  };
  return (
    <Card label={s.closing.openTitle}>
      <h2 className="text-lg font-bold">{s.closing.openTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.closing.openWhy}</p>
      <form onSubmit={submit} className="mt-4 grid max-w-xl gap-4 sm:grid-cols-2">
        <Field id="open-float" label={s.closing.openingFloat} type="number" inputMode="decimal" min="0" step="0.01" value={float} onChange={(e) => setFloat(e.target.value)} />
        <div className="sm:col-span-2"><button type="submit" disabled={open.isPending} className={primaryBtn}>{open.isPending ? s.closing.opening : s.closing.openAction}</button></div>
      </form>
    </Card>
  );
}

function BlindForm({ shift, currency, onClosed }: { shift: Shift; currency: string | null; onClosed: (s: Shift) => void }) {
  const toast = useToast();
  const [counted, setCounted] = useState("");
  const [nonCash, setNonCash] = useState("");
  const [note, setNote] = useState("");
  const close = useFinancePost<{ counted_cash: string; non_cash_total: string; note: string | null }, Shift>(`/shifts/${shift.id}/close`);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    close.mutate({ counted_cash: counted, non_cash_total: nonCash || "0", note: note || null },
      { onSuccess: (r) => { toast(s.closing.closedToast); onClosed(r as Shift); }, onError: () => toast(s.closing.closeFailed) });
  };
  return (
    <Card label={s.closing.blindTitle}>
      <h2 className="text-lg font-bold">{s.closing.openShiftTitle(dateTime(shift.opened_at))}</h2>
      <p className="mt-1 text-sm text-muted">
        {shift.opened_by ? `${s.closing.openedBy(shift.opened_by)} ` : ""}{s.closing.floatLine(money(shift.opening_float, currency))}
      </p>
      <h3 className="mt-5 text-base font-bold">{s.closing.blindTitle}</h3>
      <p className="mt-1 rounded-xl bg-brand-soft p-3 text-sm text-brand">{s.closing.blindNote}</p>
      <form onSubmit={submit} className="mt-4 grid max-w-xl gap-4 sm:grid-cols-2">
        <Field id="count-cash" label={s.closing.countedCash} type="number" inputMode="decimal" min="0" step="0.01" required value={counted} onChange={(e) => setCounted(e.target.value)} />
        <Field id="count-noncash" label={s.closing.nonCash} hint={s.closing.nonCashHint} type="number" inputMode="decimal" min="0" step="0.01" value={nonCash} onChange={(e) => setNonCash(e.target.value)} />
        <Field id="count-note" label={s.closing.note} value={note} onChange={(e) => setNote(e.target.value)} />
        <div className="sm:col-span-2"><button type="submit" disabled={close.isPending || counted === ""} className={primaryBtn}>{close.isPending ? s.closing.submitting : s.closing.submit}</button></div>
      </form>
    </Card>
  );
}

function Result({ shift, currency, onNew }: { shift: Shift; currency: string | null; onNew: () => void }) {
  const d = Number(shift.difference);
  const rows: [string, string][] = [
    [s.closing.resultSales, money(shift.sales_total, currency)], [s.closing.resultFloat, money(shift.opening_float, currency)],
    [s.closing.resultNonCash, money(shift.non_cash_total, currency)], [s.closing.resultExpected, money(shift.expected_cash, currency)],
    [s.closing.resultCounted, money(shift.counted_cash, currency)],
  ];
  return (
    <Card label={s.closing.resultTitle}>
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="text-lg font-bold">{s.closing.resultTitle}</h2>
        <Difference shift={shift} currency={currency} />
      </div>
      <p className="mt-1.5 text-sm text-muted">{d === 0 ? s.closing.whyBalanced : d > 0 ? s.closing.whyOver : s.closing.whyShort}</p>
      {shift.sales_may_be_incomplete ? <p className="mt-3 flex max-w-xl flex-wrap items-center gap-2 text-sm"><StatusChip tone="warn">{s.closing.incompleteChip}</StatusChip><span>{s.closing.incompleteWhy}</span></p> : null}
      <dl className="mt-4 grid max-w-xl grid-cols-2 gap-x-6 gap-y-2 text-[15px]">
        {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="text-end font-bold tabular-nums">{v}</dd></div>)}
      </dl>
      <p className="mt-3 text-xs text-muted">{s.closing.formula}</p>
      <div className="mt-4"><button type="button" onClick={onNew} className={ghostBtn}>{s.closing.startNew}</button></div>
    </Card>
  );
}

export function Closing() {
  const { data: cur, isError, refetch, isLoading } = useShiftCurrent();
  // The shift history is for pharmacists and owners; a cashier only opens and closes the till.
  const { can } = useAuth();
  const showHistory = can("pharmacist");
  const { data: history } = useShifts(showHistory);
  const { data: settings } = useSettings();
  const currency = settings?.currency ?? null;
  const [result, setResult] = useState<Shift | null>(null);
  const shift = cur?.shift ?? null;
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.closing.title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{s.closing.subtitle}</p>
      </div>
      {isError ? <ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} />
        : isLoading ? <p className="text-sm text-muted">{s.loading}</p>
        : shift ? <BlindForm key={shift.id} shift={shift} currency={currency} onClosed={setResult} />
        : result ? <Result shift={result} currency={currency} onNew={() => setResult(null)} />
        : <OpenForm />}
      {showHistory && <Card label={s.closing.historyTitle}>
        <h2 className="text-lg font-bold">{s.closing.historyTitle}</h2>
        {history && history.length === 0 ? <p className="mt-2 text-sm text-muted">{s.closing.historyEmpty}</p> : (
          <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={s.closing.historyCaption}>
            <table className="w-full min-w-[560px] text-start text-sm">
              <caption className="sr-only">{s.closing.historyCaption}</caption>
              <thead><tr className="border-b border-line text-start text-xs font-semibold text-muted">
                <th scope="col" className="py-2 pe-3 text-start font-semibold">{s.closing.cols.closed}</th>
                <th scope="col" className="py-2 pe-3 text-start font-semibold">{s.closing.cols.by}</th>
                <th scope="col" className="py-2 pe-3 text-end font-semibold">{s.closing.cols.sales}</th>
                <th scope="col" className="py-2 pe-3 text-end font-semibold">{s.closing.cols.expected}</th>
                <th scope="col" className="py-2 pe-3 text-end font-semibold">{s.closing.cols.counted}</th>
                <th scope="col" className="py-2 text-end font-semibold">{s.closing.cols.diff}</th>
              </tr></thead>
              <tbody>
                {(history ?? []).map((h) => (
                  <tr key={h.id} className="border-b border-line last:border-0">
                    <th scope="row" className="py-2.5 pe-3 text-start font-semibold">{h.closed_at ? dateTime(h.closed_at) : s.noValue}</th>
                    <td className="py-2.5 pe-3">{h.closed_by || s.closing.unknownPerson}</td>
                    <td className="py-2.5 pe-3 text-end tabular-nums">{money(h.sales_total, currency)}</td>
                    <td className="py-2.5 pe-3 text-end tabular-nums">{money(h.expected_cash, currency)}</td>
                    <td className="py-2.5 pe-3 text-end tabular-nums">{money(h.counted_cash, currency)}</td>
                    <td className="py-2.5"><div className="flex flex-wrap justify-end gap-1.5">{h.sales_may_be_incomplete ? <StatusChip tone="warn">{s.closing.incompleteChip}</StatusChip> : null}<Difference shift={h} currency={currency} /></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {history?.some((h) => h.sales_may_be_incomplete) ? <p className="mt-3 text-[13px] text-muted">{s.closing.incompleteChip}: {s.closing.incompleteWhy}</p> : null}
      </Card>}
    </div>
  );
}
