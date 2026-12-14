import { useAuth } from "../lib/auth";
import { useBackupStatus } from "../lib/queries";
import { s } from "../strings";

/** Pharmacist and owner see this when backups are late or failing. "Never" is shown only on the Admin screen. */
export function BackupBanner() {
  const { can } = useAuth();
  const { data } = useBackupStatus(can("pharmacist"));
  if (!can("pharmacist") || !data || data.state === "ok" || data.state === "never") return null;
  const failing = data.state === "failing";
  const when = data.last_ok_at ? new Date(data.last_ok_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : s.auth.backupUnknownWhen;
  const copy = data.state === "copy_failing";
  const title = copy ? s.auth.backupCopyTitle : failing ? s.auth.backupFailTitle : s.auth.backupLateTitle;
  const why = copy ? s.auth.backupCopyWhy(data.last_error ?? s.noValue) : failing ? s.auth.backupFailWhy(data.last_error ?? s.noValue) : s.auth.backupLateWhy(when);
  return (
    <div role="alert" className={`mx-4 mt-4 rounded-xl px-4 py-3 text-sm md:mx-8 ${failing ? "bg-danger-bg text-danger" : "bg-warn-bg text-warn"}`}>
      <strong className="font-bold">{title}.</strong> {why} {s.auth.backupAction}
    </div>
  );
}
