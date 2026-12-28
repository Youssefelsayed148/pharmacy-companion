import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { dateTime, money, pct, shortDate, todayIso, weekdayInitial } from "../lib/format";
import { usePeriodReport } from "../lib/queries";
import type { ExposurePart, Money, PeriodReport as Data, PeriodUnusual, ReportPeriod } from "../lib/types";
import { s } from "../strings";
import { BarChart, type BarDatum } from "./BarChart";
import { Card, ErrorBox } from "./Field";
import { StatusChip } from "./StatusChip";

function Fact({ label, value, note, big }: { label: string; value: string; note?: string; big?: boolean }) {
  return (
    <div>
      <dt className="text-[13px] font-semibold text-muted">{label}</dt>
      <dd className={`mt-1 font-bold tabular-nums ${big ? "text-[28px] tracking-tight" : "text-xl"}`}>{value}</dd>
      {note ? <dd className="mt-0.5 text-xs text-muted">{note}</dd> : null}
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return <Card label={title}><h2 className="text-lg font-bold">{title}</h2>{children}</Card>;
}

const facts = "mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3";
const note = "mt-3 text-[13px] text-muted";

function unusualText(u: PeriodUnusual, currency: string | null) {
  const t = s.report.period.unusual;
  if (u.kind === "sales_change") return { what: t.salesWhat(Math.round(Math.abs(u.pct)), u.pct > 0), why: t.salesWhy, action: t.salesAction, to: "/report" };
  if (u.kind === "returns") return { what: t.returnsWhat(u.pct), why: t.returnsWhy, action: t.returnsAction, to: "/report" };
  return { what: t.cashWhat(money(u.amount, currency)), why: t.cashWhy, action: t.cashAction, to: "/closing" };
}

/** Why there is no percentage, or null when there is one. */
function noChangeReason(d: Data): string | null {
  const t = s.report.period;
  if (d.previous.net === null) return t.beforeUnknown;
  if (d.previous.change_pct !== null) return null;
  return Number(d.previous.net) > 0 ? t.beforeOtherLength : t.beforeNoSales;
}

function Figures({ d }: { d: Data }) {
  const t = s.report.period;
  const cur = d.currency;
  const val = (v: Money | null) => (v === null ? t.unknown : money(v, cur));
  // The server sends 0 for days it has not read yet. Those are unknown, not days without sales.
  const readDay = d.data_until?.slice(0, 10) ?? null;
  const nothingRead = d.sales.invoices === 0 && (readDay === null || readDay < d.from);
  const bars: BarDatum[] = d.series.map((x) => {
    const unread = Number(x.total) === 0 && (readDay === null || x.date > readDay);
    const day = Number(x.date.slice(8));
    const axis = d.period === "week" ? weekdayInitial(x.date) : day === 1 || day % 5 === 0 ? String(day) : "";
    return { key: shortDate(x.date), axis, value: unread ? null : Number(x.total), text: unread ? t.unknown : money(x.total, cur) };
  });
  const noChange = noChangeReason(d);
  const { margin, cash, exposure, balances } = d;
  const part = (p: ExposurePart, count: string) => `${count}${p.without_cost > 0 ? `. ${t.withoutCost(p.without_cost)}` : ""}`;
  const hasBalances = balances.customers_owe !== null || balances.owed_to_suppliers !== null;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <p className="font-bold">{t.covers(shortDate(d.from), shortDate(d.to))}</p>
        <p className="mt-1 text-sm text-muted">{d.data_until ? t.readUntil(dateTime(d.data_until)) : t.neverRead}</p>
      </div>
      {d.incomplete ? (
        <div role="status" className="rounded-xl bg-warn-bg p-4 text-warn">
          <p className="font-bold">{t.incompleteTitle}</p>
          <p className="mt-1 text-sm">{t.incompleteWhy}</p>
        </div>
      ) : null}

      <Block title={t.salesTitle}>
        <dl className={facts}>
          <Fact big label={t.net} value={nothingRead ? t.unknown : money(d.sales.net, cur)} />
          <Fact label={t.returns} value={nothingRead ? t.unknown : money(d.sales.returns, cur)} note={d.sales.returns_pct === null ? undefined : t.returnsShare(d.sales.returns_pct)} />
          <Fact label={s.report.invoices} value={nothingRead ? t.unknown : String(d.sales.invoices)} />
        </dl>
        <div className="mt-4 border-t border-line pt-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <StatusChip tone={noChange || nothingRead || d.incomplete ? "neutral" : d.previous.change_pct! >= 0 ? "ok" : "warn"}>
              {noChange || nothingRead ? t.changeUnknown : t.change(pct(d.previous.change_pct))}
            </StatusChip>
            <span className="text-sm text-muted">{t.before(shortDate(d.previous.from), shortDate(d.previous.to), val(d.previous.net))}</span>
          </div>
          {noChange ? <p className="mt-2 text-[13px] text-muted">{noChange}</p>
            : d.incomplete ? <p className="mt-2 text-[13px] text-muted">{t.changeIncomplete}</p>
            : d.to === todayIso() ? <p className="mt-2 text-[13px] text-muted">{t.changeRunning}</p> : null}
        </div>
        <h3 className="mt-5 text-base font-bold">{t.daily}</h3>
        <div className="mt-3"><BarChart data={bars} caption={t.daily} columnLabel={s.home.salesColumn} valueLabel={t.net} /></div>
        {bars.some((b) => b.value === null) ? <p className="mt-2 text-[13px] text-muted">{t.unreadDays}</p> : null}
        {d.target ? <p className="mt-4 border-t border-line pt-4 text-sm"><strong>{t.target}:</strong> {money(d.target.amount, cur)}. {nothingRead ? t.targetUnknown : t.targetReached(d.target.pct)}</p> : null}
      </Block>

      {d.unusual.length > 0 ? (
        <Block title={t.unusual.title}>
          <p className="mt-1 text-sm text-muted">{t.unusual.intro}</p>
          <ul className="mt-3 divide-y divide-line">
            {d.unusual.map((u) => {
              const x = unusualText(u, cur);
              return (
                <li key={u.kind} className="py-3 first:pt-0 last:pb-0">
                  <h3 className="font-semibold">{x.what}</h3>
                  <p className="mt-1 text-sm text-muted">{x.why}</p>
                  <Link to={x.to} className="mt-1.5 inline-block text-[13px] font-bold text-brand hover:underline">{x.action}</Link>
                </li>
              );
            })}
          </ul>
        </Block>
      ) : null}

      <Block title={t.marginTitle}>
        {margin ? <>
          <dl className={facts}>
            <Fact big label={t.margin} value={val(margin.amount)} note={margin.pct === null ? undefined : t.marginPct(margin.pct)} />
            <Fact label={t.coverage} value={`${margin.sales_with_cost_pct}%`} />
          </dl>
          {margin.amount === null ? <p className="mt-3 text-sm">{margin.sales_with_cost_pct < margin.needed_pct ? t.marginLow(margin.needed_pct) : t.marginNoSales}</p> : null}
        </> : <p className="mt-3 text-sm">{t.marginNone}</p>}
        <p className={note}>{t.marginNote}</p>
      </Block>

      <Block title={t.purchasesTitle}>
        <dl className={facts}>
          <Fact label={t.purchases} value={nothingRead && Number(d.purchases) === 0 ? t.unknown : val(d.purchases)} />
          {d.period === "month" ? <Fact label={t.budget} value={d.purchase_budget === null ? t.budgetUnset : money(d.purchase_budget, cur)} note={d.purchase_budget === null ? undefined : t.budgetNote} /> : null}
        </dl>
      </Block>

      {cash ? (
        <Block title={t.cashTitle}>
          {cash.shifts === 0 ? <p className="mt-3 text-sm">{t.cashNone}</p> : <>
            <dl className={facts}>
              <Fact label={t.cashShort} value={money(cash.short, cur)} />
              <Fact label={t.cashOver} value={money(cash.over, cur)} />
              <Fact label={t.cashShifts} value={String(cash.shifts)} />
            </dl>
            {cash.shifts_with_late_data > 0 ? <p className="mt-3 rounded-xl bg-warn-bg p-3 text-sm text-warn">{t.cashLate(cash.shifts_with_late_data)}</p> : null}
          </>}
        </Block>
      ) : null}

      {exposure ? (
        <Block title={t.stockTitle}>
          <dl className={facts}>
            <Fact big label={t.stockValue} value={val(exposure.stock_value)} note={exposure.batches_without_cost > 0 ? t.withoutCost(exposure.batches_without_cost) : undefined} />
            {exposure.expiry ? <Fact label={t.stockExpiry} value={val(exposure.expiry.value)} note={part(exposure.expiry, s.batches(exposure.expiry.count))} /> : null}
            {exposure.dead_stock ? <Fact label={t.stockDead} value={val(exposure.dead_stock.value)} note={part(exposure.dead_stock, s.items(exposure.dead_stock.count))} /> : null}
            {exposure.overstock ? <Fact label={t.stockOver} value={val(exposure.overstock.value)} note={part(exposure.overstock, s.items(exposure.overstock.count))} /> : null}
          </dl>
          <p className={note}>{t.stockNote}</p>
        </Block>
      ) : null}

      {hasBalances ? (
        <Block title={t.balancesTitle}>
          <p className="mt-1 text-sm text-muted">{t.balancesNote}</p>
          <dl className={facts}>
            {balances.customers_owe !== null ? <Fact label={t.customersOwe} value={money(balances.customers_owe, cur)} /> : null}
            {balances.owed_to_suppliers !== null ? <Fact label={t.owedSuppliers} value={money(balances.owed_to_suppliers, cur)}
              note={balances.overdue_to_suppliers === null ? undefined : t.overdueSuppliers(money(balances.overdue_to_suppliers, cur))} /> : null}
          </dl>
        </Block>
      ) : null}
    </div>
  );
}

/** Weekly or monthly summary. A figure the server does not know is shown as unknown, never as 0. */
export function PeriodReport({ period, date }: { period: ReportPeriod; date: string }) {
  const { data, isError, refetch } = usePeriodReport(period, date);
  if (isError) return <ErrorBox message={s.report.error} onRetry={() => refetch()} retryLabel={s.retry} />;
  if (!data) return <p role="status" className="text-muted">{s.report.loading}</p>;
  return <Figures d={data} />;
}
