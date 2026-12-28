import { useState, type FormEvent } from "react";
import { useSaveRule } from "../lib/queries";
import { useToast } from "../lib/toast";
import type { ItemDetail } from "../lib/types";
import { s } from "../strings";
import { Field, ghostBtn } from "./Field";

const text = (n: number | null) => (n === null ? "" : String(n));

/** Reorder point, pack size and smallest order of one item. Empty means no rule. Stored in the companion only. */
export function ItemRuleForm({ item }: { item: ItemDetail }) {
  const d = s.stock.drawer;
  const toast = useToast();
  const save = useSaveRule(item.item_source_id);
  const [f, setF] = useState({ point: text(item.rule.reorder_point), pack: text(item.rule.pack_size), min: text(item.rule.min_order_qty) });
  const [err, setErr] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const parse = (v: string, low: number) => (v.trim() === "" ? null : /^\d+$/.test(v.trim()) && Number(v) >= low ? Number(v) : undefined);
    const reorder_point = parse(f.point, 0), pack_size = parse(f.pack, 1), min_order_qty = parse(f.min, 1);
    if (reorder_point === undefined || pack_size === undefined || min_order_qty === undefined) return setErr(d.ruleInvalid);
    setErr("");
    save.mutate({ reorder_point, pack_size, min_order_qty }, { onSuccess: () => toast(d.ruleSaved), onError: () => setErr(d.actionFailed) });
  };
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  return (
    <form onSubmit={submit} noValidate aria-labelledby="item-rule" className="flex flex-col gap-3">
      <h3 id="item-rule" className="text-sm font-bold">{d.ruleTitle}</h3>
      <Field id="rule-point" label={d.reorderPoint} hint={d.reorderPointHint(item.source_min_qty)} inputMode="numeric" autoComplete="off" value={f.point} onChange={set("point")} />
      <div className="grid grid-cols-2 gap-3">
        <Field id="rule-pack" label={d.packSize} inputMode="numeric" autoComplete="off" value={f.pack} onChange={set("pack")} />
        <Field id="rule-min" label={d.minOrder} inputMode="numeric" autoComplete="off" value={f.min} onChange={set("min")} />
      </div>
      {err ? <p role="alert" className="text-[13px] text-danger">{err}</p> : null}
      <div><button type="submit" disabled={save.isPending} className={ghostBtn}>{d.ruleSave}</button></div>
    </form>
  );
}
