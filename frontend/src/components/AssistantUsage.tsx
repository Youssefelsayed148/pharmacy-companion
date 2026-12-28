import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useAssistantUsage, useChange } from "../lib/automation";
import { useToast } from "../lib/toast";
import { numberLocale, s } from "../strings";
import { Card, ErrorBox, Field, primaryBtn } from "./Field";

const count = (n: number) => n.toLocaleString(numberLocale());

function Rows({ head, rows }: { head: string[]; rows: [string, number, number][] }) {
  return (
    <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label={head[0]}>
      <table className="w-full min-w-[360px] text-sm">
        <thead><tr className="border-b border-line text-xs text-muted">{head.map((h) => <th key={h} scope="col" className="py-2 pe-3 text-start font-semibold">{h}</th>)}</tr></thead>
        <tbody>
          {rows.map(([name, a, b]) => (
            <tr key={name} className="border-b border-line tabular-nums last:border-0">
              <th scope="row" className="py-2 pe-3 text-start font-semibold">{name}</th><td className="py-2 pe-3">{count(a)}</td><td className="py-2">{count(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Owner: how much the free-text assistant was used this month, and the shared limit. */
export function AssistantUsage() {
  const t = s.automation;
  const toast = useToast();
  const qc = useQueryClient();
  const { data, isError, refetch } = useAssistantUsage();
  const [typed, setTyped] = useState<string>();
  const [err, setErr] = useState("");
  const save = useChange((tokens: number | null) => api("/settings", { method: "PUT", body: JSON.stringify({ assistant_monthly_tokens: tokens }) }));
  if (isError) return <ErrorBox message={t.failed} onRetry={() => refetch()} retryLabel={s.retry} />;
  if (!data) return <p role="status" className="text-sm text-muted">{s.admin.loading}</p>;
  const limit = typed ?? String(data.budget_tokens ?? "");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = limit.trim();
    if (v && !/^[1-9]\d{0,8}$/.test(v)) { setErr(t.budgetInvalid); return; }
    setErr("");
    save.mutate(v ? Number(v) : null, {
      onSuccess: () => { setTyped(undefined); toast(t.saved); qc.invalidateQueries({ queryKey: ["settings"] }); },
      onError: () => setErr(t.failed),
    });
  };
  const facts: [string, string][] = [
    [t.questions, count(data.questions)], [t.tokens, count(data.tokens)], [t.budget, data.budget_tokens === null ? t.budgetNone : count(data.budget_tokens)],
    [t.refused, count((data.by_status.refused ?? 0) + (data.by_status.blocked ?? 0))], [t.flagged, count(data.answers_with_unverified_numbers)],
  ];
  return (
    <Card>
      <h2 className="text-lg font-bold">{t.usageTitle}</h2>
      <p className="mt-1 text-sm text-muted">{t.usageIntro}</p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {facts.map(([label, value]) => <div key={label}><dt className="text-xs font-semibold text-muted">{label}</dt><dd className="mt-0.5 text-base font-bold tabular-nums">{value}</dd></div>)}
      </dl>
      {data.questions === 0 ? <p className="mt-3 text-sm">{t.usageEmpty}</p> : <Rows head={[t.colPerson, t.questions, t.tokens]} rows={data.people.map((p) => [p.name, p.questions, p.tokens])} />}
      {data.tools.length ? <Rows head={[t.colTool, t.colCalls, t.colRefused]} rows={data.tools.map((x) => [s.assistant.tools[x.name] ?? x.name, x.calls, x.refused_or_failed])} /> : null}
      <form onSubmit={submit} noValidate className="mt-5 flex max-w-md flex-col gap-3">
        <Field id="ai-month" label={t.budgetField} hint={t.budgetHint} inputMode="numeric" autoComplete="off" value={limit} onChange={(e) => setTyped(e.target.value)} />
        {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger">{err}</p> : null}
        <div><button type="submit" disabled={save.isPending} className={primaryBtn}>{t.save}</button></div>
      </form>
    </Card>
  );
}
