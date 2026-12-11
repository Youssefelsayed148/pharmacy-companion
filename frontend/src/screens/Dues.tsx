import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Drawer } from "../components/Drawer";
import { Card, ErrorBox, Field, ghostBtn, primaryBtn, VoidButton } from "../components/Field";
import { StatusChip } from "../components/StatusChip";
import { money, shortDate, todayIso } from "../lib/format";
import { getActor, setActor, useDues, useFinancePost, useSearch, useSettings, useSupplierDues, useUnbilled } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { DuesInvoice, DuesPayment, DuesSupplier } from "../lib/types";
import { s } from "../strings/en";

interface InvoiceBody { supplier_source_id: string; amount: string; invoice_no: string | null; invoice_date: string; due_date: string | null; purchase_no: string | null; note: string | null; actor: string | null }

function SupplierPicker({ value, onChange }: { value: { id: string; name: string } | null; onChange: (v: { id: string; name: string } | null) => void }) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 200); return () => clearTimeout(t); }, [q]);
  const { data } = useSearch(debounced);
  if (value) {
    return (
      <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
        <span className="text-sm font-semibold">{s.dues.supplierChosen(value.name)}</span>
        <button type="button" onClick={() => onChange(null)} className={ghostBtn}>{s.dues.supplierChange}</button>
      </div>
    );
  }
  return (
    <div className="sm:col-span-2">
      <Field id="sup-search" label={s.dues.supplierSearch} value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off" />
      {data && debounced.trim().length >= 2 ? (
        data.suppliers.length === 0 ? <p className="mt-2 text-sm text-muted">{s.dues.noSupplierFound}</p> : (
          <ul className="mt-2 flex flex-wrap gap-2">
            {data.suppliers.map((x) => (
              <li key={x.supplier_source_id}><button type="button" aria-label={s.dues.supplierPick(x.name)} onClick={() => onChange({ id: x.supplier_source_id, name: x.name })} className={ghostBtn}>{x.name}</button></li>
            ))}
          </ul>
        )
      ) : null}
    </div>
  );
}

