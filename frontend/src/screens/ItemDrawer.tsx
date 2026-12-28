import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { BarChart } from "../components/BarChart";
import { Drawer } from "../components/Drawer";
import { StatusChip, type Tone } from "../components/StatusChip";
import { ItemRuleForm } from "../components/ItemRuleForm";
import { useAuth } from "../lib/auth";
import { dateTime, money, pct, shortDate, weekdayInitial } from "../lib/format";
import { tomorrowIso, useAlertAction, useAlertHistory, useItem, useSettings } from "../lib/queries";
import { useToast } from "../lib/toast";
import { s } from "../strings";

const STATUS_TONE: Record<string, Tone> = { open: "warn", handled: "ok", resolved: "neutral" };

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-surface2 p-3">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-base font-bold tabular-nums">{value}</dd>
    </div>
  );
}

function History({ id }: { id: number }) {
  const [open, setOpen] = useState(false);
  const { data } = useAlertHistory(id, open);
  const d = s.stock.drawer;
  return (
    <details className="w-full text-[13px]" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer text-muted">{d.history}</summary>
      {data?.length === 0 ? <p className="mt-1 text-muted">{d.historyEmpty}</p> : (
        <ul className="mt-1 flex flex-col gap-1">
          {data?.map((h) => (
            <li key={h.created_at}>{dateTime(h.created_at)} · {d.actionNames[h.action] ?? h.action}{h.assignee ? `: ${h.assignee}` : ""}{h.outcome ? `: ${s.expiry.outcomes[h.outcome] ?? h.outcome}` : ""}{h.actor ? ` · ${h.actor}` : ""}</li>
          ))}
        </ul>
      )}
    </details>
  );
}

