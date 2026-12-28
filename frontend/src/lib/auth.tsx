import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, post } from "./api";
import type { Me, Role } from "./types";

const RANK: Record<Role, number> = { cashier: 1, pharmacist: 2, owner: 3 };
export const atLeast = (role: Role | undefined, min: Role) => !!role && RANK[role] >= RANK[min];

interface Auth {
  /** undefined while checking, null when signed out. */
  user: Me | null | undefined;
  can: (min: Role) => boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** True when the session ended by itself (expiry), so the login page can say so. */
  ended: boolean;
  /** The server gave no answer yet about who is signed in. */
  unreachable: boolean;
}
const AuthContext = createContext<Auth>({ user: undefined, can: () => false, login: async () => {}, logout: async () => {}, ended: false, unreachable: false });
export const useAuth = () => useContext(AuthContext);

const ME_KEY = ["auth", "me"];

/** Knows who is signed in. A 401 anywhere moves to the signed-out state; the URL is kept, so signing in lands back on the same page. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [ended, setEnded] = useState(false);
  const { data, errorUpdateCount } = useQuery({
    queryKey: ME_KEY,
    queryFn: async () => {
      try { return await api<Me>("/auth/me", { signal: AbortSignal.timeout(10_000) }); } catch (e) { if (e instanceof ApiError && e.status === 401) return null; throw e; }
    },
    staleTime: Infinity, retry: 1,
    refetchInterval: (q) => (q.state.data === undefined && q.state.errorUpdateCount > 0 ? 5000 : false),
  });

  const signedOut = useCallback(() => {
    qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
    qc.setQueryData(ME_KEY, null);
  }, [qc]);

  useEffect(() => {
    const onExpired = () => { setEnded(true); signedOut(); };
    window.addEventListener("companion:unauthorized", onExpired);
    return () => window.removeEventListener("companion:unauthorized", onExpired);
  }, [signedOut]);

  const login = useCallback(async (username: string, password: string) => {
    const me = await post<Me>("/auth/login", { username, password });
    qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
    qc.setQueryData(ME_KEY, me);
    setEnded(false);
  }, [qc]);

  const logout = useCallback(async () => {
    try { await post("/auth/logout", {}); } catch { /* the session is gone either way */ }
    signedOut();
  }, [signedOut]);

  const value = useMemo<Auth>(() => ({ user: data, can: (min) => atLeast(data?.role, min), login, logout, ended, unreachable: data === undefined && errorUpdateCount > 0 }), [data, login, logout, ended, errorUpdateCount]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
