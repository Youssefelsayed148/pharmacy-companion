// Response shapes of the backend (see docs/API.md). Money values are decimal strings.
export type Money = string;

export interface SyncRunInfo { kind: string; status: string; started_at: string; finished_at: string | null; error: string | null; detail: unknown }
export interface SyncStatus {
  state: "ok" | "late" | "failing" | "never";
  last_synced_at: string | null;
  seconds_since_last_sync: number | null;
  late_after_seconds: number;
  last_delta: SyncRunInfo | null;
  last_reconcile: SyncRunInfo | null;
}

export interface Settings {
  currency: string | null;
  daily_target: Money | null;
  owner_name: string | null;
  pharmacy_name: string | null;
  report_hour: number;
  assistant_daily_questions: number;
  assistant_daily_tokens: number;
  rate_window_days: number; lead_time_days: number; cover_days: number; dead_stock_days: number; overstock_days: number; on_order_days: number;
  monthly_purchase_budget: Money | null;
}

export interface AlertPayload { [k: string]: unknown }
export interface Alert {
  id: number; kind: "expiry" | "shortage" | "stockout_risk" | "overstock" | "dead_stock"; horizon: number | null; status: string; assignee: string | null;
  item_source_id: string; batch_source_id: string | null;
  value_at_risk: Money | null; likely_unsold_value: Money | null;
  snoozed_until: string | null; first_seen: string; payload: AlertPayload;
}
export type Verdict = "sells_in_time" | "likely_unsold" | "expired" | "unknown";
export const OUTCOMES = ["returned", "moved", "discounted", "written_off", "not_needed", "other"] as const;
export type Outcome = (typeof OUTCOMES)[number];
export interface Assignee { username: string; name: string }
export interface AlertHistoryRow { assignee: string | null; action: string; outcome: string | null; note: string | null; actor: string | null; created_at: string }
export interface HorizonSummary { value_at_risk: Money | null; batches: number; likely_unsold_value?: Money | null; unsold_unknown?: number }
export interface AlertSummary {
  expiring_by_horizon: Record<"0" | "30" | "60" | "90", HorizonSummary>;
  expiring_value: Money | null;
  expiring_likely_unsold_value: Money | null;
  items_below_minimum: number;
  stockout_risk: number;
  dead_stock: { items: number; value: Money | null; known: boolean; needed_days: number }; // known: enough sales history to tell
  overstock: { items: number; value: Money | null };
  alerts_with_unknown_cost: number;
}

export interface SalesOverview {
  /** Null figures: hidden from a cashier while a shift is open, so the cash count stays blind. */
  today: { date: string; total: Money | null; lines: number | null; invoices: number | null };
  hidden?: "open_shift";
  same_day_last_week: { date: string; total: Money };
  change_pct: number | null;
  series: { date: string; total: Money | null }[];
  daily_target: Money | null;
  target_pct: number | null;
  currency: string | null;
}
export interface KpiHistory {
  expiring_value: { date: string; value: Money }[];
  items_below_minimum: { date: string; value: Money }[];
  dead_stock_value: { date: string; value: Money }[];
}

export interface OrderLine {
  alert_id: number; item_source_id: string; item_name: string; supplier_source_id: string | null;
  stock: number; expired_qty?: number; min_qty: number; units_sold_in_window: number | null; window_days: number | null; daily_rate: string | null;
  lead_time_days: number; cover_days: number; suggested_qty: number; est_unit_cost: Money | null; est_line_total: Money | null;
  reason: "shortage" | "stockout_risk"; on_order_qty: number; needed_qty: number; pack_size: number | null; min_order_qty: number | null;
  days_of_cover: number | null; over_budget?: boolean;
  other_prices: { supplier_source_id: string; supplier_name: string; unit_cost: Money; purchased_on: string }[];
}
export interface SupplierRule { lead_time_days: number | null; min_order_value: Money | null }
export interface OrderBudget { budget: Money | null; bought: Money | null; on_order: Money; left: Money | null; on_order_lines_without_cost: number }
export type OrderState = "waiting" | "partly_received" | "received" | "late" | "cancelled" | "closed" | "untracked";
export interface OrderRecord {
  id: number; supplier_source_id: string | null; supplier_name: string | null; total: Money; state: OrderState; actor: string | null; approved_at: string;
  lines: { item_source_id: string; item_name: string; qty: number; suggested_qty?: number | null; est_unit_cost: Money | null; received_qty: number | null; received_unit_cost: Money | null }[];
  events: { event: string; actor: string | null; at: string }[];
}
export interface OrderGroup { supplier_source_id: string | null; supplier_name: string; est_total: Money; lines: OrderLine[]; lines_without_cost: number; rule: SupplierRule }

