// Clients for Rover Mail and Rover Storage. Same rules as lib/account.ts:
// cookie session, X-Rover-Client on every state-changing request.

import { API_BASE_URL } from "../config";

async function call<T>(path: string, init: RequestInit = {}, json = true): Promise<T> {
  const headers: Record<string, string> = { "X-Rover-Client": "web" };
  if (json && init.body) headers["Content-Type"] = "application/json";
  const res = await fetch(`${API_BASE_URL}${path}`, { credentials: "same-origin", ...init, headers: { ...headers, ...(init.headers as Record<string, string> || {}) } });
  if (!res.ok) {
    let code = `http_${res.status}`;
    try { code = (await res.json()).detail || code; } catch { }
    throw new Error(code);
  }
  return res.json() as Promise<T>;
}

// ── Mail ────────────────────────────────────────────────────────────────
export type MailAccount = { address: string; display_name: string };
export type Attachment = { id: string; name: string; size: number; mime?: string };
export type MailMessage = {
  id: number; folder: string; from: string; from_name: string; to: string[]; cc: string[];
  subject: string; snippet: string; is_read: boolean; starred: boolean; created_at: string;
  attachments: Attachment[]; body?: string; in_reply_to?: number | null;
};
export type MailMe = { account: MailAccount | null; domain: string; external_sending: boolean; unread: Record<string, number> };

export const mailMe = () => call<MailMe>("/mail/me");
export const mailClaim = (local: string, display_name: string) =>
  call<{ account: MailAccount }>("/mail/claim", { method: "POST", body: JSON.stringify({ local, display_name }) });
export const mailList = (folder: string, q?: string) =>
  call<{ messages: MailMessage[]; unread: Record<string, number> }>(`/mail/messages?folder=${folder}${q ? `&q=${encodeURIComponent(q)}` : ""}`);
export const mailGet = (id: number) => call<{ message: MailMessage }>(`/mail/messages/${id}`).then(r => r.message);
export const mailUpdate = (id: number, patch: { folder?: string; starred?: boolean; is_read?: boolean }) =>
  call<{ ok: boolean }>(`/mail/messages/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
export const mailDelete = (id: number) => call<{ ok: boolean }>(`/mail/messages/${id}`, { method: "DELETE" });
export const mailSend = (m: { to: string; cc: string; subject: string; body: string; attachments: string[]; in_reply_to?: number | null }) =>
  call<{ id: number; delivered: number; external: number }>("/mail/send", { method: "POST", body: JSON.stringify(m) });
export const mailAttach = (file: File) => {
  const fd = new FormData();
  fd.append("file", file);
  return call<{ item: Attachment }>("/mail/attachments", { method: "POST", body: fd }, false).then(r => r.item);
};
export const mailAttachmentUrl = (msgId: number, fileId: string) => `${API_BASE_URL}/mail/messages/${msgId}/attachments/${fileId}`;

// ── Storage ─────────────────────────────────────────────────────────────
export type StoredItem = {
  id: string; name: string; is_folder: boolean; size: number; mime: string | null;
  parent_id: string | null; created_at: string; updated_at: string; shared: boolean; trashed: boolean;
};
export type Usage = { used: number; quota: number };

export const stList = (parent: string | null, trash = false) =>
  call<{ items: StoredItem[]; path: { id: string; name: string }[]; usage: Usage }>(
    `/storage/files?${parent ? `parent=${parent}&` : ""}${trash ? "trash=true" : ""}`);
export const stFolder = (name: string, parent_id: string | null) =>
  call<{ item: StoredItem }>("/storage/folders", { method: "POST", body: JSON.stringify({ name, parent_id }) });
export const stUpload = (file: File, parent_id: string | null) => {
  const fd = new FormData();
  fd.append("file", file);
  if (parent_id) fd.append("parent_id", parent_id);
  return call<{ item: StoredItem }>("/storage/upload", { method: "POST", body: fd }, false).then(r => r.item);
};
export const stRename = (id: string, name: string) =>
  call<{ ok: boolean }>(`/storage/files/${id}`, { method: "PATCH", body: JSON.stringify({ name }) });
export const stTrash = (id: string, restore = false) =>
  call<{ ok: boolean }>(`/storage/files/${id}/trash${restore ? "?restore=true" : ""}`, { method: "POST" });
export const stDelete = (id: string) => call<{ ok: boolean }>(`/storage/files/${id}`, { method: "DELETE" });
export const stShare = (id: string, on: boolean) =>
  call<{ url: string | null }>(`/storage/files/${id}/share?on=${on}`, { method: "POST" });
export const stDownloadUrl = (id: string) => `${API_BASE_URL}/storage/files/${id}/download`;

export function formatBytes(n: number, lang = "tr") {
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let v = n / 1024, i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toLocaleString(lang, { maximumFractionDigits: v < 10 ? 1 : 0 })} ${units[i]}`;
}
