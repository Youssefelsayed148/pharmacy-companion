import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "./api";
import type {
  Alert, AlertSummary, AssistantAnswer, AssistantKind, ItemDetail, KpiHistory, OrderGroup,
  SalesOverview, SearchResults, Settings, StockList, SyncStatus, DailyReport,
  ChatAnswer, ChatTurn, NotificationStatus, CreditCustomerDetail, CreditOverview, DuesOverview, DuesSupplierDetail, Shift, UnbilledPurchase,
} from "./types";

export const useSettings = () => useQuery({ queryKey: ["settings"], queryFn: () => api<Settings>("/settings"), staleTime: 60_000 });
export const useSyncStatus = () => useQuery({ queryKey: ["sync"], queryFn: () => api<SyncStatus>("/sync/status"), refetchInterval: 15_000 });
export const useSummary = () => useQuery({ queryKey: ["summary"], queryFn: () => api<AlertSummary>("/alerts/summary") });
export const useSales = () => useQuery({ queryKey: ["sales"], queryFn: () => api<SalesOverview>("/sales/overview") });
export const useKpiHistory = () => useQuery({ queryKey: ["kpi"], queryFn: () => api<KpiHistory>("/kpi/history") });
export const useOrders = () => useQuery({ queryKey: ["orders"], queryFn: () => api<OrderGroup[]>("/orders/suggestions") });
export const useAlerts = (params: { kind?: string; horizon?: number; limit?: number } = {}) => {
  const qs = new URLSearchParams();
  if (params.kind) qs.set("kind", params.kind);
  if (params.horizon !== undefined) qs.set("horizon", String(params.horizon));
  qs.set("limit", String(params.limit ?? 100));
  return useQuery({ queryKey: ["alerts", params], queryFn: () => api<Alert[]>(`/alerts?${qs}`) });
};
export const useStock = (tab: string, q: string, limit = 50, offset = 0) =>
  useQuery({
    queryKey: ["stock", tab, q, limit, offset],
    queryFn: () => api<StockList>(`/stock?tab=${tab}&q=${encodeURIComponent(q)}&limit=${limit}&offset=${offset}`),
    placeholderData: (prev) => prev,
  });
export const useItem = (id: string | null) =>
  useQuery({ queryKey: ["item", id], queryFn: () => api<ItemDetail>(`/items/${encodeURIComponent(id!)}`), enabled: !!id });
export const useSearch = (q: string) =>
  useQuery({ queryKey: ["search", q], queryFn: () => api<SearchResults>(`/search?q=${encodeURIComponent(q)}`), enabled: q.trim().length >= 2 });
export const useDailyReport = (date: string) =>
  useQuery({ queryKey: ["report", date], queryFn: () => api<DailyReport>(`/reports/daily?date=${date}`) });

export function useAsk() {
  return useMutation({ mutationFn: (q: AssistantKind) => api<AssistantAnswer>(`/assistant/ask?q=${q}`) });
}

/** Snooze or mark an alert done. Refreshes everything that shows alerts. */
export function useAlertAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: number; action: "done" | "postponed"; snoozed_until?: string }) =>
      post(`/alerts/${v.id}/actions`, { action: v.action, snoozed_until: v.snoozed_until ?? null }),
    onSuccess: () => {
      for (const key of ["alerts", "summary", "orders", "stock", "item", "kpi"]) qc.invalidateQueries({ queryKey: [key] });
    },
  });
}

export const tomorrowIso = () => new Date(Date.now() + 24 * 3600 * 1000).toISOString();

// Phase 4
export const useShiftCurrent = () => useQuery({ queryKey: ["shift"], queryFn: () => api<{ shift: Shift | null }>("/shifts/current") });
export const useShifts = () => useQuery({ queryKey: ["shifts"], queryFn: () => api<Shift[]>("/shifts?limit=30") });
export const useCredit = () => useQuery({ queryKey: ["credit"], queryFn: () => api<CreditOverview>("/credit/customers") });
export const useCustomer = (id: string | null) =>
  useQuery({ queryKey: ["customer", id], queryFn: () => api<CreditCustomerDetail>(`/credit/customers/${id}`), enabled: !!id });
export const useDues = () => useQuery({ queryKey: ["dues"], queryFn: () => api<DuesOverview>("/dues/suppliers") });
export const useSupplierDues = (id: string | null) =>
  useQuery({ queryKey: ["supplier-dues", id], queryFn: () => api<DuesSupplierDetail>(`/dues/suppliers/${encodeURIComponent(id!)}`), enabled: !!id });
export const useUnbilled = () => useQuery({ queryKey: ["unbilled"], queryFn: () => api<UnbilledPurchase[]>("/dues/purchases") });

/** POST that refreshes every Phase 4 query afterwards. */
export function useFinancePost<B, R = unknown>(path: string | ((b: B) => string)) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: B) => post<R>(typeof path === "function" ? path(body) : path, body),
    onSuccess: () => { for (const key of ["shift", "shifts", "credit", "customer", "dues", "supplier-dues", "unbilled"]) qc.invalidateQueries({ queryKey: [key] }); },
  });
}

/** The person using this screen, remembered in this browser (free text, there is no login yet). */
export function getActor(): string { try { return localStorage.getItem("companion.actor") ?? ""; } catch { return ""; } }
export function setActor(v: string) { try { localStorage.setItem("companion.actor", v); } catch { /* private mode: not remembered */ } }

// Phase 5
export const useNotificationStatus = () =>
  useQuery({ queryKey: ["notif-status"], queryFn: () => api<NotificationStatus>("/notifications/status"), staleTime: 60_000 });
export function useChat() {
  return useMutation({ mutationFn: (v: { question: string; history: ChatTurn[] }) => post<ChatAnswer>("/assistant/chat", v) });
}
export function useSendTelegram() {
  return useMutation({ mutationFn: (date: string) => post<{ status: string }>(`/notifications/telegram/daily?date=${date}`, {}) });
}