export interface StockRow {
  item_source_id: string; name: string; supplier_name: string | null; stock: number | null; min_qty: number | null;
  health: "out" | "low" | "ok" | "unknown"; units_30d: number | null; value: Money | null; has_expiry_alert: boolean; is_dead: boolean;
  is_overstocked: boolean; days_of_cover: number | null; expired_qty: number;
}
export interface StockList { total: number; items: StockRow[] }

export interface ItemBatch {
  batch_source_id: string; batch_no: string | null; expiry_date: string; days_left: number; quantity: number;
  unit_cost: Money | null; value_at_risk: Money | null; likely_unsold_units: number | null; verdict: Verdict;
}
export interface ItemRule { reorder_point: number | null; pack_size: number | null; min_order_qty: number | null }
export interface QualityReport {
  issues: Record<string, { count: number; items: { item_source_id: string; name: string }[] }>;
  sales_history: { since: string | null; enough: boolean; needed_days: number; days_used: number | null };
}
export interface ForecastCheck {
  available: boolean; periods: number; window_days: number; ahead_days: number;
  average_error_pct?: number; naive_error_pct?: number; better?: "average" | "naive";
}
export interface ItemDetail {
  item_source_id: string; name: string; supplier_name: string | null; sell_price: Money | null; avg_cost: Money | null;
  margin_pct: number | null; stock: number | null; expired_qty: number; min_qty: number | null; source_min_qty: number | null;
  units_30d: number | null; daily_rate: string | null; days_of_cover: number | null; barcode: string | null; rule: ItemRule;
  sales_14d: { date: string; units: number | null }[]; batches: ItemBatch[];
  alerts: { id: number; kind: string; status: string; horizon: number | null; value_at_risk: Money | null }[];
  suggested_order_qty: number | null;
}

export interface SearchResults {
  items: { item_source_id: string; name: string }[];
  batches: { batch_source_id: string; batch_no: string | null; item_source_id: string; item_name: string }[];
  suppliers: { supplier_source_id: string; name: string }[];
}

export type AssistantKind = "expiring" | "order" | "sales_today" | "dead_stock";
export interface AssistantAnswer {
  q: AssistantKind;
  data: {
    by_horizon?: Record<string, HorizonSummary>;
    likely_unsold_value?: Money;
    top?: { item_name: string; batch_no?: string | null; days_left?: number; value_at_risk: Money; likely_unsold_value?: Money; last_sold_at?: string | null }[];
    items_below_minimum?: number;
    suppliers?: { supplier_name: string; lines: number; est_total?: Money }[]; // no total for a cashier
    today?: SalesOverview["today"];
    same_day_last_week?: SalesOverview["same_day_last_week"];
    change_pct?: number | null;
    items?: number;
    value?: Money;
  };
}

export interface DailyReport {
  date: string; sales_total: Money; same_day_last_week_total: Money; change_pct: number | null;
  lines: number; invoices: number; payment_split: null | Record<string, Money>;
  attention: { kind: string; item_name: string; value_at_risk: Money | null }[];
  currency: string | null;
}

