const BASE = "/api";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail: string = "") { super(message); }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) {
    let detail = "";
    try { const j = await res.json(); if (typeof j?.detail === "string") detail = j.detail; } catch { /* body is not JSON */ }
    throw new ApiError(res.status, `${res.status} ${res.statusText}`, detail);
  }
  return (await res.json()) as T;
}

export const post = <T>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const apiUrl = (path: string) => BASE + path;
