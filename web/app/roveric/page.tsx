"use client";

import { useSearchParams, useRouter } from "next/navigation";
import { useEffect, useState, Suspense, useRef, useCallback } from "react";
import { Search, Zap, ExternalLink, Clock, Globe, ChevronLeft, ChevronRight, Shield, Lock, Cpu } from "lucide-react";
import Link from "next/link";
import { API_BASE_URL, APP } from "../config";
import { useTranslation } from "../lib/i18n";

/* ─── Types ─────────────────────────────────────────────────── */
interface RoverResult {
  title: string;
  url: string;
  snippet: string;
  score: number;
  domain: string;
  favicon_url?: string;
}

interface SearchData {
  query: string;
  results: RoverResult[];
  total_results: number;
  took_ms: number;
  engine: string;
}

/* ─── Favicon Component ─────────────────────────────────────── */
function Favicon({ url, favicon_url }: { url: string; favicon_url?: string }) {
  const [err, setErr] = useState(false);
  let domain = "";
  try { domain = new URL(url).hostname; } catch { /* */ }

  if (favicon_url && !err) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={favicon_url}
        alt=""
        width={20}
        height={20}
        className="w-5 h-5 rounded-sm shrink-0"
        onError={() => setErr(true)}
      />
    );
  }

  return (
    <div className="w-5 h-5 rounded-sm bg-white/10 flex items-center justify-center text-[10px] font-bold text-gray-500 shrink-0 uppercase">
      {domain.charAt(0)}
    </div>
  );
}

/* ─── Result Card ───────────────────────────────────────────── */
function ResultCard({ result, index }: { result: RoverResult; index: number }) {
  let domain = "";
  try { domain = new URL(result.url).hostname.replace("www.", ""); } catch { /* */ }

  return (
    <a
      href={result.url}
      target="_blank"
      rel="noopener noreferrer"
      className="group block py-4 px-6 rounded-2xl bg-white/[0.02] border border-white/[0.06] hover:bg-white/[0.05] hover:border-emerald-500/30 transition-all duration-200"
    >
      {/* URL row */}
      <div className="flex items-center gap-3 mb-1.5">
        <Favicon url={result.url} favicon_url={result.favicon_url} />
        <span className="text-sm text-gray-500 truncate font-mono">{domain}</span>
        <ExternalLink className="w-4 h-4 text-gray-600 opacity-0 group-hover:opacity-100 transition-opacity ml-auto shrink-0" />
      </div>

      {/* Title */}
      <h3 className="text-[18px] font-semibold text-emerald-400 group-hover:text-emerald-300 transition-colors leading-snug mb-1.5">
        {result.title}
      </h3>

      {/* Snippet */}
      {result.snippet && (
        <p className="text-[15px] text-gray-400 leading-relaxed line-clamp-2">
          {result.snippet}
        </p>
      )}

      {/* Score badge */}
      <div className="flex items-center gap-3 mt-3">
        <span className="text-[11px] font-mono text-gray-600">
          #{index + 1}
        </span>
        <span className="text-[11px] font-mono text-gray-600">
          score: {result.score.toFixed(2)}
        </span>
      </div>
    </a>
  );
}

