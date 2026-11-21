"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { clsx } from "clsx";
import { Inbox, Star, Send, Archive, ShieldAlert, Trash2, PenSquare, Paperclip, Reply, X, Search, ArrowLeft, Mail as MailIcon } from "lucide-react";
import AppBar from "../components/AppBar";
import { useTranslation } from "../lib/i18n";
import { getMe, type Account } from "../lib/account";
import {
  formatBytes, mailAttach, mailAttachmentUrl, mailClaim, mailDelete, mailGet, mailList, mailMe, mailSend, mailUpdate,
  type Attachment, type MailMe, type MailMessage,
} from "../lib/apps";

const FOLDERS = [
  { id: "inbox", icon: Inbox, key: "mail_inbox" },
  { id: "starred", icon: Star, key: "mail_starred" },
  { id: "sent", icon: Send, key: "mail_sent" },
  { id: "archive", icon: Archive, key: "mail_archive" },
  { id: "spam", icon: ShieldAlert, key: "mail_spam" },
  { id: "trash", icon: Trash2, key: "mail_trash" },
];

function when(iso: string, lang: string) {
  const d = new Date(iso);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString(lang, { day: "numeric", month: "short", ...(d.getFullYear() !== now.getFullYear() ? { year: "numeric" } : {}) });
}

