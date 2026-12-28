import { useSearchParams } from "react-router-dom";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { StatusChip, type Tone } from "../components/StatusChip";
import { money, shortDate } from "../lib/format";
import { tomorrowIso, useAlertAction, useAlerts, useSettings, useSummary } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { Alert } from "../lib/types";
import { s } from "../strings";

const TABS = ["0", "30", "60", "90"] as const;

interface ExpiryPayload {
  item_name?: string; batch_no: string | null; expiry_date: string; days_left: number; quantity: number;
  units_sold_in_window: number; window_days: number; daily_rate: string; likely_unsold_units: number; verdict: string;
}

function daysTone(days: number): Tone {
  return days <= 0 ? "danger" : days <= 30 ? "warn" : "neutral";
}

function Row({ alert, currency }: { alert: Alert; currency: string | null }) {
  const [, setParams] = useSearchParams();
  const toast = useToast();
  const act = useAlertAction();
  const p = alert.payload as unknown as ExpiryPayload;
  const name = p.item_name ?? s.expiry.itemFallback(alert.item_source_id);
  const soldBefore = Math.max(0, p.quantity - p.likely_unsold_units);
  const openItem = () => setParams((prev) => { const n = new URLSearchParams(prev); n.set("item", alert.item_source_id); return n; });
  const explain = p.days_left < 0
    ? s.expiry.explainExpired({ daysAgo: -p.days_left, quantity: p.quantity })
    : s.expiry.explain({ units: p.units_sold_in_window, windowDays: p.window_days, rate: p.daily_rate, daysLeft: p.days_left, soldBefore, quantity: p.quantity });
  const btn = "rounded-[10px] border border-line bg-transparent px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2 disabled:opacity-60";
  return (
    <li>
      <article className="fade-up rounded-[18px] border border-line bg-surface p-5 shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-[17px] font-bold">{name}</h2>
            <p className="mt-0.5 text-[13px] text-muted">{s.expiry.batch(p.batch_no)} · {s.expiry.expires(shortDate(p.expiry_date))}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusChip tone={daysTone(p.days_left)}>{s.expiry.daysLeft(p.days_left)}</StatusChip>
            {p.verdict === "sells_in_time"
              ? <StatusChip tone="ok">{s.expiry.verdictSells}</StatusChip>
              : <StatusChip tone="warn">{s.expiry.verdictUnsold(p.likely_unsold_units)}</StatusChip>}
          </div>
        </div>
        <dl className="mt-3.5 grid grid-cols-3 gap-3 text-sm">
          <div><dt className="text-xs font-semibold text-muted">{s.expiry.quantity}</dt><dd className="mt-0.5 text-base font-bold tabular-nums">{p.quantity}</dd></div>
          <div><dt className="text-xs font-semibold text-muted">{s.expiry.valueAtRisk} ({s.expiry.atCost})</dt><dd className="mt-0.5 text-base font-bold tabular-nums">{money(alert.value_at_risk, currency)}</dd></div>
          <div><dt className="text-xs font-semibold text-muted">{s.expiry.likelyUnsold}</dt><dd className="mt-0.5 text-base font-bold tabular-nums">{money(alert.likely_unsold_value, currency)}</dd></div>
        </dl>
        <p className="mt-3 text-[13px] leading-relaxed text-muted"><strong className="font-semibold text-text">{s.expiry.explainLabel}:</strong> {explain}</p>
        <div className="mt-3.5 flex flex-wrap gap-2">
          <button type="button" onClick={openItem} aria-label={s.expiry.openItemLabel(name)} className="rounded-[10px] border-0 bg-brand px-4 py-2.5 text-[13px] font-bold text-onbrand">{s.expiry.openItem}</button>
          <button type="button" disabled={act.isPending} aria-label={s.expiry.snoozeLabel(name)} className={btn}
            onClick={() => act.mutate({ id: alert.id, action: "postponed", snoozed_until: tomorrowIso() }, { onSuccess: () => toast(s.expiry.snoozedToast) })}>{s.expiry.snooze}</button>
          <button type="button" disabled={act.isPending} aria-label={s.expiry.doneLabel(name)} className={btn}
            onClick={() => act.mutate({ id: alert.id, action: "done" }, { onSuccess: () => toast(s.expiry.doneToast) })}>{s.expiry.done}</button>
        </div>
      </article>
    </li>
  );
}

export function Expiry() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab") ?? "";
  const tab = (TABS as readonly string[]).includes(raw) ? raw : "30";
  const { data: summary } = useSummary();
  const { data: settings } = useSettings();
  const alerts = useAlerts({ kind: "expiry", horizon: Number(tab), limit: 200 });
  const currency = settings?.currency ?? null;
  const setTab = (v: string) => setParams((prev) => { const n = new URLSearchParams(prev); n.set("tab", v); return n; });

  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.expiry.title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{s.expiry.subtitle}</p>
      </div>
      <SegmentedTabs value={tab} onChange={setTab} label={s.expiry.tabsLabel}
        tabs={TABS.map((v) => ({ value: v, label: s.expiry.tabs[v], count: summary?.expiring_by_horizon[v].batches }))}>
        {alerts.isError ? (
          <div role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">
            <p>{s.error}</p>
            <button type="button" onClick={() => alerts.refetch()} className="mt-2 rounded-[10px] border border-line bg-surface px-3.5 py-2 text-[13px] font-semibold text-text">{s.retry}</button>
          </div>
        ) : alerts.isLoading ? (
          <p className="text-sm text-muted">{s.loading}</p>
        ) : alerts.data && alerts.data.length === 0 ? (
          <p className="rounded-[18px] border border-line bg-surface p-5 text-sm text-muted shadow-card">{s.expiry.empty[tab]}</p>
        ) : (
          <>
            <p className="mb-3 text-[13px] text-muted">{tab === "0" ? s.expiry.suggestedExpired : s.expiry.suggested}</p>
            <ul aria-label={s.expiry.listLabel(s.expiry.tabs[tab])} className="flex flex-col gap-3.5">
              {(alerts.data ?? []).map((a) => <Row key={a.id} alert={a} currency={currency} />)}
            </ul>
          </>
        )}
      </SegmentedTabs>
    </div>
  );
}
