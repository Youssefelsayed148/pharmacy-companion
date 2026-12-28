import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "../lib/api";
import { useFeatures, type FeatureName, type Features } from "../lib/features";
import { dateTime } from "../lib/format";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ErrorBox, primaryBtn } from "./Field";
import { StatusChip } from "./StatusChip";

interface SourceInfo {
  source_key: string; mapping: { name: string; hash: string } | null; mapping_error: string | null;
  tables: { table: string; mapped: boolean; missing_fields: string[]; rows: number; read_up_to: string | null }[];
}
interface Check { ok: boolean; error: string | null; missing: string[]; writable: string[]; clock_off_minutes: number | null }
interface Run { id: number; kind: string; status: string; started_at: string; error: string | null; detail: unknown }

const th = "py-2 pe-3 text-start font-semibold";

export function FeaturesTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data, isError, refetch } = useFeatures();
  const save = useMutation({
    mutationFn: (body: Partial<Record<FeatureName, boolean>>) => api<Features>("/features", { method: "PUT", body: JSON.stringify(body) }),
    onSuccess: (r) => { qc.setQueryData(["features"], r); qc.invalidateQueries(); toast(s.source.saved); },
    onError: () => toast(s.source.saveFailed),
  });
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.source.featuresTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.source.featuresIntro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} /></div> : (
        <ul className="mt-3 divide-y divide-line">
          {Object.entries(data ?? {}).map(([name, st]) => {
            // Only an owner switch can be changed here; a source or deployment block stays.
            const locked = !st.enabled && st.reason !== "off";
            return (
              <li key={name} className="py-2.5">
                <label className="flex min-h-11 items-center gap-3">
                  <input type="checkbox" className="size-5" checked={st.enabled} disabled={locked || save.isPending}
                    onChange={(e) => save.mutate({ [name]: e.target.checked })} />
                  <span className="flex-1 text-sm font-semibold">{s.source.features[name] ?? name}</span>
                  {st.reason && st.reason !== "off" ? <span className="text-[13px] text-muted">{s.source.reason(st.reason)}</span> : null}
                </label>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function SourceTab() {
  const info = useQuery({ queryKey: ["source"], queryFn: () => api<SourceInfo>("/source") });
  const runs = useQuery({ queryKey: ["sync-runs"], queryFn: () => api<Run[]>("/sync/runs?limit=20") });
  const check = useMutation({ mutationFn: () => post<Check>("/source/check", {}) });
  const c = check.data;
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.source.title}</h2>
      <p className="mt-1 text-sm text-muted">{s.source.intro}</p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="button" className={primaryBtn} disabled={check.isPending} onClick={() => check.mutate()}>{s.source.check}</button>
        {c ? <StatusChip tone={c.ok ? "ok" : "danger"}>{c.ok ? s.source.checkOk : s.source.checkFailed}</StatusChip> : null}
      </div>
      {c && !c.ok ? (
        <div role="alert" className="mt-3 rounded-xl bg-danger-bg p-3 text-sm text-danger">
          {c.error ? <p>{s.source.connectError(c.error)}</p> : null}
          {c.missing.length ? <p>{s.source.missing(c.missing.join(", "))}</p> : null}
          {c.writable.length ? <p>{s.source.writable(c.writable.join(", "))}</p> : null}
          {c.clock_off_minutes && Math.abs(c.clock_off_minutes) >= 5 ? <p>{s.source.clock(c.clock_off_minutes)}</p> : null}
        </div>
      ) : null}
      {info.isError ? <div className="mt-3"><ErrorBox message={s.error} onRetry={() => info.refetch()} retryLabel={s.retry} /></div> : null}
      {info.data?.mapping_error ? <p role="alert" className="mt-3 text-sm text-danger">{info.data.mapping_error}</p> : null}
      <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label={s.source.tablesTitle}>
        <table className="w-full min-w-[520px] text-sm">
          <caption className="sr-only">{s.source.tablesTitle}</caption>
          <thead><tr className="border-b border-line text-xs text-muted">
            <th scope="col" className={th}>{s.source.colTable}</th><th scope="col" className={th}>{s.source.colRows}</th>
            <th scope="col" className={th}>{s.source.colReadUpTo}</th><th scope="col" className={th}>{s.source.colMissing}</th>
          </tr></thead>
          <tbody>{info.data?.tables.map((t) => (
            <tr key={t.table} className="border-b border-line last:border-0">
              <th scope="row" className="py-2.5 pe-3 text-start font-semibold"><bdi dir="ltr">{t.table}</bdi></th>
              <td className="py-2.5 pe-3 tabular-nums">{t.rows}</td>
              <td className="py-2.5 pe-3 tabular-nums">{t.read_up_to ? dateTime(t.read_up_to) : s.noValue}</td>
              <td className="py-2.5 text-muted">{t.mapped ? t.missing_fields.join(", ") || s.noValue : s.source.notMapped}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <h3 className="mt-6 text-base font-bold">{s.source.runsTitle}</h3>
      <ul className="mt-2 divide-y divide-line">
        {runs.data?.map((r) => (
          <li key={r.id} className="py-2.5 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip tone={r.status === "ok" ? "ok" : r.status === "failed" ? "danger" : "neutral"}>{r.status}</StatusChip>
              <span className="font-semibold">{r.kind}</span><span className="text-muted tabular-nums">{dateTime(r.started_at)}</span>
            </div>
            {r.error ? <p className="mt-1 text-[13px] text-danger">{r.error}</p> : null}
            {r.detail ? <details className="mt-1 text-[13px]"><summary className="cursor-pointer text-muted">{s.source.differences}</summary><pre className="mt-1 overflow-x-auto rounded-lg bg-surface2 p-2" dir="ltr">{JSON.stringify(r.detail, null, 2)}</pre></details> : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