/* ─── Main Search Controller ─────────────────────────────── */
function RovericController() {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const router = useRouter();
  const q = searchParams.get("q") || "";
  const page = parseInt(searchParams.get("page") || "1");

  const [query, setQuery] = useState(q);
  const [data, setData] = useState<SearchData | null>(null);
  const [loading, setLoading] = useState(false);
  const [hasFetched, setHasFetched] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const doSearch = useCallback(async (searchQuery: string, searchPage: number) => {
    if (!searchQuery.trim()) return;
    setLoading(true);
    setHasFetched(false);

    try {
      const params = new URLSearchParams({
        q: searchQuery.trim(),
        page: String(searchPage),
        size: "20",
      });

      const res = await fetch(`${API_BASE_URL}/roveric?${params.toString()}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error("Roveric error:", err);
      setData(null);
    } finally {
      setLoading(false);
      setHasFetched(true);
    }
  }, []);

  useEffect(() => {
    if (!q) {
      document.title = "Rover";
      return;
    }
    
    const targetTitle = `${q} - Rover`;
    document.title = targetTitle;
    
    const observer = new MutationObserver(() => {
      if (document.title !== targetTitle) {
        document.title = targetTitle;
      }
    });
    
    const titleElement = document.querySelector('title');
    if (titleElement) {
      observer.observe(titleElement, { childList: true, characterData: true, subtree: true });
    }
    
    const t = setTimeout(() => { document.title = targetTitle; }, 100);
    
    return () => {
      observer.disconnect();
      clearTimeout(t);
    };
  }, [q]);

  useEffect(() => {
    if (q) {
      setQuery(q);
      doSearch(q, page);
    } else {
      setQuery("");
      setData(null);
      setHasFetched(false);
      setLoading(false);
    }
  }, [q, page, doSearch]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim()) {
      router.push(`/roveric?q=${encodeURIComponent(query.trim())}`);
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white flex flex-col">
      {/* Header */}
      {(q || hasFetched || loading) && (
      <header className="sticky top-0 z-50 bg-[#0a0a0a]/90 backdrop-blur-xl border-b border-white/[0.06] h-auto min-h-[90px] flex flex-col justify-center">
        <div className="w-full max-w-[1700px] mx-auto px-4 sm:px-8 xl:px-10 flex flex-col sm:flex-row items-center gap-4 sm:gap-6 py-4">
          {/* Logo */}
          <Link href="/roveric" className="flex items-center gap-3 text-3xl sm:text-[36px] font-black tracking-tighter shrink-0 hover:scale-105 transition-transform sm:mr-4">
            <img src="/roveric-logo.png" alt="Roveric" className="w-8 h-8 sm:w-10 sm:h-10 object-contain" />
            <span className="hidden sm:block">Roveric</span>
          </Link>

          {/* Search form */}
          <form onSubmit={handleSubmit} className="w-full max-w-[700px]">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search..."
                className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-white/[0.04] border border-white/[0.08] text-sm text-white placeholder:text-gray-600 outline-none focus:border-emerald-500/40 focus:bg-white/[0.06] transition-all"
                autoFocus
              />
            </div>
          </form>
        </div>
      </header>
      )}

      {/* Content */}
      <main className={`flex-1 w-full max-w-[1700px] mx-auto flex flex-col ${(!q && !loading && !hasFetched) ? 'items-center justify-center px-4' : 'px-4 sm:px-8 xl:px-10 py-6 sm:py-10'}`}>
        {/* No query state */}
        {!q && !loading && !hasFetched && (
          <div className="flex flex-col items-center w-full max-w-2xl text-center py-20">
            <div className="flex items-center justify-center gap-5 mb-8">
              <img src="/roveric-logo.png" alt="Roveric" className="w-16 h-16 sm:w-20 sm:h-20 object-contain" />
              <h1 className="text-6xl sm:text-7xl font-black text-white tracking-tighter">Roveric</h1>
            </div>
            
            <form onSubmit={handleSubmit} className="w-full">
              <div className="relative">
                <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search the web..."
                  className="w-full pl-12 pr-4 py-4 rounded-2xl bg-white/[0.04] border border-white/[0.08] text-base text-white placeholder:text-gray-400 outline-none focus:border-emerald-500/40 focus:bg-white/[0.06] transition-all shadow-xl"
                  autoFocus
                />
              </div>
            </form>
          </div>
        )}

        {/* Stats bar */}
        {data && hasFetched && (
          <div className="flex items-center gap-4 mb-6 text-xs text-gray-500">
            <div className="flex items-center gap-1.5">
              <Globe className="w-3 h-3" />
              <span>{data.total_results.toLocaleString()} results</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Clock className="w-3 h-3" />
              <span className="text-emerald-400 font-mono font-bold">{data.took_ms}ms</span>
            </div>
          </div>
        )}

        {/* Loading state */}
        {loading && (
          <div className="space-y-4 max-w-[800px]">
            {[1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="p-6 rounded-2xl bg-white/[0.02] border border-white/[0.06] animate-pulse">
                <div className="h-4 w-48 bg-white/[0.05] rounded mb-3.5" />
                <div className="h-5 w-3/4 bg-white/[0.05] rounded mb-3" />
                <div className="h-4 w-full bg-white/[0.03] rounded" />
              </div>
            ))}
          </div>
        )}

        {/* Results */}
        {!loading && data && data.results.length > 0 && (
          <div className="space-y-4 max-w-[800px]">
            {data.results.map((result, i) => (
              <ResultCard key={i} result={result} index={(page - 1) * 20 + i} />
            ))}
          </div>
        )}

        {/* No results */}
        {!loading && hasFetched && data && data.results.length === 0 && (
          <div className="flex flex-col items-center justify-center min-h-[40vh] text-center">
            <Search className="w-10 h-10 text-gray-700 mb-4" />
            <h2 className="text-lg font-semibold text-gray-400 mb-1">No results found</h2>
            <p className="text-xs text-gray-600">Try different keywords</p>
          </div>
        )}

        {/* Pagination */}
        {!loading && data && data.total_results > 20 && (
          <div className="flex items-center justify-center gap-3 mt-10 mb-16">
            <Link
              href={page > 1 ? `/roveric?q=${encodeURIComponent(q)}&page=${page - 1}` : "#"}
              className={`p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] text-gray-500 transition-all ${page > 1 ? "hover:bg-white/[0.06] hover:text-white hover:border-emerald-500/30" : "opacity-30 pointer-events-none"}`}
            >
              <ChevronLeft className="w-4 h-4" />
            </Link>

            <span className="text-sm font-mono text-gray-400 px-4">
              Page {page} of {Math.ceil(data.total_results / 20)}
            </span>

            <Link
              href={page < Math.ceil(data.total_results / 20) ? `/roveric?q=${encodeURIComponent(q)}&page=${page + 1}` : "#"}
              className={`p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] text-gray-500 transition-all ${page < Math.ceil(data.total_results / 20) ? "hover:bg-white/[0.06] hover:text-white hover:border-emerald-500/30" : "opacity-30 pointer-events-none"}`}
            >
              <ChevronRight className="w-4 h-4" />
            </Link>
          </div>
        )}
      </main>

      {/* Footer */}
      {!q && !loading && !hasFetched && (
        <footer className="absolute bottom-10 py-6 px-10 w-full flex flex-col md:flex-row justify-between items-center gap-6 border-t border-white/5 text-[10px] font-black text-gray-500 tracking-[0.3em] uppercase">
          <div className="flex flex-wrap justify-center md:justify-start gap-4 md:gap-10">
            <Link href="/privacy" className="cursor-pointer hover:text-emerald-500 transition-colors flex items-center gap-2">
              <Lock className="hidden sm:block w-3 h-3" /> {t("privacy_label")}
            </Link>
            <Link href="/terms" className="cursor-pointer hover:text-emerald-500 transition-colors flex items-center gap-2">
              <Shield className="hidden sm:block w-3 h-3" /> {t("terms_label")}
            </Link>
            <Link href="/developers" className="cursor-pointer hover:text-emerald-500 transition-colors hidden sm:flex items-center gap-2">
              <Cpu className="hidden sm:block w-3 h-3" /> {t("developers")}
            </Link>
          </div>
          <div className="hidden md:flex items-center gap-6">
            <span className="text-gray-700 font-bold" lang="en">{APP.company1.toUpperCase()}</span>
            <div className="h-0.5 w-4 bg-emerald-500/20 rounded-full" />
            <span className="text-gray-700 font-bold" lang="en">{APP.company2.toUpperCase()}</span>
            <div className="h-0.5 w-4 bg-emerald-500/20 rounded-full" />
            <span className="text-gray-700 font-bold" lang="en">{APP.name.toUpperCase()}</span>
          </div>
        </footer>
      )}
    </div>
  );
}

/* ─── Page Export ─────────────────────────────────────────── */
export default function RovericPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#0a0a0a]" />}>
      <RovericController />
    </Suspense>
  );
}
