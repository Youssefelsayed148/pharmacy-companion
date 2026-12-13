import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { useEffect, useState } from "react";
import { useSearch } from "../lib/queries";
import { useAuth } from "../lib/auth";
import { s } from "../strings";
import { moneyNav, type NavItem } from "./navItems";

const goList = (): NavItem[] => [
  { to: "/", key: "home", label: s.nav.home, min: "cashier" }, { to: "/expiry", key: "expiry", label: s.nav.expiry, min: "cashier" },
  { to: "/orders", key: "orders", label: s.nav.orders, min: "pharmacist" }, { to: "/stock", key: "stock", label: s.nav.stock, min: "cashier" },
  { to: "/report", key: "report", label: s.nav.report, min: "pharmacist" }, ...moneyNav(),
  { to: "/admin", key: "admin", label: s.nav.admin, min: "owner" },
];


/** Command palette (Ctrl+K). Esc closes it. Searches items, batches and suppliers in the backend. */
export function CommandPalette({ open, onOpenChange, onGo }: { open: boolean; onOpenChange: (o: boolean) => void; onGo: (to: string) => void }) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => { if (!open) setQ(""); }, [open]);
  const { data } = useSearch(debounced);
  const { can } = useAuth();
  const nav = goList().filter((g) => can(g.min)).filter((g) => g.label.toLowerCase().includes(q.trim().toLowerCase()));
  const row = "flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2.5 text-sm data-[selected=true]:bg-brand-soft data-[selected=true]:text-brand";
  const group = "px-1 py-1 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-bold [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-muted";
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-in fixed inset-0 z-40 bg-scrim" />
        <Dialog.Content aria-describedby={undefined} className="fade-up fixed start-1/2 top-[12vh] z-50 w-[min(640px,calc(100vw-24px))] -translate-x-1/2 overflow-hidden rounded-2xl border border-line bg-surface shadow-card rtl:translate-x-1/2">
          <Dialog.Title className="sr-only">{s.palette.title}</Dialog.Title>
          <Command shouldFilter={false} label={s.palette.title}>
            <Command.Input value={q} onValueChange={setQ} placeholder={s.palette.placeholder} aria-label={s.palette.title}
              className="w-full border-0 border-b border-line bg-transparent px-4 py-3.5 text-[15px] outline-none" />
            <Command.List className="max-h-[60vh] overflow-y-auto p-1.5">
              {nav.length > 0 && (
                <Command.Group heading={s.palette.groupGo} className={group}>
                  {nav.map((g) => <Command.Item key={g.to} value={`go ${g.to}`} onSelect={() => onGo(g.to)} className={row}>{g.label}</Command.Item>)}
                </Command.Group>
              )}
              {data && data.items.length > 0 && (
                <Command.Group heading={s.palette.groupItems} className={group}>
                  {data.items.map((i) => <Command.Item key={i.item_source_id} value={`item ${i.item_source_id}`} onSelect={() => onGo(`/stock?item=${encodeURIComponent(i.item_source_id)}`)} className={row}>{i.name}</Command.Item>)}
                </Command.Group>
              )}
              {data && data.batches.length > 0 && (
                <Command.Group heading={s.palette.groupBatches} className={group}>
                  {data.batches.map((b) => <Command.Item key={b.batch_source_id} value={`batch ${b.batch_source_id}`} onSelect={() => onGo(`/expiry?item=${encodeURIComponent(b.item_source_id)}`)} className={row}>{s.palette.batch(b.batch_no)} <span className="text-muted">{b.item_name}</span></Command.Item>)}
                </Command.Group>
              )}
              {data && data.suppliers.length > 0 && (
                <Command.Group heading={s.palette.groupSuppliers} className={group}>
                  {data.suppliers.map((x) => <Command.Item key={x.supplier_source_id} value={`supplier ${x.supplier_source_id}`} onSelect={() => onGo("/orders")} className={row}>{x.name}</Command.Item>)}
                </Command.Group>
              )}
              {q.trim().length >= 2 && data && !data.items.length && !data.batches.length && !data.suppliers.length && !nav.length && (
                <div className="px-3 py-6 text-center text-sm text-muted">{s.palette.empty}</div>
              )}
              {q.trim().length < 2 && <div className="px-3 py-2 text-xs text-muted">{s.palette.hintMin}</div>}
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
