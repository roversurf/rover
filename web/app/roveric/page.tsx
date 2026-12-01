"use client";

// Roveric: Rover's own index. The original Roveric look (logo, dark #0a0a0a,
// green, results on the left, footer on the start page), kept plain: no
// settings of any kind are applied here, no scores or debug rows.

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Search, X, ChevronLeft, ChevronRight, ExternalLink, Globe, Clock, Lock, Shield, Cpu } from "lucide-react";
import { API, API_BASE_URL, APP } from "../config";
import { useTranslation } from "../lib/i18n";

type RovericResult = { title: string; url: string; snippet: string; domain: string; favicon_url?: string };
type RovericData = { results: RovericResult[]; total_results: number; took_ms: number };

const PAGE_SIZE = 20;

function SearchInput({ initial, big }: { initial: string; big?: boolean }) {
  const router = useRouter();
  const { lang } = useTranslation();
  const [value, setValue] = useState(initial);
  useEffect(() => setValue(initial), [initial]);
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    if (q) router.push(`/roveric?q=${encodeURIComponent(q)}`);
  };
  return (
    <form onSubmit={submit} className="relative w-full">
      <Search className={`absolute top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none ${big ? "left-5 w-5 h-5" : "left-4 w-4 h-4"}`} />
      <input
        value={value}
        onChange={e => setValue(e.target.value)}
        autoFocus={big}
        placeholder={lang === "tr" ? "Ara..." : "Search..."}
        className={`w-full rounded-full bg-white/[0.04] border border-white/[0.08] text-white placeholder:text-gray-600 outline-none focus:border-emerald-500/40 focus:bg-white/[0.06] transition-colors ${big ? "pl-14 pr-12 py-4 text-base shadow-xl" : "pl-11 pr-10 py-2.5 text-sm"}`}
      />
      {value && (
        <button type="button" onClick={() => setValue("")} aria-label="clear"
          className="absolute right-3 top-1/2 -translate-y-1/2 p-1.5 rounded-full text-gray-500 hover:text-white hover:bg-white/10">
          <X className="w-4 h-4" />
        </button>
      )}
    </form>
  );
}

function Favicon({ url, favicon_url }: { url: string; favicon_url?: string }) {
  const [err, setErr] = useState(false);
  let host = "";
  try { host = new URL(url).hostname.replace(/^www\./, ""); } catch { /* */ }
  if (err) {
    return <div className="w-5 h-5 rounded-sm bg-white/10 flex items-center justify-center text-[10px] font-bold text-gray-500 uppercase shrink-0">{host.charAt(0)}</div>;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={favicon_url || `${API.favicon}?url=${encodeURIComponent(url)}`} alt="" width={20} height={20}
      className="w-5 h-5 rounded-sm object-contain shrink-0" onError={() => setErr(true)} />
  );
}

function ResultCard({ r }: { r: RovericResult }) {
  let host = "", crumb = "";
  try {
    const u = new URL(r.url);
    host = u.hostname.replace(/^www\./, "");
    const parts = u.pathname.split("/").filter(Boolean);
    crumb = parts.length ? [host, ...parts].join(" > ") : "";
  } catch { host = r.domain; }
  return (
    <a href={r.url} target="_blank" rel="noopener noreferrer"
      className="group block py-4 px-6 rounded-2xl border border-white/[0.06] bg-white/[0.02] hover:bg-white/[0.05] hover:border-emerald-500/30 transition-all duration-200">
      <div className="flex items-center gap-3 mb-1.5">
        <Favicon url={r.url} favicon_url={r.favicon_url} />
        <div className="flex flex-col overflow-hidden">
          <span className="text-sm font-medium text-gray-400 leading-none mb-0.5 truncate">{host}</span>
          {crumb && <span className="text-[11px] text-gray-600 truncate">{crumb}</span>}
        </div>
        <ExternalLink className="w-4 h-4 text-gray-600 opacity-0 group-hover:opacity-100 transition-opacity ml-auto shrink-0" />
      </div>
      <h3 className="text-[18px] font-semibold text-emerald-400 leading-snug mb-1.5 group-hover:text-emerald-300 transition-colors">{r.title}</h3>
      {r.snippet && <p className="text-[15px] text-gray-400 leading-relaxed line-clamp-2">{r.snippet}</p>}
    </a>
  );
}

