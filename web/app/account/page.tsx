"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { clsx } from "clsx";
import DocShell from "../components/DocShell";
import { useTranslation } from "../lib/i18n";
import { deleteAccount, getMe, signIn, signOut, signUp, type Account } from "../lib/account";

function safeNext(next: string | null): string {
  // Only same-site paths: never redirect to another origin after login.
  if (!next || !next.startsWith("/") || next.startsWith("//")) return "/";
  return next;
}

function AccountInner() {
  const { t } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [mode, setMode] = useState<"login" | "register">(params.get("mode") === "register" ? "register" : "login");
  const [me, setMe] = useState<Account | null | undefined>(undefined);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDelete, setShowDelete] = useState(false);
  const [deletePw, setDeletePw] = useState("");

  useEffect(() => {
    getMe().then(setMe);
  }, []);

  const errText = (code: string) => {
    const k = `acct_err_${code}`;
    return t(k) === k ? t("acct_err_generic") : t(k);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = mode === "login" ? await signIn(email, password) : await signUp(email, name, password);
      setMe(user);
      setPassword("");
      if (next !== "/") router.push(next);
    } catch (err) {
      setError(errText((err as Error).message));
    } finally {
      setBusy(false);
    }
  };

  if (me === undefined) {
    return <div className="max-w-sm h-64 rounded-lg border border-white/[0.08] animate-pulse" />;
  }

  if (me) {
    return (
      <div className="max-w-xl">
        <h1 className="text-[28px] font-semibold text-white">{t("acct_title")}</h1>
        <dl className="mt-8 rounded-lg border border-white/[0.08] divide-y divide-white/[0.05] text-[14px]">
          <div className="px-4 py-3 grid grid-cols-[140px_minmax(0,1fr)]">
            <dt className="text-gray-500">{t("acct_email")}</dt><dd className="text-gray-200 truncate">{me.email}</dd>
          </div>
          {me.name && (
            <div className="px-4 py-3 grid grid-cols-[140px_minmax(0,1fr)]">
              <dt className="text-gray-500">{t("acct_name")}</dt><dd className="text-gray-200 truncate">{me.name}</dd>
            </div>
          )}
        </dl>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/developers#keys" className="h-9 px-4 inline-flex items-center rounded-md border border-white/[0.12] text-[14px] text-gray-200 hover:bg-white/[0.05]">
            {t("api_keys_label")}
          </Link>
          <button onClick={async () => { await signOut().catch(() => null); setMe(null); }}
            className="h-9 px-4 rounded-md text-[14px] text-gray-400 hover:text-white">
            {t("acct_sign_out")}
          </button>
        </div>

        <div className="mt-16 border-t border-white/[0.07] pt-8">
          <h2 className="text-[16px] font-medium text-white">{t("acct_delete_title")}</h2>
          <p className="mt-2 text-[14px] text-gray-400">{t("acct_delete_text")}</p>
          {!showDelete ? (
            <button onClick={() => setShowDelete(true)} className="mt-4 h-9 px-4 rounded-md border border-red-500/30 text-[14px] text-red-300 hover:bg-red-500/10">
              {t("acct_delete_title")}
            </button>
          ) : (
            <form className="mt-4 flex flex-wrap gap-3" onSubmit={async e => {
              e.preventDefault();
              setError(null);
              try {
                await deleteAccount(deletePw);
                setMe(null);
                setShowDelete(false);
              } catch (err) {
                setError(errText((err as Error).message));
              }
            }}>
              <input type="password" required value={deletePw} onChange={e => setDeletePw(e.target.value)}
                placeholder={t("acct_password")} autoComplete="current-password"
                className="h-9 w-60 rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white focus:outline-none focus:border-white/30" />
              <button className="h-9 px-4 rounded-md bg-red-600 text-white text-[14px] hover:bg-red-500">{t("acct_delete_confirm")}</button>
              {error && <span className="self-center text-[13px] text-red-400">{error}</span>}
            </form>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-sm">
      <h1 className="text-[28px] font-semibold text-white">{mode === "login" ? t("acct_sign_in") : t("acct_create")}</h1>
      <p className="mt-2 text-[14px] text-gray-400">{t("acct_intro")}</p>

      <div className="mt-8 grid grid-cols-2 rounded-md border border-white/[0.1] p-0.5 text-[13px]">
        {(["login", "register"] as const).map(m => (
          <button key={m} type="button" onClick={() => { setMode(m); setError(null); }}
            className={clsx("h-8 rounded transition-colors", mode === m ? "bg-white/[0.09] text-white" : "text-gray-400 hover:text-white")}>
            {m === "login" ? t("acct_sign_in") : t("acct_create")}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="mt-6 space-y-4">
        <label className="block">
          <span className="text-[13px] text-gray-400">{t("acct_email")}</span>
          <input type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}
            className="mt-1.5 h-10 w-full rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white focus:outline-none focus:border-white/30" />
        </label>
        {mode === "register" && (
          <label className="block">
            <span className="text-[13px] text-gray-400">{t("acct_name")} <span className="text-gray-600">({t("acct_optional")})</span></span>
            <input type="text" autoComplete="name" maxLength={80} value={name} onChange={e => setName(e.target.value)}
              className="mt-1.5 h-10 w-full rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white focus:outline-none focus:border-white/30" />
          </label>
        )}
        <label className="block">
          <span className="text-[13px] text-gray-400">{t("acct_password")}</span>
          <input type="password" required minLength={mode === "register" ? 10 : 1} maxLength={200}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password} onChange={e => setPassword(e.target.value)}
            className="mt-1.5 h-10 w-full rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white focus:outline-none focus:border-white/30" />
          {mode === "register" && <span className="mt-1.5 block text-[12px] text-gray-500">{t("acct_password_rule")}</span>}
        </label>
        {error && <p className="text-[13px] text-red-400">{error}</p>}
        <button disabled={busy} className="h-10 w-full rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200 disabled:opacity-50">
          {busy ? "…" : mode === "login" ? t("acct_sign_in") : t("acct_create")}
        </button>
      </form>
      <p className="mt-6 text-[12px] leading-relaxed text-gray-500">
        {t("acct_legal_prefix")} <Link href="/terms" className="underline underline-offset-4 hover:text-gray-300">{t("terms_label")}</Link> · <Link href="/privacy" className="underline underline-offset-4 hover:text-gray-300">{t("privacy_label")}</Link>
      </p>
    </div>
  );
}

export default function AccountPage() {
  const { t } = useTranslation();
  return (
    <DocShell section={t("acct_title")}>
      <Suspense fallback={null}>
        <AccountInner />
      </Suspense>
    </DocShell>
  );
}