/** Invoice form. With `fixedSupplier` (inside a supplier drawer) the supplier is preset; on the page it can come from a synced purchase or be typed in. */
function InvoiceForm({ fixedSupplier, onDone }: { fixedSupplier?: { id: string; name: string }; onDone: () => void }) {
  const toast = useToast();
  const { data: purchases } = useUnbilled();
  const [mode, setMode] = useState<"purchase" | "manual">(fixedSupplier ? "manual" : "purchase");
  const [purchaseNo, setPurchaseNo] = useState("");
  const [supplier, setSupplier] = useState<{ id: string; name: string } | null>(fixedSupplier ?? null);
  const [amount, setAmount] = useState(""); const [invoiceNo, setInvoiceNo] = useState("");
  const [invDate, setInvDate] = useState(todayIso()); const [dueDate, setDueDate] = useState(""); const [note, setNote] = useState("");
  const [actor, setActorState] = useState(getActor());
  const add = useFinancePost<InvoiceBody>("/dues/invoices");
  // A purchase number can repeat across suppliers, so a purchase is identified by supplier + number.
  const pKey = (p: { supplier_source_id: string; purchase_no: string }) => `${p.supplier_source_id}|${p.purchase_no}`;
  const chosen = mode === "purchase" ? (purchases ?? []).find((p) => pKey(p) === purchaseNo) : undefined;
  const pickPurchase = (key: string) => {
    setPurchaseNo(key);
    const p = (purchases ?? []).find((x) => pKey(x) === key);
    if (p) { setAmount(p.total); setInvDate(p.purchased_on); }
  };
  const supplierId = mode === "purchase" ? chosen?.supplier_source_id : supplier?.id;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!supplierId) return;
    setActor(actor);
    add.mutate({ supplier_source_id: supplierId, amount, invoice_no: invoiceNo || null, invoice_date: invDate, due_date: dueDate || null,
      purchase_no: mode === "purchase" ? chosen?.purchase_no ?? null : null, note: note || null, actor: actor || null },
      { onSuccess: () => { toast(s.dues.invoiceSaved); onDone(); }, onError: () => toast(s.dues.invoiceFailed) });
  };
  return (
    <form onSubmit={submit} aria-label={s.dues.addInvoiceTitle} className="mt-3 grid gap-4 rounded-xl bg-surface2 p-4 sm:grid-cols-2">
      <h3 className="text-sm font-bold sm:col-span-2">{s.dues.addInvoiceTitle}</h3>
      {!fixedSupplier ? (
        <fieldset className="sm:col-span-2">
          <legend className="mb-1.5 text-[13px] font-semibold">{s.dues.modeLabel}</legend>
          <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2"><input type="radio" name="inv-mode" checked={mode === "purchase"} onChange={() => setMode("purchase")} />{s.dues.modePurchase}</label>
            <label className="flex items-center gap-2"><input type="radio" name="inv-mode" checked={mode === "manual"} onChange={() => setMode("manual")} />{s.dues.modeManual}</label>
          </div>
        </fieldset>
      ) : null}
      {mode === "purchase" ? (
        <div className="flex flex-col gap-1.5 sm:col-span-2">
          <label htmlFor="inv-purchase" className="text-[13px] font-semibold">{s.dues.purchaseLabel}</label>
          {(purchases ?? []).length === 0 ? <p className="text-sm text-muted">{s.dues.noPurchases}</p> : (
            <select id="inv-purchase" required value={purchaseNo} onChange={(e) => pickPurchase(e.target.value)} className="min-h-11 rounded-xl border border-line bg-surface px-3 py-2.5 text-[15px]">
              <option value="">{s.dues.purchaseChoose}</option>
              {(purchases ?? []).map((p) => <option key={pKey(p)} value={pKey(p)}>{s.dues.purchaseOption(p.purchase_no, p.supplier_name, shortDate(p.purchased_on), p.total)}</option>)}
            </select>
          )}
        </div>
      ) : !fixedSupplier ? <SupplierPicker value={supplier} onChange={setSupplier} /> : null}
      <Field id="inv-amount" label={s.dues.amount} type="number" inputMode="decimal" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Field id="inv-no" label={s.dues.invoiceNo} value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} autoComplete="off" />
      <Field id="inv-date" label={s.dues.invoiceDate} type="date" required value={invDate} onChange={(e) => setInvDate(e.target.value)} />
      <Field id="inv-due" label={s.dues.dueDate} hint={s.dues.dueDateHint} type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
      <Field id="inv-note" label={s.dues.note} value={note} onChange={(e) => setNote(e.target.value)} />
      <Field id="inv-actor" label={s.dues.yourName} value={actor} onChange={(e) => setActorState(e.target.value)} autoComplete="off" />
      {!supplierId ? <p className="text-sm text-muted sm:col-span-2">{s.dues.chooseSupplierFirst}</p> : null}
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={add.isPending || !supplierId || !amount} className={primaryBtn}>{add.isPending ? s.dues.saving : s.dues.save}</button>
        <button type="button" onClick={onDone} className={ghostBtn}>{s.dues.cancel}</button>
      </div>
    </form>
  );
}

function PaymentForm({ supplierId, onDone }: { supplierId: string; onDone: () => void }) {
  const toast = useToast();
  const [amount, setAmount] = useState(""); const [date, setDate] = useState(todayIso()); const [note, setNote] = useState(""); const [actor, setActorState] = useState(getActor());
  const add = useFinancePost<{ supplier_source_id: string; amount: string; paid_date: string; note: string | null; actor: string | null }>("/dues/payments");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setActor(actor);
    add.mutate({ supplier_source_id: supplierId, amount, paid_date: date, note: note || null, actor: actor || null }, { onSuccess: () => { toast(s.dues.paymentSaved); onDone(); }, onError: () => toast(s.dues.paymentFailed) });
  };
  return (
    <form onSubmit={submit} aria-label={s.dues.paymentTitle} className="mt-3 grid gap-3 rounded-xl bg-surface2 p-4 sm:grid-cols-2">
      <h3 className="text-sm font-bold sm:col-span-2">{s.dues.paymentTitle}</h3>
      <Field id="pay-amount" label={s.dues.amount} type="number" inputMode="decimal" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Field id="pay-date" label={s.dues.paidDate} type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
      <Field id="pay-note" label={s.dues.note} value={note} onChange={(e) => setNote(e.target.value)} />
      <Field id="pay-actor" label={s.dues.yourName} value={actor} onChange={(e) => setActorState(e.target.value)} autoComplete="off" />
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={add.isPending || !amount} className={primaryBtn}>{s.dues.savePayment}</button>
        <button type="button" onClick={onDone} className={ghostBtn}>{s.dues.cancel}</button>
      </div>
    </form>
  );
}

