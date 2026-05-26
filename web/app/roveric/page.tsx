"use client";

import { useSearchParams, useRouter } from "next/navigation";
import { useEffect, useState, Suspense, useRef, useCallback } from "react";
import { Search, Zap, ExternalLink, Clock, Globe, ChevronLeft, ChevronRight, Shield, Lock, Cpu, Loader2, X, EyeOff } from "lucide-react";
import Link from "next/link";
import { API_BASE_URL, APP, API } from "../config";
import { useTranslation } from "../lib/i18n";
import { motion } from "framer-motion";
import { clsx } from "clsx";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { loadRovericSettings, UserSettings } from "../components/SettingsModal";
import { aiSharedMemory } from "../search/components/AiSharedMemory";
import { parseRealBang } from "../components/SearchBox";

// Normalize URL for consistent cache key
function normalizeUrl(url: string): string {
  try {
    const u = new URL(url);
    return u.origin.replace(/\/$/, '').toLowerCase();
  } catch {
    return url.toLowerCase();
  }
}

// Favicon with instant localStorage cache + background update
function ShortcutFavicon({ sc, onInfoFound }: { sc: { id: string, name?: string, url?: string }, onInfoFound?: (color: string | null, logo: string | null) => void }) {
  const [src, setSrc] = useState<string>("");
  const [failed, setFailed] = useState(false);
  const [isLoaded, setIsLoaded] = useState(false);

  useEffect(() => {
    if (!sc.url) return;

    const normalizedUrl = normalizeUrl(sc.url);
    const cacheKey = `favicon_${normalizedUrl}`;
    const colorKey = `favicon_color_${normalizedUrl}`;
    
    try {
      const cached = localStorage.getItem(cacheKey);
      const cachedColor = localStorage.getItem(colorKey);
      if (cached) {
        setSrc(cached);
        if (cachedColor) onInfoFound?.(cachedColor, cached);
      }
    } catch {}

    fetch(`${API.faviconColor}?url=${encodeURIComponent(normalizedUrl)}`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        if (data.url) {
          try {
            localStorage.setItem(cacheKey, data.url);
            if (data.color) localStorage.setItem(colorKey, data.color);
          } catch {}
          
          if (!src.includes('proxy=true')) {
            setSrc(data.url);
            if (data.color) onInfoFound?.(data.color, data.url);
          }
        }
      })
      .catch((err) => {
        if (!src) setFailed(true);
      });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc.url, sc.id, onInfoFound]);

  const handleError = () => {
    if (src.includes('proxy=true')) {
      setFailed(true);
      return;
    }
    const proxySrc = `${API.favicon}?url=${encodeURIComponent(src)}&proxy=true`;
    setSrc(proxySrc);
  };

  const handleLoad = () => {
    setIsLoaded(true);
  };

  return (
    <div className="relative w-full h-full flex items-center justify-center">
      {(!isLoaded || failed || !src) && (
        <span className="absolute text-[12px] font-bold text-gray-400">
          {(sc.name || '?').charAt(0).toUpperCase()}
        </span>
      )}
      
      {src && !failed && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={src}
          alt=""
          className={clsx(
            "relative z-10 w-full h-full object-contain p-1.5 transition-opacity duration-200",
            isLoaded ? "opacity-100" : "opacity-0"
          )}
          crossOrigin="anonymous"
          onLoad={handleLoad}
          onError={handleError}
        />
      )}
    </div>
  );
}

interface BangData {
  c: string;
  d: string;
  r: number;
  s: string;
  sc: string;
  t: string;
  u: string;
}

interface BangItem {
  type: 'bang';
  text: string;
  data: BangData;
}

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

interface KnowledgePanelData {
  title: string;
  url: string;
  description?: string;
  image_url?: string;
  facts?: Record<string, string[]>;
}

