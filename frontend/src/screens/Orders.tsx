import { useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { QuantityStepper } from "../components/QuantityStepper";
import { OrderBudgetCard, OrderHistory, SupplierRuleForm } from "../components/OrderExtras";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { StatusChip } from "../components/StatusChip";
import { apiUrl } from "../lib/api";
import { money, shortDate } from "../lib/format";
import { useOrders, useRefreshOrders, useSettings } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { OrderGroup, OrderLine } from "../lib/types";
import { s } from "../strings";

/** An edit is only valid while the suggestion it was made against is unchanged; otherwise the new suggestion wins. */
type Edits = Record<number, { base: number; qty: number }>;
const qtyOf = (l: OrderLine, edits: Edits) => (edits[l.alert_id]?.base === l.suggested_qty ? edits[l.alert_id].qty : l.suggested_qty);

function OrderCard({ group, currency }: { group: OrderGroup; currency: string | null }) {
  const [, setParams] = useSearchParams();
  const toast = useToast();
  const refresh = useRefreshOrders();
  const request = useRef({ body: "", id: "" });
  const [edits, setEdits] = useState<Edits>({});
  const [pending, setPending] = useState(false);
  const name = group.supplier_source_id ? group.supplier_name : s.orders.noSupplier;
  const qty = (l: OrderLine) => qtyOf(l, edits);
  const costed = group.lines.filter((l) => l.est_unit_cost !== null);
  const total = costed.reduce((a, l) => a + qty(l) * Number(l.est_unit_cost), 0);
  const noCost = group.lines.length - costed.length;
  const openItem = (id: string) => setParams((prev) => { const n = new URLSearchParams(prev); n.set("item", id); return n; });

  const approve = async (format: "csv" | "xlsx") => {
    setPending(true);
    const order = {
      supplier_source_id: group.supplier_source_id,
      lines: group.lines.filter((l) => qty(l) > 0).map((l) => ({ item_source_id: l.item_source_id, qty: qty(l), est_unit_cost: l.est_unit_cost, on_order_qty: l.on_order_qty })),
    };
    // The same order sent again (lost answer, double click) keeps its id, so the server records it once.
    const body = JSON.stringify(order);
    if (request.current.body !== body) request.current = { body, id: newId() };
    try {
      const res = await fetch(apiUrl(`/orders/approve?format=${format}`), {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ ...order, request_id: request.current.id }),
      });
      if (res.status === 401) window.dispatchEvent(new Event("companion:unauthorized"));
      if (res.status === 403) window.dispatchEvent(new Event("companion:forbidden"));
      if (res.status === 409) { toast(s.orders.changed); refresh(); return; }
      if (!res.ok) throw new Error(String(res.status));
      const draftId = res.headers.get("X-Order-Draft-Id");
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      const fileName = s.orders.csvName(name, new Date().toISOString().slice(0, 10));
      a.download = format === "xlsx" ? fileName.replace(/\.csv$/, ".xlsx") : fileName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast(s.orders.approved(draftId));
      request.current = { body: "", id: "" };
      setEdits({});
      refresh();
    } catch {
      toast(s.orders.approveFailed);
    } finally {
      setPending(false);
    }
  };

  const anyQty = group.lines.some((l) => qty(l) > 0);
  return (
    <section aria-label={s.orders.supplierLabel(name)} className="fade-up rounded-[18px] border border-line bg-surface p-5 shadow-card">
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="text-lg font-bold">{name}</h2>
        <StatusChip tone="brand">{s.orders.itemsChip(group.lines.length)}</StatusChip>
      </div>
      <ul className="mt-3 divide-y divide-line">
        {group.lines.map((l) => (
          <li key={l.alert_id} className="py-3.5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <button type="button" onClick={() => openItem(l.item_source_id)} aria-label={s.orders.openItemLabel(l.item_name)}
                  className="text-start text-[15px] font-bold text-brand hover:underline">{l.item_name}</button>
                <p className="mt-0.5 text-[13px] text-muted">{s.orders.inStock(l.stock, l.min_qty)}{l.days_of_cover === null ? "" : ` · ${s.orders.lasts(l.days_of_cover)}`}{l.expired_qty ? ` · ${s.expiredNotCounted(l.expired_qty)}` : ""}</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {l.reason === "stockout_risk" ? <StatusChip tone="warn">{s.orders.runningOut}</StatusChip> : null}
                  {l.on_order_qty > 0 ? <StatusChip tone="brand">{s.orders.onOrder(l.on_order_qty)}</StatusChip> : null}
                  {l.over_budget ? <StatusChip tone="danger">{s.orders.overBudget}</StatusChip> : null}
                </div>
              </div>
              <div className="flex items-center gap-4">
                <QuantityStepper value={qty(l)} label={s.orders.quantityLabel(l.item_name)}
                  decreaseLabel={s.orders.decrease(l.item_name)} increaseLabel={s.orders.increase(l.item_name)}
                  onChange={(n) => setEdits((p) => ({ ...p, [l.alert_id]: { base: l.suggested_qty, qty: n } }))} />
                <div className="min-w-24 text-end">
                  <div className="text-xs font-semibold text-muted">{s.orders.lineTotal}</div>
                  <div className="text-[15px] font-bold tabular-nums">{l.est_unit_cost === null ? s.noValue : money(qty(l) * Number(l.est_unit_cost), currency)}</div>
                </div>
              </div>
            </div>
            <details className="mt-2 text-[13px]">
              <summary className="cursor-pointer font-semibold text-muted hover:text-text">{s.orders.explain}</summary>
              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 rounded-xl bg-surface2 p-3 sm:grid-cols-4">
                <Fact label={s.orders.explainRows.stock} value={String(l.stock)} />
                <Fact label={s.orders.explainRows.min} value={String(l.min_qty)} />
                <Fact label={l.window_days === null ? s.orders.explainRows.soldUnknown : s.orders.explainRows.sold(l.window_days)} value={String(l.units_sold_in_window ?? s.noValue)} />
                <Fact label={s.orders.explainRows.rate} value={l.daily_rate === null ? s.noValue : s.orders.perDay(l.daily_rate)} />
                <Fact label={s.orders.explainRows.onOrder} value={String(l.on_order_qty)} />
                <Fact label={s.orders.explainRows.needed} value={String(l.needed_qty)} />
                {l.pack_size ? <Fact label={s.orders.explainRows.pack} value={String(l.pack_size)} /> : null}
                {l.min_order_qty ? <Fact label={s.orders.explainRows.smallest} value={String(l.min_order_qty)} /> : null}
                <Fact label={s.orders.explainRows.lead} value={String(l.lead_time_days)} />
                <Fact label={s.orders.explainRows.cover} value={String(l.cover_days)} />
                <Fact label={s.orders.explainRows.suggested} value={String(l.suggested_qty)} />
                <Fact label={s.orders.explainRows.unitCost} value={l.est_unit_cost === null ? s.orders.noCost : money(l.est_unit_cost, currency)} />
              </dl>
              <p className="mt-2 text-muted">{l.daily_rate === null ? s.orders.formulaNoRate : s.orders.formula}</p>
              {l.other_prices.length > 0 ? (
                <div className="mt-2">
                  <p className="font-semibold">{s.orders.pricesTitle}</p>
                  <ul className="mt-1">{l.other_prices.map((p) => <li key={p.supplier_source_id} className="tabular-nums">{p.supplier_name}: {money(p.unit_cost, currency)} · {shortDate(p.purchased_on)}</li>)}</ul>
                  <p className="mt-1 text-muted">{s.orders.pricesNote}</p>
                </div>
              ) : null}
            </details>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <div>
          <div className="text-xs font-semibold text-muted">{s.orders.estimatedTotal}</div>
          <div className="text-xl font-extrabold tabular-nums">{money(total, currency)}</div>
          {group.rule.min_order_value !== null && total < Number(group.rule.min_order_value) && total > 0 ? <p className="mt-0.5 text-xs font-semibold text-warn">{s.orders.belowMinimum(money(group.rule.min_order_value, currency))}</p> : null}
          {noCost > 0 ? <p className="mt-0.5 text-xs text-muted">{s.orders.excluded(noCost)}</p> : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => approve("csv")} disabled={pending || !anyQty} aria-label={s.orders.approveLabel(name)}
            className="rounded-xl border-0 bg-brand px-[18px] py-3 text-sm font-bold text-onbrand shadow-card disabled:opacity-60">
            {pending ? s.orders.approving : s.orders.approve}
          </button>
          <button type="button" onClick={() => approve("xlsx")} disabled={pending || !anyQty} aria-label={s.orders.approveXlsxLabel(name)}
            className="rounded-xl border border-line bg-surface px-[18px] py-3 text-sm font-bold text-text hover:bg-surface2 disabled:opacity-60">
            {s.orders.approveXlsx}
          </button>
        </div>
      </div>
      {group.supplier_source_id ? <SupplierRuleForm key={JSON.stringify(group.rule)} supplierId={group.supplier_source_id} name={name} rule={group.rule} /> : null}
    </section>
  );
}

/** crypto.randomUUID needs https; the pharmacy network may use plain http. */
function newId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div><dt className="text-xs text-muted">{label}</dt><dd className="font-semibold tabular-nums">{value}</dd></div>;
}

export function Orders() {
  const { data, isLoading, isError, refetch } = useOrders();
  const { data: settings } = useSettings();
  const currency = settings?.currency ?? null;
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "history" ? "history" : "draft";
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.orders.title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{s.orders.subtitle}</p>
        <a href={apiUrl("/orders/export.xlsx")} download className="mt-3 inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-4 text-sm font-semibold text-brand hover:bg-surface2">{s.orders.downloadXlsx}</a>
      </div>
      <SegmentedTabs value={tab} label={s.orders.tabsLabel} onChange={(v) => setParams({ tab: v }, { replace: true })}
        tabs={[{ value: "draft", label: s.orders.tabDraft }, { value: "history", label: s.orders.tabHistory }]} />
      {tab === "draft" ? <OrderBudgetCard currency={currency} /> : null}
      {tab === "history" ? <OrderHistory currency={currency} /> : isError ? (
        <div role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">
          <p>{s.error}</p>
          <button type="button" onClick={() => refetch()} className="mt-2 rounded-[10px] border border-line bg-surface px-3.5 py-2 text-[13px] font-semibold text-text">{s.retry}</button>
        </div>
      ) : isLoading ? (
        <p className="text-sm text-muted">{s.loading}</p>
      ) : data && data.length === 0 ? (
        <div className="rounded-[18px] border border-line bg-surface p-5 shadow-card">
          <p className="text-base font-bold">{s.orders.empty}</p>
          <p className="mt-1 text-sm text-muted">{s.orders.emptyNote}</p>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {(data ?? []).map((g) => <OrderCard key={g.supplier_source_id ?? "none"} group={g} currency={currency} />)}
        </div>
      )}
    </div>
  );
}
