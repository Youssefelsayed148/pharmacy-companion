import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Drawer } from "../components/Drawer";
import { Card, ErrorBox, Field, ghostBtn, primaryBtn, VoidButton } from "../components/Field";
import { StatusChip } from "../components/StatusChip";
import { daysSince, money, shortDate, todayIso } from "../lib/format";
import { getActor, setActor, useCredit, useCustomer, useFinancePost, useSettings } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { Ageing, Bucket, CreditCustomer, CreditEntry } from "../lib/types";
import { s } from "../strings/en";

const BUCKETS: Bucket[] = ["0_30", "31_60", "61_90", "91_plus"];
// Four distinct token colors. The legend always carries the words and amounts, so color is never the only signal.
const SWATCH: Record<Bucket, string> = { "0_30": "bg-ok", "31_60": "bg-brand", "61_90": "bg-warn", "91_plus": "bg-danger" };

function AgeingBar({ ageing, currency }: { ageing: Ageing; currency: string | null }) {
  const total = BUCKETS.reduce((a, b) => a + Number(ageing[b]), 0);
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full bg-surface2" aria-hidden="true">
        {BUCKETS.map((b) => Number(ageing[b]) > 0 && <div key={b} className={SWATCH[b]} style={{ width: `${(Number(ageing[b]) / total) * 100}%`, transition: "width .8s ease" }} />)}
      </div>
      <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[13px] sm:grid-cols-4">
        {BUCKETS.map((b) => (
          <li key={b} className="flex items-start gap-2">
            <span className={`mt-1 size-3 shrink-0 rounded-sm ${SWATCH[b]}`} aria-hidden="true" />
            <span><span className="block text-muted">{s.credit.bucket[b]}</span><span className="font-bold tabular-nums">{money(ageing[b], currency)}</span></span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AddCustomer() {
  const toast = useToast();
  const [openForm, setOpenForm] = useState(false);
  const [name, setName] = useState(""); const [code, setCode] = useState(""); const [phone, setPhone] = useState("");
  const add = useFinancePost<{ name: string; code: string | null; phone: string | null }>("/credit/customers");
  if (!openForm) return <button type="button" onClick={() => setOpenForm(true)} className={ghostBtn}>{s.credit.addCustomer}</button>;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate({ name, code: code || null, phone: phone || null }, {
      onSuccess: () => { toast(s.credit.customerAdded); setName(""); setCode(""); setPhone(""); setOpenForm(false); },
      onError: () => toast(s.credit.customerFailed),
    });
  };
  return (
    <form onSubmit={submit} aria-label={s.credit.addCustomerTitle} className="grid max-w-2xl gap-4 rounded-xl bg-surface2 p-4 sm:grid-cols-3">
      <Field id="cust-name" label={s.credit.name} required value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
      <Field id="cust-code" label={s.credit.code} value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" />
      <Field id="cust-phone" label={s.credit.phone} type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="off" />
      <div className="flex gap-2 sm:col-span-3">
        <button type="submit" disabled={add.isPending || !name.trim()} className={primaryBtn}>{add.isPending ? s.credit.saving : s.credit.save}</button>
        <button type="button" onClick={() => setOpenForm(false)} className={ghostBtn}>{s.credit.cancel}</button>
      </div>
    </form>
  );
}

function rowWhy(c: CreditCustomer, currency: string | null): string {
  const bal = Number(c.balance);
  if (bal > 0) return s.credit.rowOwes(money(c.balance, currency), c.oldest_open_charge ? shortDate(c.oldest_open_charge) : null, c.oldest_open_charge ? daysSince(c.oldest_open_charge) : null);
  if (bal < 0) return s.credit.rowAhead(money(Math.abs(bal), currency));
  return s.credit.rowClear;
}

function EntryRow({ e, currency }: { e: CreditEntry; currency: string | null }) {
  const toast = useToast();
  const [confirming, setConfirming] = useState(false);
  const voidIt = useFinancePost<{ id: number }>((b) => `/credit/entries/${b.id}/void`);
  const kind = e.kind === "charge" ? s.credit.chargeKind : s.credit.paymentKind;
  return (
    <li className="py-3">
      <div className={`flex flex-wrap items-center justify-between gap-2 ${e.voided ? "text-muted line-through" : ""}`}>
        <div className="flex items-center gap-2.5">
          <StatusChip tone={e.kind === "charge" ? "warn" : "ok"}>{kind}</StatusChip>
          <span className="font-bold tabular-nums">{money(e.amount, currency)}</span>
        </div>
        <span className="text-[13px] text-muted">{shortDate(e.entry_date)}{e.actor ? `, ${s.credit.by(e.actor)}` : ""}</span>
      </div>
      {e.note ? <p className="mt-1 text-[13px] text-muted">{e.note}</p> : null}
      <div className="mt-1.5">
        {e.voided ? <StatusChip>{s.credit.voided}</StatusChip> : (
          <VoidButton label={s.credit.voidLabel(kind.toLowerCase(), money(e.amount, currency))} ask={s.credit.voidAsk} yes={s.credit.voidYes} keep={s.credit.voidKeep}
            voidText={s.credit.void} pending={voidIt.isPending} confirming={confirming} setConfirming={setConfirming}
            onConfirm={() => voidIt.mutate({ id: e.id }, { onSuccess: () => { toast(s.credit.voidedToast); setConfirming(false); }, onError: () => toast(s.credit.voidFailed) })} />
        )}
      </div>
    </li>
  );
}

function EntryForm({ customerId, kind, onDone }: { customerId: number; kind: "charge" | "payment"; onDone: () => void }) {
  const toast = useToast();
  const [amount, setAmount] = useState(""); const [date, setDate] = useState(todayIso()); const [note, setNote] = useState(""); const [actor, setActorState] = useState(getActor());
  const add = useFinancePost<{ kind: string; amount: string; entry_date: string; note: string | null; actor: string | null }>(`/credit/customers/${customerId}/entries`);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setActor(actor);
    add.mutate({ kind, amount, entry_date: date, note: note || null, actor: actor || null }, { onSuccess: () => { toast(s.credit.entrySaved); onDone(); }, onError: () => toast(s.credit.entryFailed) });
  };
  const title = kind === "charge" ? s.credit.formTitleCharge : s.credit.formTitlePayment;
  return (
    <form onSubmit={submit} aria-label={title} className="mt-3 grid gap-3 rounded-xl bg-surface2 p-4 sm:grid-cols-2">
      <h3 className="text-sm font-bold sm:col-span-2">{title}</h3>
      <Field id={`e-amount-${kind}`} label={s.credit.amount} type="number" inputMode="decimal" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Field id={`e-date-${kind}`} label={s.credit.date} type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
      <Field id={`e-note-${kind}`} label={s.credit.note} value={note} onChange={(e) => setNote(e.target.value)} />
      <Field id={`e-actor-${kind}`} label={s.credit.yourName} value={actor} onChange={(e) => setActorState(e.target.value)} autoComplete="off" />
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={add.isPending || !amount} className={primaryBtn}>{s.credit.saveEntry}</button>
        <button type="button" onClick={onDone} className={ghostBtn}>{s.credit.cancel}</button>
      </div>
    </form>
  );
}

function CustomerDrawer({ id, currency, onClose }: { id: string | null; currency: string | null; onClose: () => void }) {
  const { data, isError } = useCustomer(id);
  const [form, setForm] = useState<null | "charge" | "payment">(null);
  return (
    <Drawer open={!!id} onClose={() => { setForm(null); onClose(); }} title={data?.name ?? s.credit.title}>
      {isError ? <p role="alert" className="text-danger">{s.credit.closeDrawerError}</p> : !data ? <p className="text-sm text-muted">{s.loading}</p> : (
        <div>
          <div className="text-xs font-semibold text-muted">{s.credit.balance}</div>
          <div className="text-[28px] font-extrabold tabular-nums">{money(data.balance, currency)}</div>
          <p className="mt-1 text-sm text-muted">{rowWhy(data, currency)}</p>
          <h3 className="mb-2 mt-4 text-sm font-bold">{s.credit.ageingFor}</h3>
          <AgeingBar ageing={data.ageing} currency={currency} />
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={() => setForm("payment")} className={primaryBtn}>{s.credit.addPayment}</button>
            <button type="button" onClick={() => setForm("charge")} className={ghostBtn}>{s.credit.addCharge}</button>
          </div>
          {form ? <EntryForm key={form} customerId={data.id} kind={form} onDone={() => setForm(null)} /> : null}
          <h3 className="mb-1 mt-6 text-sm font-bold">{s.credit.entriesTitle}</h3>
          {data.entries.length === 0 ? <p className="text-sm text-muted">{s.credit.noEntries}</p> : (
            <ul className="divide-y divide-line">{data.entries.map((e) => <EntryRow key={e.id} e={e} currency={currency} />)}</ul>
          )}
        </div>
      )}
    </Drawer>
  );
}

export function Credit() {
  const { data, isError, isLoading, refetch } = useCredit();
  const { data: settings } = useSettings();
  const currency = settings?.currency ?? null;
  const [params, setParams] = useSearchParams();
  const open = params.get("customer");
  const setOpen = (id: string | null) => setParams((p) => { const n = new URLSearchParams(p); if (id) n.set("customer", id); else n.delete("customer"); return n; });
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.credit.title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{s.credit.subtitle}</p>
      </div>
      {isError ? <ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} /> : isLoading || !data ? <p className="text-sm text-muted">{s.loading}</p> : (
        <>
          <Card label={s.credit.totalOwed}>
            <div className="text-[13px] font-semibold text-muted">{s.credit.totalOwed}</div>
            <div key={data.total_owed} className="fade-up text-[32px] font-extrabold tracking-tight tabular-nums">{money(data.total_owed, currency)}</div>
            <h2 className="mb-2.5 mt-4 text-base font-bold">{s.credit.ageingTitle}</h2>
            <AgeingBar ageing={data.ageing} currency={currency} />
            <p className="mt-2.5 text-xs text-muted">{s.credit.ageingNote}</p>
          </Card>
          <Card label={s.credit.listTitle}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-bold">{s.credit.listTitle}</h2>
              <AddCustomer />
            </div>
            {data.customers.length === 0 ? (
              <div className="mt-3"><p className="text-base font-bold">{s.credit.empty}</p><p className="mt-1 text-sm text-muted">{s.credit.emptyNote}</p></div>
            ) : (
              <ul className="mt-2 divide-y divide-line">
                {data.customers.map((c) => (
                  <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 py-3.5">
                    <div className="min-w-0 flex-1 basis-60">
                      <h3 className="text-[15px] font-bold">{c.name}{c.code ? <span className="ms-2 text-[13px] font-normal text-muted">{c.code}</span> : null}</h3>
                      <p className="mt-0.5 text-[13px] text-muted">{rowWhy(c, currency)}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      {Number(c.balance) > 0 && Number(c.ageing["91_plus"]) > 0 ? <StatusChip tone="danger">{s.credit.bucket["91_plus"]}</StatusChip> : null}
                      <span className="min-w-20 text-end text-[17px] font-extrabold tabular-nums">{money(c.balance, currency)}</span>
                      <button type="button" onClick={() => setOpen(String(c.id))} aria-label={s.credit.rowActionLabel(c.name)} className={ghostBtn}>{s.credit.rowAction}</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
      <CustomerDrawer id={open} currency={currency} onClose={() => setOpen(null)} />
    </div>
  );
}
