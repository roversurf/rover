"use client";

import React, { useState, useEffect, useRef } from "react";
import { Search as SearchIcon, X, Loader2, Clock, ArrowUpRight, Camera, Mic, MicOff, Sparkles, ChevronLeft, ChevronRight, ChevronDown } from "lucide-react";
import { clsx } from "clsx";
import { motion, AnimatePresence } from "framer-motion";
import { API, APP, API_BASE_URL } from "../config";
import ReverseImageModal from "./ReverseImageModal";
import { useTranslation } from "../lib/i18n";
import { loadSettings, UserSettings } from "./SettingsModal";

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
    const colorKey = `favicon_color_${normalizedUrl}`;

    setSrc(`${API.favicon}?url=${encodeURIComponent(sc.url)}`);

    try {
      const cachedColor = localStorage.getItem(colorKey);
      if (cachedColor) onInfoFound?.(cachedColor, null);
    } catch {}

    fetch(`${API.faviconColor}?url=${encodeURIComponent(normalizedUrl)}`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const ct = res.headers.get("content-type") || "";
        if (!ct.includes("application/json")) throw new Error("Not JSON");
        return res.json();
      })
      .then(data => {
        if (!data) return;
        if (data.color) {
          onInfoFound?.(data.color, null);
          try { localStorage.setItem(colorKey, data.color); } catch {}
        }
      })
      .catch(() => {
        if (!src) setFailed(true);
      });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc.url, sc.id, onInfoFound]);

  const handleError = () => {
    setFailed(true);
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
          onLoad={handleLoad}
          onError={handleError}
        />
      )}
    </div>
  );
}

interface SearchBoxProps {
    initialValue?: string;
    className?: string;
    autoFocus?: boolean;
    onChange?: (val: string) => void;
}

// ─── Search History (localStorage) ────────────────────────
const HISTORY_KEY = "rover_search_history";
const MAX_HISTORY = 20;

function getSearchHistory(): string[] {
    if (typeof window === "undefined") return [];
    try {
        const raw = localStorage.getItem(HISTORY_KEY);
        return raw ? JSON.parse(raw) : [];
    } catch {
        return [];
    }
}

function addToHistory(q: string): void {
    if (typeof window === "undefined" || !q.trim()) return;
    const history = getSearchHistory().filter(h => h.toLowerCase() !== q.trim().toLowerCase());
    history.unshift(q.trim());
    localStorage.setItem(HISTORY_KEY, JSON.stringify(history.slice(0, MAX_HISTORY)));
}

function clearSearchHistory(): void {
    if (typeof window === "undefined") return;
    localStorage.removeItem(HISTORY_KEY);
}

export function getDevicePlatform(): string {
    if (typeof window === "undefined" || !window.navigator) return "server";
    
    const ua = window.navigator.userAgent.toLowerCase();
    
    if (ua.includes("android")) return "android_web";
    if (ua.includes("iphone") || ua.includes("ipad") || ua.includes("ipod")) return "ios_web";
    if (ua.includes("windows")) return "windows_web";
    if (ua.includes("mac os") || ua.includes("macos") || ua.includes("macintosh")) return "macos_web";
    if (ua.includes("cros")) return "chrome_os_web";
    if (ua.includes("freebsd") || ua.includes("openbsd") || ua.includes("netbsd")) return "bsd_web";
    if (ua.includes("hurd")) return "hurd_web";
    if (ua.includes("qnx")) return "qnx_web";
    if (ua.includes("linux")) return "linux_web";
    
    return "unknown_web";
}

export function generateRoverParams(q: string) {
    const randStr = (len: number) => {
        let str = "";
        while (str.length < len) str += Math.random().toString(36).substring(2);
        return str.substring(0, len);
    };
    const r_csrf = `R${randStr(10)}_${randStr(10)}:${Date.now()}`;
    const r_ei = randStr(22);
    const r_sig = `R${randStr(22)}`;
    const r_vid = `2ahRKEwj${randStr(10)}`;
    const r_lp = Math.random().toString(36).substring(2, 10);
    const r_ua = getDevicePlatform();
    return `&r_sv=${randStr(16)}&r_csrf=${r_csrf}&r_src=hp&r_ei=${r_ei}&r_sig=${r_sig}&r_vid=${r_vid}&r_ua=${r_ua}&r_oq=${encodeURIComponent(q)}&r_lp=${r_lp}&r_cli=r_sapi`;
}

