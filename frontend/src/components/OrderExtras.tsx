import { useState, type FormEvent } from "react";
import { apiUrl } from "../lib/api";
import { dateTime, money } from "../lib/format";
import { useEndOrder, useOrderBudget, useOrderHistory, useSaveSupplierRule } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { OrderRecord, OrderState, SupplierRule } from "../lib/types";
import { s } from "../strings";
import { Card, ErrorBox, Field, ghostBtn, VoidButton } from "./Field";
import { StatusChip, type Tone } from "./StatusChip";

const TONE: Record<OrderState, Tone> = { waiting: "brand", partly_received: "warn", received: "ok", late: "danger", cancelled: "neutral", closed: "neutral", untracked: "neutral" };

/** This month's purchasing budget. Hidden until an owner sets one. */
export function OrderBudgetCard({ currency }: { currency: string | null }) {
  const { data } = useOrderBudget();
  if (!data?.budget) return null;
  const facts = [[s.orders.budget, data.budget], [s.orders.budgetBought, data.bought], [s.orders.budgetComing, data.on_order], [s.orders.budgetLeft, data.left]] as const;
  return (
    <Card label={s.orders.budgetTitle}>
      <h2 className="text-base font-bold">{s.orders.budgetTitle}</h2>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label}><dt className="text-xs font-semibold text-muted">{label}</dt><dd className="mt-0.5 text-base font-bold tabular-nums">{value === null ? s.noValue : money(value, currency)}</dd></div>
        ))}
      </dl>
      {data.on_order_lines_without_cost > 0 ? <p className="mt-2 text-xs text-muted">{s.orders.excluded(data.on_order_lines_without_cost)}</p> : null}
    </Card>
  );
}

export function SupplierRuleForm({ supplierId, name, rule }: { supplierId: string; name: string; rule: SupplierRule }) {
  const toast = useToast();
  const save = useSaveSupplierRule(supplierId);
  const [lead, setLead] = useState(rule.lead_time_days === null ? "" : String(rule.lead_time_days));
  const [min, setMin] = useState(rule.min_order_value ?? "");
  const [err, setErr] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const l = lead.trim(), m = min.trim();
    if ((l && !/^\d{1,3}$/.test(l)) || (m && !/^\d+(\.\d{1,2})?$/.test(m))) return setErr(s.orders.ruleInvalid);
    setErr("");
    save.mutate({ lead_time_days: l ? Number(l) : null, min_order_value: m || null }, { onSuccess: () => toast(s.orders.ruleSaved), onError: () => setErr(s.orders.ruleInvalid) });
  };
  return (
    <details className="mt-4 border-t border-line pt-3 text-[13px]">
      <summary className="cursor-pointer font-semibold text-muted hover:text-text">{s.orders.ruleTitle}</summary>
      <form onSubmit={submit} noValidate aria-label={s.orders.ruleLabel(name)} className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field id={`lead-${supplierId}`} label={s.orders.ruleLead} hint={s.orders.ruleLeadHint} inputMode="numeric" autoComplete="off" value={lead} onChange={(e) => setLead(e.target.value)} />
        <Field id={`min-${supplierId}`} label={s.orders.ruleMin} inputMode="decimal" autoComplete="off" value={min} onChange={(e) => setMin(e.target.value)} />
        {err ? <p role="alert" className="text-danger sm:col-span-2">{err}</p> : null}
        <div className="sm:col-span-2"><button type="submit" disabled={save.isPending} className={ghostBtn}>{s.orders.ruleSave}</button></div>
      </form>
    </details>
  );
}

function OrderRow({ order, currency }: { order: OrderRecord; currency: string | null }) {
  const toast = useToast();
  const end = useEndOrder();
  const [asking, setAsking] = useState(false);
  const name = order.supplier_name ?? s.orders.noSupplier;
  const arrived = order.lines.some((l) => l.received_qty);
  const open = ["waiting", "partly_received", "late"].includes(order.state);
  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-base font-bold">{s.orders.orderNo(order.id)} · {name}</h2>
          <StatusChip tone={TONE[order.state]}>{s.orders.states[order.state]}</StatusChip>
          <span className="ms-auto font-bold tabular-nums">{money(order.total, currency)}</span>
        </div>
        <p className="mt-1 text-[13px] text-muted">{dateTime(order.approved_at)}{order.actor ? ` · ${order.actor}` : ""}</p>
        {order.state === "late" ? <p className="mt-2 text-[13px]">{s.orders.lateNote}</p> : null}
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer font-semibold text-muted">{s.orders.itemsChip(order.lines.length)}</summary>
          <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={s.orders.orderNo(order.id)}>
            <table className="w-full min-w-[520px]">
              <thead><tr className="border-b border-line text-xs text-muted">
                {[s.orders.colItem, s.orders.colSuggested, s.orders.colOrdered, s.orders.colReceived, s.orders.colCost, s.orders.colPaid].map((h) => <th key={h} scope="col" className="py-2 pe-3 text-start font-semibold">{h}</th>)}
              </tr></thead>
              <tbody>{order.lines.map((l) => (
                <tr key={l.item_source_id} className="border-b border-line tabular-nums last:border-0">
                  <th scope="row" className="py-2 pe-3 text-start font-semibold">{l.item_name}</th>
                  <td className="py-2 pe-3">{l.suggested_qty ?? s.noValue}</td><td className="py-2 pe-3">{l.qty}</td>
                  <td className="py-2 pe-3">{l.received_qty ?? s.noValue}</td>
                  <td className="py-2 pe-3">{money(l.est_unit_cost, currency)}</td><td className="py-2">{money(l.received_unit_cost, currency)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <ul className="mt-2 text-[13px] text-muted">{order.events.map((e, i) => <li key={i}>{dateTime(e.at)} · {s.orders.events[e.event] ?? e.event}{e.actor ? ` · ${e.actor}` : ""}</li>)}</ul>
        </details>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <a href={apiUrl(`/orders/${order.id}/export?format=xlsx`)} download className={`${ghostBtn} inline-flex items-center`}>{s.orders.downloadAgain}</a>
          {open ? <VoidButton label={s.orders.endLabel(order.id)} voidText={arrived ? s.orders.close : s.orders.cancel} ask={arrived ? s.orders.closeAsk : s.orders.cancelAsk}
            yes={s.orders.endYes} keep={s.orders.endKeep} pending={end.isPending} confirming={asking} setConfirming={setAsking}
            onConfirm={() => end.mutate({ id: order.id, end: arrived ? "close" : "cancel" }, { onSuccess: () => setAsking(false), onError: () => toast(s.orders.endFailed) })} /> : null}
        </div>
      </Card>
    </li>
  );
}

export function OrderHistory({ currency }: { currency: string | null }) {
  const { data, isError, refetch } = useOrderHistory();
  if (isError) return <ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} />;
  if (!data) return <p role="status" className="text-sm text-muted">{s.loading}</p>;
  if (data.length === 0) return <Card><p className="text-sm">{s.orders.historyEmpty}</p></Card>;
  return <ul className="flex flex-col gap-3.5">{data.map((o) => <OrderRow key={o.id} order={o} currency={currency} />)}</ul>;
}