// v2: weekly and monthly report. null = unknown, or the module is off (see backend/app/reports/period.py)
export type ReportPeriod = "week" | "month";
export interface ExposurePart { value: Money | null; count: number; without_cost: number }
export type PeriodUnusual = { kind: "sales_change"; pct: number } | { kind: "returns"; pct: number } | { kind: "cash_short"; amount: Money };
export interface PeriodReport {
  period: ReportPeriod; from: string; to: string; currency: string | null; source: "pharmacy_system";
  data_until: string | null; incomplete: boolean;
  sales: { gross: Money | null; returns: Money | null; net: Money | null; invoices: number | null; returns_pct: number | null };
  previous: { from: string; to: string; net: Money | null; change_pct: number | null; until: string | null }; // until: compared only up to this moment
  series: { date: string; total: Money | null }[];
  target: { amount: Money; pct: number | null } | null;
  margin: { sales_with_cost_pct: number; needed_pct: number; amount: Money | null; pct: number | null } | null;
  purchases: Money | null; purchase_budget: Money | null;
  cash: { shifts: number; short: Money; over: Money; shifts_with_late_data: number } | null;
  exposure: { stock_value: Money | null; batches_without_cost: number; expiry: ExposurePart | null; dead_stock: ExposurePart | null; overstock: ExposurePart | null } | null;
  balances: { source: "companion"; customers_owe: Money | null; owed_to_suppliers: Money | null; overdue_to_suppliers: Money | null };
  unusual: PeriodUnusual[];
}

// Phase 4: shift closing, credit, supplier dues
export interface Shift {
  id: number; status: "open" | "closed"; opened_at: string; opened_by: string | null; opening_float: Money;
  // Only on closed shifts. While a shift is open the backend never sends an expected figure.
  closed_at?: string; closed_by?: string | null; counted_cash?: Money; non_cash_total?: Money;
  sales_total?: Money; expected_cash?: Money; difference?: Money; note?: string | null; sales_may_be_incomplete?: boolean;
}
export type Bucket = "0_30" | "31_60" | "61_90" | "91_plus";
export type Ageing = Record<Bucket, Money>;
export interface CreditCustomer {
  id: number; name: string; code: string | null; phone: string | null; balance: Money; ageing: Ageing; oldest_open_charge: string | null;
}
export interface CreditOverview { total_owed: Money; ageing: Ageing; customers: CreditCustomer[] }
export interface CreditEntry { id: number; kind: "charge" | "payment"; amount: Money; entry_date: string; note: string | null; actor: string | null; voided: boolean }
export interface CreditCustomerDetail extends CreditCustomer { entries: CreditEntry[] }
export interface DuesSupplier { supplier_source_id: string; supplier_name: string; due: Money; overdue: Money; credit_left: Money; next_due: string | null }
export interface DuesOverview { total_due: Money; total_overdue: Money; suppliers: DuesSupplier[] }
export interface DuesInvoice { id: number; invoice_no: string | null; invoice_date: string; due_date: string | null; amount: Money; purchase_no: string | null; voided: boolean }
export interface DuesPayment { id: number; paid_date: string; amount: Money; note: string | null; voided: boolean }
export interface DuesSupplierDetail { supplier_source_id: string; supplier_name: string; due: Money; overdue: Money; credit_left: Money; invoices: DuesInvoice[]; payments: DuesPayment[] }
export interface UnbilledPurchase { purchase_no: string; supplier_source_id: string; supplier_name: string; purchased_on: string; total: Money }

// Phase 5
export interface NotificationStatus { telegram_configured: boolean; ai_enabled: boolean }
export interface ChatAnswer {
  answer: string | null; tools_used: { name: string; input: unknown }[]; refused: boolean; reason: "clinical" | "model" | null;
  unverified_numbers: string[]; data_until: string | null; stale: boolean; drafts: { id: number }[];
}
export interface ChatTurn { role: "user" | "assistant"; content: string }

// Phase 6: login, users, activity, backups
export type Role = "cashier" | "pharmacist" | "owner";
export interface Me { username: string; role: Role; display_name: string | null; login_required: boolean }
export interface AppUserRow { id: number; username: string; display_name: string | null; role: Role; active: boolean }
export interface ActivityRow { id: number; at: string; username: string | null; role: string | null; action: string; target: string | null; detail: Record<string, unknown> | null }
export interface BackupStatus { state: "ok" | "late" | "failing" | "copy_failing" | "never"; last_ok_at: string | null; last_error: string | null }
export interface BackupRunRow { id: number; started_at: string; status: string; file_name: string | null; size_bytes: number | null; error: string | null }
