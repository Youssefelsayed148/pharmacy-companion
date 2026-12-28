import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { StatusChip, type Tone } from "../components/StatusChip";
import { money } from "../lib/format";
import { useSettings, useStock } from "../lib/queries";
import { useAuth } from "../lib/auth";
import { useOn } from "../lib/features";
import { StockChecks } from "../components/StockChecks";
import type { StockRow } from "../lib/types";
import { s } from "../strings";

const PAGE = 50;
const TAB_KEYS = ["all", "low", "expiring", "dead", "over", "checks"] as const;
const HEALTH_TONE: Record<StockRow["health"], Tone> = { out: "danger", low: "warn", ok: "ok", unknown: "neutral" };

function LevelBar({ row }: { row: StockRow }) {
  if (row.stock === null || row.min_qty === null) return <span className="text-xs tabular-nums text-muted">{row.stock ?? s.noValue}</span>;
  const text = s.stock.level(row.stock, row.min_qty);
  const width = Math.min(100, Math.max(0, (row.stock / Math.max(row.min_qty, 1)) * 100));
  const short = row.stock < row.min_qty;
  return (
    <div className="min-w-32">
      <div role="img" aria-label={text} className="h-2 overflow-hidden rounded-full bg-surface2">
        <div className={`h-full rounded-full ${short ? "bg-danger" : "bg-brand"}`} style={{ width: `${width}%`, transition: "width .6s ease" }} />
      </div>
      <div className="mt-1 text-xs tabular-nums text-muted">{text}</div>
    </div>
  );
}

function Chips({ row }: { row: StockRow }) {
  return (
    <>
      <StatusChip tone={HEALTH_TONE[row.health]}>{s.stock.health[row.health]}</StatusChip>
      {row.expired_qty > 0 ? <StatusChip tone="danger">{s.expiredNotCounted(row.expired_qty)}</StatusChip> : null}
      {row.has_expiry_alert ? <StatusChip tone="warn">{s.stock.chipExpiring}</StatusChip> : null}
      {row.is_dead ? <StatusChip tone="neutral">{s.stock.chipDead}</StatusChip> : null}
      {row.is_overstocked ? <StatusChip tone="neutral">{s.stock.chipOver}</StatusChip> : null}
    </>
  );
}

