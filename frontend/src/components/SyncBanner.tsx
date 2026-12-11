import { useSyncStatus } from "../lib/queries";
import { agoText } from "../lib/format";
import { s } from "../strings/en";

/** A clear warning when the sync is late or failing: what is wrong, why, and what to do. */
export function SyncBanner() {
  const { data } = useSyncStatus();
  if (!data || data.state === "ok") return null;
  const failing = data.state === "failing";
  const err = data.last_delta?.status === "failed" ? data.last_delta.error : data.last_reconcile?.error;
  const title = data.state === "never" ? s.sync.never : failing ? s.sync.bannerFailTitle : s.sync.bannerLateTitle;
  const why = data.state === "never" ? s.sync.bannerNever : failing ? s.sync.bannerFailWhy(err ?? s.noValue) : s.sync.bannerLateWhy(agoText(data.seconds_since_last_sync));
  const tone = failing ? "bg-danger-bg text-danger" : data.state === "late" ? "bg-warn-bg text-warn" : "bg-surface2 text-text";
  return (
    <div role="alert" className={`mx-4 mt-4 rounded-xl px-4 py-3 text-sm md:mx-8 ${tone}`}>
      <strong className="font-bold">{title}.</strong> {why} {data.state === "never" ? null : s.sync.bannerAction}
    </div>
  );
}
