import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../lib/api";
import { dateTime } from "../lib/format";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ErrorBox, ghostBtn, primaryBtn } from "./Field";
import { StatusChip, type Tone } from "./StatusChip";

interface Part {
  name: string; state: "ok" | "warning" | "failing" | "off"; code: string; at: string | null; error: string | null;
  info: { failed_24h?: number; free_bytes?: number; place?: string; messages_failed?: number; messages_unknown?: number };
}
interface Status {
  state: Part["state"]; checked_at: string; version: string; plan: string | null; parts: Part[];
  ai_allowance: { questions: number | null; tokens: number | null; monthly_tokens: number | null };
}

const TONE: Record<Part["state"], Tone> = { ok: "ok", warning: "warn", failing: "danger", off: "neutral" };
const gb = (bytes: number) => `\u2066${(bytes / 1024 ** 3).toFixed(1)} GB\u2069`; // kept left to right inside Arabic text

/** Owner: one clear state per part, what it means and what to do. */
export function SystemStatus() {
  const { data, isError, refetch, isFetching } = useQuery({
    queryKey: ["system-status"], queryFn: () => api<Status>("/system/status"), refetchInterval: 60_000,
  });
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-bold">{s.system.title}</h2>
        {data ? <StatusChip tone={TONE[data.state]}>{s.system.states[data.state]}</StatusChip> : null}
        <button type="button" className={`${ghostBtn} ms-auto`} disabled={isFetching} onClick={() => refetch()}>{s.system.checkAgain}</button>
      </div>
      <p className="mt-1 text-sm text-muted">{s.system.intro}</p>
      {isError ? <div className="mt-3"><ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} /></div> : null}
      {!data ? (isError ? null : <p role="status" className="mt-3 text-sm text-muted">{s.loading}</p>) : (
        <>
          <ul className="mt-3 divide-y divide-line">
            {data.parts.map((p) => (
              <li key={p.name} className="py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="flex-1 font-semibold">{s.system.parts[p.name] ?? p.name}</span>
                  <StatusChip tone={TONE[p.state]}>{s.system.states[p.state]}</StatusChip>
                </div>
                {p.code !== "ok" ? <p className="mt-1">{s.system.codes[p.code] ?? p.code}</p> : null}
                {p.error ? <p className="mt-1 break-words text-[13px] text-danger" dir="ltr">{p.error}</p> : null}
                <p className="mt-1 text-[13px] text-muted tabular-nums">
                  {[p.at ? s.system.lastGood(dateTime(p.at)) : "",
                    p.info.failed_24h ? s.system.failedCount(p.info.failed_24h) : "",
                    s.system.messageCount(p.info.messages_failed ?? 0, p.info.messages_unknown ?? 0),
                    p.info.free_bytes !== undefined ? s.system.freeSpace(gb(p.info.free_bytes), p.info.place === "copy") : ""].filter(Boolean).join(" · ")}
                </p>
              </li>
            ))}
          </ul>
          <dl className="mt-3 grid gap-x-6 gap-y-1 rounded-xl bg-surface2 p-4 text-sm sm:grid-cols-[auto_1fr]">
            <dt className="text-muted">{s.system.version}</dt><dd className="font-semibold"><bdi dir="ltr">{data.version}</bdi></dd>
            <dt className="text-muted">{s.system.plan}</dt><dd className="font-semibold">{data.plan ? s.system.plans[data.plan] ?? data.plan : s.system.planNone}</dd>
            {data.ai_allowance.questions || data.ai_allowance.tokens || data.ai_allowance.monthly_tokens ? (
              <><dt className="text-muted">{s.system.allowance}</dt><dd>{s.system.allowanceText(data.ai_allowance.questions, data.ai_allowance.tokens, data.ai_allowance.monthly_tokens)}</dd></>
            ) : null}
          </dl>
          <p className="mt-2 text-xs text-muted">{s.system.checkedAt(dateTime(data.checked_at))}</p>
        </>
      )}
    </Card>
  );
}

/** Owner: end every session except this one, for example after a lost phone or when staff leave. */
export function SignOutEveryone() {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const run = useMutation({
    mutationFn: () => post<{ ended: number }>("/users/sign-out-all", {}),
    onSuccess: (r) => { setAsking(false); toast(s.system.signedOut(r.ended)); },
    onError: () => toast(s.system.signOutFailed),
  });
  if (!asking) return <div className="mt-4"><button type="button" className={ghostBtn} onClick={() => setAsking(true)}>{s.system.signOutAll}</button></div>;
  return (
    <div role="group" aria-label={s.system.signOutAll} className="mt-4 rounded-xl bg-warn-bg p-4 text-sm">
      <p>{s.system.signOutAsk}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className={primaryBtn} disabled={run.isPending} onClick={() => run.mutate()}>{s.system.signOutYes}</button>
        <button type="button" className={ghostBtn} onClick={() => setAsking(false)}>{s.system.signOutKeep}</button>
      </div>
    </div>
  );
}
