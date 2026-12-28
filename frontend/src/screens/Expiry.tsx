import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { StatusChip, type Tone } from "../components/StatusChip";
import { money, shortDate } from "../lib/format";
import { tomorrowIso, useAlertAction, useAlerts, useAssignees, useSettings, useSummary } from "../lib/queries";
import { useToast } from "../lib/toast";
import { OUTCOMES, type Alert, type Outcome, type Verdict } from "../lib/types";
import { useAuth } from "../lib/auth";
import { s } from "../strings";

const TABS = ["0", "30", "60", "90"] as const;

interface ExpiryPayload {
  item_name?: string; batch_no: string | null; expiry_date: string; days_left: number; quantity: number;
  units_sold_in_window: number | null; window_days: number | null; daily_rate: string | null; likely_unsold_units: number | null;
  other_batches?: number; verdict: Verdict;
}

function daysTone(days: number): Tone {
  return days <= 0 ? "danger" : days <= 30 ? "warn" : "neutral";
}

/** Who looks after this batch. Saves as soon as a person is chosen. */
function AssignSelect({ alert, name }: { alert: Alert; name: string }) {
  const toast = useToast();
  const act = useAlertAction();
  const { data: people } = useAssignees(true);
  const [picked, setPicked] = useState<string | null>(null);
  useEffect(() => setPicked(null), [alert.assignee]);
  const id = `assignee-${alert.id}`;
  const value = picked ?? alert.assignee ?? "";
  const list = people ?? [];
  const assign = (username: string) => {
    setPicked(username);
    act.mutate({ id: alert.id, action: "assigned", assignee: username }, {
      onSuccess: () => toast(s.expiry.assignedToast(list.find((p) => p.username === username)?.name ?? username)),
      onError: () => { setPicked(null); toast(s.expiry.saveFailed); },
    });
  };
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-[13px] font-semibold"><span aria-hidden="true">{s.expiry.assignLabel}</span><span className="sr-only">{s.expiry.assignFor(name)}</span></label>
      <select id={id} value={value} disabled={!people || act.isPending} onChange={(e) => assign(e.target.value)} className="min-h-11 min-w-0 rounded-xl border border-line bg-surface px-3 py-2 text-sm disabled:opacity-60">
        <option value="" disabled>{s.expiry.assignNobody}</option>
        {/* Someone who has since left the list stays visible. */}
        {value && !list.some((p) => p.username === value) ? <option value={value} disabled>{value}</option> : null}
        {list.map((p) => <option key={p.username} value={p.username}>{p.name}</option>)}
      </select>
    </div>
  );
}