function VoidRow({ voided, label, onVoid, children }: { voided: boolean; label: string; onVoid: () => void; children: React.ReactNode }) {
  const [confirming, setConfirming] = useState(false);
  return (
    <li className="py-3">
      <div className={voided ? "text-muted line-through" : ""}>{children}</div>
      <div className="mt-1.5">
        {voided ? <StatusChip>{s.dues.voided}</StatusChip> : (
          <VoidButton label={label} ask={s.dues.voidAsk} yes={s.dues.voidYes} keep={s.dues.voidKeep} voidText={s.dues.void} pending={false} confirming={confirming}
            setConfirming={setConfirming} onConfirm={() => { onVoid(); setConfirming(false); }} />
        )}
      </div>
    </li>
  );
}

function SupplierDrawer({ id, currency, onClose }: { id: string | null; currency: string | null; onClose: () => void }) {
  const toast = useToast();
  const { data, isError } = useSupplierDues(id);
  const [form, setForm] = useState<null | "invoice" | "payment">(null);
  const voidInvoice = useFinancePost<{ id: number }>((b) => `/dues/invoices/${b.id}/void`);
  const voidPayment = useFinancePost<{ id: number }>((b) => `/dues/payments/${b.id}/void`);
  const done = { onSuccess: () => toast(s.dues.voidedToast), onError: () => toast(s.dues.voidFailed) };
  const inv = (i: DuesInvoice) => (
    <VoidRow key={i.id} voided={i.voided} label={s.dues.voidInvoiceLabel(money(i.amount, currency))} onVoid={() => voidInvoice.mutate({ id: i.id }, done)}>
      <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-bold tabular-nums">{money(i.amount, currency)}</span>
        <span className="text-[13px] text-muted">{s.dues.invoiceLine(i.invoice_no, shortDate(i.invoice_date))}</span></div>
      <p className="text-[13px] text-muted">{i.due_date ? s.dues.dueOn(shortDate(i.due_date)) : s.dues.noDue}{i.purchase_no ? `, ${s.dues.fromPurchase(i.purchase_no)}` : ""}</p>
    </VoidRow>
  );
  const pay = (p: DuesPayment) => (
    <VoidRow key={p.id} voided={p.voided} label={s.dues.voidPaymentLabel(money(p.amount, currency))} onVoid={() => voidPayment.mutate({ id: p.id }, done)}>
      <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-bold tabular-nums">{money(p.amount, currency)}</span><span className="text-[13px] text-muted">{shortDate(p.paid_date)}</span></div>
      {p.note ? <p className="text-[13px] text-muted">{p.note}</p> : null}
    </VoidRow>
  );
  return (
    <Drawer open={!!id} onClose={() => { setForm(null); onClose(); }} title={data?.supplier_name ?? s.dues.title}>
      {isError ? <p role="alert" className="text-danger">{s.error}</p> : !data ? <p className="text-sm text-muted">{s.loading}</p> : (
        <div>
          <div className="flex flex-wrap gap-6">
            <div><div className="text-xs font-semibold text-muted">{s.dues.totalDue}</div><div className="text-[26px] font-extrabold tabular-nums">{money(data.due, currency)}</div></div>
            <div><div className="text-xs font-semibold text-muted">{s.dues.totalOverdue}</div><div className="text-[26px] font-extrabold tabular-nums">{money(data.overdue, currency)}</div></div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={() => setForm("payment")} className={primaryBtn}>{s.dues.addPayment}</button>
            <button type="button" onClick={() => setForm("invoice")} className={ghostBtn}>{s.dues.addInvoice}</button>
          </div>
          {form === "payment" ? <PaymentForm supplierId={data.supplier_source_id} onDone={() => setForm(null)} /> : null}
          {form === "invoice" ? <InvoiceForm fixedSupplier={{ id: data.supplier_source_id, name: data.supplier_name }} onDone={() => setForm(null)} /> : null}
          <h3 className="mb-1 mt-6 text-sm font-bold">{s.dues.invoicesTitle}</h3>
          {data.invoices.length === 0 ? <p className="text-sm text-muted">{s.dues.noInvoices}</p> : <ul className="divide-y divide-line">{data.invoices.map(inv)}</ul>}
          <h3 className="mb-1 mt-6 text-sm font-bold">{s.dues.paymentsTitle}</h3>
          {data.payments.length === 0 ? <p className="text-sm text-muted">{s.dues.noPayments}</p> : <ul className="divide-y divide-line">{data.payments.map(pay)}</ul>}
        </div>
      )}
    </Drawer>
  );
}

