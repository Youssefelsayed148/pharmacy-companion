import { post } from "../lib/api";
import { putAutomation, useAutomation, useChange, type AutomationInfo } from "../lib/automation";
import { shortDate } from "../lib/format";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ErrorBox, ghostBtn } from "./Field";
import { StatusChip, type Tone } from "./StatusChip";

const TONE: Record<AutomationInfo["messages"][number]["status"], Tone> = {
  pending: "warn", sending: "brand", sent: "ok", failed: "danger", unknown: "warn", skipped: "neutral",
};

function Switches({ values, labels, hint, disabled, onChange }: {
  values: Record<string, boolean>; labels: Record<string, string>; hint?: (key: string) => string | null; disabled: boolean; onChange: (key: string, on: boolean) => void;
}) {
  return (
    <ul className="mt-3 divide-y divide-line">
      {Object.entries(values).map(([key, on]) => (
        <li key={key} className="py-2.5">
          <label className="flex min-h-11 items-center gap-3">
            <input type="checkbox" className="size-5" checked={on} disabled={disabled} onChange={(e) => onChange(key, e.target.checked)} />
            <span className="flex-1 text-sm font-semibold">{labels[key] ?? key}</span>
            {hint?.(key) ? <span className="text-[13px] text-muted">{hint(key)}</span> : null}
          </label>
        </li>
      ))}
    </ul>
  );
}

/** Owner: which tasks are made and which Telegram messages are sent. */
export function Automation() {
  const t = s.automation;
  const toast = useToast();
  const { data, isError, refetch } = useAutomation();
  const save = useChange(putAutomation);
  const retry = useChange((id: number) => post(`/automation/messages/${id}/retry`, {}));
  const said = { onSuccess: () => toast(t.saved), onError: () => toast(t.failed) };
  if (isError) return <ErrorBox message={t.failed} onRetry={() => refetch()} retryLabel={s.retry} />;
  if (!data) return <p role="status" className="text-sm text-muted">{s.admin.loading}</p>;
  return (
    <>
      <Card>
        <h2 className="text-lg font-bold">{t.templatesTitle}</h2>
        <p className="mt-1 text-sm text-muted">{data.tasks.enabled ? t.templatesIntro : t.tasksOff}</p>
        <Switches values={data.templates} labels={t.templates} disabled={save.isPending} hint={(k) => (data.template_modules[k] ? null : t.moduleOff)}
          onChange={(k, on) => save.mutate({ templates: { [k]: on } }, said)} />
      </Card>
      <Card>
        <h2 className="text-lg font-bold">{t.sendsTitle}</h2>
        <p className="mt-1 text-sm text-muted">{t.sendsIntro}</p>
        {data.telegram.enabled ? null : <p className="mt-2 rounded-xl bg-warn-bg p-3 text-[13px] text-warn">{t.telegramOff}</p>}
        <Switches values={data.sends} labels={t.sends} disabled={save.isPending} onChange={(k, on) => save.mutate({ sends: { [k]: on } }, said)} />
        <h3 className="mt-5 text-base font-bold">{t.messagesTitle}</h3>
        {data.messages.length === 0 ? <p className="mt-2 text-sm text-muted">{t.messagesEmpty}</p> : (
          <ul className="mt-2 divide-y divide-line">
            {data.messages.map((m) => {
              const what = `${t.keys[m.key] ?? m.key}, ${shortDate(m.day)}`;
              return (
                <li key={m.id} className="py-2.5 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusChip tone={TONE[m.status]}>{t.messageStates[m.status]}</StatusChip>
                    <span className="font-semibold">{what}</span>
                    <span className="text-muted">{t.attempts(m.attempts)}</span>
                    {m.status === "failed" || m.status === "unknown" ? (
                      <button type="button" className={`${ghostBtn} ms-auto`} disabled={retry.isPending} aria-label={t.retryLabel(what)} onClick={() => retry.mutate(m.id, said)}>{t.retry}</button>
                    ) : null}
                  </div>
                  {m.status === "unknown" ? <p className="mt-1 text-[13px]">{t.unknownHint}</p> : null}
                  {m.error ? <p dir="auto" className="mt-1 text-[13px] text-danger">{m.error}</p> : null}
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </>
  );
}