function Pager({ q, page, total, tr }: { q: string; page: number; total: number; tr: boolean }) {
  const pages = Math.ceil(total / PAGE_SIZE);
  if (pages <= 1) return null;
  const href = (p: number) => `/roveric?q=${encodeURIComponent(q)}&page=${p}`;
  const btn = "p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] text-gray-500 transition-all";
  const on = "hover:bg-white/[0.06] hover:text-white hover:border-emerald-500/30";
  return (
    <div className="flex items-center justify-center gap-3 mt-10 mb-16 max-w-2xl">
      <Link href={page > 1 ? href(page - 1) : "#"} className={`${btn} ${page > 1 ? on : "opacity-30 pointer-events-none"}`}>
        <ChevronLeft className="w-4 h-4" />
      </Link>
      <span className="text-sm font-mono text-gray-400 px-4">{tr ? `Sayfa ${page} / ${pages}` : `Page ${page} of ${pages}`}</span>
      <Link href={page < pages ? href(page + 1) : "#"} className={`${btn} ${page < pages ? on : "opacity-30 pointer-events-none"}`}>
        <ChevronRight className="w-4 h-4" />
      </Link>
    </div>
  );
}

function Roveric() {
  const params = useSearchParams();
  const q = (params.get("q") || "").trim();
  const page = Math.max(1, Number(params.get("page") || 1));
  const { t, lang } = useTranslation();
  const tr = lang === "tr";
  const [data, setData] = useState<RovericData | null>(null);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!q) { setData(null); return; }
    const ctrl = new AbortController();
    setLoading(true);
    setFailed(false);
    fetch(`${API_BASE_URL}/roveric?${new URLSearchParams({ q, page: String(page), size: String(PAGE_SIZE) })}`, { signal: ctrl.signal })
      .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d: RovericData) => setData(d))
      .catch(e => { if ((e as Error)?.name !== "AbortError") setFailed(true); })
      .finally(() => setLoading(false));
    window.scrollTo(0, 0);
    return () => ctrl.abort();
  }, [q, page]);

  useEffect(() => { document.title = q ? `${q} - Roveric` : "Roveric"; }, [q]);

  if (!q) {
    return (
      <div className="min-h-screen bg-[#0a0a0a] text-white flex flex-col selection:bg-emerald-500/30 selection:text-emerald-200">
        <main className="flex-1 flex flex-col items-center justify-center px-4">
          <div className="flex flex-col items-center w-full max-w-2xl text-center py-20">
            <Link href="/roveric" draggable={false} className="flex items-center justify-center gap-5 mb-8 select-none">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/roveric-logo.png" alt="Roveric" draggable={false} className="w-16 h-16 sm:w-20 sm:h-20 object-contain" />
              <h1 className="text-6xl sm:text-7xl font-black text-white tracking-tighter">Roveric</h1>
            </Link>
            <SearchInput initial="" big />
          </div>
        </main>
        <footer className="py-6 px-10 w-full flex flex-col md:flex-row justify-between items-center gap-6 border-t border-white/5 text-[10px] font-black text-gray-500 tracking-[0.3em] uppercase">
          <div className="flex flex-wrap justify-center md:justify-start gap-4 md:gap-10">
            <Link href="/privacy" className="hover:text-emerald-500 transition-colors flex items-center gap-2">
              <Lock className="hidden sm:block w-3 h-3" /> {t("privacy_label")}
            </Link>
            <Link href="/terms" className="hover:text-emerald-500 transition-colors flex items-center gap-2">
              <Shield className="hidden sm:block w-3 h-3" /> {t("terms_label")}
            </Link>
            <Link href="/developers" className="hover:text-emerald-500 transition-colors hidden sm:flex items-center gap-2">
              <Cpu className="hidden sm:block w-3 h-3" /> {t("developers")}
            </Link>
          </div>
          <div className="hidden md:flex items-center gap-6">
            <span className="text-gray-700 font-bold" lang="en">{APP.company1.toUpperCase()}</span>
            <div className="h-0.5 w-4 bg-emerald-500/20 rounded-full" />
            <span className="text-gray-700 font-bold" lang="en">{APP.name.toUpperCase()}</span>
          </div>
        </footer>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white flex flex-col selection:bg-emerald-500/30 selection:text-emerald-200">
      <header className="sticky top-0 z-50 bg-[#0a0a0a]/90 backdrop-blur-xl border-b border-white/[0.06] min-h-[90px] flex flex-col justify-center">
        <div className="w-full max-w-[1700px] mx-auto px-4 sm:px-8 xl:px-10 flex flex-col sm:flex-row items-center gap-4 sm:gap-6 py-4">
          <Link href="/roveric" draggable={false} className="flex items-center gap-3 text-3xl sm:text-[36px] font-black tracking-tighter shrink-0 sm:mr-4 select-none">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/roveric-logo.png" alt="Roveric" draggable={false} className="w-8 h-8 sm:w-10 sm:h-10 object-contain" />
            <span className="hidden sm:block">Roveric</span>
          </Link>
          <div className="w-full max-w-[700px]"><SearchInput initial={q} /></div>
        </div>
      </header>

      <main className="flex-1 w-full max-w-[1700px] mx-auto px-4 sm:px-8 xl:px-10 py-6 sm:py-10">
        {data && !loading && (
          <div className="flex items-center gap-4 mb-6 text-xs text-gray-500">
            <div className="flex items-center gap-1.5">
              <Globe className="w-3 h-3" />
              <span>{data.total_results.toLocaleString(lang)} {tr ? "sonuç" : "results"}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Clock className="w-3 h-3" />
              <span className="text-emerald-400 font-mono font-bold">{Math.round(data.took_ms)}ms</span>
            </div>
          </div>
        )}

        {loading ? (
          <div className="space-y-4 max-w-2xl">
            {[1, 2, 3, 4, 5].map(i => (
              <div key={i} className="p-6 rounded-2xl bg-white/[0.02] border border-white/[0.06] animate-pulse">
                <div className="h-4 w-48 bg-white/[0.05] rounded mb-3.5" />
                <div className="h-5 w-3/4 bg-white/[0.05] rounded mb-3" />
                <div className="h-4 w-full bg-white/[0.03] rounded" />
              </div>
            ))}
          </div>
        ) : failed ? (
          <div className="flex flex-col items-center justify-center min-h-[40vh] text-center">
            <h2 className="text-lg font-semibold text-gray-400 mb-1">{tr ? "Şu an aranamıyor" : "Search is unavailable"}</h2>
            <p className="text-xs text-gray-600">{tr ? "Biraz sonra tekrar dene." : "Try again shortly."}</p>
          </div>
        ) : data && data.results.length > 0 ? (
          <>
            <div className="space-y-4 max-w-2xl">
              {data.results.map(r => <ResultCard key={r.url} r={r} />)}
            </div>
            <Pager q={q} page={page} total={data.total_results} tr={tr} />
          </>
        ) : data ? (
          <div className="flex flex-col items-center justify-center min-h-[40vh] text-center">
            <Search className="w-10 h-10 text-gray-700 mb-4" />
            <h2 className="text-lg font-semibold text-gray-400 mb-1">{tr ? "Sonuç bulunamadı" : "No results found"}</h2>
            <p className="text-xs text-gray-600">{tr ? "Farklı kelimeler dene" : "Try different keywords"}</p>
          </div>
        ) : null}
      </main>
    </div>
  );
}

export default function RovericPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#0a0a0a]" />}>
      <Roveric />
    </Suspense>
  );
}
