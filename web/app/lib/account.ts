// Client for /api/auth and /api/developer. The session lives in an HttpOnly
// cookie set by the API; this code never sees or stores the token.
// Every state-changing call sends X-Rover-Client, which the API requires (CSRF guard).

import { API_BASE_URL } from "../config";

export type Account = { id: number; email: string; name: string };
export type DevKey = {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  request_count: number;
  key?: string; // only present right after creation
};

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "same-origin",
    ...init,
    headers: { "Content-Type": "application/json", "X-Rover-Client": "web", ...(init.headers || {}) },
  });
  if (!res.ok) {
    let code = `http_${res.status}`;
    try {
      code = (await res.json()).detail || code;
    } catch { }
    throw new Error(code);
  }
  return res.json() as Promise<T>;
}

export const getMe = () =>
  call<{ user: Account }>("/auth/me").then(r => r.user).catch(() => null);
export const signIn = (email: string, password: string) =>
  call<{ user: Account }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }).then(r => r.user);
export const signUp = (email: string, name: string, password: string) =>
  call<{ user: Account }>("/auth/register", { method: "POST", body: JSON.stringify({ email, name, password }) }).then(r => r.user);
export const signOut = () => call<{ ok: boolean }>("/auth/logout", { method: "POST" });
export const deleteAccount = (password: string) =>
  call<{ ok: boolean }>("/auth/delete", { method: "POST", body: JSON.stringify({ password }) });

export const listKeys = () => call<{ keys: DevKey[] }>("/developer/keys").then(r => r.keys);
export const createKey = (name: string) =>
  call<{ key: DevKey }>("/developer/keys", { method: "POST", body: JSON.stringify({ name }) }).then(r => r.key);
export const revokeKey = (id: number) => call<{ ok: boolean }>(`/developer/keys/${id}`, { method: "DELETE" });
