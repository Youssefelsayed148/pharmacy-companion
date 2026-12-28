import { useMemo, type ReactElement } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { AssistantPanel } from "../components/AssistantPanel";
import { BarChart, type BarDatum } from "../components/BarChart";
import { InsightCard, type InsightAction } from "../components/InsightCard";
import { KpiCard } from "../components/KpiCard";
import { ProgressRing } from "../components/ProgressRing";
import type { Tone } from "../components/StatusChip";
import { money, pct, shortDate, weekdayInitial } from "../lib/format";
import { tomorrowIso, useAlertAction, useAlerts, useCredit, useDues, useKpiHistory, useOrders, useSales, useSettings, useSummary } from "../lib/queries";
import { Link } from "react-router-dom";
import { moneyNav } from "../components/navItems";
import { useAuth } from "../lib/auth";
import { useOn } from "../lib/features";
import { useToast } from "../lib/toast";
import { s } from "../strings";

interface Insight { key: string; impact: number; node: (cur: string | null) => ReactElement }

export function Home() {
  const nav = useNavigate();
  const [, setParams] = useSearchParams();
  const toast = useToast();
  const { data: settings } = useSettings();
  const { data: summary, isError: sumErr } = useSummary();
  const { data: sales } = useSales();
  const { data: kpi } = useKpiHistory();
  // Orders, dues and credit are for pharmacists and owners: a cashier's Home does not ask for them.
  const { can } = useAuth();
  const money_ = can("pharmacist");
  const on = useOn();
  const ordersQ = useOrders(money_ && on("orders"));
  const duesQ = useDues(money_ && on("dues"));
  const creditQ = useCredit(money_ && on("credit"));
  const topQ = useAlerts({ kind: "expiry", limit: 3 });
  const { data: orders } = ordersQ;
  const { data: dues } = duesQ;
  const { data: creditData } = creditQ;
  const { data: top } = topQ;
  // "Nothing needs your attention" may only be said once everything has answered.
  const parts = [ordersQ, duesQ, creditQ, topQ];
  const waiting = !summary || parts.some((q) => q.isLoading);
  const partFailed = parts.some((q) => q.isError);
  const act = useAlertAction();
  const cur = settings?.currency ?? null;
  const hour = new Date().getHours();
  const greet = hour < 12 ? s.home.greetMorning : hour < 18 ? s.home.greetAfternoon : s.home.greetEvening;

  const insights = useMemo<Insight[]>(() => {
    if (!summary) return [];
    const list: Insight[] = [];
    const h = summary.expiring_by_horizon;
    const expired = Number(h["0"].value_at_risk);
    if (h["0"].batches > 0) list.push({
      key: "expired", impact: expired,
      node: (c) => <InsightCard key="expired" tag={s.home.tag.expired} tone="danger" impact={s.home.batchImpact(money(h["0"].value_at_risk, c))}
        title={s.home.expiredTitle(h["0"].batches)} why={s.home.expiredWhy(money(h["0"].value_at_risk, c))}
        actions={[{ label: s.home.expiredAction, primary: true, onClick: () => nav("/expiry?tab=0") }]} />,
    });
    if (h["30"].batches > 0) list.push({
      key: "soon", impact: Number(h["30"].likely_unsold_value ?? 0),
      node: (c) => <InsightCard key="soon" tag={s.home.tag.soon} tone="warn" impact={s.home.soonImpact(money(h["30"].likely_unsold_value, c))}
        title={s.home.soonTitle(h["30"].batches)}
        why={`${h["30"].likely_unsold_value === null ? s.home.soonWhyUnknown(money(h["30"].value_at_risk, c)) : s.home.soonWhy(money(h["30"].value_at_risk, c), money(h["30"].likely_unsold_value, c))}${h["30"].unsold_unknown && h["30"].likely_unsold_value !== null ? ` ${s.home.soonPartial(h["30"].unsold_unknown)}` : ""}`}
        actions={[{ label: s.home.soonAction, primary: true, onClick: () => nav("/expiry?tab=30") }]} />,
    });
    if (money_ && on("orders") && summary.items_below_minimum > 0) {
      const total = (orders ?? []).reduce((a, g) => a + Number(g.est_total), 0);
      list.push({
        key: "order", impact: total,
        node: (c) => <InsightCard key="order" tag={s.home.tag.order} tone="danger" impact={orders ? s.home.orderImpact(money(total, c)) : undefined}
          title={s.home.orderTitle(summary.items_below_minimum)} why={orders ? s.home.orderWhy(orders.length) : ordersQ.isError ? s.error : s.loading}
          actions={[{ label: s.home.orderAction, primary: true, onClick: () => nav("/orders") }]} />,
      });
    }
    if (summary.stockout_risk > 0) list.push({
      key: "stockout", impact: 0,
      node: () => <InsightCard key="stockout" tag={s.home.tag.stockout} tone="warn"
        title={s.home.stockoutTitle(summary.stockout_risk)} why={s.home.stockoutWhy}
        actions={[{ label: money_ && on("orders") ? s.home.orderAction : s.home.stockoutAction, primary: true, onClick: () => nav(money_ && on("orders") ? "/orders" : "/stock") }]} />,
    });
    if (summary.overstock.items > 0) list.push({
      key: "over", impact: Number(summary.overstock.value),
      node: (c) => <InsightCard key="over" tag={s.home.tag.over} tone="neutral" impact={s.home.deadImpact(money(summary.overstock.value, c))}
        title={s.home.overTitle(summary.overstock.items)} why={s.home.overWhy(settings?.overstock_days ?? null)}
        actions={[{ label: s.home.overAction, primary: true, onClick: () => nav("/stock?tab=over") }]} />,
    });
    if (summary.dead_stock.items > 0) list.push({
      key: "dead", impact: Number(summary.dead_stock.value),
      node: (c) => <InsightCard key="dead" tag={s.home.tag.dead} tone="neutral" impact={s.home.deadImpact(money(summary.dead_stock.value, c))}
        title={s.home.deadTitle(summary.dead_stock.items)} why={s.home.deadWhy}
        actions={[{ label: s.home.deadAction, primary: true, onClick: () => nav("/stock?tab=dead") }]} />,
    });
    if (dues && Number(dues.total_overdue) > 0) list.push({
      key: "dues", impact: Number(dues.total_overdue),
      node: (c) => <InsightCard key="dues" tag={s.home.tag.dues} tone="danger" impact={s.home.duesImpact(money(dues.total_due, c))}
        title={s.home.duesTitle(money(dues.total_overdue, c))} why={s.home.duesWhy(dues.suppliers.filter((x) => Number(x.overdue) > 0).length)}
        actions={[{ label: s.home.duesAction, primary: true, onClick: () => nav("/dues") }]} />,
    });
    if (creditData && Number(creditData.total_owed) > 0) list.push({
      key: "credit", impact: Number(creditData.total_owed),
      node: (c) => <InsightCard key="credit" tag={s.home.tag.credit} tone="warn" impact={s.home.creditImpact(creditData.customers.filter((x) => Number(x.balance) > 0).length)}
        title={s.home.creditTitle(money(creditData.total_owed, c))} why={s.home.creditWhy}
        actions={[{ label: s.home.creditAction, primary: true, onClick: () => nav("/credit") }]} />,
    });
    return list.sort((a, b) => b.impact - a.impact);
  }, [summary, orders, ordersQ.isError, dues, creditData, nav, money_]);

  const batchCards = (top ?? []).map((a) => {
    const p = a.payload as { days_left: number; quantity: number; likely_unsold_units: number; batch_no: string | null; item_name?: string };
    const actions: InsightAction[] = [
      { label: s.home.openItem, primary: true, onClick: () => setParams({ item: a.item_source_id }) },
      ...(money_ ? [
      { label: s.snooze, onClick: () => act.mutate({ id: a.id, action: "postponed", snoozed_until: tomorrowIso() }, { onSuccess: () => toast(s.home.snoozeToast) }) },
      { label: s.markDone, onClick: () => act.mutate({ id: a.id, action: "done" }, { onSuccess: () => toast(s.home.doneToast) }) },
      ] : []),
    ];
    return (
      <InsightCard key={`b${a.id}`} tag={a.horizon === 0 ? s.home.tag.expired : s.home.tag.soon} tone={a.horizon === 0 ? "danger" : "warn"}
        impact={s.home.batchImpact(money(a.value_at_risk, cur))}
        title={s.home.batchTitle(p.item_name ?? `#${a.item_source_id}`, p.batch_no)}
        why={s.home.batchWhy(p.days_left, p.quantity, p.likely_unsold_units)} actions={actions} />
    );
  });

  const openCount = insights.length + batchCards.length;
  const series = (sales?.series ?? []);
  // A cashier with an open shift does not see today's sales, so the cash count stays blind.
  const hidden = sales?.today.total === null;
  const bars: BarDatum[] = series.map((d, i) => ({
    key: shortDate(d.date), axis: weekdayInitial(d.date), value: d.total === null ? null : Number(d.total), highlight: i === series.length - 1,
    text: d.total === null ? s.home.salesHidden : money(d.total, cur),
  }));
  const horizons = summary ? (["0", "30", "60", "90"] as const).map((k) => ({ k, v: Number(summary.expiring_by_horizon[k].value_at_risk ?? 0), known: summary.expiring_by_horizon[k].value_at_risk !== null })) : [];
  const maxH = Math.max(1, ...horizons.map((x) => x.v));
  const hist = (rows?: { value: string }[]) => (rows ?? []).map((r) => Number(r.value));
  const change = sales?.change_pct ?? null;
  const salesTone: Tone = change === null ? "neutral" : change >= 0 ? "ok" : "warn";
  const expBatches = summary ? Object.values(summary.expiring_by_horizon).reduce((a, x) => a + x.batches, 0) : 0;

  if (sumErr) return <p role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">{s.error}</p>;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-6">
      <div>
        <h1 className="text-[30px] font-extrabold tracking-tight">{greet}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{waiting ? s.loading : openCount ? s.home.headline(openCount) : partFailed ? s.error : s.home.headlineEmpty}</p>
      </div>

      <section aria-label="KPIs" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {on("sales") ? <KpiCard label={s.home.kpiSales} value={hidden ? s.home.salesHidden : money(sales?.today.total, cur)} tone={salesTone} onClick={() => nav(hidden ? "/closing" : "/report")}
          delta={!sales ? undefined : hidden ? s.home.salesHiddenDelta : change === null ? s.home.noLastWeek : s.home.vsLastWeek(pct(change))} series={series.flatMap((d) => (d.total === null ? [] : [Number(d.total)]))} sparkLabel={s.home.spark(s.home.kpiSales)} /> : null}
        {on("expiry") ? <KpiCard label={s.home.kpiExpiring} value={money(summary?.expiring_value, cur)} tone="warn" onClick={() => nav("/expiry")}
          delta={summary ? s.home.kpiExpiringDelta(expBatches) : undefined} series={hist(kpi?.expiring_value)} sparkLabel={s.home.spark(s.home.kpiExpiring)} /> : null}
        {on("shortage") ? <KpiCard label={s.home.kpiBelowMin} value={summary ? String(summary.items_below_minimum) : s.noValue} tone="danger" onClick={() => nav(money_ ? "/orders" : "/stock")}
          delta={!money_ ? s.home.kpiBelowMinCashier : orders ? s.home.kpiBelowMinDelta(orders.length) : undefined} series={hist(kpi?.items_below_minimum)} sparkLabel={s.home.spark(s.home.kpiBelowMin)} /> : null}
        {on("dead_stock") ? <KpiCard label={s.home.kpiDead} value={summary?.dead_stock.known === false ? s.report.period.unknown : money(summary?.dead_stock.value, cur)} tone="neutral" onClick={() => nav("/stock?tab=dead")}
          delta={summary?.dead_stock.known === false ? s.home.kpiDeadUnknown(summary.dead_stock.needed_days) : summary ? s.home.kpiDeadDelta(summary.dead_stock.items) : undefined} series={hist(kpi?.dead_stock_value)} sparkLabel={s.home.spark(s.home.kpiDead)} /> : null}
      </section>

      <div className="flex flex-col gap-6 xl:flex-row">
        <div className="flex min-w-0 flex-1 flex-col gap-6">
          <section aria-labelledby="attention-h" className="flex flex-col gap-3.5">
            <div className="flex items-center gap-2.5">
              <h2 id="attention-h" className="text-xl font-bold">{s.home.attention}</h2>
              {waiting ? null : <span className="rounded-full bg-brand-soft px-2.5 py-1 text-xs font-bold text-brand">{s.home.openCount(openCount)}</span>}
            </div>
            {insights.map((i) => i.node(cur))}
            {batchCards}
          </section>

          <div className="flex flex-wrap gap-4">
            {on("sales") ? <section className="min-w-[280px] flex-1 basis-72 rounded-[18px] border border-line bg-surface p-5 shadow-card">
              <h2 className="text-base font-bold">{s.home.salesChart}</h2>
              <div className="mt-3"><BarChart data={bars} caption={s.home.salesChart} columnLabel={s.home.salesColumn} valueLabel={s.home.salesValue} /></div>
              <p className="mt-2.5 text-[13px] text-muted">{hidden ? s.home.salesHiddenNote : s.home.salesChartNote}</p>
            </section> : null}
            <section className="flex min-w-[280px] flex-1 basis-72 flex-col gap-3.5 rounded-[18px] border border-line bg-surface p-5 shadow-card">
              <h2 className="text-base font-bold">{s.home.horizons}</h2>
              {horizons.map((x) => (
                <div key={x.k}>
                  <div className="mb-1.5 flex justify-between text-[13px]"><span className="font-semibold">{s.home.horizonLabel[x.k]}</span><span className="tabular-nums">{x.known ? money(x.v, cur) : s.report.period.unknown}</span></div>
                  <div className="h-2.5 rounded-full bg-surface2"><div className="h-full rounded-full bg-brand" style={{ width: `${(x.v / maxH) * 100}%`, transition: "width .8s ease" }} /></div>
                </div>
              ))}
              <div className="mt-1 flex items-center gap-3.5 border-t border-line pt-3.5">
                {sales?.target_pct != null ? (
                  <>
                    <ProgressRing pct={sales.target_pct} label={s.home.ringLabel(sales.target_pct)} />
                    <div><div className="text-[22px] font-extrabold">{s.home.ring(sales.target_pct)}</div><div className="text-[13px] text-muted">{s.home.ringCaption}</div></div>
                  </>
                ) : <p className="text-[13px] text-muted">{hidden ? s.home.salesHiddenNote : s.home.targetUnset}</p>}
              </div>
            </section>
          </div>
        </div>
        {on("assistant") ? <AssistantPanel className="hidden xl:flex xl:w-[380px] xl:shrink-0 xl:self-start" /> : null}
      </div>

      <nav aria-label={s.moreTitle} className="rounded-[18px] border border-line bg-surface p-5 shadow-card md:hidden">
        <h2 className="text-base font-bold">{s.moreTitle}</h2>
        <ul className="mt-2 divide-y divide-line">
          {[{ to: "/stock", label: s.nav.stock, min: "cashier" as const, feature: undefined }, { to: "/report", label: s.nav.report, min: "pharmacist" as const, feature: "reports" as const }, ...moneyNav()].filter((n) => can(n.min) && on(n.feature)).map((n) => (
            <li key={n.to}><Link to={n.to} className="flex min-h-11 items-center py-2.5 text-[15px] font-semibold text-brand">{n.label}</Link></li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
