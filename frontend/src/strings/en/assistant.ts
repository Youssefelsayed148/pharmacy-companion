import type { AssistantAnswer } from "../../lib/types";
import { money, pct } from "../../lib/format";

type D = AssistantAnswer["data"];

export const assistant = {
  title: "Assistant",
  subtitle: "Answers from your pharmacy data",
  welcomeChat: "Hi. Ask me about stock, expiry, orders, sales, credit or supplier dues, or tap a button below.",
  inputLabel: "Ask the assistant",
  inputPlaceholder: "Ask about stock, expiry, sales",
  send: "Send",
  you: "You",
  welcome: "Hi. I can answer four questions from your pharmacy data. Tap one below.",
  prompts: {
    expiring: "What expires soon?",
    order: "What should I order?",
    sales_today: "How are sales today?",
    dead_stock: "What is dead stock?",
  },
  unknown: "I can only answer these four questions: what expires soon, what to order, sales today, and dead stock.",
  failed: "I could not read the data just now. Check that the companion backend is running.",
  thinking: "Looking...",
  chatRefused: "I can't answer that.",
  chatFailed: "The assistant could not answer just now. Try again, or use the buttons below.",
  chatLimit: "You have reached today's limit for free-text questions. Use the buttons below, or try again tomorrow.",
  chatOff: "Free-text questions are switched off. Use the buttons below.",
  basedOn: (topics: string) => `Based on: ${topics}`,
  tools: {
    get_sales: "sales", get_expiring: "expiring stock", get_shortages: "items below minimum", get_dead_stock: "dead stock",
    find_item: "item lookup", get_customer_credit: "customer credit totals", get_supplier_dues: "supplier dues",
    get_running_out: "items running out", get_overstock: "too much stock", explain_item_risk: "item risk", get_period_summary: "period report",
    get_orders_on_the_way: "orders on their way", get_purchase_budget: "purchasing budget", draft_task: "task draft", draft_order: "order draft",
  } as Record<string, string>,
  answer: {
    expiring: (d: D, cur: string | null) => {
      const h = d.by_horizon ?? {};
      const within = (k: string) => h[k]?.batches ?? 0;
      const soon = within("30") + within("60") + within("90");
      const top = (d.top ?? []).map((t) => `${t.item_name}${t.batch_no ? ` (batch ${t.batch_no})` : ""}: ${money(t.value_at_risk, cur)}`).join("; ");
      return `${soon} batches expire within 90 days (${within("30")} within 30 days) and ${within("0")} are already expired. Likely unsold at the current sales pace: ${money(d.likely_unsold_value, cur)}.${top ? ` Largest: ${top}.` : ""}`;
    },
    order: (d: D, cur: string | null) => {
      const sup = d.suppliers ?? [];
      if (!d.items_below_minimum) return "No items are below their minimum. Nothing to order.";
      const lines = sup.map((x) => `${x.supplier_name}: ${x.lines} ${x.lines === 1 ? "item" : "items"}${x.est_total == null ? "" : `, about ${money(x.est_total, cur)}`}`).join("; ");
      return `${d.items_below_minimum} items are below their minimum. Draft orders: ${lines}.`;
    },
    sales_today: (d: D, cur: string | null) => d.today?.total === null
      ? `Today's sales are hidden until the shift is closed. Same weekday last week: ${money(d.same_day_last_week?.total, cur)}.`
      : `Sales today: ${money(d.today?.total, cur)} from ${d.today?.invoices ?? 0} invoices. Same weekday last week: ${money(d.same_day_last_week?.total, cur)} (${pct(d.change_pct ?? null)}).`,
    dead_stock: (d: D, cur: string | null) => {
      if (!d.items) return "No dead stock right now.";
      const top = (d.top ?? []).map((t) => `${t.item_name}: ${money(t.value_at_risk, cur)}`).join("; ");
      return `${d.items} items have not sold in the dead-stock window, tying up ${money(d.value, cur)} at cost.${top ? ` Largest: ${top}.` : ""}`;
    },
  },
};