// Plain-text body with links made clickable. Nothing is rendered as HTML.
function Body({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s<>"]+)/g);
  return (
    <div className="whitespace-pre-wrap break-words text-[15px] leading-[1.7] text-gray-200">
      {parts.map((p, i) => /^https?:\/\//.test(p)
        ? <a key={i} href={p} target="_blank" rel="noopener noreferrer nofollow" className="text-blue-400 underline underline-offset-2">{p}</a>
        : <span key={i}>{p}</span>)}
    </div>
  );
}

type Draft = { to: string; cc: string; subject: string; body: string; attachments: Attachment[]; in_reply_to?: number | null };

export default function MailPage() {
  const { t, lang } = useTranslation();
  const router = useRouter();
  const [user, setUser] = useState<Account | null | undefined>(undefined);
  const [me, setMe] = useState<MailMe | null>(null);
  const [folder, setFolder] = useState("inbox");
  const [query, setQuery] = useState("");
  const [list, setList] = useState<MailMessage[]>([]);
  const [unread, setUnread] = useState<Record<string, number>>({});
  const [loadingList, setLoadingList] = useState(true);
  const [open, setOpen] = useState<MailMessage | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [claimLocal, setClaimLocal] = useState("");
  const [claimError, setClaimError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const err = useCallback((code: string) => {
    const base = code.split(":")[0];
    const k = `mail_err_${base}`;
    const extra = code.includes(":") ? ` (${code.split(":")[1]})` : "";
    return (t(k) === k ? t("acct_err_generic") : t(k)) + extra;
  }, [t]);

  useEffect(() => {
    getMe().then(u => {
      if (!u) { router.replace("/account?next=/mail"); return; }
      setUser(u);
      mailMe().then(setMe).catch(() => setMe(null));
    });
  }, [router]);

  const refresh = useCallback(async () => {
    if (!me?.account) return;
    setLoadingList(true);
    try {
      const r = await mailList(folder, query || undefined);
      setList(r.messages);
      setUnread(r.unread);
    } catch { setList([]); }
    setLoadingList(false);
  }, [folder, query, me?.account]);

  useEffect(() => { refresh(); }, [refresh]);

  // New mail arrives without a reload.
  useEffect(() => {
    if (!me?.account) return;
    const id = setInterval(() => { if (document.visibilityState === "visible") refresh(); }, 20000);
    return () => clearInterval(id);
  }, [refresh, me?.account]);

  const openMessage = async (m: MailMessage) => {
    setOpen({ ...m });
    const full = await mailGet(m.id).catch(() => null);
    if (full) {
      setOpen(full);
      if (!m.is_read) {
        setList(l => l.map(x => x.id === m.id ? { ...x, is_read: true } : x));
        setUnread(u => ({ ...u, [m.folder]: Math.max(0, (u[m.folder] || 0) - 1) }));
      }
    }
  };

  const act = async (fn: () => Promise<unknown>, closeAfter = true) => {
    await fn().catch(() => null);
    if (closeAfter) setOpen(null);
    refresh();
  };

  const startReply = (m: MailMessage) => setDraft({
    to: m.folder === "sent" ? m.to.join(", ") : m.from, cc: "",
    subject: /^(re|ynt):/i.test(m.subject) ? m.subject : `${lang === "tr" ? "Ynt" : "Re"}: ${m.subject}`,
    body: `\n\n${t("mail_quote_header", { from: m.from_name || m.from })}\n${(m.body || "").split("\n").map(l => `> ${l}`).join("\n")}`,
    attachments: [], in_reply_to: m.id,
  });

  const send = async () => {
    if (!draft) return;
    setSending(true);
    setNotice(null);
    try {
      await mailSend({ ...draft, attachments: draft.attachments.map(a => a.id) });
      setDraft(null);
      setNotice(t("mail_sent_ok"));
      if (folder === "sent") refresh();
    } catch (e) {
      setNotice(err((e as Error).message));
    }
    setSending(false);
  };

  const addFiles = async (files: FileList | null) => {
    if (!files || !draft) return;
    for (const f of Array.from(files)) {
      try {
        const a = await mailAttach(f);
        setDraft(d => d ? { ...d, attachments: [...d.attachments, a] } : d);
      } catch (e) {
        setNotice(err((e as Error).message));
      }
    }
  };

  const folderName = useMemo(() => t(FOLDERS.find(f => f.id === folder)?.key || "mail_inbox"), [folder, t]);

  if (user === undefined || me === null && user) {
    return <div className="h-screen bg-[#0b0b0c]" />;
  }

  // First visit: pick an address.
  if (me && !me.account) {
    return (
      <div className="min-h-screen bg-[#0b0b0c] text-gray-200 flex flex-col">
        <AppBar logo="/rover-mail.svg" name="Rover Mail" email={user?.email} />
        <main className="flex-1 flex items-start justify-center px-5 pt-20">
          <form className="w-full max-w-md" onSubmit={async e => {
            e.preventDefault();
            setClaimError(null);
            try {
              const r = await mailClaim(claimLocal, user?.name || "");
              setMe({ ...me, account: r.account });
            } catch (er) { setClaimError(err((er as Error).message)); }
          }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/rover-mail.svg" alt="" className="w-12 h-12" />
            <h1 className="mt-5 text-[26px] font-semibold text-white">{t("mail_claim_title")}</h1>
            <p className="mt-2 text-[14px] text-gray-400">{t("mail_claim_text")}</p>
            <div className="mt-6 flex items-center rounded-md border border-white/[0.12] focus-within:border-white/30">
              <input value={claimLocal} onChange={e => setClaimLocal(e.target.value.toLowerCase())} required maxLength={32}
                pattern="[a-z0-9._-]+" placeholder={t("mail_claim_ph")}
                className="h-10 flex-1 min-w-0 bg-transparent px-3 text-[15px] text-white focus:outline-none" />
              <span className="px-3 text-[15px] text-gray-500">@{me.domain}</span>
            </div>
            <p className="mt-2 text-[12px] text-gray-500">{t("mail_claim_rule")}</p>
            {claimError && <p className="mt-3 text-[13px] text-red-400">{claimError}</p>}
            <button className="mt-6 h-10 w-full rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200">{t("mail_claim_button")}</button>
          </form>
        </main>
      </div>
    );
  }

  return (
    <div className="h-screen bg-[#0b0b0c] text-gray-200 flex flex-col">
      <AppBar logo="/rover-mail.svg" name="Rover Mail" email={me?.account?.address}>
        <label className="hidden md:flex w-full max-w-xl h-9 items-center gap-2 rounded-md bg-white/[0.05] px-3">
          <Search className="w-4 h-4 text-gray-500" />
          <input value={query} onChange={e => setQuery(e.target.value)} placeholder={t("mail_search_ph")}
            className="flex-1 bg-transparent text-[14px] text-white placeholder:text-gray-500 focus:outline-none" />
        </label>
      </AppBar>

      <div className="flex-1 min-h-0 flex">
        {/* Folders */}
        <nav className={clsx("w-56 shrink-0 border-r border-white/[0.07] p-3 space-y-1", open || draft ? "hidden lg:block" : "hidden md:block")}>
          <button onClick={() => setDraft({ to: "", cc: "", subject: "", body: "", attachments: [] })}
            className="mb-3 h-10 w-full rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium inline-flex items-center justify-center gap-2 hover:bg-gray-200">
            <PenSquare className="w-4 h-4" />{t("mail_compose")}
          </button>
          {FOLDERS.map(f => (
            <button key={f.id} onClick={() => { setFolder(f.id); setOpen(null); }}
              className={clsx("w-full h-9 px-3 rounded-md flex items-center gap-3 text-[14px] transition-colors",
                folder === f.id ? "bg-white/[0.08] text-white" : "text-gray-400 hover:bg-white/[0.04] hover:text-gray-200")}>
              <f.icon className="w-4 h-4" />
              <span className="flex-1 text-left">{t(f.key)}</span>
              {!!unread[f.id] && f.id !== "sent" && <span className="text-[12px] text-gray-300 tabular-nums">{unread[f.id]}</span>}
            </button>
          ))}
          {me && !me.external_sending && <p className="pt-4 px-3 text-[12px] leading-relaxed text-gray-600">{t("mail_internal_only")}</p>}
        </nav>

        {/* List */}
        <section className={clsx("flex-1 min-w-0 md:max-w-md md:border-r border-white/[0.07] overflow-y-auto", open && "hidden md:block")}>
          <div className="h-11 px-4 flex items-center justify-between border-b border-white/[0.05]">
            <span className="text-[14px] font-medium text-white">{folderName}</span>
            <button onClick={() => setDraft({ to: "", cc: "", subject: "", body: "", attachments: [] })} className="md:hidden text-[13px] text-gray-300 inline-flex items-center gap-1"><PenSquare className="w-4 h-4" />{t("mail_compose")}</button>
          </div>
          {loadingList && list.length === 0 ? (
            <div className="p-4 space-y-3">{[0, 1, 2].map(i => <div key={i} className="h-14 rounded-md bg-white/[0.03] animate-pulse" />)}</div>
          ) : list.length === 0 ? (
            <div className="p-10 text-center text-[14px] text-gray-500">
              <MailIcon className="w-6 h-6 mx-auto mb-3 text-gray-600" />{t("mail_empty")}
            </div>
          ) : list.map(m => (
            <button key={m.id} onClick={() => openMessage(m)}
              className={clsx("w-full text-left px-4 py-3 border-b border-white/[0.04] transition-colors",
                open?.id === m.id ? "bg-white/[0.06]" : "hover:bg-white/[0.03]")}>
              <div className="flex items-baseline gap-2">
                <span className={clsx("flex-1 truncate text-[14px]", m.is_read ? "text-gray-400" : "text-white font-semibold")}>
                  {m.folder === "sent" ? `${t("mail_to")}: ${m.to.join(", ")}` : (m.from_name || m.from)}
                </span>
                {m.starred && <Star className="w-3.5 h-3.5 text-amber-400 fill-amber-400" />}
                <span className="text-[12px] text-gray-500 shrink-0">{when(m.created_at, lang)}</span>
              </div>
              <div className={clsx("truncate text-[14px] mt-0.5", m.is_read ? "text-gray-400" : "text-gray-100")}>{m.subject || t("mail_no_subject")}</div>
              <div className="truncate text-[13px] text-gray-500 mt-0.5 flex items-center gap-1">
                {m.attachments.length > 0 && <Paperclip className="w-3 h-3 shrink-0" />}{m.snippet}
              </div>
            </button>
          ))}
        </section>

        {/* Reading pane */}
        <section className={clsx("flex-1 min-w-0 overflow-y-auto", !open && "hidden md:block")}>
          {!open ? (
            <div className="h-full flex items-center justify-center text-[14px] text-gray-600">{t("mail_select")}</div>
          ) : (
            <article className="max-w-3xl px-6 py-6">
              <div className="flex items-center gap-1 mb-6 -ml-2">
                <button onClick={() => setOpen(null)} className="md:hidden p-2 rounded-md hover:bg-white/[0.06]" aria-label="back"><ArrowLeft className="w-4 h-4" /></button>
                <button onClick={() => startReply(open)} className="h-8 px-3 rounded-md hover:bg-white/[0.06] text-[13px] inline-flex items-center gap-1.5"><Reply className="w-4 h-4" />{t("mail_reply")}</button>
                <button onClick={() => act(() => mailUpdate(open.id, { starred: !open.starred }), false).then(() => setOpen(o => o ? { ...o, starred: !o.starred } : o))}
                  className="h-8 px-3 rounded-md hover:bg-white/[0.06] text-[13px] inline-flex items-center gap-1.5">
                  <Star className={clsx("w-4 h-4", open.starred && "text-amber-400 fill-amber-400")} />{t("mail_star")}
                </button>
                {open.folder !== "archive" && <button onClick={() => act(() => mailUpdate(open.id, { folder: "archive" }))} className="h-8 px-3 rounded-md hover:bg-white/[0.06] text-[13px] inline-flex items-center gap-1.5"><Archive className="w-4 h-4" />{t("mail_archive")}</button>}
                {open.folder !== "spam" && open.folder !== "sent" && <button onClick={() => act(() => mailUpdate(open.id, { folder: "spam" }))} className="h-8 px-3 rounded-md hover:bg-white/[0.06] text-[13px] inline-flex items-center gap-1.5"><ShieldAlert className="w-4 h-4" />{t("mail_spam")}</button>}
                <button onClick={() => act(() => mailDelete(open.id))} className="h-8 px-3 rounded-md hover:bg-white/[0.06] text-[13px] inline-flex items-center gap-1.5 text-gray-300"><Trash2 className="w-4 h-4" />{open.folder === "trash" ? t("mail_delete_forever") : t("mail_delete")}</button>
              </div>
              <h1 className="text-[22px] leading-snug font-semibold text-white">{open.subject || t("mail_no_subject")}</h1>
              <div className="mt-4 flex items-start gap-3">
                <div className="w-9 h-9 rounded-full bg-white/[0.08] flex items-center justify-center text-[14px] text-gray-200 uppercase shrink-0">{(open.from_name || open.from).charAt(0)}</div>
                <div className="min-w-0 flex-1 text-[13px]">
                  <div className="text-gray-100"><span className="font-medium">{open.from_name || open.from}</span> <span className="text-gray-500">&lt;{open.from}&gt;</span></div>
                  <div className="text-gray-500 truncate">{t("mail_to")}: {open.to.join(", ")}{open.cc.length ? ` · Cc: ${open.cc.join(", ")}` : ""}</div>
                </div>
                <span className="text-[12px] text-gray-500 shrink-0">{new Date(open.created_at).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" })}</span>
              </div>
              <div className="mt-6">{open.body === undefined ? <div className="h-24 rounded-md bg-white/[0.03] animate-pulse" /> : <Body text={open.body} />}</div>
              {open.attachments.length > 0 && (
                <div className="mt-8 flex flex-wrap gap-2">
                  {open.attachments.map(a => (
                    <a key={a.id} href={mailAttachmentUrl(open.id, a.id)} className="h-10 px-3 rounded-md border border-white/[0.1] inline-flex items-center gap-2 text-[13px] hover:bg-white/[0.04]">
                      <Paperclip className="w-4 h-4 text-gray-500" /><span className="max-w-[220px] truncate">{a.name}</span><span className="text-gray-500">{formatBytes(a.size, lang)}</span>
                    </a>
                  ))}
                </div>
              )}
            </article>
          )}
        </section>
      </div>

      {/* Compose */}
      {draft && (
        <div className="fixed inset-0 md:inset-auto md:right-6 md:bottom-0 md:w-[560px] z-50 bg-[#141416] md:rounded-t-lg border border-white/[0.1] shadow-2xl flex flex-col max-h-screen md:max-h-[80vh]">
          <div className="h-11 px-4 flex items-center justify-between border-b border-white/[0.07]">
            <span className="text-[14px] font-medium text-white">{draft.in_reply_to ? t("mail_reply") : t("mail_new_message")}</span>
            <button onClick={() => setDraft(null)} className="p-1 rounded hover:bg-white/[0.08]" aria-label="close"><X className="w-4 h-4" /></button>
          </div>
          {(["to", "cc"] as const).map(f => (
            <label key={f} className="flex items-center border-b border-white/[0.05] px-4">
              <span className="w-10 text-[13px] text-gray-500">{f === "to" ? t("mail_to") : "Cc"}</span>
              <input value={draft[f]} onChange={e => setDraft({ ...draft, [f]: e.target.value })} type="text" autoComplete="email"
                placeholder={f === "to" ? `ornek@${me?.domain}` : ""}
                className="h-10 flex-1 bg-transparent text-[14px] text-white focus:outline-none" />
            </label>
          ))}
          <input value={draft.subject} onChange={e => setDraft({ ...draft, subject: e.target.value })} placeholder={t("mail_subject")}
            className="h-10 px-4 border-b border-white/[0.05] bg-transparent text-[14px] text-white focus:outline-none" />
          <textarea value={draft.body} onChange={e => setDraft({ ...draft, body: e.target.value })}
            className="flex-1 min-h-[220px] px-4 py-3 bg-transparent text-[14px] leading-relaxed text-gray-100 resize-none focus:outline-none" />
          {draft.attachments.length > 0 && (
            <div className="px-4 pb-2 flex flex-wrap gap-2">
              {draft.attachments.map(a => (
                <span key={a.id} className="h-8 pl-3 pr-1 rounded-md bg-white/[0.06] inline-flex items-center gap-2 text-[12px]">
                  <span className="max-w-[180px] truncate">{a.name}</span><span className="text-gray-500">{formatBytes(a.size, lang)}</span>
                  <button onClick={() => setDraft({ ...draft, attachments: draft.attachments.filter(x => x.id !== a.id) })} className="p-1 hover:text-white"><X className="w-3 h-3" /></button>
                </span>
              ))}
            </div>
          )}
          <div className="h-14 px-4 flex items-center gap-2 border-t border-white/[0.07]">
            <button onClick={send} disabled={sending || !draft.to.trim()} className="h-9 px-5 rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200 disabled:opacity-50">
              {sending ? "…" : t("mail_send")}
            </button>
            <button onClick={() => fileRef.current?.click()} className="p-2 rounded-md hover:bg-white/[0.08]" aria-label={t("mail_attach")}><Paperclip className="w-4 h-4" /></button>
            <input ref={fileRef} type="file" multiple className="hidden" onChange={e => { addFiles(e.target.files); e.target.value = ""; }} />
            {notice && <span className="text-[13px] text-red-400 truncate">{notice}</span>}
          </div>
        </div>
      )}
      {!draft && notice && (
        <div className="fixed bottom-5 left-1/2 -translate-x-1/2 z-50 px-4 h-10 rounded-md bg-white text-[#0b0b0c] text-[14px] inline-flex items-center gap-3 shadow-xl">
          {notice}<button onClick={() => setNotice(null)} aria-label="close"><X className="w-4 h-4" /></button>
        </div>
      )}
    </div>
  );
}
