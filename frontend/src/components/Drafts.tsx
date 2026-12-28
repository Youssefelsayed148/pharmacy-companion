import { ApiError, apiUrl, post } from "../lib/api";
import { useChange, useDrafts, type Draft, type OrderDraftContent } from "../lib/automation";
import { useOn } from "../lib/features";
import { money, shortDate } from "../lib/format";
import { useRefreshOrders, useSettings } from "../lib/queries";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Card, ghostBtn, primaryBtn } from "./Field";

/** The normal approval of the Orders screen, with exactly the lines shown here. Repeating it returns the same order. */
async function approveOrder(content: OrderDraftContent) {
  const res = await fetch(apiUrl("/orders/approve?format=xlsx"), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(content) });
  if (res.status === 401) window.dispatchEvent(new Event("companion:unauthorized"));
  if (res.status === 403) window.dispatchEvent(new Event("companion:forbidden"));
  if (!res.ok) throw new ApiError(res.status, String(res.status));
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `order-${res.headers.get("X-Order-Draft-Id") ?? "draft"}.xlsx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** What the assistant prepared. Nothing takes effect before the person confirms what is on screen. */
export function Drafts() {
  const t = s.automation;
  const toast = useToast();
  const refreshOrders = useRefreshOrders();
  const { data } = useDrafts(useOn()("assistant"));
  const currency = useSettings().data?.currency ?? null;
  const confirm = useChange((d: Draft) => (d.kind === "order" ? approveOrder(d.content) : post(`/assistant/drafts/${d.id}/confirm`, { content: d.content })));
  const dismiss = useChange((id: number) => post(`/assistant/drafts/${id}/dismiss`, {}));
  const busy = confirm.isPending || dismiss.isPending;
  if (!data?.length) return null;
  return (
    <Card label={t.draftsTitle}>
      <h2 className="text-lg font-bold">{t.draftsTitle}</h2>
      <p className="mt-1 text-sm text-muted">{t.draftsIntro}</p>
      <ul className="mt-3 divide-y divide-line">
        {data.map((d) => {
          const name = d.kind === "order" ? t.draftOrder(d.content.supplier_name) : t.draftTask;
          const yes = d.kind === "order" ? t.approveOrder : t.confirmTask;
          return (
            <li key={d.id} className="py-3.5">
              <h3 className="text-sm font-bold">{name}</h3>
              {d.kind === "task" ? (
                <div dir="auto" className="mt-1 text-sm">
                  <p className="font-semibold">{d.content.title}</p>
                  {d.content.note ? <p className="whitespace-pre-wrap text-muted">{d.content.note}</p> : null}
                  {d.content.due_on ? <p className="text-muted">{t.dueOn(shortDate(d.content.due_on))}</p> : null}
                </div>
              ) : (
                <>
                  <ul className="mt-1 text-sm tabular-nums">
                    {d.content.lines.map((l) => (
                      <li key={l.item_source_id}>{t.draftLine(l.item_name, l.qty)} <span className="text-muted">{t.draftCost(money(l.est_unit_cost, currency))}</span></li>
                    ))}
                  </ul>
                  <p className="mt-1 text-xs text-muted">{t.approveHint}</p>
                </>
              )}
              {d.unverified_numbers.length ? <p className="mt-2 rounded-xl bg-warn-bg p-3 text-[13px] text-warn">{t.draftUnverified(d.unverified_numbers.join(", "))}</p> : null}
              <div className="mt-2.5 flex flex-wrap gap-2">
                <button type="button" disabled={busy} className={primaryBtn} aria-label={`${yes}: ${name}`}
                  onClick={() => confirm.mutate(d, {
                    onSuccess: () => { toast(t.confirmed); if (d.kind === "order") refreshOrders(); },
                    onError: (e) => toast(e instanceof ApiError && e.status === 409 ? t.changed : t.failed),
                  })}>{yes}</button>
                <button type="button" disabled={busy} className={ghostBtn} aria-label={`${t.dismiss}: ${name}`}
                  onClick={() => dismiss.mutate(d.id, { onError: () => toast(t.failed) })}>{t.dismiss}</button>
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