export function Stock() {
  const [params, setParams] = useSearchParams();
  const tabParam = params.get("tab") ?? "all";
  const tab = (TAB_KEYS as readonly string[]).includes(tabParam) ? tabParam : "all";
  const q = params.get("q") ?? "";
  const [input, setInput] = useState(q);
  const [offset, setOffset] = useState(0);
  const { data: settings } = useSettings();
  const on = useOn();
  const { can } = useAuth();
  const checks = tab === "checks";
  const cur = settings?.currency ?? null;
  const { data, isLoading, isError, refetch } = useStock(checks ? "all" : tab, q, PAGE, offset);

  const update = (fn: (n: URLSearchParams) => void) =>
    setParams((prev) => { const n = new URLSearchParams(prev); fn(n); return n; });

  // Debounced search: write the text into the URL after a short pause.
  useEffect(() => {
    if (input === q) return;
    const t = setTimeout(() => { update((n) => { if (input) n.set("q", input); else n.delete("q"); }); setOffset(0); }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [input, q]);

  const openItem = (id: string) => update((n) => n.set("item", id));
  const rows = data?.items ?? [];
  const total = data?.total ?? 0;
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + PAGE, total);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <h1 className="text-[28px] font-extrabold tracking-tight">{s.stock.title}</h1>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedTabs
          value={tab} label={s.stock.tabsLabel}
          onChange={(v) => { update((n) => n.set("tab", v)); setOffset(0); }}
          tabs={TAB_KEYS.filter((k) => (k !== "checks" || can("pharmacist")) && on(k === "expiring" ? "expiry" : k === "dead" ? "dead_stock" : k === "over" ? "overstock" : undefined)).map((k) => ({ value: k, label: s.stock.tabs[k] }))}
        />
        <div className="flex min-w-60 flex-1 basis-60 flex-col gap-1 sm:max-w-sm">
          <label htmlFor="stock-search" className="text-xs font-semibold text-muted">{s.stock.searchLabel}</label>
          <input id="stock-search" type="search" value={input} onChange={(e) => setInput(e.target.value)} placeholder={s.stock.searchPlaceholder}
            className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm" />
        </div>
      </div>

      {checks ? <StockChecks onOpen={openItem} /> : isError ? (
        <div role="alert" className="rounded-xl bg-danger-bg p-4 text-danger">
          {s.stock.error} <button type="button" onClick={() => refetch()} className="ms-2 font-bold underline">{s.stock.retry}</button>
        </div>
      ) : isLoading ? (
        <p role="status" className="text-muted">{s.stock.loading}</p>
      ) : rows.length === 0 ? (
        <div className="rounded-[18px] border border-line bg-surface p-6 shadow-card">
          <p className="font-bold">{s.stock.empty}</p>
          <p className="mt-1 text-sm text-muted">{s.stock.emptyWhy}</p>
          {q ? <button type="button" onClick={() => { setInput(""); update((n) => n.delete("q")); }} className="mt-3 rounded-[10px] border border-line px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2">{s.stock.clearSearch}</button> : null}
        </div>
      ) : (
        <>
          <div className="hidden overflow-x-auto rounded-[18px] border border-line bg-surface shadow-card md:block">
            <table className="w-full border-collapse text-sm">
              <caption className="sr-only">{s.stock.tableCaption}</caption>
              <thead>
                <tr className="border-b border-line text-start text-xs font-bold uppercase tracking-wider text-muted">
                  <th scope="col" className="px-4 py-3 text-start">{s.stock.columns.item}</th>
                  <th scope="col" className="px-4 py-3 text-start">{s.stock.columns.supplier}</th>
                  <th scope="col" className="px-4 py-3 text-start">{s.stock.columns.health}</th>
                  <th scope="col" className="px-4 py-3 text-start">{s.stock.columns.level}</th>
                  <th scope="col" className="px-4 py-3 text-end">{s.stock.columns.cover}</th>
                  <th scope="col" className="px-4 py-3 text-end">{s.stock.columns.sold}</th>
                  <th scope="col" className="px-4 py-3 text-end">{s.stock.columns.value}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.item_source_id} className="fade-up border-b border-line last:border-b-0 hover:bg-surface2">
                    <th scope="row" className="px-4 py-3 text-start font-semibold">
                      <button type="button" onClick={() => openItem(r.item_source_id)} aria-label={s.stock.openItem(r.name)} className="text-start text-brand hover:underline">{r.name}</button>
                    </th>
                    <td className="px-4 py-3 text-muted">{r.supplier_name ?? s.stock.noSupplier}</td>
                    <td className="px-4 py-3"><div className="flex flex-wrap gap-1.5"><Chips row={r} /></div></td>
                    <td className="px-4 py-3"><LevelBar row={r} /></td>
                    <td className="px-4 py-3 text-end tabular-nums">{r.days_of_cover === null ? s.noValue : s.stock.coverDays(r.days_of_cover)}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{r.units_30d ?? s.noValue}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{money(r.value, cur)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="flex flex-col gap-3 md:hidden">
            {rows.map((r) => (
              <li key={r.item_source_id} className="fade-up rounded-[18px] border border-line bg-surface p-4 shadow-card">
                <button type="button" onClick={() => openItem(r.item_source_id)} aria-label={s.stock.openItem(r.name)} className="text-start text-base font-bold text-brand">{r.name}</button>
                <div className="mt-0.5 text-xs text-muted">{r.supplier_name ?? s.stock.noSupplier}</div>
                <div className="mt-2 flex flex-wrap gap-1.5"><Chips row={r} /></div>
                <div className="mt-3"><LevelBar row={r} /></div>
                <dl className="mt-3 grid grid-cols-3 gap-2 text-sm">
                  <div><dt className="text-xs text-muted">{s.stock.columns.cover}</dt><dd className="font-semibold tabular-nums">{r.days_of_cover === null ? s.noValue : s.stock.coverDays(r.days_of_cover)}</dd></div>
                  <div><dt className="text-xs text-muted">{s.stock.columns.sold}</dt><dd className="font-semibold tabular-nums">{r.units_30d === null ? s.noValue : s.stock.soldUnits(r.units_30d)}</dd></div>
                  <div><dt className="text-xs text-muted">{s.stock.columns.value}</dt><dd className="font-semibold tabular-nums">{money(r.value, cur)}</dd></div>
                </dl>
              </li>
            ))}
          </ul>

          <nav aria-label={s.stock.pagingLabel} className="flex flex-wrap items-center justify-between gap-3">
            <span role="status" className="text-sm text-muted tabular-nums">{s.stock.showing(from, to, total)}</span>
            <div className="flex gap-2">
              <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))} className="rounded-[10px] border border-line px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2 disabled:opacity-50">{s.stock.previous}</button>
              <button type="button" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)} className="rounded-[10px] border border-line px-3.5 py-2.5 text-[13px] font-semibold hover:bg-surface2 disabled:opacity-50">{s.stock.next}</button>
            </div>
          </nav>
        </>
      )}
    </div>
  );
}
