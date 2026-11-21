"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { clsx } from "clsx";
import { Folder, FileText, FileImage, FileVideo, FileArchive, File as FileIcon, Upload, FolderPlus, Download, Link2, Pencil, Trash2, RotateCcw, ChevronRight, HardDrive } from "lucide-react";
import AppBar from "../components/AppBar";
import { useTranslation } from "../lib/i18n";
import { getMe, type Account } from "../lib/account";
import { formatBytes, stDelete, stDownloadUrl, stFolder, stList, stRename, stShare, stTrash, stUpload, type StoredItem, type Usage } from "../lib/apps";

function iconFor(item: StoredItem) {
  if (item.is_folder) return Folder;
  const m = item.mime || "";
  if (m.startsWith("image/")) return FileImage;
  if (m.startsWith("video/")) return FileVideo;
  if (m.includes("zip") || m.includes("compressed") || m.includes("tar")) return FileArchive;
  if (m.startsWith("text/") || m.includes("pdf") || m.includes("document")) return FileText;
  return FileIcon;
}

export default function StoragePage() {
  const { t, lang } = useTranslation();
  const router = useRouter();
  const [user, setUser] = useState<Account | null | undefined>(undefined);
  const [folder, setFolder] = useState<string | null>(null);
  const [trash, setTrash] = useState(false);
  const [items, setItems] = useState<StoredItem[]>([]);
  const [path, setPath] = useState<{ id: string; name: string }[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploads, setUploads] = useState<{ name: string; done: boolean; error?: string }[]>([]);
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const err = useCallback((code: string) => {
    const k = `st_err_${code}`;
    return t(k) === k ? t("acct_err_generic") : t(k);
  }, [t]);

  useEffect(() => {
    getMe().then(u => {
      if (!u) { router.replace("/account?next=/storage"); return; }
      setUser(u);
    });
  }, [router]);

  const load = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const r = await stList(trash ? null : folder, trash);
      setItems(r.items);
      setPath(r.path);
      setUsage(r.usage);
    } catch { setItems([]); }
    setLoading(false);
  }, [user, folder, trash]);

  useEffect(() => { load(); }, [load]);

  const upload = async (files: FileList | File[]) => {
    const list = Array.from(files);
    if (!list.length) return;
    setUploads(u => [...u, ...list.map(f => ({ name: f.name, done: false }))]);
    for (const f of list) {
      try {
        await stUpload(f, folder);
        setUploads(u => u.map(x => x.name === f.name && !x.done ? { ...x, done: true } : x));
      } catch (e) {
        setUploads(u => u.map(x => x.name === f.name && !x.done ? { ...x, done: true, error: err((e as Error).message) } : x));
      }
    }
    load();
    setTimeout(() => setUploads(u => u.filter(x => x.error)), 2500);
  };

  const newFolder = async () => {
    const name = window.prompt(t("st_folder_name"), t("st_new_folder"));
    if (!name?.trim()) return;
    await stFolder(name.trim(), folder).catch(e => setNotice(err((e as Error).message)));
    load();
  };

  const rename = async (it: StoredItem) => {
    const name = window.prompt(t("st_rename"), it.name);
    if (!name?.trim() || name === it.name) return;
    await stRename(it.id, name.trim()).catch(e => setNotice(err((e as Error).message)));
    load();
  };

  const share = async (it: StoredItem) => {
    try {
      const r = await stShare(it.id, !it.shared);
      if (r.url) {
        const full = `${window.location.origin}${r.url}`;
        await navigator.clipboard.writeText(full).catch(() => null);
        setNotice(t("st_link_copied"));
      } else {
        setNotice(t("st_link_removed"));
      }
      load();
    } catch (e) { setNotice(err((e as Error).message)); }
  };

  if (!user) return <div className="h-screen bg-[#0b0b0c]" />;

  const pct = usage && usage.quota ? Math.min(100, (usage.used / usage.quota) * 100) : 0;

  return (
    <div className="min-h-screen bg-[#0b0b0c] text-gray-200 flex flex-col"
      onDragOver={e => { if (!trash) { e.preventDefault(); setDragging(true); } }}
      onDragLeave={e => { if (e.currentTarget === e.target) setDragging(false); }}
      onDrop={e => { e.preventDefault(); setDragging(false); if (!trash) upload(e.dataTransfer.files); }}>
      <AppBar logo="/rover-storage.svg" name="Rover Storage" email={user.email} />

      <div className="flex-1 flex min-h-0">
        <aside className="hidden md:flex w-56 shrink-0 border-r border-white/[0.07] p-3 flex-col gap-1">
          <button onClick={() => fileRef.current?.click()} className="mb-2 h-10 rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium inline-flex items-center justify-center gap-2 hover:bg-gray-200">
            <Upload className="w-4 h-4" />{t("st_upload")}
          </button>
          <button onClick={() => { setTrash(false); setFolder(null); }} className={clsx("h-9 px-3 rounded-md flex items-center gap-3 text-[14px]", !trash ? "bg-white/[0.08] text-white" : "text-gray-400 hover:bg-white/[0.04]")}>
            <HardDrive className="w-4 h-4" />{t("st_my_files")}
          </button>
          <button onClick={() => setTrash(true)} className={clsx("h-9 px-3 rounded-md flex items-center gap-3 text-[14px]", trash ? "bg-white/[0.08] text-white" : "text-gray-400 hover:bg-white/[0.04]")}>
            <Trash2 className="w-4 h-4" />{t("st_trash")}
          </button>
          {usage && (
            <div className="mt-auto px-3 pb-2">
              <div className="h-1.5 rounded-full bg-white/[0.08] overflow-hidden"><div className="h-full bg-blue-500" style={{ width: `${pct}%` }} /></div>
              <p className="mt-2 text-[12px] text-gray-500">{t("st_usage", { used: formatBytes(usage.used, lang), total: formatBytes(usage.quota, lang) })}</p>
            </div>
          )}
        </aside>

        <main className="flex-1 min-w-0 px-5 py-5">
          <div className="flex flex-wrap items-center gap-2 mb-5">
            <nav className="flex items-center gap-1 text-[15px] min-w-0 flex-1">
              {trash ? <span className="text-white font-medium">{t("st_trash")}</span> : (
                <>
                  <button onClick={() => setFolder(null)} className={clsx("px-1.5 rounded hover:bg-white/[0.06]", path.length ? "text-gray-400" : "text-white font-medium")}>{t("st_my_files")}</button>
                  {path.map((p, i) => (
                    <span key={p.id} className="flex items-center gap-1 min-w-0">
                      <ChevronRight className="w-4 h-4 text-gray-600 shrink-0" />
                      <button onClick={() => setFolder(p.id)} className={clsx("px-1.5 rounded hover:bg-white/[0.06] truncate", i === path.length - 1 ? "text-white font-medium" : "text-gray-400")}>{p.name}</button>
                    </span>
                  ))}
                </>
              )}
            </nav>
            {!trash && (
              <>
                <button onClick={newFolder} className="h-9 px-3 rounded-md border border-white/[0.12] text-[13px] inline-flex items-center gap-2 hover:bg-white/[0.05]"><FolderPlus className="w-4 h-4" />{t("st_new_folder")}</button>
                <button onClick={() => fileRef.current?.click()} className="md:hidden h-9 px-3 rounded-md bg-white text-[#0b0b0c] text-[13px] inline-flex items-center gap-2"><Upload className="w-4 h-4" />{t("st_upload")}</button>
              </>
            )}
            <input ref={fileRef} type="file" multiple className="hidden" onChange={e => { if (e.target.files) upload(e.target.files); e.target.value = ""; }} />
          </div>

          <div className={clsx("rounded-lg border overflow-x-auto transition-colors", dragging ? "border-blue-500/60 bg-blue-500/[0.04]" : "border-white/[0.08]")}>
            <table className="w-full text-left text-[14px]">
              <thead className="text-[12px] text-gray-500 border-b border-white/[0.06]">
                <tr>
                  <th className="px-4 py-2.5 font-normal">{t("st_col_name")}</th>
                  <th className="px-4 py-2.5 font-normal hidden sm:table-cell">{t("st_col_modified")}</th>
                  <th className="px-4 py-2.5 font-normal hidden sm:table-cell text-right">{t("st_col_size")}</th>
                  <th className="px-4 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {loading && items.length === 0 ? (
                  [0, 1, 2].map(i => <tr key={i}><td colSpan={4} className="px-4 py-3"><div className="h-5 rounded bg-white/[0.03] animate-pulse" /></td></tr>)
                ) : items.length === 0 ? (
                  <tr><td colSpan={4} className="px-4 py-14 text-center text-gray-500">{trash ? t("st_trash_empty") : t("st_empty")}</td></tr>
                ) : items.map(it => {
                  const Icon = iconFor(it);
                  return (
                    <tr key={it.id} className="group border-t border-white/[0.04] hover:bg-white/[0.02]">
                      <td className="px-4 py-2.5">
                        <button disabled={!it.is_folder || trash} onClick={() => setFolder(it.id)} className="flex items-center gap-3 min-w-0 text-left disabled:cursor-default">
                          <Icon className={clsx("w-5 h-5 shrink-0", it.is_folder ? "text-blue-400" : "text-gray-400")} />
                          <span className="truncate text-gray-100">{it.name}</span>
                          {it.shared && <Link2 className="w-3.5 h-3.5 text-gray-500 shrink-0" />}
                        </button>
                      </td>
                      <td className="px-4 py-2.5 text-gray-500 hidden sm:table-cell whitespace-nowrap">{new Date(it.updated_at).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" })}</td>
                      <td className="px-4 py-2.5 text-gray-500 hidden sm:table-cell text-right tabular-nums">{it.is_folder ? "—" : formatBytes(it.size, lang)}</td>
                      <td className="px-2 py-2.5">
                        <div className="flex justify-end gap-0.5 sm:opacity-0 group-hover:opacity-100 transition-opacity">
                          {trash ? (
                            <>
                              <button title={t("st_restore")} onClick={async () => { await stTrash(it.id, true); load(); }} className="p-2 rounded hover:bg-white/[0.08]"><RotateCcw className="w-4 h-4" /></button>
                              <button title={t("st_delete_forever")} onClick={async () => { if (window.confirm(t("st_delete_confirm"))) { await stDelete(it.id); load(); } }} className="p-2 rounded hover:bg-white/[0.08] text-red-300"><Trash2 className="w-4 h-4" /></button>
                            </>
                          ) : (
                            <>
                              {!it.is_folder && <a title={t("st_download")} href={stDownloadUrl(it.id)} className="p-2 rounded hover:bg-white/[0.08]"><Download className="w-4 h-4" /></a>}
                              {!it.is_folder && <button title={it.shared ? t("st_unshare") : t("st_share")} onClick={() => share(it)} className={clsx("p-2 rounded hover:bg-white/[0.08]", it.shared && "text-blue-400")}><Link2 className="w-4 h-4" /></button>}
                              <button title={t("st_rename")} onClick={() => rename(it)} className="p-2 rounded hover:bg-white/[0.08]"><Pencil className="w-4 h-4" /></button>
                              <button title={t("st_move_to_trash")} onClick={async () => { await stTrash(it.id); load(); }} className="p-2 rounded hover:bg-white/[0.08]"><Trash2 className="w-4 h-4" /></button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {!trash && <p className="mt-3 text-[12px] text-gray-600">{t("st_drop_hint")}</p>}
        </main>
      </div>

      {(uploads.length > 0 || notice) && (
        <div className="fixed bottom-5 right-5 z-50 w-80 rounded-lg border border-white/[0.1] bg-[#141416] shadow-2xl p-3 space-y-2 text-[13px]">
          {uploads.map((u, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="flex-1 truncate text-gray-200">{u.name}</span>
              <span className={clsx("shrink-0", u.error ? "text-red-400" : u.done ? "text-emerald-400" : "text-gray-500")}>{u.error || (u.done ? "✓" : "…")}</span>
            </div>
          ))}
          {notice && <div className="flex items-center gap-2"><span className="flex-1 text-gray-200">{notice}</span><button onClick={() => setNotice(null)} className="text-gray-500 hover:text-white">×</button></div>}
          {uploads.some(u => u.error) && <button onClick={() => setUploads([])} className="text-gray-500 hover:text-white">{t("st_clear")}</button>}
        </div>
      )}
    </div>
  );
}