function Row({ alert, currency }: { alert: Alert; currency: string | null }) {
  const [, setParams] = useSearchParams();
  const toast = useToast();
  const act = useAlertAction();
  const p = alert.payload as unknown as ExpiryPayload;
  const name = p.item_name ?? s.expiry.itemFallback(alert.item_source_id);
  const { can } = useAuth();
  const [closing, setClosing] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | "">("");
  const expired = p.days_left < 0;
  const openItem = () => setParams((prev) => { const n = new URLSearchParams(prev); n.set("item", alert.item_source_id); return n; });
  const explain = expired
    ? s.expiry.explainExpired({ daysAgo: -p.days_left, quantity: p.quantity })
    : p.likely_unsold_units === null || p.daily_rate === null || p.window_days === null || p.units_sold_in_window === null
      ? s.expiry.explainUnknown
      : `${s.expiry.explain({ units: p.units_sold_in_window, windowDays: p.window_days, rate: p.daily_rate, daysLeft: p.days_left, soldBefore: p.quantity - p.likely_unsold_units, quantity: p.quantity })}${p.other_batches ? ` ${s.expiry.explainShared(p.other_batches)}` : ""}`;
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
            {expired ? null
              : p.likely_unsold_units === null ? <StatusChip tone="neutral">{s.expiry.verdictUnknown}</StatusChip>
              : p.likely_unsold_units === 0 ? <StatusChip tone="ok">{s.expiry.verdictSells}</StatusChip>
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
          {can("pharmacist") ? <>
          <button type="button" disabled={act.isPending} aria-label={s.expiry.snoozeLabel(name)} className={btn}
            onClick={() => act.mutate({ id: alert.id, action: "postponed", snoozed_until: tomorrowIso() }, { onSuccess: () => toast(s.expiry.snoozedToast) })}>{s.expiry.snooze}</button>
          <button type="button" aria-expanded={closing} aria-label={s.expiry.doneLabel(name)} className={btn} onClick={() => setClosing(!closing)}>{s.expiry.done}</button>
          <div className="ms-auto"><AssignSelect alert={alert} name={name} /></div>
          </> : null}
        </div>
        {closing ? (
          <div className="mt-3 flex flex-wrap items-end gap-2 rounded-xl bg-surface2 p-3">
            <div className="flex flex-col gap-1.5">
              <label htmlFor={`outcome-${alert.id}`} className="text-[13px] font-semibold">{s.expiry.outcomeLabel}</label>
              <select id={`outcome-${alert.id}`} value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome | "")} className="min-h-11 rounded-xl border border-line bg-surface px-3 py-2.5 text-[15px]">
                <option value="">{s.expiry.outcomeChoose}</option>
                {OUTCOMES.filter((o) => !(expired && (o === "discounted" || o === "moved"))).map((o) => <option key={o} value={o}>{s.expiry.outcomes[o]}</option>)}
              </select>
            </div>
            <button type="button" disabled={!outcome || act.isPending} className="min-h-11 rounded-xl border-0 bg-brand px-4 py-2.5 text-[13px] font-bold text-onbrand disabled:opacity-60"
              onClick={() => outcome && act.mutate({ id: alert.id, action: "done", outcome }, { onSuccess: () => toast(s.expiry.doneToast), onError: () => toast(s.expiry.saveFailed) })}>{s.expiry.outcomeSave}</button>
          </div>
        ) : null}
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
  const { user, can } = useAuth();
  const mine = can("pharmacist") && params.get("mine") === "1";
  // The server has no filter by person, so ask for the most it gives before filtering here.
  const alerts = useAlerts({ kind: "expiry", horizon: Number(tab), limit: mine ? 500 : 200 });
  const currency = settings?.currency ?? null;
  const byDate = params.get("sort") === "date";
  const rows = (alerts.data ?? []).filter((a) => !mine || a.assignee === user?.username);
  if (byDate) rows.sort((a, b) => String(a.payload.expiry_date).localeCompare(String(b.payload.expiry_date)));
  const setSort = (v: string) => setParams((prev) => { const n = new URLSearchParams(prev); if (v === "date") n.set("sort", v); else n.delete("sort"); return n; });
  const setMine = (v: boolean) => setParams((prev) => { const n = new URLSearchParams(prev); if (v) n.set("mine", "1"); else n.delete("mine"); return n; });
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
            <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
              <p className="max-w-2xl text-[13px] text-muted">{tab === "0" ? s.expiry.suggestedExpired : `${s.expiry.suggested} ${s.expiry.assumption}`}</p>
              <div className="flex flex-wrap items-center gap-2">
                {can("pharmacist") ? <label className="me-3 flex min-h-11 items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="size-4 accent-brand" />{s.expiry.mineLabel}</label> : null}
                <label htmlFor="expiry-sort" className="text-[13px] font-semibold">{s.expiry.sortLabel}</label>
                <select id="expiry-sort" value={byDate ? "date" : "value"} onChange={(e) => setSort(e.target.value)} className="min-h-11 rounded-xl border border-line bg-surface px-3 py-2 text-sm">
                  <option value="value">{s.expiry.sortValue}</option><option value="date">{s.expiry.sortDate}</option>
                </select>
              </div>
            </div>
            {rows.length === 0 ? <p role="status" className="rounded-[18px] border border-line bg-surface p-5 text-sm text-muted shadow-card">{s.expiry.mineEmpty}</p> : null}
            <ul aria-label={s.expiry.listLabel(s.expiry.tabs[tab])} className="flex flex-col gap-3.5">
              {rows.map((a) => <Row key={a.id} alert={a} currency={currency} />)}
            </ul>
          </>
        )}
      </SegmentedTabs>
    </div>
  );
}
