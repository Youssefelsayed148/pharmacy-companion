import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Card, ErrorBox, Field, ghostBtn, primaryBtn } from "../components/Field";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { AssistantUsage } from "../components/AssistantUsage";
import { Automation } from "../components/Automation";
import { FeaturesTab, SourceTab } from "../components/AdminSource";
import { Retention } from "../components/Retention";
import { StatusChip, type Tone } from "../components/StatusChip";
import { SignOutEveryone, SystemStatus } from "../components/SystemStatus";
import { api, ApiError, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { dateTime } from "../lib/format";
import { useActivity, useBackupRuns, useBackupStatus, useSettings, useUsers } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { AppUserRow, Role, Settings } from "../lib/types";
import { s } from "../strings";

const ROLES: Role[] = ["cashier", "pharmacist", "owner"];
const selectCls = "min-h-11 rounded-xl border border-line bg-surface px-3 py-2.5 text-[15px]";
const th = "py-2 pe-3 text-start font-semibold";

function Loading() { return <p role="status" className="text-sm text-muted">{s.admin.loading}</p>; }

// ---------- Users ----------

function UserRow({ u, isMe }: { u: AppUserRow; isMe: boolean }) {
  const toast = useToast();
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  const [confirmOff, setConfirmOff] = useState(false);
  const [reset, setReset] = useState(false);
  const [pw, setPw] = useState("");
  const name = u.display_name || u.username;
  const patch = useMutation({ mutationFn: (b: { role?: Role; active?: boolean }) => api<AppUserRow>(`/users/${u.id}`, { method: "PATCH", body: JSON.stringify(b) }) });
  const doPatch = (b: { role?: Role; active?: boolean }, ok: string) => {
    setErr("");
    patch.mutate(b, {
      onSuccess: () => { toast(ok); setConfirmOff(false); qc.invalidateQueries({ queryKey: ["users"] }); },
      onError: (e) => { setConfirmOff(false); setErr(e instanceof ApiError && e.status === 409 ? s.admin.lastOwner : s.admin.actionFailed); qc.invalidateQueries({ queryKey: ["users"] }); },
    });
  };
  const resetPw = useMutation({ mutationFn: () => post(`/users/${u.id}/password`, { new_password: pw }) });
  const submitReset = (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (pw.length < 10) { setErr(s.admin.passwordShort); return; }
    resetPw.mutate(undefined, {
      onSuccess: () => { toast(s.admin.resetDone(name)); setReset(false); setPw(""); },
      onError: (e) => setErr(e instanceof ApiError && e.status === 422 ? s.admin.passwordShort : s.admin.actionFailed),
    });
  };
  return (
    <>
      <tr className="border-b border-line align-top last:border-0">
        <th scope="row" className="py-3 pe-3 text-start font-semibold">
          {u.username}{isMe ? <span className="ms-2 text-xs font-normal text-muted">({s.admin.you})</span> : null}
          {u.display_name ? <div className="text-[13px] font-normal text-muted">{u.display_name}</div> : null}
        </th>
        <td className="py-3 pe-3">
          <label className="sr-only" htmlFor={`role-${u.id}`}>{s.admin.roleFor(u.username)}</label>
          <select id={`role-${u.id}`} className={selectCls} value={u.role} disabled={patch.isPending}
            onChange={(e) => doPatch({ role: e.target.value as Role }, s.admin.roleChanged(u.username, s.auth.roles[e.target.value as Role]))}>
            {ROLES.map((r) => <option key={r} value={r}>{s.auth.roles[r]}</option>)}
          </select>
        </td>
        <td className="py-3 pe-3"><StatusChip tone={u.active ? "ok" : "neutral"}>{u.active ? s.admin.active : s.admin.disabled}</StatusChip></td>
        <td className="py-3">
          <div className="flex flex-wrap gap-2">
            {u.active ? (
              <button type="button" onClick={() => setConfirmOff(true)} aria-label={`${s.admin.disable} ${u.username}`} className={ghostBtn}>{s.admin.disable}</button>
            ) : (
              <button type="button" disabled={patch.isPending} onClick={() => doPatch({ active: true }, s.admin.userEnabled(name))} aria-label={`${s.admin.enable} ${u.username}`} className={ghostBtn}>{s.admin.enable}</button>
            )}
            <button type="button" onClick={() => { setReset((r) => !r); setErr(""); }} aria-label={s.admin.resetFor(u.username)} className={ghostBtn}>{s.admin.resetPassword}</button>
          </div>
        </td>
      </tr>
      {(confirmOff || reset || err) && (
        <tr className="border-b border-line last:border-0">
          <td colSpan={4} className="pb-3">
            {confirmOff ? (
              <div role="group" aria-label={`${s.admin.disable} ${u.username}`} className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger">
                <p>{s.admin.disableAsk(name)}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" disabled={patch.isPending} onClick={() => doPatch({ active: false }, s.admin.userDisabled(name))} className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-bold text-danger">{s.admin.disableYes}</button>
                  <button type="button" onClick={() => setConfirmOff(false)} className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-semibold text-text">{s.admin.keep}</button>
                </div>
              </div>
            ) : null}
            {reset ? (
              <form onSubmit={submitReset} aria-label={s.admin.resetFor(u.username)} className="mt-2 flex max-w-md flex-col gap-3 rounded-xl bg-surface2 p-4">
                <Field id={`reset-${u.id}`} label={s.admin.resetFor(u.username)} hint={s.admin.resetHint} type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" required />
                <div className="flex gap-2">
                  <button type="submit" disabled={resetPw.isPending} className={primaryBtn}>{s.auth.save}</button>
                  <button type="button" onClick={() => { setReset(false); setPw(""); setErr(""); }} className={ghostBtn}>{s.auth.cancel}</button>
                </div>
              </form>
            ) : null}
            {err ? <p role="alert" className="mt-2 rounded-xl bg-danger-bg p-3 text-[13px] text-danger">{err}</p> : null}
          </td>
        </tr>
      )}
    </>
  );
}

function AddUser() {
  const toast = useToast();
  const qc = useQueryClient();
  const [username, setUsername] = useState(""); const [display, setDisplay] = useState("");
  const [password, setPassword] = useState(""); const [role, setRole] = useState<Role>("cashier");
  const [err, setErr] = useState("");
  const create = useMutation({ mutationFn: () => post("/users", { username: username.trim(), password, role, display_name: display.trim() || null }) });
  const submit = (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (!/^[A-Za-z0-9_.-]{2,60}$/.test(username.trim())) { setErr(s.admin.usernameInvalid); return; }
    if (password.length < 10) { setErr(s.admin.passwordShort); return; }
    create.mutate(undefined, {
      onSuccess: () => { toast(s.admin.userAdded(username.trim())); setUsername(""); setDisplay(""); setPassword(""); qc.invalidateQueries({ queryKey: ["users"] }); },
      onError: (x) => setErr(x instanceof ApiError && x.status === 409 ? s.admin.usernameTaken : x instanceof ApiError && x.status === 422 ? s.admin.passwordShort : s.admin.actionFailed),
    });
  };
  return (
    <form onSubmit={submit} aria-label={s.admin.addUser} className="mt-5 grid gap-4 rounded-xl bg-surface2 p-4 sm:grid-cols-2">
      <h3 className="text-sm font-bold sm:col-span-2">{s.admin.addUser}</h3>
      <Field id="nu-name" label={s.admin.newUsername} hint={s.admin.newUsernameHint} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" required />
      <Field id="nu-display" label={s.admin.newDisplayName} value={display} onChange={(e) => setDisplay(e.target.value)} autoComplete="off" />
      <Field id="nu-pass" label={s.admin.newPassword} hint={s.admin.newPasswordHint} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required />
      <div className="flex flex-col gap-1.5">
        <label htmlFor="nu-role" className="text-[13px] font-semibold">{s.admin.newRole}</label>
        <select id="nu-role" className={selectCls} value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((r) => <option key={r} value={r}>{s.auth.roles[r]}</option>)}
        </select>
      </div>
      {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger sm:col-span-2">{err}</p> : null}
      <div className="sm:col-span-2"><button type="submit" disabled={create.isPending} className={primaryBtn}>{create.isPending ? s.admin.creating : s.admin.create}</button></div>
    </form>
  );
}

function UsersTab() {
  const { data, isError, refetch } = useUsers();
  const { user } = useAuth();
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.admin.usersTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.admin.usersIntro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.admin.error} onRetry={() => refetch()} retryLabel={s.admin.retry} /></div> : !data ? <div className="mt-3"><Loading /></div> : (
        <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={s.admin.usersTitle}>
          <table className="w-full min-w-[560px] text-sm">
            <caption className="sr-only">{s.admin.usersTitle}</caption>
            <thead><tr className="border-b border-line text-xs text-muted">
              <th scope="col" className={th}>{s.admin.colUser}</th><th scope="col" className={th}>{s.admin.colRole}</th>
              <th scope="col" className={th}>{s.admin.colStatus}</th><th scope="col" className={th}>{s.admin.colActions}</th>
            </tr></thead>
            <tbody>{data.map((u) => <UserRow key={u.id} u={u} isMe={u.username === user?.username} />)}</tbody>
          </table>
        </div>
      )}
      <SignOutEveryone />
      <AddUser />
    </Card>
  );
}

