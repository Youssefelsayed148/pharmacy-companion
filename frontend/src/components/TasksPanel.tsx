import { useState, type FormEvent } from "react";
import { post } from "../lib/api";
import { assignTask, endTask, useChange, useTasks, type TaskRow } from "../lib/automation";
import { dateTime, shortDate, todayIso } from "../lib/format";
import { useAssignees } from "../lib/queries";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ErrorBox, Field, primaryBtn, VoidButton } from "./Field";
import { StatusChip } from "./StatusChip";

function AssigneeSelect({ id, label, hideLabel, value, disabled, onChange }: {
  id: string; label: string; hideLabel?: boolean; value: string; disabled?: boolean; onChange: (v: string) => void;
}) {
  const { data } = useAssignees(true);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={hideLabel ? "sr-only" : "text-[13px] font-semibold"}>{label}</label>
      <select id={id} className="min-h-11 rounded-xl border border-line bg-surface px-3 py-2.5 text-[15px]" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        <option value="">{s.automation.nobody}</option>
        {/* someone who has left the team since */}
        {value && !data?.some((u) => u.username === value) ? <option value={value}>{value}</option> : null}
        {data?.map((u) => <option key={u.username} value={u.username}>{u.name}</option>)}
      </select>
    </div>
  );
}

function Row({ task }: { task: TaskRow }) {
  const t = s.automation;
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const end = useChange(endTask);
  const assign = useChange(assignTask);
  const title = t.templateTask(task);
  const failed = { onError: () => toast(t.failed) };
  const overdue = task.status === "open" && task.due_on !== null && task.due_on < todayIso();
  return (
    <li className="py-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <h3 dir="auto" className="text-[15px] font-bold">{title}</h3>
        <StatusChip tone={task.source === "manual" ? "neutral" : "brand"}>{t.sources[task.source]}</StatusChip>
        {task.due_on ? <StatusChip tone={overdue ? "danger" : "neutral"}>{(overdue ? t.overdue : t.dueOn)(shortDate(task.due_on))}</StatusChip> : null}
      </div>
      {task.note ? <p dir="auto" className="mt-1 whitespace-pre-wrap text-sm text-muted">{task.note}</p> : null}
      {task.status === "open" ? (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <AssigneeSelect id={`task-${task.id}`} label={t.assigneeFor(title)} hideLabel value={task.assignee ?? ""} disabled={assign.isPending}
            onChange={(v) => assign.mutate({ id: task.id, assignee: v || null }, failed)} />
          <button type="button" className={primaryBtn} disabled={end.isPending} aria-label={t.doneLabel(title)}
            onClick={() => end.mutate({ id: task.id, end: "done" }, failed)}>{t.done}</button>
          <VoidButton label={t.cancelLabel(title)} voidText={t.cancel} ask={t.cancelAsk} yes={t.cancelYes} keep={t.keep} pending={end.isPending}
            confirming={asking} setConfirming={setAsking} onConfirm={() => end.mutate({ id: task.id, end: "cancel" }, failed)} />
        </div>
      ) : task.ended_at ? <p className="mt-1 text-[13px] text-muted">{t.ended(task.ended_by ?? s.noValue, dateTime(task.ended_at))}</p> : null}
    </li>
  );
}

export function TaskList({ status }: { status: TaskRow["status"] }) {
  const { data, isError, refetch } = useTasks(status);
  if (isError) return <ErrorBox message={s.automation.failed} onRetry={() => refetch()} retryLabel={s.retry} />;
  if (!data) return <p role="status" className="text-sm text-muted">{s.admin.loading}</p>;
  return (
    <Card label={s.automation.states[status]}>
      {data.length === 0 ? <p className="text-sm">{s.automation.empty}</p> : <ul className="divide-y divide-line">{data.map((t) => <Row key={t.id} task={t} />)}</ul>}
    </Card>
  );
}

const EMPTY = { title: "", note: "", assignee: "", due_on: "" };

export function AddTask() {
  const t = s.automation;
  const toast = useToast();
  const [f, setF] = useState(EMPTY);
  const [err, setErr] = useState("");
  const create = useChange((v: typeof EMPTY) => post("/tasks", { title: v.title.trim(), note: v.note.trim() || null, assignee: v.assignee || null, due_on: v.due_on || null }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!f.title.trim()) { setErr(t.titleMissing); return; }
    setErr("");
    create.mutate(f, { onSuccess: () => { setF(EMPTY); toast(t.added); }, onError: () => setErr(t.failed) });
  };
  return (
    <Card>
      <h2 className="text-lg font-bold">{t.addTitle}</h2>
      <form onSubmit={submit} noValidate aria-label={t.addTitle} className="mt-3 grid gap-4 sm:grid-cols-2">
        <Field id="task-title" label={t.taskTitle} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} autoComplete="off" required />
        <Field id="task-note" label={t.note} maxLength={2000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} autoComplete="off" />
        <Field id="task-due" label={t.due} type="date" value={f.due_on} onChange={(e) => setF({ ...f, due_on: e.target.value })} />
        <AssigneeSelect id="task-assignee" label={t.assignee} value={f.assignee} onChange={(v) => setF({ ...f, assignee: v })} />
        {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger sm:col-span-2">{err}</p> : null}
        <div className="sm:col-span-2"><button type="submit" disabled={create.isPending} className={primaryBtn}>{t.add}</button></div>
      </form>
    </Card>
  );
}