function rowWhy(x: DuesSupplier, currency: string | null): string {
  const due = money(x.due, currency);
  const next = x.next_due ? shortDate(x.next_due) : null;
  if (Number(x.overdue) > 0) return s.dues.rowOverdueWhy(due, money(x.overdue, currency), next);
  if (Number(x.due) > 0) return s.dues.rowWhy(due, next);
  if (Number(x.credit_left) > 0) return s.dues.rowAhead(money(x.credit_left, currency));
  return s.dues.rowSettled;
}

export function Dues() {
  const { data, isError, isLoading, refetch } = useDues();
  const { data: settings } = useSettings();
  const currency = settings?.currency ?? null;
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const open = params.get("supplier");
  const setOpen = (id: string | null) => setParams((p) => { const n = new URLSearchParams(p); if (id) n.set("supplier", id); else n.delete("supplier"); return n; });
  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.dues.title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{s.dues.subtitle}</p>
      </div>
      {isError ? <ErrorBox message={s.error} onRetry={() => refetch()} retryLabel={s.retry} /> : isLoading || !data ? <p className="text-sm text-muted">{s.loading}</p> : (
        <>
          <section aria-label={s.dues.title} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="fade-up rounded-[18px] border border-line bg-surface p-[18px] shadow-card">
              <div className="text-[13px] font-semibold text-muted">{s.dues.totalDue}</div>
              <div key={data.total_due} className="fade-up text-[28px] font-extrabold tabular-nums">{money(data.total_due, currency)}</div>
            </div>
            <div className="fade-up rounded-[18px] border border-line bg-surface p-[18px] shadow-card">
              <div className="flex items-center justify-between gap-2 text-[13px] font-semibold text-muted">{s.dues.totalOverdue}
                {Number(data.total_overdue) > 0 ? <StatusChip tone="danger">{s.dues.overdueChip(money(data.total_overdue, currency))}</StatusChip> : <StatusChip tone="ok">{s.dues.onTimeChip}</StatusChip>}</div>
              <div key={data.total_overdue} className="fade-up text-[28px] font-extrabold tabular-nums">{money(data.total_overdue, currency)}</div>
            </div>
          </section>
          <Card label={s.dues.listTitle}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-bold">{s.dues.listTitle}</h2>
              {!adding ? <button type="button" onClick={() => setAdding(true)} className={ghostBtn}>{s.dues.addInvoice}</button> : null}
            </div>
            {adding ? <InvoiceForm onDone={() => setAdding(false)} /> : null}
            {data.suppliers.length === 0 ? (
              <div className="mt-3"><p className="text-base font-bold">{s.dues.empty}</p><p className="mt-1 text-sm text-muted">{s.dues.emptyNote}</p></div>
            ) : (
              <ul className="mt-2 divide-y divide-line">
                {data.suppliers.map((x) => (
                  <li key={x.supplier_source_id} className="flex flex-wrap items-center justify-between gap-3 py-3.5">
                    <div className="min-w-0 flex-1 basis-60">
                      <h3 className="text-[15px] font-bold">{x.supplier_name}</h3>
                      <p className="mt-0.5 text-[13px] text-muted">{rowWhy(x, currency)}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      {Number(x.overdue) > 0 ? <StatusChip tone="danger">{s.dues.overdueChip(money(x.overdue, currency))}</StatusChip> : null}
                      <span className="min-w-20 text-end text-[17px] font-extrabold tabular-nums">{money(x.due, currency)}</span>
                      <button type="button" onClick={() => setOpen(x.supplier_source_id)} aria-label={s.dues.rowActionLabel(x.supplier_name)} className={ghostBtn}>{s.dues.rowAction}</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
      <SupplierDrawer id={open} currency={currency} onClose={() => setOpen(null)} />
    </div>
  );
}