export function parseBang(inputQuery: string) {
    let q = inputQuery.trim();
    let lens: string | null = null;
    const match = q.match(/^\*([a-zA-Z0-9_]+)(?:\s+|$)/);
    if (match) {
        const potentialLens = match[1].toLowerCase();
        const cleaned = q.substring(match[0].length).trim();
        if (cleaned) {
            lens = potentialLens;
            q = cleaned;
        }
    }
    return { q, lens };
}

export function parseRealBang(inputQuery: string) {
    let q = inputQuery.trim();
    let bang: string | null = null;
    const match = q.match(/^!([a-zA-Z0-9_]+)(?:\s+|$)/);
    if (match) {
        bang = match[1].toLowerCase();
        q = q.substring(match[0].length).trim();
    }
    return { q, bang };
}

export interface BangItem {
    c?: string;
    d: string;
    r?: number;
    s: string;
    sc?: string;
    t: string;
    u: string;
}

export default function SearchBox({ initialValue = "", className, autoFocus = false, onChange }: SearchBoxProps) {
    const [query, setQuery] = useState(initialValue);
    const [suggestions, setSuggestions] = useState<string[]>([]);
    const [bangSuggestions, setBangSuggestions] = useState<BangItem[]>([]);
    const [history, setHistory] = useState<string[]>([]);
    const [showDropdown, setShowDropdown] = useState(false);
    const [selectedIndex, setSelectedIndex] = useState(-1);
    const [isLoading, setIsLoading] = useState(false);
    const [isReverseModalOpen, setIsReverseModalOpen] = useState(false);
    const [isListening, setIsListening] = useState(false);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const [smartHistory, setSmartHistory] = useState<any>(null); // TODO: Define interface if needed
    const [isLoadingSmartHistory, setIsLoadingSmartHistory] = useState(false);
    const [isManualFocus, setIsManualFocus] = useState(false);
    const [isResearchExpanded, setIsResearchExpanded] = useState(false);
    const [carouselIndex, setCarouselIndex] = useState(0);
    const { t } = useTranslation();
    const containerRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const [currentTab, setCurrentTab] = useState<string | null>(null);
    const [settings, setSettings] = useState<UserSettings | null>(null);

    useEffect(() => {
        if (typeof window !== 'undefined') {
            const sp = new URLSearchParams(window.location.search);
            setCurrentTab(sp.get('tab'));
        }
        const s = loadSettings();
        setSettings(s);
        if (s?.autoFocus === true) {
            setTimeout(() => inputRef.current?.focus(), 100);
        }
    }, []);

    useEffect(() => {
        setQuery(initialValue);
    }, [initialValue]);

    // Load history and fetch smart groupings
    useEffect(() => {
        const hist = getSearchHistory();
        setHistory(hist);

        if (hist.length > 0 && settings?.enableSmartResearch === true && isResearchExpanded) {
            fetchSmartHistory(hist);
        }
    }, [isResearchExpanded, settings]);

    const fetchSmartHistory = async (hist: string[]) => {
        // 1. Load from cache instantly
        const cacheKey = 'rover_smart_history';
        let hasCache = false;
        try {
            const cached = localStorage.getItem(cacheKey);
            if (cached) {
                setSmartHistory(JSON.parse(cached));
                hasCache = true;
            }
        } catch (e) {
            console.error("Cache load error:", e);
        }

        // 2. Fetch fresh data in background
        // Only show loading if there's no cache
        if (!hasCache) {
            setIsLoadingSmartHistory(true);
        }
        
        try {
            const res = await fetch(`${API.history}?q=${encodeURIComponent(hist.slice(0, 10).join(','))}`);
            if (res.ok) {
                const data = await res.json();
                setSmartHistory(data);
                // Save to cache
                try {
                    localStorage.setItem(cacheKey, JSON.stringify(data));
                } catch (e) {
                    console.error("Cache save error:", e);
                }
            }
        } catch (e) {
            console.error("Smart history fetch error:", e);
        } finally {
            setIsLoadingSmartHistory(false);
        }
    };

    // Fetch suggestions with debounce
    useEffect(() => {
        if (settings && settings.autoComplete === false) {
            setSuggestions([]);
            setBangSuggestions([]);
            return;
        }

        let active = true;
        const isBangQuery = query.startsWith("!");
        const hasSpace = query.includes(" ");

        if (isBangQuery && !hasSpace) {
            // Fetch bang suggestions
            if (query.length > 0) {
                setIsLoading(true);
                const delayDebounceFn = setTimeout(async () => {
                    try {
                        const res = await fetch(`${API_BASE_URL}/bangs/suggest?q=${encodeURIComponent(query)}`);
                        if (active && res.ok) {
                            const data = await res.json();
                            setBangSuggestions(data);
                            setShowDropdown(true);
                        }
                    } catch (e) {
                        console.error("Bangs fetch error", e);
                    } finally {
                        if (active) setIsLoading(false);
                    }
                }, 100);
                return () => {
                    active = false;
                    clearTimeout(delayDebounceFn);
                };
            } else {
                setBangSuggestions([]);
            }
        } else if (query.length > 0 && query !== initialValue) {
            // Geçmiş eşleşmelerini anında göster (API beklemeden)
            const matchingHistory = history.filter((h: string) =>
                h.toLowerCase().startsWith(query.toLowerCase())
            ).slice(0, 3);
            if (matchingHistory.length > 0) {
                setShowDropdown(true);
            }

            setIsLoading(true);
            const delayDebounceFn = setTimeout(async () => {
                try {
                    const searchQ = isBangQuery && hasSpace ? parseRealBang(query).q : query;
                    if (!searchQ) {
                        if (active) {
                            setSuggestions([]);
                            setIsLoading(false);
                        }
                        return;
                    }
                    const res = await fetch(`${API.suggest}?q=${encodeURIComponent(searchQ.toLowerCase())}`);
                    if (!active || !res.body) return;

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
                } catch (error) {
                    console.error("Suggestions fetch error:", error);
                } finally {
                    if (active) setIsLoading(false);
                }
            }, 80);

            return () => {
                active = false;
                clearTimeout(delayDebounceFn);
            }
        } else {
            setSuggestions([]);
            setBangSuggestions([]);
            setIsLoading(false);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [query]);

    // Hot cache pre-fetch: fire background search as user types
    useEffect(() => {
        if (!query || query.length < 2) return;
        const isBang = query.startsWith("!");
        if (isBang) return;

        let active = true;
        const timer = setTimeout(async () => {
            if (!active) return;
            try {
                const q = query.trim();
                const params = generateRoverParams(q);
                const safe = settings?.safeSearch !== false;
                const region = settings?.region || 'global';
                const lang = settings?.language || 'en';
                // prefetch=1: the API answers from cache or free engines only, so
                // typing never spends paid search quota. The real search right
                // after Enter then hits the warm cache.
                const prefetchUrl = `${API.search}?q=${encodeURIComponent(q)}&safe_search=${safe}&region=${region}&language=${lang}&prefetch=1${params}`;
                fetch(prefetchUrl, {
                    method: 'GET',
                    credentials: 'include',
                }).then(r => r.json()).then(data => {
                    if (data && data.results) {
                        try {
                            sessionStorage.setItem(`prefetch:${q.toLowerCase()}`, JSON.stringify({ data, ts: Date.now() }));
                        } catch {}
                    }
                }).catch(() => {});
            } catch {}
        }, 300);

        return () => {
            active = false;
            clearTimeout(timer);
        };
    }, [query, settings]);

    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
                setShowDropdown(false);
            }
        };
        document.addEventListener("mousedown", handleClickOutside);
        return () => document.removeEventListener("mousedown", handleClickOutside);
    }, []);

    const handleSearch = async (rawQuery: string) => {
        if (!rawQuery.trim()) return;
        
        // External !bang redirect check
        const { q: bangQ, bang: externalBang } = parseRealBang(rawQuery);
        if (externalBang) {
            try {
                const res = await fetch(`${API_BASE_URL}/bangs/redirect?t=${encodeURIComponent(externalBang)}&q=${encodeURIComponent(bangQ)}`);
                if (res.ok) {
                    const data = await res.json();
                    if (data.url) {
                        window.location.href = data.url;
                        return;
                    }
                }
            } catch (e) {
                console.error("Bang redirect error", e);
            }
        }
        
        const { q, lens } = parseBang(rawQuery);
        
        addToHistory(rawQuery.trim());
        setHistory(getSearchHistory());
        const params = generateRoverParams(q);
        // Read the tab at search time: switching tabs doesn't remount this box,
        // so the value captured on mount would send an Images search back to "All".
        const liveTab = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("tab") : currentTab;
        const tab = liveTab && liveTab !== "all" ? liveTab : null;
        let url = tab
            ? `/search?q=${encodeURIComponent(q)}&tab=${tab}${params}`
            : `/search?q=${encodeURIComponent(q)}${params}`;
            
        if (lens) {
            url += `&lens=${encodeURIComponent(lens)}`;
        }
        
        window.location.href = url;
        setShowDropdown(false);
    };

    const handleImageSearched = (file: File) => {
        let cleanQuery = file.name.split('.')[0] || "";
        cleanQuery = cleanQuery.replace(/[-_]/g, ' ');
        cleanQuery = cleanQuery.replace(/[^A-Za-z0-9ğüşıöçĞÜŞİÖÇ ]/g, ' ').trim();
        if (cleanQuery.length < 3) cleanQuery = "photo";

        // Store the image in sessionStorage as base64 for the reverse image search component
        const reader = new FileReader();
        reader.onloadend = () => {
            try {
                sessionStorage.setItem("rover_reverse_image", reader.result as string);
                sessionStorage.setItem("rover_reverse_image_name", file.name);
            } catch (e) {
                console.warn("Could not store image in sessionStorage:", e);
            }
            setQuery(cleanQuery);
            addToHistory(cleanQuery);
            window.location.href = `/search?q=${encodeURIComponent(cleanQuery)}&tab=reverse-image&image_name=${encodeURIComponent(file.name)}`;
            setShowDropdown(false);
        };
        reader.readAsDataURL(file);
    };

    const handleKeyDown = (e: React.KeyboardEvent) => {
        const items = allDropdownItems;
        if (e.key === "ArrowDown") {
            e.preventDefault();
            setSelectedIndex((prev: number) => Math.min(prev + 1, items.length - 1));
        } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setSelectedIndex((prev: number) => Math.max(prev - 1, -1));
        } else if (e.key === "Enter") {
            if (selectedIndex >= 0 && selectedIndex < items.length) {
                if (items[selectedIndex].type === "bang" && items[selectedIndex].data) {
                    setQuery(`!${items[selectedIndex].data.t} `);
                    // Do not search immediately, let them type
                } else {
                    handleSearch(items[selectedIndex].text);
                }
            } else {
                handleSearch(query);
            }
        } else if (e.key === "Escape") {
            setShowDropdown(false);
        }
    };

    // Combine suggestions and history into dropdown items
    type DropdownItem = { text: string; type: "suggestion" | "history" | "bang"; data?: BangItem };

    const allDropdownItems: DropdownItem[] = [];

    const isBangQuery = query.startsWith("!");
    const hasSpace = query.includes(" ");

    if (isBangQuery && !hasSpace && bangSuggestions.length > 0) {
        bangSuggestions.forEach(b => {
            allDropdownItems.push({ text: `!${b.t} ${b.s}`, type: "bang", data: b });
        });
    } else if (query.length > 0) {
        // 1. Önce eşleşen geçmiş öğeleri (saat ikonu ile, en üstte)
        const sugSet = new Set(suggestions.map((s: string) => s.toLowerCase()));
        history
            .filter((h: string) => h.toLowerCase().startsWith(query.toLowerCase()))
            .slice(0, 3)
            .forEach((h: string) => allDropdownItems.push({ text: h, type: "history" }));

        // 2. Ardından API önerileri (geçmişte olmayanlar)
        const histSet = new Set(allDropdownItems.map(i => i.text.toLowerCase()));
        suggestions
            .filter((s: string) => !histSet.has(s.toLowerCase()))
            .forEach((s: string) => allDropdownItems.push({ text: s, type: "suggestion" }));
    } else if (query.length === 0) {
        // Kutu boşken: son aramalar
        const historyLimit = isResearchExpanded ? 4 : 8;
        history.slice(0, historyLimit).forEach((h: string) => allDropdownItems.push({ text: h, type: "history" }));
    }

    // Toplam max 10 öneri
    if (allDropdownItems.length > 10) allDropdownItems.splice(10);

    const showHistoryClear = query.length === 0 && history.length > 0;

    const startListening = () => {
        if (!('webkitSpeechRecognition' in window) && !('SpeechRecognition' in window)) {
            alert("Voice search is not supported in this browser.");
            return;
        }
        // Minimal interface for SpeechRecognition to satisfy TS
        interface ISpeechRecognition {
            lang: string;
            interimResults: boolean;
            maxAlternatives: number;
            onstart: () => void;
            onend: () => void;
            onerror: () => void;
            onresult: (event: { results: { [key: number]: { [key: number]: { transcript: string } } } }) => void;
            start: () => void;
        }
        const SpeechRecognitionConstructor = (window as unknown as Record<string, new () => ISpeechRecognition>).SpeechRecognition || (window as unknown as Record<string, new () => ISpeechRecognition>).webkitSpeechRecognition;
        const recognition: ISpeechRecognition = new SpeechRecognitionConstructor();

        // Use user's browser language, but allow override or fallbacks
        // This is better than hardcoding 'en-US'
        recognition.lang = typeof window !== 'undefined' ? (navigator.language || 'en-US') : 'en-US';

        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.onstart = () => setIsListening(true);
        recognition.onend = () => setIsListening(false);
        recognition.onerror = () => setIsListening(false);

        recognition.onresult = (event: { results: { [key: number]: { [key: number]: { transcript: string } } } }) => {
            const transcript = event.results[0][0].transcript;
            setQuery(transcript);
            handleSearch(transcript);
        };

        recognition.start();
    };

    return (
        <div ref={containerRef} className={clsx("relative w-full max-w-2xl", className)}>
            <div className="relative group">
                <div className="absolute inset-y-0 left-5 flex items-center pointer-events-none">
                    {isLoading ? (
                        <Loader2 className="h-4 w-4 text-blue-500 animate-spin" />
                    ) : (
                        <SearchIcon className="h-4 w-4 text-gray-500 group-focus-within:text-blue-500 transition-colors" />
                    )}
                </div>
                <input
                    ref={inputRef}
                    type="text"
                    value={query}
                    autoFocus={settings?.autoFocus === true ? autoFocus : false}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                        const val = e.target.value;
                        setQuery(val);
                        setSelectedIndex(-1);
                        onChange?.(val);
                    }}
                    onFocus={() => {
                        // Only show the dropdown if it's a manual focus (not autoFocus on load)
                        // This prevents the dropdown from opening when navigating to home via logo
                        if (isManualFocus || !autoFocus) {
                            setShowDropdown(true);
                        }
                        setHistory(getSearchHistory());
                    }}
                    onMouseDown={() => {
                        setIsManualFocus(true);
                        setShowDropdown(true);
                    }}
                    onKeyDown={handleKeyDown}
                    className="w-full pl-12 pr-32 py-2.5 sm:py-3 rounded-full bg-[#303134] text-[15px] text-white border border-transparent focus:bg-[#303134] focus:border-blue-500/50 shadow-md outline-none transition-all placeholder:text-gray-400 font-normal hover:bg-[#3c4043] hover:shadow-lg hover:border-white/10"
                    placeholder={t("search_placeholder", { name: APP.name })}
                />
                <div className="absolute inset-y-0 right-4 flex items-center gap-1.5">
                    {query && (
                        <button
                            onClick={() => { setQuery(""); onChange?.(""); }}
                            className="p-1 flex items-center justify-center text-gray-500 hover:text-white transition-colors"
                        >
                            <X className="h-5 w-5" />
                        </button>
                    )}
                    <button
                        onClick={startListening}
                        title={t("voice_search")}
                        className={clsx(
                            "p-1 flex items-center justify-center transition-colors",
                            isListening ? "text-red-500 animate-pulse" : "text-gray-400 hover:text-blue-400"
                        )}
                    >
                        {isListening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                    </button>
                    <button
                        onClick={() => setIsReverseModalOpen(true)}
                        title={t("image_search")}
                        className="p-1 flex items-center justify-center text-blue-400 hover:text-blue-300 transition-colors"
                    >
                        <Camera className="h-5 w-5" />
                    </button>
                    {settings?.enableAiSearchIcon && (
                    <button
                        onClick={(e: React.MouseEvent) => {
                            e.preventDefault();
                            if (!query.trim()) return;
                            const { q, lens } = parseBang(query);
                            addToHistory(q);
                            setHistory(getSearchHistory());
                            const params = generateRoverParams(q);
                            let url = `/search?q=${encodeURIComponent(q)}&tab=ai${params}`;
                            if (lens) {
                                url += `&lens=${encodeURIComponent(lens)}`;
                            }
                            window.location.href = url;
                            setShowDropdown(false);
                        }}
                        title={t("ai_search")}
                        className="p-1 flex items-center justify-center text-purple-400 hover:text-purple-300 transition-colors ml-1"
                    >
                        <Sparkles className="h-5 w-5" />
                    </button>
                    )}
                </div>
            </div>

            <ReverseImageModal
                isOpen={isReverseModalOpen}
                onClose={() => setIsReverseModalOpen(false)}
                onImageSearched={handleImageSearched}
            />

            <AnimatePresence>
                {showDropdown && allDropdownItems.length > 0 && (
                    <motion.div
                        initial={{ opacity: 0, y: -10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -10 }}
                        className="absolute top-full left-0 right-0 mt-3 bg-[#1a1a1a] border border-white/10 rounded-2xl shadow-2xl py-2 z-50 overflow-hidden backdrop-blur-2xl"
                    >
                        {/* Smart History Groups */}
                        {query.length === 0 && settings?.enableSmartResearch === true && (
                            <div className="px-2 mb-2">
                                <div 
                                    className="flex items-center justify-between px-3 py-2 mb-1 cursor-pointer hover:bg-white/5 rounded-xl transition-colors group/header"
                                    onClick={() => setIsResearchExpanded(!isResearchExpanded)}
                                >
                                    <div className="flex items-center gap-2">
                                        <Sparkles className={clsx("w-3.5 h-3.5 transition-colors", isLoadingSmartHistory ? "text-blue-500 animate-pulse" : "text-blue-400")} />
                                        <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-blue-400/80">{t("smart_paths")}</span>
                                        {isLoadingSmartHistory && <Loader2 className="w-2.5 h-2.5 text-blue-500/50 animate-spin" />}
                                    </div>
                                    <motion.div
                                        animate={{ rotate: isResearchExpanded ? 180 : 0 }}
                                        transition={{ duration: 0.2 }}
                                    >
                                        <ChevronDown className="w-3.5 h-3.5 text-gray-600 group-hover/header:text-blue-400" />
                                    </motion.div>
                                </div>

                                <AnimatePresence>
                                    {isResearchExpanded && (
                                        <motion.div
                                            initial={false}
                                            animate={{ height: isResearchExpanded ? "auto" : 0, opacity: isResearchExpanded ? 1 : 0 }}
                                            transition={{ duration: 0.3, ease: "easeInOut" }}
                                            className="overflow-hidden"
                                        >
                                            {isLoadingSmartHistory ? (
                                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 px-1">
                                                    {[1, 2].map((i) => (
                                                        <div key={i} className="bg-white/5 rounded-xl p-3 border border-white/5 animate-pulse">
                                                            <div className="h-2 w-16 bg-white/10 rounded mb-2"></div>
                                                            <div className="flex flex-wrap gap-1.5">
                                                                <div className="h-5 w-12 bg-white/10 rounded-md"></div>
                                                                <div className="h-5 w-16 bg-white/10 rounded-md"></div>
                                                                <div className="h-5 w-10 bg-white/10 rounded-md"></div>
                                                            </div>
                                                        </div>
                                                    ))}
                                                </div>
                                            ) : smartHistory?.groups?.length > 0 ? (
                                                <div className="relative group/carousel px-1">
                                                    <div className="overflow-hidden">
                                                        <AnimatePresence mode="wait">
                                                            <motion.div
                                                                key={carouselIndex}
                                                                initial={{ x: 20, opacity: 0 }}
                                                                animate={{ x: 0, opacity: 1 }}
                                                                exit={{ x: -20, opacity: 0 }}
                                                                transition={{ duration: 0.2, ease: "easeOut" }}
                                                                className="grid grid-cols-1 sm:grid-cols-2 gap-2"
                                                            >
                                                                {smartHistory.groups
                                                                    .slice(carouselIndex, carouselIndex + 2)
                                                                    .map((group: { title: string; items: string[]; suggestions?: string[] }, gIdx: number) => (
                                                                        <div key={gIdx} className="bg-white/5 rounded-xl p-3 border border-white/5 hover:border-blue-500/30 transition-all">
                                                                            <div className="text-[10px] font-bold text-gray-400/80 mb-2 truncate uppercase tracking-widest">{group.title}</div>
                                                                            <div className="flex flex-wrap gap-1.5">
                                                                                {group.items.slice(0, 3).map((item: string, iIdx: number) => (
                                                                                    <button
                                                                                        key={iIdx}
                                                                                        onClick={() => handleSearch(item)}
                                                                                        className="px-2 py-1 bg-white/5 hover:bg-blue-600/20 rounded-md text-[11px] text-gray-300 hover:text-white transition-all border border-white/5"
                                                                                    >
                                                                                        {item}
                                                                                    </button>
                                                                                ))}
                                                                                {group.suggestions?.slice(0, 2).map((item: string, iIdx: number) => (
                                                                                    <button
                                                                                        key={`s-${iIdx}`}
                                                                                        onClick={() => handleSearch(item)}
                                                                                        className="px-2 py-1 bg-blue-500/10 hover:bg-blue-600/30 rounded-md text-[11px] text-blue-300 hover:text-white transition-all border border-blue-500/20 italic"
                                                                                    >
                                                                                        + {item}
                                                                                    </button>
                                                                                ))}
                                                                            </div>
                                                                        </div>
                                                                    ))}
                                                            </motion.div>
                                                        </AnimatePresence>
                                                    </div>

                                                    {smartHistory.groups.length > 2 && (
                                                        <>
                                                            <button
                                                                onClick={(e) => { e.stopPropagation(); setCarouselIndex(prev => Math.max(0, prev - 2)); }}
                                                                disabled={carouselIndex === 0}
                                                                className="absolute left-0 top-1/2 -translate-y-1/2 p-2 bg-white/5 hover:bg-blue-500/20 backdrop-blur-md rounded-full text-gray-400 hover:text-blue-400 opacity-0 group-hover/carousel:opacity-100 transition-all disabled:opacity-0 shadow-lg border border-white/5 z-10"
                                                            >
                                                                <ChevronLeft size={16} />
                                                            </button>
                                                            <button
                                                                onClick={(e) => { e.stopPropagation(); setCarouselIndex(prev => Math.min(smartHistory.groups.length - 2, prev + 2)); }}
                                                                disabled={carouselIndex >= smartHistory.groups.length - 2}
                                                                className="absolute right-0 top-1/2 -translate-y-1/2 p-2 bg-white/5 hover:bg-blue-500/20 backdrop-blur-md rounded-full text-gray-400 hover:text-blue-400 opacity-0 group-hover/carousel:opacity-100 transition-all disabled:opacity-0 shadow-lg border border-white/5 z-10"
                                                            >
                                                                <ChevronRight size={16} />
                                                            </button>
                                                        </>
                                                    )}
                                                </div>
                                            ) : (
                                                !isLoadingSmartHistory && (
                                                    <div className="text-[10px] text-gray-600 text-center py-4 italic uppercase tracking-widest">
                                                        {t("unlock_research")}
                                                    </div>
                                                )
                                            )}
                                        </motion.div>
                                    )}
                                </AnimatePresence>
                            </div>
                        )}

                        {/* History header */}
                        {showHistoryClear && (
                            <div className="flex items-center justify-between px-5 py-2 border-b border-white/5 mb-1">
                                <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-gray-600">{t("history")}</span>
                                <button
                                    onClick={() => { clearSearchHistory(); setHistory([]); setSmartHistory(null); }}
                                    className="text-[10px] font-bold uppercase tracking-wider text-gray-600 hover:text-red-400 transition-colors"
                                >
                                    {t("clear_all")}
                                </button>
                            </div>
                        )}

                        {allDropdownItems.length > 0 && allDropdownItems[0].type === "bang" ? (
                            <div className="grid grid-cols-2 gap-1 p-2">
                                {allDropdownItems.map((item, index) => (
                                    <button
                                        key={`bang-${item.data?.t}-${index}`}
                                        onClick={() => {
                                            const existingQ = parseRealBang(query).q;
                                            handleSearch(`!${item.data?.t} ${existingQ}`.trim());
                                        }}
                                        onMouseEnter={() => setSelectedIndex(index)}
                                        className={clsx(
                                            "w-full text-left px-3 py-2 rounded-xl flex items-center gap-3 transition-colors",
                                            index === selectedIndex ? "bg-blue-600/20 shadow-inner" : "hover:bg-white/5"
                                        )}
                                    >
                                        <div className="w-8 h-8 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 shadow-sm overflow-hidden">
                                            <ShortcutFavicon sc={{ id: item.data?.t || "", name: item.data?.s, url: 'https://' + item.data?.d }} />
                                        </div>
                                        <div className="flex flex-col flex-1 min-w-0">
                                            <span className="text-[13px] font-bold text-gray-200 truncate">{item.data?.s}</span>
                                            <span className="text-[10px] text-gray-500 font-medium tracking-wide">!{item.data?.t}</span>
                                        </div>
                                    </button>
                                ))}
                            </div>
                        ) : (
                            allDropdownItems.map((item, index) => (
                                <button
                                    key={`${item.type}-${index}`}
                                    onClick={() => handleSearch(item.text)}
                                    onMouseEnter={() => setSelectedIndex(index)}
                                    className={clsx(
                                        "w-full text-left px-5 py-2.5 flex items-center gap-3.5 transition-colors",
                                        index === selectedIndex ? "bg-blue-600/10 text-white" : "hover:bg-white/5 text-gray-400"
                                    )}
                                >
                                    {item.type === "history" ? (
                                        <Clock className={clsx("w-3.5 h-3.5 shrink-0", index === selectedIndex ? "text-blue-400" : "text-gray-600")} />
                                    ) : (
                                        <SearchIcon className={clsx("w-3.5 h-3.5 shrink-0", index === selectedIndex ? "text-blue-400" : "text-gray-600")} />
                                    )}
                                    <span className="text-sm font-medium truncate flex-1">
                                        {item.type === "suggestion" && query.length > 0 ? (
                                            (() => {
                                                const searchQ = isBangQuery && hasSpace ? parseRealBang(query).q : query;
                                                const lowerText = item.text.toLowerCase();
                                                const lowerQuery = searchQ.toLowerCase();
                                                const startIdx = lowerText.indexOf(lowerQuery);
                                                if (startIdx !== -1 && searchQ) {
                                                    return (
                                                        <>
                                                            <span className="text-gray-500">{item.text.substring(0, startIdx)}</span>
                                                            <span className="text-white">{item.text.substring(startIdx, startIdx + searchQ.length)}</span>
                                                            <span className="text-gray-400">{item.text.substring(startIdx + searchQ.length)}</span>
                                                        </>
                                                    );
                                                }
                                                return <span className="text-gray-300">{item.text}</span>;
                                            })()
                                        ) : (
                                            <span className={index === selectedIndex ? "text-white" : "text-gray-300"}>{item.text}</span>
                                        )}
                                    </span>
                                    <ArrowUpRight className={clsx("w-3 h-3 shrink-0 opacity-0 transition-opacity", index === selectedIndex && "opacity-50")} />
                                </button>
                            ))
                        )}
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}
