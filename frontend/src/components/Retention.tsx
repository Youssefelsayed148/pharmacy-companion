import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, post } from "../lib/api";
import { dateTime } from "../lib/format";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ErrorBox, Field, ghostBtn, primaryBtn } from "./Field";

interface Log { key: string; days: number | null; min_days: number; max_days: number; rows: number; oldest: string | null }
interface Retained { logs: Log[]; last_run: { status: string; started_at: string; removed: Record<string, number> | null } | null }
type Periods = Record<string, number | null>;

/** Owner: how long each log is kept. A period can be saved only after seeing what it would remove. */
export function Retention() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data, isError, refetch } = useQuery({ queryKey: ["retention"], queryFn: () => api<Retained>("/retention") });
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  const preview = useMutation({ mutationFn: (periods: Periods) => post<{ would_remove: Record<string, number> }>("/retention/preview", { periods }) });
  const save = useMutation({
    mutationFn: (periods: Periods) => api<Retained>("/retention", { method: "PUT", body: JSON.stringify({ periods, confirm: true }) }),
    onSuccess: (r) => { qc.setQueryData(["retention"], r); setEdits({}); preview.reset(); toast(s.system.saved); },
    onError: () => setErr(s.system.saveFailed),
  });
  const name = (key: string) => s.system.logs[key] ?? key;
  const edit = (key: string, value: string) => { setEdits((p) => ({ ...p, [key]: value })); setErr(""); preview.reset(); };

  const check = (e: FormEvent) => {
    e.preventDefault();
    const periods: Periods = {};
    for (const log of data?.logs ?? []) {
      const text = (edits[log.key] ?? (log.days === null ? "" : String(log.days))).trim();
      if (text && !(/^\d{1,5}$/.test(text) && Number(text) >= log.min_days && Number(text) <= log.max_days)) {
        setErr(s.system.invalid(name(log.key), log.min_days, log.max_days));
        return;
      }
      periods[log.key] = text ? Number(text) : null;
    }
    setErr("");
    preview.mutate(periods, { onError: () => setErr(s.system.saveFailed) });
  };
  const removing = Object.entries(preview.data?.would_remove ?? {}).filter(([, n]) => n > 0);
  const last = data?.last_run;
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.system.keepTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.system.keepIntro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} /></div> : null}
      {data ? (
        <form onSubmit={check} noValidate className="mt-4 grid max-w-2xl gap-4 sm:grid-cols-2">
          {data.logs.map((log) => (
            <Field key={log.key} id={`keep-${log.key}`} label={name(log.key)} hint={s.system.logHint(log.rows, log.min_days)} inputMode="numeric" autoComplete="off"
              value={edits[log.key] ?? (log.days === null ? "" : String(log.days))} onChange={(e) => edit(log.key, e.target.value)} />
          ))}
          {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger sm:col-span-2">{err}</p> : null}
          {preview.data ? (
            <p role="status" className={`rounded-xl p-3 text-sm sm:col-span-2 ${removing.length ? "bg-warn-bg text-warn" : "bg-surface2"}`}>
              {removing.length ? s.system.previewSome(removing.map(([k, n]) => `${name(k)} (${n})`).join(", ")) : s.system.previewNone}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2 sm:col-span-2">
            <button type="submit" className={preview.data ? ghostBtn : primaryBtn} disabled={preview.isPending}>{s.system.preview}</button>
            {preview.data ? <button type="button" className={primaryBtn} disabled={save.isPending} onClick={() => save.mutate(preview.variables)}>{s.system.save}</button> : null}
          </div>
        </form>
      ) : null}
      {last ? (
        <p className="mt-3 text-[13px] text-muted">
          {last.status === "failed" ? s.system.lastRunFailed(dateTime(last.started_at))
            : s.system.lastRun(dateTime(last.started_at), Object.values(last.removed ?? {}).reduce((a, b) => a + b, 0))}
        </p>
      ) : null}
    </Card>
  );
}