/** Global item drawer: opens whenever the URL has ?item=<item_source_id>. Esc closes it. */
export function ItemDrawer() {
  const [params, setParams] = useSearchParams();
  const id = params.get("item");
  const nav = useNavigate();
  const toast = useToast();
  const { data: settings } = useSettings();
  const cur = settings?.currency ?? null;
  const { data, isLoading, isError } = useItem(id);
  const act = useAlertAction();
  const { can } = useAuth();
  const staff = can("pharmacist");
  const d = s.stock.drawer;

  const close = () => setParams((prev) => { const n = new URLSearchParams(prev); n.delete("item"); return n; });
  const openAlerts = (data?.alerts ?? []).filter((a) => a.status === "open");

  const apply = async (action: "done" | "postponed") => {
    try {
      for (const a of openAlerts) {
        await act.mutateAsync({ id: a.id, action, snoozed_until: action === "postponed" ? tomorrowIso() : undefined });
      }
      toast(action === "done" ? d.done : d.snoozed);
    } catch {
      toast(d.actionFailed);
    }
  };

  const series = data?.sales_14d ?? [];
  const btnPrimary = "rounded-[10px] border-0 bg-brand px-4 py-2.5 text-[13px] font-bold text-onbrand disabled:opacity-60";
  const btn = "rounded-[10px] border border-line bg-transparent px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2 disabled:opacity-60";

  return (
    <Drawer open={!!id} onClose={close} title={data?.name ?? d.loadingTitle}>
      {isLoading ? <p role="status" className="text-muted">{d.loading}</p> : null}
      {isError ? <p role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">{d.error}</p> : null}
      {data ? (
        <div className="flex flex-col gap-6">
          <p className="text-sm text-muted">{d.supplier(data.supplier_name)}</p>

          <section aria-labelledby="item-facts">
            <h3 id="item-facts" className="mb-2 text-sm font-bold">{d.facts}</h3>
            <dl className="grid grid-cols-2 gap-2.5">
              <Fact label={d.stock} value={data.expired_qty > 0 ? s.withExpired(data.stock!, data.expired_qty) : String(data.stock ?? s.noValue)} />
              <Fact label={d.minimum} value={String(data.min_qty ?? s.noValue)} />
              <Fact label={d.sellPrice} value={money(data.sell_price, cur)} />
              <Fact label={d.avgCost} value={money(data.avg_cost, cur)} />
              <Fact label={d.margin} value={data.margin_pct === null ? s.noValue : pct(data.margin_pct).replace("+", "")} />
              <Fact label={d.sold30} value={data.units_30d === null ? s.noValue : d.units(data.units_30d)} />
              <Fact label={d.cover} value={data.days_of_cover === null ? s.noValue : s.stock.coverDays(data.days_of_cover)} />
              {data.barcode ? <Fact label={d.barcode} value={data.barcode} /> : null}
            </dl>
          </section>

          <section aria-labelledby="item-sales">
            <h3 id="item-sales" className="mb-2 text-sm font-bold">{d.salesTitle}</h3>
            <BarChart
              height={110} caption={d.salesTitle} columnLabel={d.salesColumn} valueLabel={d.salesValue}
              data={series.map((p, i) => ({ key: shortDate(p.date), axis: weekdayInitial(p.date), value: p.units, highlight: i === series.length - 1, text: p.units === null ? s.home.salesHidden : d.units(p.units) }))}
            />
          </section>

          <section aria-labelledby="item-batches">
            <h3 id="item-batches" className="mb-2 text-sm font-bold">{d.batches}</h3>
            {data.batches.length === 0 ? <p className="text-sm text-muted">{d.noBatches}</p> : (
              <ul className="flex flex-col gap-2.5">
                {data.batches.map((b) => (
                  <li key={b.batch_source_id} className="rounded-xl border border-line p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">{d.batchNo(b.batch_no)}</span>
                      <StatusChip tone={b.days_left < 0 ? "danger" : b.days_left <= 30 ? "warn" : "neutral"}>
                        {b.days_left < 0 ? d.expired(b.days_left) : d.daysLeft(b.days_left)}
                      </StatusChip>
                    </div>
                    <div className="mt-1 text-xs text-muted">{d.expires(shortDate(b.expiry_date))} · {d.quantity(b.quantity)} · {d.atRisk(money(b.value_at_risk, cur))}</div>
                    <div className="mt-2">
                      {b.verdict === "expired" ? null : b.likely_unsold_units === null
                        ? <StatusChip tone="neutral">{d.unknownPace}</StatusChip>
                        : b.likely_unsold_units === 0 ? <StatusChip tone="ok">{d.sellsInTime}</StatusChip>
                        : <StatusChip tone="warn">{d.likelyUnsold(b.likely_unsold_units)}</StatusChip>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="item-alerts">
            <h3 id="item-alerts" className="mb-2 text-sm font-bold">{d.alerts}</h3>
            {data.alerts.length === 0 ? <p className="text-sm text-muted">{d.noAlerts}</p> : (
              <ul className="flex flex-col gap-2">
                {data.alerts.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="font-semibold">{d.kind[a.kind] ?? a.kind}</span>
                    {a.kind === "expiry" ? <span className="text-muted">{d.horizon(a.horizon)}</span> : null}
                    <StatusChip tone={STATUS_TONE[a.status] ?? "neutral"}>{d.status[a.status] ?? a.status}</StatusChip>
                    {a.value_at_risk ? <span className="ms-auto tabular-nums text-muted">{d.atRisk(money(a.value_at_risk, cur))}</span> : null}
                    {staff ? <History id={a.id} /> : null}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {staff ? <ItemRuleForm key={data.item_source_id} item={data} /> : null}

          {staff ? <section aria-labelledby="item-actions">
            <h3 id="item-actions" className="mb-2 text-sm font-bold">{d.actions}</h3>
            <div className="flex flex-wrap gap-2">
              {data.suggested_order_qty !== null ? (
                <button type="button" className={btnPrimary} onClick={() => nav("/orders")}>
                  {d.addToOrder} <span className="font-semibold opacity-90">({d.suggested(data.suggested_order_qty)})</span>
                </button>
              ) : null}
              <button type="button" className={btn} disabled={openAlerts.length === 0 || act.isPending} onClick={() => apply("postponed")}>{d.snooze}</button>
              <button type="button" className={btn} disabled={openAlerts.length === 0 || act.isPending} onClick={() => apply("done")}>{d.markDone}</button>
            </div>
          </section> : null}
        </div>
      ) : null}
    </Drawer>
  );
}