// ---------- Activity ----------

const ACTION_KEYS = Object.keys(s.admin.actions);
const detailText = (d: Record<string, unknown> | null) => (d ? Object.entries(d).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(", ") : "");

function ActivityTab() {
  const [action, setAction] = useState("");
  const { data, isError, refetch } = useActivity(action);
  const label = (a: string) => s.admin.actions[a] ?? a;
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.admin.activityTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.admin.activityIntro}</p>
      <div className="mt-3 flex flex-col gap-1.5 sm:max-w-xs">
        <label htmlFor="act-filter" className="text-[13px] font-semibold">{s.admin.filter}</label>
        <select id="act-filter" className={selectCls} value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="">{s.admin.filterAll}</option>
          {ACTION_KEYS.map((k) => <option key={k} value={k}>{label(k)}</option>)}
        </select>
      </div>
      {isError ? <div className="mt-3"><ErrorBox message={s.admin.error} onRetry={() => refetch()} retryLabel={s.admin.retry} /></div> : !data ? <div className="mt-3"><Loading /></div> : data.length === 0 ? <p className="mt-3 text-sm text-muted">{s.admin.activityEmpty}</p> : (
        <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={s.admin.activityTitle}>
          <table className="w-full min-w-[640px] text-sm">
            <caption className="sr-only">{s.admin.activityTitle}</caption>
            <thead><tr className="border-b border-line text-xs text-muted">
              <th scope="col" className={th}>{s.admin.colWhen}</th><th scope="col" className={th}>{s.admin.colWho}</th>
              <th scope="col" className={th}>{s.admin.colAction}</th><th scope="col" className={th}>{s.admin.colTarget}</th><th scope="col" className={th}>{s.admin.colDetail}</th>
            </tr></thead>
            <tbody>
              {data.map((a) => (
                <tr key={a.id} className="border-b border-line align-top last:border-0">
                  <th scope="row" className="whitespace-nowrap py-2.5 pe-3 text-start font-normal tabular-nums">{dateTime(a.at)}</th>
                  <td className="py-2.5 pe-3 font-semibold">{a.username ?? s.noValue}</td>
                  <td className="py-2.5 pe-3">{label(a.action)}</td>
                  <td className="py-2.5 pe-3">{a.target ?? s.noValue}</td>
                  <td className="py-2.5 text-[13px] text-muted"><bdi dir="ltr">{detailText(a.detail)}</bdi></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

// ---------- Backups ----------

const STATE_TONE: Record<string, Tone> = { ok: "ok", late: "warn", failing: "danger", copy_failing: "warn", never: "neutral" };
const sizeText = (b: number | null) => (b == null ? s.noValue : b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`);

function BackupsTab() {
  const qc = useQueryClient();
  const { data: st, isError, refetch } = useBackupStatus(true);
  const { data: runs } = useBackupRuns();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const run = useMutation({ mutationFn: () => post<{ file_name: string }>("/backups/run", {}) });
  const go = () => {
    setMsg(null);
    run.mutate(undefined, {
      onSuccess: (r) => setMsg({ ok: true, text: s.admin.backupDone(r.file_name) }),
      onError: (e) => setMsg({ ok: false, text: s.admin.backupFailed(e instanceof ApiError ? e.detail || e.message : s.noValue) }),
      onSettled: () => { qc.invalidateQueries({ queryKey: ["backup-status"] }); qc.invalidateQueries({ queryKey: ["backup-runs"] }); },
    });
  };
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.admin.backupsTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.admin.backupsIntro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.admin.error} onRetry={() => refetch()} retryLabel={s.admin.retry} /></div> : !st ? <div className="mt-3"><Loading /></div> : (
        <div className="mt-4 rounded-xl bg-surface2 p-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <StatusChip tone={STATE_TONE[st.state]}>{s.admin.states[st.state]}</StatusChip>
            <span className="text-sm">{s.admin.lastGood}: <strong>{st.last_ok_at ? dateTime(st.last_ok_at) : s.admin.never}</strong></span>
          </div>
          {st.last_error ? <p className="mt-2 text-sm text-danger">{st.last_error}</p> : null}
          <p className="mt-2 text-sm text-muted">{s.admin.stateAction[st.state]}</p>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="button" onClick={go} disabled={run.isPending} className={primaryBtn}>{s.admin.backupNow}</button>
        {run.isPending ? <span role="status" className="text-sm text-muted">{s.admin.backingUp}</span> : null}
      </div>
      {msg ? <p role={msg.ok ? "status" : "alert"} className={`mt-3 rounded-xl p-3 text-sm ${msg.ok ? "bg-ok-bg text-ok" : "bg-danger-bg text-danger"}`}>{msg.text}</p> : null}
      <h3 className="mt-6 text-base font-bold">{s.admin.runsTitle}</h3>
      {!runs ? <div className="mt-2"><Loading /></div> : runs.length === 0 ? <p className="mt-2 text-sm text-muted">{s.admin.runsEmpty}</p> : (
        <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={s.admin.runsTitle}>
          <table className="w-full min-w-[520px] text-sm">
            <caption className="sr-only">{s.admin.runsTitle}</caption>
            <thead><tr className="border-b border-line text-xs text-muted">
              <th scope="col" className={th}>{s.admin.colWhen}</th><th scope="col" className={th}>{s.admin.colStatus}</th>
              <th scope="col" className={th}>{s.admin.colFile}</th><th scope="col" className={th}>{s.admin.colSize}</th>
            </tr></thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="border-b border-line align-top last:border-0">
                  <th scope="row" className="whitespace-nowrap py-2.5 pe-3 text-start font-normal tabular-nums">{dateTime(r.started_at)}</th>
                  <td className="py-2.5 pe-3"><StatusChip tone={r.status === "ok" ? "ok" : r.status === "failed" ? "danger" : "neutral"}>{s.admin.runStatus[r.status] ?? r.status}</StatusChip>
                    {r.error ? <div className="mt-1 text-[13px] text-danger">{r.error}</div> : null}</td>
                  <td className="py-2.5 pe-3 text-[13px]"><bdi dir="ltr">{r.file_name ?? s.noValue}</bdi></td>
                  <td className="py-2.5 tabular-nums"><bdi dir="ltr">{sizeText(r.size_bytes)}</bdi></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

// ---------- Settings ----------

function SettingsTab() {
  const { data, isError, refetch } = useSettings();
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ currency: "", daily_target: "", owner_name: "", pharmacy_name: "", report_hour: "", aq: "", at: "" });
  const [errs, setErrs] = useState<{ target?: string; hour?: string; aq?: string; at?: string; form?: string }>({});
  useEffect(() => {
    if (data) setF({ currency: data.currency ?? "", daily_target: data.daily_target ?? "", owner_name: data.owner_name ?? "", pharmacy_name: data.pharmacy_name ?? "", report_hour: data.report_hour == null ? "" : String(data.report_hour), aq: String(data.assistant_daily_questions), at: String(data.assistant_daily_tokens) });
  }, [data]);
  const save = useMutation({ mutationFn: (b: Record<string, unknown>) => api<Settings>("/settings", { method: "PUT", body: JSON.stringify(b) }) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const next: typeof errs = {};
    const target = f.daily_target.trim();
    if (target && !(Number.isFinite(Number(target)) && Number(target) > 0)) next.target = s.admin.targetInvalid;
    const hour = f.report_hour.trim();
    if (hour && !(/^\d+$/.test(hour) && Number(hour) >= 0 && Number(hour) <= 23)) next.hour = s.admin.hourInvalid;
    const aq = f.aq.trim(), at = f.at.trim();
    if (aq && !/^\d+$/.test(aq)) next.aq = s.admin.capInvalid;
    if (at && !/^\d+$/.test(at)) next.at = s.admin.capInvalid;
    setErrs(next);
    if (next.target || next.hour || next.aq || next.at) return;
    save.mutate({
      currency: f.currency.trim() || null, daily_target: target || null, owner_name: f.owner_name.trim() || null,
      pharmacy_name: f.pharmacy_name.trim() || null, report_hour: hour ? Number(hour) : null,
      assistant_daily_questions: aq ? Number(aq) : null, assistant_daily_tokens: at ? Number(at) : null,
    }, {
      onSuccess: (r) => { qc.setQueryData(["settings"], r); qc.invalidateQueries(); toast(s.admin.settingsSaved); },
      onError: (x) => setErrs({ form: x instanceof ApiError && x.status === 422 ? s.admin.settingsInvalid : s.admin.actionFailed }),
    });
  };
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.admin.settingsTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.admin.settingsIntro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.admin.error} onRetry={() => refetch()} retryLabel={s.admin.retry} /></div> : !data ? <div className="mt-3"><Loading /></div> : (
        <form onSubmit={submit} noValidate className="mt-4 grid max-w-2xl gap-4 sm:grid-cols-2">
          <Field id="set-currency" label={s.admin.currency} hint={s.admin.currencyHint} maxLength={10} value={f.currency} onChange={set("currency")} autoComplete="off" />
          <div>
            <Field id="set-target" label={s.admin.dailyTarget} hint={s.admin.dailyTargetHint} inputMode="decimal" value={f.daily_target} onChange={set("daily_target")} autoComplete="off" aria-invalid={!!errs.target} />
            {errs.target ? <p role="alert" className="mt-1 text-[13px] text-danger">{errs.target}</p> : null}
          </div>
          <Field id="set-owner" label={s.admin.ownerName} maxLength={100} value={f.owner_name} onChange={set("owner_name")} autoComplete="off" />
          <Field id="set-pharmacy" label={s.admin.pharmacyName} maxLength={100} value={f.pharmacy_name} onChange={set("pharmacy_name")} autoComplete="off" />
          <div>
            <Field id="set-hour" label={s.admin.reportHour} hint={s.admin.reportHourHint} inputMode="numeric" value={f.report_hour} onChange={set("report_hour")} autoComplete="off" aria-invalid={!!errs.hour} />
            {errs.hour ? <p role="alert" className="mt-1 text-[13px] text-danger">{errs.hour}</p> : null}
          </div>
          <div>
            <Field id="set-aq" label={s.admin.assistantQuestions} hint={s.admin.assistantQuestionsHint} inputMode="numeric" value={f.aq} onChange={set("aq")} autoComplete="off" aria-invalid={!!errs.aq} />
            {errs.aq ? <p role="alert" className="mt-1 text-[13px] text-danger">{errs.aq}</p> : null}
          </div>
          <div>
            <Field id="set-at" label={s.admin.assistantTokens} hint={s.admin.assistantTokensHint} inputMode="numeric" value={f.at} onChange={set("at")} autoComplete="off" aria-invalid={!!errs.at} />
            {errs.at ? <p role="alert" className="mt-1 text-[13px] text-danger">{errs.at}</p> : null}
          </div>
          {errs.form ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger sm:col-span-2">{errs.form}</p> : null}
          <div className="sm:col-span-2"><button type="submit" disabled={save.isPending} className={primaryBtn}>{save.isPending ? s.admin.saving : s.admin.saveSettings}</button></div>
        </form>
      )}
    </Card>
  );
}

// ---------- Planning ----------

const PLAN = { rate_window_days: [7, 365], lead_time_days: [0, 365], cover_days: [1, 365], overstock_days: [14, 1095], dead_stock_days: [7, 1095], on_order_days: [1, 365] } as const;
type PlanKey = keyof typeof PLAN;
const PLAN_KEYS = Object.keys(PLAN) as PlanKey[];

function PlanningCard() {
  const { data } = useSettings();
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState<Partial<Record<PlanKey, string>>>({});
  const [budget, setBudget] = useState<string>();
  const [err, setErr] = useState("");
  const save = useMutation({ mutationFn: (b: Partial<Record<PlanKey, number | null>> & { monthly_purchase_budget?: string | null }) => api<Settings>("/settings", { method: "PUT", body: JSON.stringify(b) }) });
  if (!data) return null;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body: Partial<Record<PlanKey, number | null>> & { monthly_purchase_budget?: string | null } = {};
    if (budget !== undefined) {
      if (budget.trim() && !/^\d+(\.\d{1,2})?$/.test(budget.trim())) return setErr(s.admin.budgetInvalid);
      body.monthly_purchase_budget = budget.trim() || null;
    }
    for (const k of PLAN_KEYS) {
      const v = f[k]?.trim();
      if (v === undefined) continue;
      const [low, high] = PLAN[k];
      if (v && !(/^\d+$/.test(v) && Number(v) >= low && Number(v) <= high)) return setErr(s.admin.planInvalid(s.admin.plan[k], low, high));
      body[k] = v ? Number(v) : null;
    }
    setErr("");
    save.mutate(body, {
      onSuccess: (r) => { qc.setQueryData(["settings"], r); qc.invalidateQueries(); setF({}); setBudget(undefined); toast(s.admin.settingsSaved); },
      onError: () => setErr(s.admin.actionFailed),
    });
  };
  return (
    <Card>
      <h2 className="text-lg font-bold">{s.admin.planTitle}</h2>
      <p className="mt-1 text-sm text-muted">{s.admin.planIntro}</p>
      <form onSubmit={submit} noValidate className="mt-4 grid max-w-2xl gap-4 sm:grid-cols-2">
        {PLAN_KEYS.map((k) => <Field key={k} id={`plan-${k}`} label={s.admin.plan[k]} inputMode="numeric" autoComplete="off" value={f[k] ?? String(data[k])} onChange={(e) => setF((p) => ({ ...p, [k]: e.target.value }))} />)}
        <Field id="plan-budget" label={s.admin.budget} hint={s.admin.budgetHint} inputMode="decimal" autoComplete="off" value={budget ?? data.monthly_purchase_budget ?? ""} onChange={(e) => setBudget(e.target.value)} />
        {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger sm:col-span-2">{err}</p> : null}
        <div className="sm:col-span-2"><button type="submit" disabled={save.isPending} className={primaryBtn}>{save.isPending ? s.admin.saving : s.admin.saveSettings}</button></div>
      </form>
    </Card>
  );
}

// ---------- Screen ----------

export function Admin() {
  const [params, setParams] = useSearchParams();
  const tab = ["users", "activity", "backups", "settings", "features", "source", "automation", "system"].includes(params.get("tab") ?? "") ? params.get("tab")! : "users";
  const tabs = [
    { value: "users", label: s.admin.tabs.users }, { value: "activity", label: s.admin.tabs.activity },
    { value: "backups", label: s.admin.tabs.backups }, { value: "settings", label: s.admin.tabs.settings },
    { value: "features", label: s.admin.tabs.features }, { value: "source", label: s.admin.tabs.source },
    { value: "automation", label: s.automation.tab }, { value: "system", label: s.system.tab },
  ];
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <h1 className="text-[28px] font-extrabold tracking-tight">{s.admin.title}</h1>
      <SegmentedTabs value={tab} onChange={(v) => setParams({ tab: v }, { replace: true })} tabs={tabs} label={s.admin.tabsLabel}>
        {tab === "users" ? <UsersTab /> : tab === "activity" ? <ActivityTab /> : tab === "backups" ? <BackupsTab />
          : tab === "features" ? <FeaturesTab /> : tab === "source" ? <SourceTab /> : tab === "system" ? <div className="flex flex-col gap-5"><SystemStatus /><Retention /></div> : tab === "automation" ? <div className="flex flex-col gap-5"><Automation /><AssistantUsage /></div> : <div className="flex flex-col gap-5"><SettingsTab /><PlanningCard /></div>}
      </SegmentedTabs>
    </div>
  );
}
