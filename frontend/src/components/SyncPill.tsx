import { useSyncStatus } from "../lib/queries";
import { agoText } from "../lib/format";
import { s } from "../strings/en";
import { useLive } from "../lib/live";

/** "Last synced" indicator in the top bar. Always shows the sync state in words. */
export function SyncPill() {
  const { data } = useSyncStatus();
  const { connected } = useLive();
  const state = data?.state ?? "never";
  const tone = state === "ok" ? "bg-ok-bg text-ok" : state === "never" ? "bg-surface2 text-muted" : state === "late" ? "bg-warn-bg text-warn" : "bg-danger-bg text-danger";
  const text = state === "ok" ? s.sync.ok(agoText(data?.seconds_since_last_sync ?? null)) : s.sync[state];
  return (
    <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-[13px] font-semibold ${tone}`}>
      <span className={`size-2 rounded-full bg-current ${state === "ok" && connected ? "pulse-dot" : ""}`} aria-hidden="true" />
      <span aria-live="polite">{text}</span>
    </span>
  );
}