// Knowledge Panel Component
function KnowledgePanel({ data }: { data: KnowledgePanelData | null }) {
  const { t, isRtl } = useTranslation();
  const [openInNewTab, setOpenInNewTab] = useState(false);
  const [dataSaver, setDataSaver] = useState(false);

  useEffect(() => {
    const s = loadRovericSettings();
    setOpenInNewTab(s.openInNewTab || false);
    setDataSaver(s.dataSaver || false);
  }, []);

  if (!data) return null;
  const facts = data.facts && typeof data.facts === 'object' ? data.facts : {};
  const factEntries = Object.entries(facts) as [string, string[]][];

  return (
    <motion.div
      initial={{ opacity: 0, x: isRtl ? -20 : 20 }}
      animate={{ opacity: 1, x: 0 }}
      className={clsx("w-full lg:w-[480px] shrink-0", isRtl && "text-right")}
      dir={isRtl ? "rtl" : "ltr"}
    >
      <div className="bg-[#1a1a1a]/40 border border-white/10 rounded-3xl overflow-hidden shadow-2xl sticky top-32">
        {!dataSaver && data.image_url && (
          <div className="relative aspect-[11/10.4] w-full bg-[#1a1a1a] overflow-hidden">
            <img
              src={data.image_url}
              alt={data.title}
              className="w-full h-full object-cover transition-opacity duration-500 opacity-0"
              style={{ objectPosition: 'center 2.6%' }}
              onLoad={(e) => (e.currentTarget.classList.remove('opacity-0'))}
            />
            <div className="absolute inset-0 bg-white/5 animate-pulse" />
            <div className="absolute inset-x-0 bottom-0 h-32 bg-gradient-to-t from-[rgb(26,26,26)] via-[rgb(26,26,26)/0.8] to-transparent z-10" />
          </div>
        )}
        <div className="p-6 sm:p-8 relative pt-6">
          <h2 className="text-2xl sm:text-[28px] font-semibold text-white mb-3 tracking-tight leading-tight">{data.title}</h2>
          {(() => {
            if (!data.description) return null;
            const cleanDesc = data.description.trim().replace(/\s+/g, ' ');
            const SOFT_LIMIT = 500;
            let text = cleanDesc;
            let isTruncated = false;

            if (text.length > SOFT_LIMIT) {
              const head = text.substring(0, 650);
              const sentenceMatch = head.match(/.*[.!?:]\s/);
              if (sentenceMatch && sentenceMatch[0].length >= 300) {
                text = sentenceMatch[0].trim();
                isTruncated = true;
              } else {
                const wordMatch = head.substring(0, SOFT_LIMIT).match(/.*?\s/g);
                if (wordMatch) {
                  text = head.substring(0, SOFT_LIMIT).match(/.*\s/)?.[0].trim() || head.substring(0, SOFT_LIMIT);
                  isTruncated = true;
                }
              }
            }

            return (
              <p className="text-[#bdc1c6] text-[14px] leading-relaxed mb-5 font-normal max-h-[260px] overflow-y-auto pr-1" style={{ scrollbarWidth: 'thin', scrollbarColor: '#3c4043 transparent' }}>
                {text}
                {isTruncated && (
                  <a href={data.url} target={openInNewTab ? "_blank" : "_self"} rel="noopener noreferrer" className="text-blue-400 hover:text-blue-300 ml-1 font-bold underline-offset-4 hover:underline">
                    {t("read_more")}
                  </a>
                )}
              </p>
            );
          })()}

          {factEntries.length > 0 && (
            <div className="border-t border-white/10 pt-4 mb-4">
              <h3 className="text-[10px] font-bold uppercase tracking-[0.2em] text-gray-500 mb-3">{t("quick_facts")}</h3>
              <div className="divide-y divide-white/5">
                {factEntries
                  .map(([label, values]) => (
                    <div key={label} className="flex flex-col sm:flex-row gap-1 sm:gap-3 py-3 items-baseline">
                      <span className="text-[12px] text-gray-500 font-bold sm:font-medium shrink-0 w-full sm:w-[110px] uppercase sm:normal-case tracking-wider sm:tracking-normal">{label}</span>
                      <div className="flex flex-wrap gap-x-1.5 gap-y-1 text-[13px] text-[#dadce0] font-normal leading-snug">
                        {values.map((v, i) => {
                          const isDate = /^\d{4}-\d{2}-\d{2}$|^\d{4}$|[a-zA-Z]+\s\d{1,2},?\s\d{4}/.test(v);
                          return (
                            <span key={i}>
                              {isDate ? (
                                <span className="text-[#dadce0]">{v}</span>
                              ) : (
                                <a
                                  href={`/search?q=${encodeURIComponent(v)}`}
                                  className="text-blue-400 hover:text-blue-300 transition-colors"
                                >
                                  {v}
                                </a>
                              )}
                              {i < values.length - 1 && <span className="text-gray-600">,</span>}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          )}

          <div className="border-t border-white/10 pt-4 flex justify-end">
            <a
              href={data.url}
              target={openInNewTab ? "_blank" : "_self"}
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-blue-400 hover:text-blue-300 font-medium transition-colors"
            >
              {t("wikipedia")}
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </div>
    </motion.div>
  );
}

/* ─── Favicon Component ─────────────────────────────────────── */
function Favicon({ url, favicon_url, style }: { url: string; favicon_url?: string; style?: string }) {
  const [err, setErr] = useState(false);
  let domain = "";
  try { domain = new URL(url).hostname; } catch { /* */ }

  if (style === "Gizli") return null;
  const sizeClass = style === "Büyük" ? "w-8 h-8 rounded-md" : "w-5 h-5 rounded-sm";
  const dim = style === "Büyük" ? 32 : 20;

  if (favicon_url && !err) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={favicon_url}
        alt=""
        width={dim}
        height={dim}
        className={`${sizeClass} shrink-0`}
        onError={() => setErr(true)}
      />
    );
  }

  return (
    <div className={`${sizeClass} bg-white/10 flex items-center justify-center text-[10px] font-bold text-gray-500 shrink-0 uppercase`}>
      {domain.charAt(0)}
    </div>
  );
}

/* ─── Result Card ───────────────────────────────────────────── */
function ResultCard({ result, index, settings }: { result: RoverResult; index: number; settings?: UserSettings | null }) {
  const { t, lang } = useTranslation();
  const [prefetched, setPrefetched] = useState(false);
  let hostname = "";
  let breadcrumb = "";
  const fullUrl = result.url;
  try {
    const u = new URL(result.url);
    hostname = u.hostname.replace("www.", "");
    const parts = u.pathname.split("/").filter(Boolean);
    breadcrumb = parts.length > 0 ? [hostname, ...parts].join(" > ") : "";
  } catch { /* */ }

  const sUrl = settings?.urlStyle || "breadcrumb";

  const handleMouseEnter = () => {
    if (settings?.prefetchLinks && !prefetched) {
      setPrefetched(true);
      console.log("[Prefetch] " + result.url);
      const link = document.createElement("link");
      link.rel = "prefetch";
      link.href = fullUrl;
      link.as = "document";
      document.head.appendChild(link);
    }
  };

  const target = settings?.openInNewTab !== false ? "_blank" : "_self";
  
  let sepClass = "border border-white/[0.06] rounded-2xl bg-white/[0.02]";
  if (settings?.resultSeparatorStyle === "line") sepClass = "border-b border-white/[0.06] rounded-none bg-transparent";
  else if (settings?.resultSeparatorStyle === "hidden") sepClass = "border-transparent bg-transparent";

  const animAll = settings?.uiAnimations !== false ? "transition-all duration-200" : "";
  const animColor = settings?.uiAnimations !== false ? "transition-colors" : "";
  const animOpacity = settings?.uiAnimations !== false ? "transition-opacity" : "";

  let underlineClass = `group-hover:text-emerald-300 ${animColor}`;
  if (settings?.linkUnderlineStyle === "always") underlineClass += " underline";
  else if (settings?.linkUnderlineStyle === "hover") underlineClass += " group-hover:underline";

  let lineClampClass = "line-clamp-2";
  if (settings?.snippetStyle === "title_only") lineClampClass = "line-clamp-1 truncate";
  else if (settings?.snippetStyle === "detailed") lineClampClass = "line-clamp-none";

  return (
    <a
      href={result.url}
      target={target}
      rel="noopener noreferrer"
      onMouseEnter={handleMouseEnter}
      className={`search-result-item group block py-4 px-6 hover:bg-white/[0.05] hover:border-emerald-500/30 ${animAll} ${sepClass}`}
    >
      {/* URL row */}
      <div className="flex items-center gap-3 mb-1.5">
        <Favicon url={result.url} favicon_url={result.favicon_url} style={settings?.faviconStyle} />
        <div className="flex flex-col overflow-hidden">
          <span className="text-sm font-medium text-gray-400 leading-none mb-0.5 truncate">{hostname}</span>
          {sUrl !== "hide" && (
            <span className="text-[11px] text-gray-600 truncate">
              {sUrl === "full" ? fullUrl : breadcrumb}
            </span>
          )}
        </div>
        <ExternalLink className={`w-4 h-4 text-gray-600 opacity-0 group-hover:opacity-100 ${animOpacity} ml-auto shrink-0`} />
      </div>

      {/* Title */}
      <h3 className={`text-[18px] font-semibold text-emerald-400 leading-snug mb-1.5 ${underlineClass}`}>
        {result.title}
      </h3>

      {/* Snippet */}
      {result.snippet && (
        <p className={`text-[15px] text-gray-400 leading-relaxed ${lineClampClass}`}>
          {result.snippet}
        </p>
      )}

      {/* Score badge & Anonymous View */}
      <div className="flex items-center justify-between mt-3">
        <div className="flex items-center gap-3">
          <span className="text-[11px] font-mono text-gray-600">
            #{index + 1}
          </span>
          <span className="text-[11px] font-mono text-gray-600">
            score: {result.score.toFixed(2)}
          </span>
        </div>
        
        <span 
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            window.open(`/anonymous?url=${encodeURIComponent(result.url)}`, '_blank');
          }}
          className="inline-flex items-center gap-1.5 text-[11px] font-bold text-emerald-500/70 hover:text-emerald-400 bg-emerald-500/10 hover:bg-emerald-500/20 px-2.5 py-1 rounded-md transition-colors cursor-pointer"
        >
          <EyeOff className="w-3.5 h-3.5" />
          {t("anonymous_view")}
        </span>
      </div>

      {settings?.developerMode && (
        <div className="mt-4 p-4 bg-black/50 border border-white/10 rounded-xl overflow-x-auto" onClick={(e) => e.preventDefault()}>
          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2 block">Geliştirici JSON Dökümü</span>
          <pre className="text-xs text-gray-300 font-mono leading-relaxed">
            {JSON.stringify(result, null, 2)}
          </pre>
        </div>
      )}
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
  const [knowledgePanel, setKnowledgePanel] = useState<KnowledgePanelData | null>(null);
  const [kpLoading, setKpLoading] = useState(false);
  const [aiResponse, setAiResponse] = useState<string | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [showFullAi, setShowFullAi] = useState(false);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [infinitePage, setInfinitePage] = useState(page);
  const [suggestions, setSuggestions] = useState<(string | BangItem)[]>([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const [isSuggestLoading, setIsSuggestLoading] = useState(false);

  const prevQRef = useRef<string | null>(null);
  const aiAbortControllerRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const centerContainerRef = useRef<HTMLDivElement>(null);
  const infiniteLoadingRef = useRef(false);

  useEffect(() => {
    setSettings(loadRovericSettings());
    const handleSettingsChange = () => setSettings(loadRovericSettings());
    window.addEventListener("roveric-settings-changed", handleSettingsChange);
    
    const handleClickOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node) &&
          centerContainerRef.current && !centerContainerRef.current.contains(event.target as Node)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    
    return () => {
      window.removeEventListener("roveric-settings-changed", handleSettingsChange);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  // Suggestions Fetch
  useEffect(() => {
    if (settings?.autoComplete === false) {
      setSuggestions([]);
      return;
    }

    let active = true;
    if (query.length > 0 && query !== q) {
      setIsSuggestLoading(true);
      const isBang = query.startsWith("!");
      const fetchUrl = isBang 
        ? `${API_BASE_URL}/bangs/suggest?q=${encodeURIComponent(query)}`
        : `${API.suggest}?q=${encodeURIComponent(query.toLowerCase())}`;

      const delayFn = setTimeout(async () => {
        try {
          const res = await fetch(fetchUrl);
          if (!active || !res.body) return;

          if (isBang) {
            const data = await res.json();
            if (active) {
              setSuggestions(data.map((d: BangData) => ({ type: 'bang', text: `!${d.t}`, data: d })));
              setShowDropdown(true);
            }
            return;
          }

          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";

          while (true) {
            const { done, value } = await reader.read();
            if (done || !active) break;
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            for (let i = 0; i < lines.length - 1; i++) {
              const line = lines[i].trim();
              if (!line) continue;
              try {
                const parsed = JSON.parse(line);
                if (parsed.suggestions && Array.isArray(parsed.suggestions)) {
                  setSuggestions(parsed.suggestions);
                  setShowDropdown(true);
                }
              } catch { }
            }
            buffer = lines[lines.length - 1];
          }
        } catch { } finally {
          if (active) setIsSuggestLoading(false);
        }
      }, 200);

      return () => {
        active = false;
        clearTimeout(delayFn);
      };
    } else {
      setSuggestions([]);
      setIsSuggestLoading(false);
    }
  }, [query, settings?.autoComplete, q]);

  useEffect(() => {
    setInfinitePage(page);
  }, [page]);

  // Keyboard Shortcuts (J/K)
  useEffect(() => {
    if (!settings?.keyboardShortcuts) return;
    
    let currentIndex = -1;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key !== 'j' && e.key !== 'k') return;
      
      const items = Array.from(document.querySelectorAll('.search-result-item'));
      if (items.length === 0) return;
      
      if (e.key === 'j') {
        currentIndex = Math.min(currentIndex + 1, items.length - 1);
      } else if (e.key === 'k') {
        currentIndex = Math.max(currentIndex - 1, 0);
      }
      
      const target = items[currentIndex] as HTMLElement;
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        items.forEach(el => el.classList.remove('ring-2', 'ring-emerald-500', 'ring-offset-4', 'ring-offset-[#0a0a0a]', 'rounded-xl'));
        target.classList.add('ring-2', 'ring-emerald-500', 'ring-offset-4', 'ring-offset-[#0a0a0a]', 'rounded-xl');
        
        const link = target.querySelector('a') as HTMLAnchorElement;
        if (link) link.focus({ preventScroll: true });
      }
    };
    
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [settings?.keyboardShortcuts, data]);

  // Infinite Scroll logic
  useEffect(() => {
    if (!settings?.infiniteScroll || loading) return;
    
    const handleScroll = () => {
      if (infiniteLoadingRef.current) return;
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 500) {
        infiniteLoadingRef.current = true;
        setInfinitePage(prev => prev + 1);
      }
    };
    
    let timeout: NodeJS.Timeout;
    const throttledScroll = () => {
      if (timeout) return;
      timeout = setTimeout(() => {
        handleScroll();
        timeout = undefined as unknown as NodeJS.Timeout;
      }, 500);
    };
    
    window.addEventListener('scroll', throttledScroll);
    return () => {
      window.removeEventListener('scroll', throttledScroll);
      if (timeout) clearTimeout(timeout);
    };
  }, [settings?.infiniteScroll, loading]);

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

      try {
        const raw = localStorage.getItem("roveric_settings");
        if (raw) {
          const s = JSON.parse(raw);
          if (s.region && s.region !== "global") params.append("region", s.region);
          if (s.language) params.append("language", s.language);
        }
      } catch (e) {}

      setKnowledgePanel(null);
      setKpLoading(false);
      setAiResponse(null);
      setShowFullAi(false);

      if (searchQuery !== prevQRef.current) {
        prevQRef.current = searchQuery;
      }

      // Safe Search
      try {
        const raw = localStorage.getItem("roveric_settings");
        if (raw) {
          const s = JSON.parse(raw);
          if (s.safeSearch) {
             params.append("safe", "true");
          }
        }
      } catch (e) {}

      if (searchQuery.trim().length >= 3) {
        let enableKp = true;
        try {
           const s = JSON.parse(localStorage.getItem("roveric_settings") || "{}");
           if (s.enableKnowledgePanels === false) enableKp = false;
        } catch (e) {}
        
        if (enableKp) {
          setKpLoading(true);
          fetch(`${API.knowledge}?q=${encodeURIComponent(searchQuery.trim())}`)
            .then(r => r.ok ? r.json() : null)
            .then(panel => { 
              if (panel) setKnowledgePanel(panel); 
              setKpLoading(false);
            })
            .catch(() => { setKpLoading(false); });
        }
      }

      // Start AI fetch
      if (aiAbortControllerRef.current) {
        aiAbortControllerRef.current.abort();
      }
      aiAbortControllerRef.current = new AbortController();

      let enableAi = true;
      let aiTone = "Dengeli";
      try {
         const s = JSON.parse(localStorage.getItem("roveric_settings") || "{}");
         if (s.enableAiAnswers === false) enableAi = false;
         if (s.aiTone) aiTone = s.aiTone;
      } catch (e) {}

      if (enableAi) {
        const mem = aiSharedMemory.get(searchQuery.trim().toLowerCase());
        if (mem && mem.response) {
          setAiResponse(mem.response);
        } else {
          setAiLoading(true);
          setAiResponse("");
          fetch(`${API.ai}?q=${encodeURIComponent(searchQuery.trim())}&tone=${aiTone}`, {
            signal: aiAbortControllerRef.current.signal
          })
            .then(async res => {
              if (!res.ok || res.headers.get("content-type")?.includes("text/html")) {
                setAiLoading(false);
                return;
              }
              const reader = res.body?.getReader();
              if (!reader) { setAiLoading(false); return; }
              const decoder = new TextDecoder();
              let full = "";
              while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                full += decoder.decode(value, { stream: true });
                aiSharedMemory.set(searchQuery.trim().toLowerCase(), { response: full, history: [], isComplete: false });
                if (settings?.aiTypingEffect !== false) {
                  setAiResponse(full);
                }
              }
              aiSharedMemory.set(searchQuery.trim().toLowerCase(), { response: full, history: [], isComplete: true });
              if (settings?.aiTypingEffect === false) {
                setAiResponse(full);
              }
              setAiLoading(false);
            })
            .catch((err) => {
              if (err.name !== 'AbortError') {
                setAiLoading(false);
              }
            });
        }
      }

      const res = await fetch(`${API_BASE_URL}/roveric?${params.toString()}`);
      const json = await res.json();
      
      // Infinite scroll: append if settings allow and page > 1
      let shouldAppend = false;
      try {
        const s = JSON.parse(localStorage.getItem("roveric_settings") || "{}");
        if (s.infiniteScroll && searchPage > 1) shouldAppend = true;
      } catch (e) {}

      if (shouldAppend) {
        setData(prev => prev ? { ...json, results: [...prev.results, ...json.results] } : json);
      } else {
        setData(json);
      }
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
      setKnowledgePanel(null);
      setKpLoading(false);
      setAiResponse(null);
      setAiLoading(false);
      setShowFullAi(false);
      if (aiAbortControllerRef.current) {
        aiAbortControllerRef.current.abort();
      }
    }
  }, [q, page, doSearch]);

  // Infinite scroll: fetch next page when infinitePage changes
  useEffect(() => {
    if (!settings?.infiniteScroll || infinitePage <= page || !q) return;
    
    const fetchMore = async () => {
      try {
        const params = new URLSearchParams({ q: q.trim(), page: String(infinitePage), size: "20" });
        const res = await fetch(`${API_BASE_URL}/roveric?${params.toString()}`);
        const json = await res.json();
        if (json.results?.length > 0) {
          setData(prev => prev ? { ...json, results: [...prev.results, ...json.results] } : json);
        }
      } catch (err) {
        console.error("Infinite scroll error:", err);
      } finally {
        infiniteLoadingRef.current = false;
      }
    };
    
    fetchMore();
  }, [infinitePage, settings?.infiniteScroll, page, q]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim()) {
      router.push(`/roveric?q=${encodeURIComponent(query.trim())}`);
    }
  };
  const handleInputKeyDown = (e: React.KeyboardEvent) => {
    if (showDropdown && suggestions.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex(prev => Math.min(prev + 1, suggestions.length - 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex(prev => Math.max(prev - 1, -1));
      } else if (e.key === "Enter" && selectedIndex >= 0) {
        e.preventDefault();
        const sel = suggestions[selectedIndex];
        const sug = typeof sel === 'string' ? sel : `!${sel.data.t} ${parseRealBang(query).q}`.trim();
        setQuery(sug);
        router.push(`/roveric?q=${encodeURIComponent(sug)}`);
        setShowDropdown(false);
      } else if (e.key === "Escape") {
        setShowDropdown(false);
      }
    }
  };

  const animAll = settings?.uiAnimations !== false ? "transition-all" : "";
  const animTransform = settings?.uiAnimations !== false ? "transition-transform" : "";
  const animSpin = settings?.uiAnimations !== false ? "animate-spin" : "";

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white font-sans selection:bg-emerald-500/30 selection:text-emerald-200 flex flex-col">
      {/* Header */}
      {q && (
      <header className={`sticky top-0 z-50 bg-[#0a0a0a]/90 backdrop-blur-xl border-b border-white/[0.06] h-auto min-h-[90px] flex flex-col justify-center ${animAll}`}>
        <div className="w-full max-w-[1700px] mx-auto px-4 sm:px-8 xl:px-10 flex flex-col sm:flex-row items-center gap-4 sm:gap-6 py-4">
          {/* Logo */}
          <Link href="/roveric" className={`flex items-center gap-3 text-3xl sm:text-[36px] font-black tracking-tighter shrink-0 hover:scale-105 ${animTransform} sm:mr-4`}>
            <img src="/roveric-logo.png" alt="Roveric" className="w-8 h-8 sm:w-10 sm:h-10 object-contain" />
            <span className="hidden sm:block">Roveric</span>
          </Link>

          {/* Search form */}
          <form onSubmit={handleSubmit} className="w-full max-w-[700px]">
            <div className="relative" ref={containerRef}>
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSelectedIndex(-1);
                }}
                onFocus={() => setShowDropdown(true)}
                onKeyDown={handleInputKeyDown}
                placeholder="Search..."
                className={`w-full pl-10 pr-4 py-2.5 rounded-xl bg-white/[0.04] border border-white/[0.08] text-sm text-white placeholder:text-gray-600 outline-none focus:border-emerald-500/40 focus:bg-white/[0.06] ${animAll}`}
                autoFocus={settings?.autoFocus !== false}
              />
              {isSuggestLoading && <Loader2 className={`absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-emerald-500 ${animSpin}`} />}
              
              {/* Dropdown */}
              {showDropdown && suggestions.length > 0 && (
                <div className="absolute top-full left-0 right-0 mt-2 bg-[#121212] border border-white/10 rounded-xl shadow-2xl py-2 z-50 overflow-hidden text-left">
                  {(suggestions[0] as BangItem)?.type === 'bang' ? (
                    <div className="grid grid-cols-2 gap-1 p-2">
                        {(suggestions as BangItem[]).map((item, index) => (
                            <button
                                key={`bang-${item.data?.t}-${index}`}
                                onClick={(e) => {
                                    e.preventDefault();
                                    const existingQ = parseRealBang(query).q;
                                    const targetQuery = `!${item.data?.t} ${existingQ}`.trim();
                                    setQuery(targetQuery);
                                    router.push(`/roveric?q=${encodeURIComponent(targetQuery)}`);
                                    setShowDropdown(false);
                                }}
                                onMouseEnter={() => setSelectedIndex(index)}
                                className={clsx(
                                    "w-full text-left px-3 py-2.5 flex items-center gap-3 rounded-lg",
                                    settings?.uiAnimations !== false ? "transition-colors" : "",
                                    index === selectedIndex ? 'bg-emerald-500/10' : 'hover:bg-white/5'
                                )}
                            >
                                <div className="w-8 h-8 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 shadow-sm overflow-hidden">
                                    <ShortcutFavicon sc={{ id: item.data?.t || "", name: item.data?.s, url: 'https://' + item.data?.d }} />
                                </div>
                                <div className="flex flex-col flex-1 min-w-0">
                                    <span className="text-[13px] font-bold text-gray-200 truncate">{item.data?.s}</span>
                                    <span className="text-[10px] text-gray-500 truncate">{item.data?.d}</span>
                                </div>
                                <span className="text-[10px] font-mono font-bold text-emerald-500/50 bg-emerald-500/10 px-1.5 py-0.5 rounded mr-2 shrink-0">
                                    !{item.data?.t}
                                </span>
                            </button>
                        ))}
                    </div>
                  ) : (
                    suggestions.map((sugObj, idx) => {
                      const sug = typeof sugObj === 'string' ? sugObj : sugObj.text;
                      return (
                        <button
                          key={idx}
                          type="button"
                          onClick={(e) => {
                            e.preventDefault();
                            setQuery(sug);
                            router.push(`/roveric?q=${encodeURIComponent(sug)}`);
                            setShowDropdown(false);
                          }}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          className={`w-full text-left px-4 py-2 flex items-center gap-3 ${settings?.uiAnimations !== false ? "transition-colors" : ""} ${idx === selectedIndex ? 'bg-emerald-500/10 text-white' : 'text-gray-400 hover:bg-white/5'}`}
                        >
                          <Search className={`w-3.5 h-3.5 shrink-0 ${idx === selectedIndex ? 'text-emerald-500' : 'text-gray-500'}`} />
                          <span className="text-sm truncate font-medium">{sug}</span>
                        </button>
                      );
                    })
                  )}
                </div>
              )}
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
              <div className="relative" ref={centerContainerRef}>
                <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setSelectedIndex(-1);
                  }}
                  onFocus={() => setShowDropdown(true)}
                  onKeyDown={handleInputKeyDown}
                  placeholder="Search the web..."
                  className={`w-full pl-12 pr-10 py-4 rounded-2xl bg-white/[0.04] border border-white/[0.08] text-base text-white placeholder:text-gray-400 outline-none focus:border-emerald-500/40 focus:bg-white/[0.06] shadow-xl ${animAll}`}
                  autoFocus={settings?.autoFocus !== false}
                />
                {isSuggestLoading && <Loader2 className={`absolute right-4 top-1/2 -translate-y-1/2 w-5 h-5 text-emerald-500 ${animSpin}`} />}
                
                {/* Dropdown */}
                {showDropdown && suggestions.length > 0 && (
                  <div className="absolute top-full left-0 right-0 mt-2 bg-[#121212] border border-white/10 rounded-xl shadow-2xl py-2 z-50 overflow-hidden text-left">
                    {(suggestions[0] as BangItem)?.type === 'bang' ? (
                      <div className="grid grid-cols-2 gap-1 p-2">
                          {(suggestions as BangItem[]).map((item, index) => (
                              <button
                                  key={`bang-${item.data?.t}-${index}`}
                                  onClick={(e) => {
                                      e.preventDefault();
                                      const existingQ = parseRealBang(query).q;
                                      const targetQuery = `!${item.data?.t} ${existingQ}`.trim();
                                      setQuery(targetQuery);
                                      router.push(`/roveric?q=${encodeURIComponent(targetQuery)}`);
                                      setShowDropdown(false);
                                  }}
                                  onMouseEnter={() => setSelectedIndex(index)}
                                  className={clsx(
                                      "w-full text-left px-3 py-2.5 flex items-center gap-3 rounded-lg",
                                      settings?.uiAnimations !== false ? "transition-colors" : "",
                                      index === selectedIndex ? 'bg-emerald-500/10' : 'hover:bg-white/5'
                                  )}
                              >
                                  <div className="w-8 h-8 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 shadow-sm overflow-hidden">
                                      <ShortcutFavicon sc={{ id: item.data?.t || "", name: item.data?.s, url: 'https://' + item.data?.d }} />
                                  </div>
                                  <div className="flex flex-col flex-1 min-w-0">
                                      <span className="text-[13px] font-bold text-gray-200 truncate">{item.data?.s}</span>
                                      <span className="text-[10px] text-gray-500 truncate">{item.data?.d}</span>
                                  </div>
                                  <span className="text-[10px] font-mono font-bold text-emerald-500/50 bg-emerald-500/10 px-1.5 py-0.5 rounded mr-2 shrink-0">
                                      !{item.data?.t}
                                  </span>
                              </button>
                          ))}
                      </div>
                    ) : (
                      suggestions.map((sugObj, idx) => {
                        const sug = typeof sugObj === 'string' ? sugObj : sugObj.text;
                        return (
                          <button
                            key={idx}
                            type="button"
                            onClick={(e) => {
                              e.preventDefault();
                              setQuery(sug);
                              router.push(`/roveric?q=${encodeURIComponent(sug)}`);
                              setShowDropdown(false);
                            }}
                            onMouseEnter={() => setSelectedIndex(idx)}
                            className={`w-full text-left px-5 py-3 flex items-center gap-3 ${settings?.uiAnimations !== false ? "transition-colors" : ""} ${idx === selectedIndex ? 'bg-emerald-500/10 text-white' : 'text-gray-400 hover:bg-white/5'}`}
                          >
                            <Search className={`w-4 h-4 shrink-0 ${idx === selectedIndex ? 'text-emerald-500' : 'text-gray-500'}`} />
                            <span className="text-base truncate font-medium">{sug}</span>
                          </button>
                        );
                      })
                    )}
                  </div>
                )}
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

        {/* Main Content Area */}
        {(loading || data || knowledgePanel || kpLoading || aiLoading || aiResponse) && (
          <div className="flex flex-col lg:flex-row items-start lg:gap-12 w-full">
            
            {/* Knowledge Panel */}
            {(knowledgePanel || kpLoading) && (
              <div className="w-full lg:w-[480px] shrink-0 lg:order-2 mb-10 lg:mb-0">
                {kpLoading ? (
                  <div className="bg-[#1a1a1a]/40 border border-white/10 rounded-3xl overflow-hidden shadow-2xl animate-pulse">
                    <div className="aspect-[11/10.4] w-full bg-white/5" />
                    <div className="p-6 space-y-4">
                      <div className="h-8 w-3/4 bg-white/5 rounded-xl" />
                      <div className="space-y-2">
                        <div className="h-4 w-full bg-white/5 rounded-lg" />
                        <div className="h-4 w-5/6 bg-white/5 rounded-lg" />
                        <div className="h-4 w-2/3 bg-white/5 rounded-lg" />
                      </div>
                    </div>
                  </div>
                ) : (
                  <KnowledgePanel data={knowledgePanel} />
                )}
              </div>
            )}

            <div className="flex-1 w-full lg:order-1">
              
              {/* AI Overview */}
              {!loading && (aiLoading || aiResponse) && (
                <motion.div
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="max-w-4xl mb-12"
                >
                  <div className="p-8 bg-[#1a1a1a]/60 border border-white/[0.08] rounded-[32px] relative overflow-hidden shadow-2xl">
                    <div className="flex items-center gap-3 mb-6 text-emerald-400 font-medium">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src="/cortex-logo.png" alt={APP.aiName} className="w-6 h-6 rounded-md object-cover" />
                      <span className="text-[10px] uppercase tracking-[0.2em] font-black">{t("ai_overview", { name: APP.aiName })}</span>
                    </div>
                    {aiLoading && (!aiResponse || aiResponse.length < 50) ? (
                      <div className="space-y-4">
                        {aiResponse ? (
                          <div className="text-[#dadce0] text-[14px] leading-relaxed font-medium prose prose-invert max-w-none">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>{aiResponse}</ReactMarkdown>
                            {aiLoading && (
                              <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-emerald-500 animate-pulse align-middle" />
                            )}
                          </div>
                        ) : (
                          <>
                            <div className="h-4 w-full bg-white/5 rounded-lg animate-pulse" />
                            <div className="h-4 w-5/6 bg-white/5 rounded-lg animate-pulse" />
                            <div className="h-4 w-full bg-white/5 rounded-lg animate-pulse" />
                          </>
                        )}
                        <div className="flex items-center gap-3 text-emerald-400/60 mt-6">
                          <Loader2 className="w-4 h-4 animate-spin" />
                          <span className="text-[9px] font-bold uppercase tracking-widest">{t("ai_thinking", { name: APP.aiName })}</span>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div
                          style={{ WebkitMaskImage: !showFullAi && aiResponse && aiResponse.length > 300 ? "linear-gradient(to bottom, black 20%, transparent 100%)" : "none" }}
                          className={`text-[#dadce0] text-[14px] leading-relaxed font-medium prose prose-invert max-w-none [&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:mb-1 [&_strong]:text-white [&_h1]:text-lg [&_h2]:text-base [&_h3]:text-sm transition-all duration-300 relative overflow-hidden ${!showFullAi && aiResponse && aiResponse.length > 300 ? "max-h-[160px]" : "max-h-[4000px]"}`}
                        >
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>{aiResponse || ""}</ReactMarkdown>
                          {aiLoading && (
                            <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-emerald-500 animate-pulse align-middle" />
                          )}
                        </div>
                        {aiResponse && aiResponse.length > 300 && (
                          <button
                            onClick={() => setShowFullAi(!showFullAi)}
                            className="w-full py-3 mt-4 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-bold uppercase tracking-widest text-gray-400 hover:text-white transition-all border border-transparent hover:border-white/10 flex justify-center items-center"
                          >
                            {showFullAi ? t("show_less") : t("show_more")}
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </motion.div>
              )}
              
              {/* Search results or Loading skeleton */}
              {loading && (!settings?.infiniteScroll || page === 1) ? (
                <div className="space-y-4 max-w-2xl">
                  {[1, 2, 3, 4, 5].map((i) => (
                    <div key={i} className="p-6 rounded-2xl bg-white/[0.02] border border-white/[0.06] animate-pulse">
                      <div className="h-4 w-48 bg-white/[0.05] rounded mb-3.5" />
                      <div className="h-5 w-3/4 bg-white/[0.05] rounded mb-3" />
                      <div className="h-4 w-full bg-white/[0.03] rounded" />
                    </div>
                  ))}
                </div>
              ) : data && data.results.length > 0 ? (
                <>
                  <div className="space-y-4 max-w-2xl">
                    {data.results.slice(0, 2).map((result, i) => (
                      <ResultCard key={i} result={result} index={(page - 1) * 20 + i} settings={settings} />
                    ))}
                    

                    {data.results.slice(2).map((result, i) => (
                      <ResultCard key={i + 2} result={result} index={(page - 1) * 20 + i + 2} settings={settings} />
                    ))}
                    
                    {settings?.infiniteScroll && infiniteLoadingRef.current && (
                      <div className="flex justify-center p-8">
                        <Loader2 className="w-6 h-6 animate-spin text-emerald-500" />
                      </div>
                    )}
                  </div>
                  
                  {!settings?.infiniteScroll && (
                  <div className="flex items-center justify-center gap-3 mt-10 mb-16 max-w-2xl">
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
                </>
              ) : null}
            </div>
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
        {!settings?.infiniteScroll && !loading && data && data.total_results > 20 && (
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
