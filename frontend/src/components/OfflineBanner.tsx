import { ApiError } from "../lib/api";
import { dateTime } from "../lib/format";
import { useSyncStatus } from "../lib/queries";
import { s } from "../strings";

/** No answer at all, or nginx answering that the backend is gone. Any other error is an answer. */
const unreachable = (e: unknown) => !(e instanceof ApiError) || [502, 503, 504].includes(e.status);

/** Shown when the companion itself cannot be reached. (The sync banner is about the pharmacy system behind it.) */
export function OfflineBanner() {
  const { isError, error, dataUpdatedAt } = useSyncStatus(); // asked every 15 seconds, so it also notices the return
  if (!isError || !unreachable(error)) return null;
  return (
    <div role="alert" className="mx-4 mt-4 rounded-xl bg-danger-bg px-4 py-3 text-sm text-danger md:mx-8">
      <strong className="font-bold">{s.system.offlineTitle}.</strong>{" "}
      {dataUpdatedAt ? s.system.offlineSince(dateTime(new Date(dataUpdatedAt).toISOString())) : null} {s.system.offlineAction}
    </div>
  );
}

/** Before anybody is signed in: the page itself opens from the browser, but the server does not answer. */
export function OfflineStart() {
  return (
    <div role="alert" className="grid min-h-dvh place-items-center bg-bg p-6 text-text">
      <div className="max-w-md text-center">
        <h1 className="text-xl font-extrabold">{s.system.offlineTitle}</h1>
        <p className="mt-2 text-sm text-muted">{s.system.offlineStart}</p>
      </div>
    </div>
  );
}
