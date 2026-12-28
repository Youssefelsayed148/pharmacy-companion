import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PeriodReport } from "../components/PeriodReport";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { StatusChip, type Tone } from "../components/StatusChip";
import { ApiError, apiUrl } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useToast } from "../lib/toast";
import { useOn } from "../lib/features";
import { money, pct, todayIso } from "../lib/format";
import { useDailyReport, useNotificationStatus, useSendTelegram } from "../lib/queries";
import { s } from "../strings";

const ROUTE: Record<string, string> = { expiry: "/expiry", shortage: "/orders", dead_stock: "/stock?tab=dead", stockout_risk: "/orders", overstock: "/stock?tab=over" };
const TABS = ["day", "week", "month"] as const;
type Tab = (typeof TABS)[number];

export function Report() {
  const today = todayIso();
  const [date, setDate] = useState(today);
  const [params, setParams] = useSearchParams();
  const tab: Tab = TABS.find((t) => t === params.get("tab")) ?? "day";
  const setTab = (v: string) => { setTgError(null); setParams((prev) => { const n = new URLSearchParams(prev); if (v === "day") n.delete("tab"); else n.set("tab", v); return n; }); };
  const { can } = useAuth();
  const { data: notif } = useNotificationStatus();
  const send = useSendTelegram();
  const toast = useToast();
  const [tgError, setTgError] = useState<string | null>(null);
  const sendTelegram = () => {
    setTgError(null);
    send.mutate(date, {
      onSuccess: () => toast(s.report.telegramSent),
      onError: (e) => setTgError(e instanceof ApiError && e.status === 409 ? s.report.telegramNotConfigured : s.report.telegramFailed(e instanceof ApiError ? e.detail : "")),
    });
  };
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.report.title}</h1>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="report-date" className="text-xs font-semibold text-muted">{s.report.dateLabel[tab]}</label>
            <input id="report-date" type="date" value={date} max={today} onChange={(e) => e.target.value && setDate(e.target.value)}
              className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm" />
          </div>
          <a href={apiUrl(tab === "day" ? `/reports/daily.pdf?date=${date}` : `/reports/period.pdf?period=${tab}&date=${date}`)} download
            className="rounded-xl bg-brand px-[18px] py-[11px] text-sm font-bold text-onbrand shadow-card">{s.report.download}</a>
          {tab === "day" && notif?.telegram_configured && can("owner") ? (
            <button type="button" onClick={sendTelegram} disabled={send.isPending}
              className="rounded-xl border border-line bg-surface px-[18px] py-[11px] text-sm font-bold text-text hover:bg-surface2 disabled:opacity-60">
              {send.isPending ? s.report.telegramSending : s.report.telegramSend}
            </button>
          ) : null}
        </div>
      </div>
      <p className="-mt-3 text-sm text-muted">{s.report.downloadHint}</p>
      {tgError ? <p role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">{tgError}</p> : null}
      <SegmentedTabs value={tab} onChange={setTab} label={s.report.tabsLabel} tabs={TABS.map((v) => ({ value: v, label: s.report.tabs[v] }))}>
        {tab === "day" ? <DayReport date={date} /> : <PeriodReport period={tab} date={date} />}
      </SegmentedTabs>
    </div>
  );
}

function DayReport({ date }: { date: string }) {
  const { data, isLoading, isError } = useDailyReport(date);
  const on = useOn();
  const cur = data?.currency ?? null;
  const change = data?.change_pct ?? null;
  const changeTone: Tone = change === null ? "neutral" : change >= 0 ? "ok" : "warn";
  /** Orders can be switched off while alerts about running out stay on: then the stock list is the place to look. */
  const link = (kind: string) => {
    const to = ROUTE[kind];
    if (!to) return null;
    return to === "/orders" && !on("orders") ? { to: "/stock", label: s.report.openStock } : { to, label: s.report.action[kind] };
  };

  return (
    <div className="flex flex-col gap-6">
      {isError ? <p role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">{s.report.error}</p> : null}
      {isLoading ? <p role="status" className="text-muted">{s.report.loading}</p> : null}

      {data ? (
        <>
          <section aria-labelledby="rep-summary" className="rounded-[18px] border border-line bg-surface p-5 shadow-card">
            <h2 id="rep-summary" className="text-lg font-bold">{s.report.summary}</h2>
            <dl className="mt-3 grid grid-cols-2 gap-4 sm:grid-cols-3">
              <div className="col-span-2 sm:col-span-1">
                <dt className="text-[13px] font-semibold text-muted">{s.report.salesTotal}</dt>
                <dd key={data.sales_total} className="fade-up mt-1 text-[30px] font-extrabold tracking-tight tabular-nums">{money(data.sales_total, cur)}</dd>
              </div>
              <div><dt className="text-[13px] font-semibold text-muted">{s.report.invoices}</dt><dd className="mt-1 text-2xl font-bold tabular-nums">{data.invoices}</dd></div>
              <div><dt className="text-[13px] font-semibold text-muted">{s.report.lines}</dt><dd className="mt-1 text-2xl font-bold tabular-nums">{data.lines}</dd></div>
            </dl>
            <div className="mt-4 flex flex-wrap items-center gap-2.5 border-t border-line pt-4">
              <StatusChip tone={changeTone}>{change === null ? s.report.noLastWeek : s.report.vsLastWeek(pct(change))}</StatusChip>
              <span className="text-sm text-muted">{s.report.lastWeekTotal(money(data.same_day_last_week_total, cur))}</span>
            </div>
          </section>

          <section aria-labelledby="rep-payment" className="rounded-[18px] border border-line bg-surface p-5 shadow-card">
            <h2 id="rep-payment" className="text-lg font-bold">{s.report.payment}</h2>
            {data.payment_split === null ? (
              <p className="mt-2 text-sm text-muted">{s.report.paymentUnavailable}</p>
            ) : (
              <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
                {Object.entries(data.payment_split).map(([k, v]) => (
                  <div key={k} className="rounded-xl bg-surface2 p-3"><dt className="text-xs text-muted">{k}</dt><dd className="font-bold tabular-nums">{money(v, cur)}</dd></div>
                ))}
              </dl>
            )}
          </section>

          <section aria-labelledby="rep-attention" className="rounded-[18px] border border-line bg-surface p-5 shadow-card">
            <h2 id="rep-attention" className="text-lg font-bold">{s.report.attention}</h2>
            <p className="mt-1 text-sm text-muted">{s.report.attentionIntro}</p>
            {data.attention.length === 0 ? <p className="mt-3 text-sm font-semibold text-ok">{s.report.attentionNone}</p> : (
              <ul className="mt-3 flex flex-col divide-y divide-line">
                {data.attention.map((a, i) => {
                  const go = link(a.kind);
                  return (
                  <li key={`${a.kind}-${i}`} className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <StatusChip tone={a.kind === "dead_stock" || a.kind === "overstock" ? "neutral" : "warn"}>{s.report.kind[a.kind] ?? a.kind}</StatusChip>
                      <span className="font-semibold">{a.item_name}</span>
                      {a.value_at_risk ? <span className="ms-auto text-sm tabular-nums text-muted">{s.report.atRisk(money(a.value_at_risk, cur))}</span> : null}
                    </div>
                    <p className="text-sm text-muted">{s.report.why[a.kind] ?? ""}</p>
                    {go ? <Link to={go.to} className="w-fit text-[13px] font-bold text-brand hover:underline">{go.label}</Link> : null}
                  </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
