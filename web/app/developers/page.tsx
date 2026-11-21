"use client";

// Developers: one short page — what the API is, a first request, your keys.
// Everything else (every endpoint, parameters, errors) is on /docs.

import { useEffect, useState } from "react";
import Link from "next/link";
import { clsx } from "clsx";
import DocShell, { CodeBlock } from "../components/DocShell";
import { useTranslation } from "../lib/i18n";
import { createKey, getMe, listKeys, revokeKey, type Account, type DevKey } from "../lib/account";

const BASE = "https://roversurf.com/api";

function fmtDate(iso: string | null, lang: string) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" }); } catch { return iso.slice(0, 10); }
}

export default function DevelopersPage() {
  const { t, lang } = useTranslation();
  const tr = lang === "tr";
  const [tab, setTab] = useState<"curl" | "Python" | "JavaScript">("curl");
  const [me, setMe] = useState<Account | null | undefined>(undefined);
  const [keys, setKeys] = useState<DevKey[]>([]);
  const [newName, setNewName] = useState("");
  const [fresh, setFresh] = useState<DevKey | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    getMe().then(u => { setMe(u); if (u) listKeys().then(setKeys).catch(() => setKeys([])); });
  }, []);

  const samples = {
    curl: `curl "${BASE}/search?q=istanbul" \\\n  -H "X-Rover-Key: rvr_YOUR_KEY"`,
    Python: `import requests\n\nr = requests.get("${BASE}/search", params={"q": "istanbul"},\n                 headers={"X-Rover-Key": "rvr_YOUR_KEY"}, timeout=10)\nprint(r.json()["results"][0]["title"])`,
    JavaScript: `const r = await fetch("${BASE}/search?q=istanbul", {\n  headers: { "X-Rover-Key": "rvr_YOUR_KEY" },\n});\nconsole.log((await r.json()).results[0].title);`,
  };

  const onCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const k = await createKey(newName.trim() || "Default");
      setFresh(k); setNewName(""); setKeys(await listKeys());
    } catch (err) {
      const code = `acct_err_${(err as Error).message}`;
      setError(t(code) === code ? (err as Error).message : t(code));
    }
  };

  const onRevoke = async (id: number) => {
    if (!window.confirm(t("dev2_revoke_confirm"))) return;
    await revokeKey(id).catch(() => null);
    setKeys(await listKeys().catch(() => []));
    if (fresh?.id === id) setFresh(null);
  };

  return (
    <DocShell section={t("developers")}>
      <section className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] items-start">
        <div>
          <h1 className="text-[32px] leading-tight font-semibold text-white">{t("dev2_title")}</h1>
          <p className="mt-3 text-[16px] leading-relaxed text-gray-400">{t("dev2_intro")}</p>
          <ul className="mt-6 space-y-2 text-[14px] text-gray-300">
            <li>{tr ? "Web, görsel, video, haber ve otomatik tamamlama" : "Web, images, videos, news and autocomplete"}</li>
            <li>{tr ? "Tekrar eden aramalar önbellekten, milisaniyeler içinde" : "Repeat searches served from cache in milliseconds"}</li>
            <li>{tr ? "Ücretsiz anahtar, kart gerekmez" : "Free key, no card needed"}</li>
          </ul>
          <div className="mt-7 flex flex-wrap gap-3">
            <a href="#keys" className="h-9 px-4 inline-flex items-center rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200">{t("dev2_get_key")}</a>
            <Link href="/docs" className="h-9 px-4 inline-flex items-center rounded-md border border-white/[0.12] text-[14px] text-gray-200 hover:bg-white/[0.05]">{t("docs_nav_title")} →</Link>
          </div>
        </div>
        <div className="min-w-0">
          <div className="flex gap-1 text-[13px] mb-2">
            {(["curl", "Python", "JavaScript"] as const).map(k => (
              <button key={k} onClick={() => setTab(k)} className={clsx("h-8 px-3 rounded-md", tab === k ? "bg-white/[0.08] text-white" : "text-gray-400 hover:text-white")}>{k}</button>
            ))}
          </div>
          <CodeBlock code={samples[tab]} label={tab} />
        </div>
      </section>

      <section id="keys" className="mt-16 scroll-mt-20">
        <h2 className="text-[20px] font-semibold text-white">{t("api_keys_label")}</h2>
        <p className="mt-2 text-[15px] text-gray-400 max-w-2xl">{t("dev2_keys_intro")}</p>
        {me === undefined ? (
          <div className="mt-5 h-20 rounded-lg border border-white/[0.08] animate-pulse" />
        ) : !me ? (
          <div className="mt-5 rounded-lg border border-white/[0.08] p-5 flex flex-wrap items-center justify-between gap-4">
            <p className="text-[15px] text-gray-300">{t("dev2_keys_signin")}</p>
            <div className="flex gap-3">
              <Link href="/account?next=/developers%23keys" className="h-9 px-4 inline-flex items-center rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200">{t("acct_sign_in")}</Link>
              <Link href="/account?mode=register&next=/developers%23keys" className="h-9 px-4 inline-flex items-center rounded-md border border-white/[0.12] text-[14px] text-gray-200 hover:bg-white/[0.05]">{t("acct_create")}</Link>
            </div>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            <form onSubmit={onCreate} className="flex flex-wrap gap-2">
              <input value={newName} onChange={e => setNewName(e.target.value)} maxLength={60} placeholder={t("dev2_key_name_ph")}
                className="h-9 w-64 rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white placeholder:text-gray-600 focus:outline-none focus:border-white/30" />
              <button className="h-9 px-4 rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200">{t("dev2_create_key")}</button>
              {error && <span className="self-center text-[13px] text-red-400">{error}</span>}
            </form>
            {fresh?.key && (
              <div className="rounded-lg border border-amber-400/30 bg-amber-400/[0.04] p-4">
                <p className="text-[14px] text-amber-200">{t("dev2_key_once")}</p>
                <div className="mt-3 flex items-center gap-2">
                  <code className="flex-1 min-w-0 truncate rounded-md bg-black/40 border border-white/[0.08] px-3 py-2 font-mono text-[13px] text-white">{fresh.key}</code>
                  <button onClick={() => { navigator.clipboard.writeText(fresh.key!); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
                    className="h-9 px-3 rounded-md border border-white/[0.12] text-[13px] text-gray-200 hover:bg-white/[0.05]">{copied ? "✓" : t("dev2_copy")}</button>
                </div>
              </div>
            )}
            <div className="rounded-lg border border-white/[0.08] overflow-x-auto">
              <table className="w-full text-left text-[14px]">
                <thead className="text-[12px] text-gray-500 border-b border-white/[0.06]">
                  <tr>
                    <th className="px-4 py-2.5 font-normal">{t("dev2_col_name")}</th>
                    <th className="px-4 py-2.5 font-normal">{t("dev2_col_key")}</th>
                    <th className="px-4 py-2.5 font-normal">{t("dev2_col_last_used")}</th>
                    <th className="px-4 py-2.5 font-normal text-right">{t("dev2_col_requests")}</th>
                    <th className="px-4 py-2.5" />
                  </tr>
                </thead>
                <tbody>
                  {keys.length === 0 ? (
                    <tr><td colSpan={5} className="px-4 py-6 text-gray-500">{t("no_api_keys_yet")}</td></tr>
                  ) : keys.map(k => (
                    <tr key={k.id} className="border-t border-white/[0.05]">
                      <td className="px-4 py-3 text-gray-200">{k.name}</td>
                      <td className="px-4 py-3 font-mono text-[13px] text-gray-400">{k.prefix}••••••••</td>
                      <td className="px-4 py-3 text-gray-400">{fmtDate(k.last_used_at, lang)}</td>
                      <td className="px-4 py-3 text-gray-400 text-right tabular-nums">{k.request_count.toLocaleString(lang)}</td>
                      <td className="px-4 py-3 text-right"><button onClick={() => onRevoke(k.id)} className="text-[13px] text-gray-500 hover:text-red-400">{t("dev2_revoke")}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      <section className="mt-16 grid gap-8 md:grid-cols-3 border-t border-white/[0.07] pt-10">
        {[1, 2, 3].map(n => (
          <div key={n}>
            <h3 className="text-[15px] font-medium text-white">{t(`dev2_limit_${n}_title`)}</h3>
            <p className="mt-2 text-[14px] leading-relaxed text-gray-400">{t(`dev2_limit_${n}_text`)}</p>
          </div>
        ))}
      </section>
    </DocShell>
  );
}
