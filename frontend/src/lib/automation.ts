import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "./api";

// v2 Phase 5: tasks, assistant drafts, automation switches and assistant usage (see docs/API.md).
export interface TaskRow {
  id: number; title: string; note: string | null; assignee: string | null; due_on: string | null; status: "open" | "done" | "cancelled";
  source: "manual" | "template" | "assistant"; template: string | null;
  data: { batches?: number; order_id?: number; supplier_name?: string | null } | null;
  ended_by: string | null; ended_at: string | null;
}
export interface OrderDraftContent {
  request_id: string; supplier_source_id: string; supplier_name: string;
  lines: { item_source_id: string; item_name: string; qty: number; est_unit_cost: string | null; on_order_qty: number }[];
}
export type Draft = { id: number; unverified_numbers: string[] } & (
  | { kind: "task"; content: { title: string; note: string | null; assignee: string | null; due_on: string | null } }
  | { kind: "order"; content: OrderDraftContent });
export interface AutomationInfo {
  templates: Record<string, boolean>; sends: Record<string, boolean>; template_modules: Record<string, boolean>;
  tasks: { enabled: boolean }; telegram: { enabled: boolean };
  messages: { id: number; key: string; day: string; status: "pending" | "sending" | "sent" | "failed" | "unknown" | "skipped"; attempts: number; error: string | null }[];
}
export interface AssistantUsageInfo {
  budget_tokens: number | null; tokens: number; questions: number; by_status: Record<string, number>; answers_with_unverified_numbers: number;
  people: { name: string; questions: number; tokens: number }[]; tools: { name: string; calls: number; refused_or_failed: number }[];
}

export const useTasks = (status: TaskRow["status"]) => useQuery({ queryKey: ["tasks", status], queryFn: () => api<TaskRow[]>(`/tasks?status=${status}`) });
export const useDrafts = (enabled: boolean) => useQuery({ queryKey: ["drafts"], queryFn: () => api<Draft[]>("/assistant/drafts"), enabled });
export const useAutomation = () => useQuery({ queryKey: ["automation"], queryFn: () => api<AutomationInfo>("/automation") });
export const useAssistantUsage = () => useQuery({ queryKey: ["assistant-usage"], queryFn: () => api<AssistantUsageInfo>("/assistant/usage") });

/** Run a change, then reload what these screens show. */
export function useChange<V>(run: (v: V) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSettled: () => { for (const key of ["tasks", "drafts", "automation", "assistant-usage"]) qc.invalidateQueries({ queryKey: [key] }); },
  });
}
export const endTask = (v: { id: number; end: "done" | "cancel" }) => post(`/tasks/${v.id}/${v.end}`, {});
export const assignTask = (v: { id: number; assignee: string | null }) => api(`/tasks/${v.id}`, { method: "PATCH", body: JSON.stringify({ assignee: v.assignee }) });
export const putAutomation = (body: Partial<Pick<AutomationInfo, "templates" | "sends">>) => api("/automation", { method: "PUT", body: JSON.stringify(body) });
