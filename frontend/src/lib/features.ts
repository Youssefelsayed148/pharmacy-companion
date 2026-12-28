import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export type FeatureName =
  | "expiry" | "shortage" | "orders" | "price_comparison" | "dead_stock" | "overstock" | "sales" | "reports" | "closing" | "credit" | "dues"
  | "assistant" | "ai_assistant" | "telegram" | "tasks";
export type Features = Record<FeatureName, { enabled: boolean; reason: string | null }>;

export const useFeatures = () => useQuery({ queryKey: ["features"], queryFn: () => api<Features>("/features"), staleTime: 30_000 });

/** Whether a module is on. Undefined while loading counts as on: the server refuses switched-off modules anyway. */
export function useOn() {
  const { data } = useFeatures();
  return (name?: FeatureName) => !name || data?.[name]?.enabled !== false;
}
