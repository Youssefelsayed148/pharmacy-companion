import { useOn } from "../lib/features";
import { shortDate } from "../lib/format";
import { useForecastCheck, useQuality } from "../lib/queries";
import { s } from "../strings";
import { Card, ErrorBox } from "./Field";

/** Problems in the source data, and how far the sales forecast missed in the past. */
export function StockChecks({ onOpen }: { onOpen: (id: string) => void }) {
  const c = s.stock.checks;
  const on = useOn();
  const q = useQuality();
  const f = useForecastCheck(on("sales")).data;
  if (q.isError) return <ErrorBox message={s.error} onRetry={() => q.refetch()} retryLabel={s.retry} />;
  if (!q.data) return <p role="status" className="text-muted">{s.loading}</p>;
  const found = Object.entries(q.data.issues).filter(([, v]) => v.count > 0);
  const h = q.data.sales_history;
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <h2 className="text-lg font-bold">{c.title}</h2>
        <p className="mt-1 text-sm text-muted">{c.intro}</p>
        {found.length === 0 ? <p className="mt-3 text-sm font-semibold">{c.none}</p> : (
          <ul className="mt-3 divide-y divide-line">
            {found.map(([key, v]) => (
              <li key={key}>
                <details className="py-2.5">
                  <summary className="cursor-pointer text-sm font-semibold">{c.issues[key] ?? key} <span className="tabular-nums text-muted">({v.count})</span></summary>
                  <ul className="mt-2 flex flex-wrap gap-2">
                    {v.items.map((i) => (
                      <li key={i.item_source_id}><button type="button" aria-label={s.stock.openItem(i.name)} onClick={() => onOpen(i.item_source_id)} className="rounded-[10px] border border-line px-3 py-2 text-[13px] font-semibold text-brand hover:bg-surface2">{i.name}</button></li>
                    ))}
                  </ul>
                  {v.count > v.items.length ? <p className="mt-2 text-xs text-muted">{c.more(v.items.length, v.count)}</p> : null}
                </details>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card>
        <h2 className="text-lg font-bold">{c.historyTitle}</h2>
        <p className="mt-1 text-sm">{!h.since ? c.historyNone : !h.enough || h.days_used === null ? c.historyShort(shortDate(h.since), h.needed_days) : c.historyOk(shortDate(h.since), h.days_used)}</p>
        {on("sales") && f ? <>
          <h2 className="mt-5 text-lg font-bold">{c.forecastTitle}</h2>
          {f.available && f.average_error_pct !== undefined && f.naive_error_pct !== undefined ? <>
            <p className="mt-1 text-sm">{c.forecast({ periods: f.periods, ahead: f.ahead_days, average: f.average_error_pct, naive: f.naive_error_pct })}</p>
            <p className="mt-1 text-sm font-semibold">{f.better === "average" ? c.forecastAverage : c.forecastNaive}</p>
          </> : <p className="mt-1 text-sm">{c.forecastNone}</p>}
        </> : null}
      </Card>
    </div>
  );
}
