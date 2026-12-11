import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiUrl } from "./api";

interface Live { connected: boolean; lastEventAt: number | null }
const LiveContext = createContext<Live>({ connected: false, lastEventAt: null });
export const useLive = () => useContext(LiveContext);

/** Server-sent events: when new data arrives, refresh every query so screens animate to the new numbers. */
export function LiveProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [state, setState] = useState<Live>({ connected: false, lastEventAt: null });

  useEffect(() => {
    const es = new EventSource(apiUrl("/events"));
    const refresh = () => {
      setState((p) => ({ ...p, lastEventAt: Date.now() }));
      qc.invalidateQueries();
    };
    es.onopen = () => setState((p) => ({ ...p, connected: true }));
    es.onerror = () => setState((p) => ({ ...p, connected: false }));
    es.addEventListener("sync", refresh);
    es.addEventListener("alerts", refresh);
    es.addEventListener("shift", refresh);
    es.addEventListener("credit", refresh);
    es.addEventListener("dues", refresh);
    return () => es.close();
  }, [qc]);

  return <LiveContext.Provider value={state}>{children}</LiveContext.Provider>;
}
