"use client";

import React, { useState, useEffect, useMemo, useCallback } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import Link from "next/link";
import SearchBox, { generateRoverParams } from "./components/SearchBox";
import { motion, AnimatePresence } from "framer-motion";
import { clsx } from "clsx";
import SettingsModal from "./components/SettingsModal";
import { Shield, Lock, Plus, Cpu, Brain, Sparkles, ExternalLink, Settings, Grid, MoreVertical, Edit2, Trash2, ChevronLeft, ChevronRight } from "lucide-react";
import { API, APP } from "./config";
import { useTranslation } from "./lib/i18n";
import { loadSettings } from "./components/SettingsModal";

interface Shortcut {
  id: string;
  name?: string;
  url?: string;
  icon?: string;
  logo?: string;
  color?: string;
  isAddButton?: boolean;
}

// Normalize URL for consistent cache key
function normalizeUrl(url: string): string {
  try {
    const u = new URL(url);
    return u.origin.replace(/\/$/, '').toLowerCase();
  } catch {
    return url.toLowerCase();
  }
}

function raceHomepageIcons(hostname: string): Promise<string> {
  const providers = [
    `https://www.google.com/s2/favicons?domain=${hostname}&sz=128`,
    `https://icon.horse/icon/${hostname}`,
    `https://favicon.im/${hostname}`,
  ];
  const fallback = `https://${hostname}/favicon.ico`;

  return new Promise<string>((resolve) => {
    let resolved = false;
    const cleanup = () => { imgs.forEach(i => { i.onload = null; i.onerror = null; i.src = ""; }); };

    const imgs = providers.map((url) => {
      const img = document.createElement("img");
      img.onload = () => {
        if (!resolved) { resolved = true; cleanup(); resolve(url); }
      };
      img.onerror = () => {};
      img.src = url;
      return img;
    });

    let errors = 0;
    imgs.forEach((img) => {
      img.onerror = () => {
        errors++;
        if (errors >= providers.length && !resolved) {
          resolved = true;
          cleanup();
          resolve(fallback);
        }
      };
    });
  });
}

function ShortcutFavicon({ sc, onInfoFound }: { sc: Shortcut; onInfoFound?: (color: string | null, logo: string | null) => void }) {
  const [src, setSrc] = React.useState<string>("");
  const [failed, setFailed] = React.useState(false);
  const [isLoaded, setIsLoaded] = React.useState(false);

  useEffect(() => {
    if (sc.id === 'heuronic') { 
      setSrc("/corporation-logo.png");
      onInfoFound?.("#3b82f6", "/corporation-logo.png"); 
      return; 
    }
    if (sc.id === 'commandra') { 
      setSrc("/commandra-logo.png");
      onInfoFound?.("#a855f7", "/commandra-logo.png"); 
      return; 
    }

    if (!sc.url) return;

    const normalizedUrl = normalizeUrl(sc.url);
    const hostname = new URL(sc.url).hostname;
    const cacheKey = `favicon_${normalizedUrl}`;
    const colorKey = `favicon_color_${normalizedUrl}`;
    let cancelled = false;

    // 1. INSTANT: localStorage cache
    try {
      const cached = localStorage.getItem(cacheKey);
      const cachedColor = localStorage.getItem(colorKey);
      if (cached) {
        setSrc(cached);
        if (cachedColor) onInfoFound?.(cachedColor, cached);
        return () => { cancelled = true; };
      }
    } catch {}

    // 2. RACE: HEAD request to find fastest provider
    const fallback = `https://${hostname}/favicon.ico`;

    raceHomepageIcons(hostname)
      .then(winner => {
        if (cancelled) return;
        setSrc(winner);
        try {
          localStorage.setItem(cacheKey, winner);
        } catch {}
      })
      .catch(() => {
        if (cancelled) return;
        if (!src) setSrc(fallback);
      });

    // 3. BACKGROUND: Fetch color from backend
    fetch(`${API.faviconColor}?url=${encodeURIComponent(normalizedUrl)}`)
      .then(res => res.ok ? res.json() : null)
      .then(data => {
        if (cancelled || !data) return;
        if (data.color) {
          onInfoFound?.(data.color, data.url || null);
          try {
            localStorage.setItem(colorKey, data.color);
          } catch {}
        }
        if (data.url && !src.includes('proxy=true')) {
          setSrc(data.url);
          try {
            localStorage.setItem(cacheKey, data.url);
          } catch {}
        }
      })
      .catch(() => {});

    return () => { cancelled = true; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc.url, sc.id, onInfoFound]);

  const handleError = () => {
    if (src.includes('proxy=true') || src.includes('favicon.im') || src.includes('icon.horse') || src.includes('google.com/s2')) {
      if (sc.url) {
        const fallback = `https://${new URL(sc.url).hostname}/favicon.ico`;
        setSrc(fallback);
      } else {
        setFailed(true);
      }
      return;
    }
    if (src) {
      const proxySrc = `${API.favicon}?url=${encodeURIComponent(src)}&proxy=true`;
      setSrc(proxySrc);
    } else {
      setFailed(true);
    }
  };

  const handleLoad = () => {
    setIsLoaded(true);
  };

  return (
    <div className="relative w-full h-full flex items-center justify-center">
      {(!isLoaded || failed || !src) && (
        <span className="absolute text-sm sm:text-base font-bold text-gray-400">
          {(sc.name || '?').charAt(0).toUpperCase()}
        </span>
      )}
      
      {src && !failed && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={src}
          alt=""
          className={clsx(
            "relative z-10 w-full h-full object-contain p-2 transition-opacity duration-200",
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

const IconMapping: Record<string, React.ElementType> = {
  Cpu,
  Brain
};

const ShortcutItem = React.memo(function ShortcutItem({ item, menuOpenId, setMenuOpenId, openEditModal, handleDeleteShortcut, handleUpdateShortcut, t }: { 
  item: Shortcut; 
  menuOpenId: string | null; 
  setMenuOpenId: (id: string | null) => void;
  openEditModal: (sc: Shortcut) => void;
  handleDeleteShortcut: (id: string) => void;
  handleUpdateShortcut: (id: string, updates: Partial<Shortcut>) => void;
  t: (key: string) => string;
}) {
  const [cardColor, setCardColor] = useState<string | null>(item.color || null);
  const isOpen = menuOpenId === item.id;
  const IconComponent = item.icon ? IconMapping[item.icon] : ExternalLink;

  const handleInfoFound = (color: string | null, logo: string | null) => {
    if (color) {
      setCardColor(color);
    }
    
    // Persist to central state if it's new info
    const isNewColor = color && color !== item.color;
    const isNewLogo = logo && logo !== item.logo;

    if (isNewColor || isNewLogo) {
      handleUpdateShortcut(item.id, {
        ...(isNewColor ? { color } : {}),
        ...(isNewLogo ? { logo } : {})
      });
    }
  };

  return (
    <motion.div
      key={item.id}
      className="relative group flex flex-col items-center gap-2 w-11 sm:w-16"
    >
      <a
        href={item.url}
        target="_blank"
        rel="noopener noreferrer"
        className="flex flex-col items-center gap-2 w-full"
      >
        <div 
          className={clsx(
            "shortcut-container w-11 h-11 sm:w-12 sm:h-12 rounded-xl sm:rounded-2xl flex items-center justify-center shadow-lg group-hover:scale-110 overflow-hidden border border-white/10"
          )}
          style={{ 
            backgroundColor: cardColor 
                ? `color-mix(in srgb, ${cardColor}, transparent calc(100% - var(--shortcut-opacity)))` 
                : 'rgba(128, 128, 128, 0.05)'
          } as React.CSSProperties}
        >
          {item.id === 'heuronic' ? (
            <div className="w-full h-full p-0">
              <Image 
                src="/corporation-logo.png" 
                alt={item.name || ""} 
                width={48} 
                height={48} 
                className="w-full h-full object-cover" 
                unoptimized
              />
            </div>
          ) : item.id === 'commandra' ? (
            <div className="w-full h-full p-0">
              <Image 
                src="/commandra-logo.png" 
                alt={item.name || ""} 
                width={48} 
                height={48} 
                className="w-full h-full object-cover" 
                unoptimized
              />
            </div>
          ) : (item.logo || item.url) ? (
            <ShortcutFavicon sc={item} onInfoFound={handleInfoFound} />
          ) : item.icon && IconMapping[item.icon] ? (
            React.createElement(IconMapping[item.icon], { className: "w-4 h-4 sm:w-5 sm:h-5 text-white" })
          ) : item.url && !item.name ? (
            <IconComponent className="w-4 h-4 sm:w-5 sm:h-5 text-white" />
          ) : item.name ? (
            <span className="text-sm sm:text-base font-bold text-gray-400 group-hover:text-white transition-colors">
              {item.name.charAt(0).toUpperCase()}
            </span>
          ) : (
            <ExternalLink className="w-4 h-4 sm:w-5 sm:h-5 text-white" />
          )}
        </div>
        <span className="text-[10px] font-medium text-gray-400 group-hover:text-white transition-colors truncate w-full text-center">
          {item.name}
        </span>
      </a>

      <button
        onClick={(e: React.MouseEvent) => {
          e.stopPropagation();
          e.preventDefault();
          setMenuOpenId(isOpen ? null : item.id);
        }}
        className={clsx(
          "absolute -top-1 -right-1 p-1.5 rounded-full bg-[#202124] border border-white/10 text-gray-400 hover:text-white shadow-xl transition-all z-20",
          isOpen ? "opacity-100 scale-100" : "opacity-0 scale-75 group-hover:opacity-100 group-hover:scale-100"
        )}
      >
        <MoreVertical className="w-3 h-3" />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, scale: 0.9, y: 5 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.9, y: 5 }}
            className="absolute top-10 right-0 min-w-[140px] bg-[#202124] border border-white/10 rounded-xl shadow-2xl py-1.5 z-30 overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => openEditModal(item)}
              className="w-full px-4 py-2 text-left text-[11px] font-bold uppercase tracking-wider text-gray-400 hover:text-white hover:bg-white/5 flex items-center gap-2 transition-colors"
            >
              <Edit2 className="w-3 h-3" /> {t("edit_shortcut")}
            </button>
            <button
              onClick={() => handleDeleteShortcut(item.id)}
              className="w-full px-4 py-2 text-left text-[11px] font-bold uppercase tracking-wider text-red-400 hover:text-red-300 hover:bg-red-500/10 flex items-center gap-2 transition-colors"
            >
              <Trash2 className="w-3 h-3" /> {t("delete_label")}
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
});

// News Section Component - Fetches from Vertex API
function NewsSection() {
  const { t, lang } = useTranslation();
  const [news, setNews] = useState<Array<{
    id: string;
    publishedAt: string;
    imageUrl: string;
    translations: Record<string, { title: string; summary?: string; content?: string }>;
    references?: string[];
    cover?: Record<string, string>;
  }>>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    const s = loadSettings();
    setEnabled(s.enableNews ?? false);
    const handler = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (detail) setEnabled(detail.enableNews ?? false);
    };
    window.addEventListener('rover-settings-changed', handler);
    return () => window.removeEventListener('rover-settings-changed', handler);
  }, []);

  const fetchNews = useCallback(async () => {
    if (!enabled) return;
    console.log('[NEWS] Starting fetch...');
    try {
      // 1. Get signed URL for news JSON via Rover proxy
      console.log('[NEWS] Fetching signed URL via proxy...');
      const vertexApiUrl = 'https://europe-west1-vertex-ai-1618.cloudfunctions.net/getNewsCacheUrl';
      const response = await fetch(`${API.fetch}?url=${encodeURIComponent(vertexApiUrl)}`);
      
      console.log('[NEWS] Proxy response:', response.ok, response.status);
      if (!response.ok) throw new Error('Proxy Error');
      
      const proxyText = await response.text();
      console.log('[NEWS] Proxy returned:', proxyText.substring(0, 200));
      
      // Parse the proxied response
      const jsonResponse = JSON.parse(proxyText);
      const signedUrl = jsonResponse.result?.signedUrl;
      console.log('[NEWS] Got signed URL:', signedUrl);
      
      if (!signedUrl) throw new Error('No signed URL');

      // 2. Fetch news data via proxy
      console.log('[NEWS] Fetching news data via proxy...');
      const newsResponse = await fetch(`${API.fetch}?url=${encodeURIComponent(signedUrl)}`);
      console.log('[NEWS] News data response:', newsResponse.ok, newsResponse.status);
      if (!newsResponse.ok) throw new Error('Failed to fetch news');
      
      const articles = await newsResponse.json();
      console.log('[NEWS] Got articles:', articles.length);
      
      // 3. Sort by date and get images
      const sorted = articles.sort((a: { publishedAt: string }, b: { publishedAt: string }) => 
        new Date(b.publishedAt).getTime() - new Date(a.publishedAt).getTime()
      );

      // 4. Fetch images for each article via proxy
      console.log('[NEWS] Fetching images via proxy...');
      const withImages = await Promise.all(sorted.map(async (article: { cover?: Record<string, string>; [key: string]: unknown }) => {
        const coverPath = article.cover?.[lang] || article.cover?.['en'] || article.cover?.[Object.keys(article.cover)[0]];
        let imageUrl = '/rover-logo.png';
        
        if (coverPath) {
          try {
            const imgApiUrl = 'https://europe-west1-vertex-ai-1618.cloudfunctions.net/getCoverDownloadUrl';
            const imgResponse = await fetch(`${API.fetch}?url=${encodeURIComponent(imgApiUrl)}`);
            
            if (imgResponse.ok) {
              const imgText = await imgResponse.text();
              const imgJson = JSON.parse(imgText);
              imageUrl = imgJson.result?.signedUrl || imageUrl;
            }
          } catch (e) {
            console.warn('[NEWS] Image fetch failed', e);
          }
        }
        
        return { ...article, imageUrl };
      }));

      console.log('[NEWS] Setting news state with', withImages.length, 'articles');
      setNews(withImages);
      setLoading(false);
      console.log('[NEWS] Done!');
    } catch (error) {
      console.error('[NEWS] Fetch failed:', error);
      setLoading(false);
    }
  }, [lang, enabled]);

  useEffect(() => {
    if (enabled) {
      setLoading(true);
      fetchNews();
    }
  }, [fetchNews, enabled]);

  if (!enabled) return null;

  if (loading) {
    return (
      <div className="w-full max-w-2xl mt-12 text-center">
        <div className="text-gray-400">{t("news_loading")}</div>
      </div>
    );
  }

  if (news.length === 0) return null;

  return (
    <div className="w-full max-w-2xl mt-12">
      <h2 className="text-2xl sm:text-3xl font-bold text-white mb-6 text-center">
        {t("news_title")}
      </h2>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {news.map((article) => {
          const content = article.translations[lang] || article.translations['en'];
          if (!content) return null;

          const date = new Date(article.publishedAt).toLocaleDateString(lang, {
            year: 'numeric',
            month: 'long',
            day: 'numeric'
          });

          const isExpanded = expandedId === article.id;
          const summary = content.summary || (content.content ? content.content.substring(0, 100) + '...' : '');

          return (
            <div
              key={article.id}
              onClick={() => setExpandedId(isExpanded ? null : article.id)}
              className="group cursor-pointer rounded-2xl bg-white/5 border border-white/10 hover:bg-white/10 hover:border-white/20 transition-all overflow-hidden"
            >
              {article.imageUrl && (
                <div className="w-full h-32 sm:h-40 overflow-hidden">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={article.imageUrl}
                    alt={content.title}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                    onError={(e) => { (e.target as HTMLImageElement).src = '/rover-logo.png'; }}
                  />
                </div>
              )}
              <div className="p-4">
                <div className="text-[10px] text-gray-500 mb-2">{date}</div>
                <h3 className="text-sm font-bold text-white group-hover:text-blue-400 transition-colors mb-2 line-clamp-2">
                  {content.title}
                </h3>
                {!isExpanded ? (
                  <p className="text-xs text-gray-400 line-clamp-2">{summary}</p>
                ) : (
                  <div className="text-xs text-gray-300 space-y-2">
                    <p className="whitespace-pre-line">{content.content || summary}</p>
                    {article.references && article.references.length > 0 && (
                      <a
                        href={article.references[0]}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="inline-block mt-2 px-3 py-1 text-[10px] font-bold uppercase tracking-wider bg-blue-600/20 hover:bg-blue-600/30 text-blue-400 rounded-lg transition-colors"
                      >
                        {t("read_more")} →
                      </a>
                    )}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Home() {
  const { t } = useTranslation();
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isAppsOpen, setIsAppsOpen] = useState(false);

  const [homeQuery, setHomeQuery] = useState("");
  const router = useRouter();
  const [enableSlidingBar, setEnableSlidingBar] = useState(false);
  const [enableHomeSearchButtons, setEnableHomeSearchButtons] = useState(false);
  const [enableGlowEffect, setEnableGlowEffect] = useState(false);

  useEffect(() => {
    const s = loadSettings();
    setEnableSlidingBar(s.enableSlidingBar ?? false);
    setEnableHomeSearchButtons(s.enableHomeSearchButtons ?? false);
    setEnableGlowEffect(s.enableGlowEffect ?? false);
    const handler = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (detail) {
        setEnableSlidingBar(detail.enableSlidingBar ?? false);
        setEnableHomeSearchButtons(detail.enableHomeSearchButtons ?? false);
        setEnableGlowEffect(detail.enableGlowEffect ?? false);
      }
    };
    window.addEventListener('rover-settings-changed', handler);
    return () => window.removeEventListener('rover-settings-changed', handler);
  }, []);

  // Load shortcuts from localStorage directly
  const defaultShortcuts = useMemo(() => [
    { id: "heuronic", name: "Heuronic", url: "https://heuronic.co", logo: "/corporation-logo.png" },
    { id: "commandra", name: "Commandra", url: "https://commandra.net", logo: "/commandra-logo.png" },
  ], []);
  const [shortcuts, setShortcuts] = useState<Shortcut[]>(defaultShortcuts);
  const [isAddingShortcut, setIsAddingShortcut] = useState(false);
  const [editingShortcutId, setEditingShortcutId] = useState<string | null>(null);
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [newShortcutName, setNewShortcutName] = useState("");
  const [newShortcutUrl, setNewShortcutUrl] = useState("");
  const [currentPage, setCurrentPage] = useState(0);

  useEffect(() => {
    try {
      const saved = localStorage.getItem("rover_shortcuts");
      if (saved) {
        setShortcuts(JSON.parse(saved));
      } else {
        localStorage.setItem("rover_shortcuts", JSON.stringify(defaultShortcuts));
        setShortcuts(defaultShortcuts);
      }
    } catch { }

    const handleClickOutside = () => {
      setMenuOpenId(null);
      setIsAppsOpen(false);
    };
    window.addEventListener('click', handleClickOutside);
    return () => window.removeEventListener('click', handleClickOutside);
  }, [defaultShortcuts]);

  const handleAddShortcut = () => {
    if (!newShortcutName.trim() || !newShortcutUrl.trim()) return;
    const url = newShortcutUrl.startsWith('http') ? newShortcutUrl : `https://${newShortcutUrl}`;

    let updated;
    if (editingShortcutId) {
      updated = shortcuts.map(sc =>
        sc.id === editingShortcutId
          ? { ...sc, name: newShortcutName.trim(), url }
          : sc
      );
    } else {
      const newShortcut = {
        id: Date.now().toString(),
        name: newShortcutName.trim(),
        url,
        color: "from-gray-600 to-gray-400"
      };
      updated = [...shortcuts, newShortcut];
    }

    setShortcuts(updated);
    localStorage.setItem("rover_shortcuts", JSON.stringify(updated));
    setIsAddingShortcut(false);
    setEditingShortcutId(null);
    setNewShortcutName("");
    setNewShortcutUrl("");
  };

  const handleUpdateShortcut = useCallback((id: string, updates: Partial<Shortcut>) => {
    setShortcuts(prev => {
      const updated = prev.map(sc => sc.id === id ? { ...sc, ...updates } : sc);
      localStorage.setItem("rover_shortcuts", JSON.stringify(updated));
      return updated;
    });
  }, []);

  const handleDeleteShortcut = (id: string) => {
    const updated = shortcuts.filter(sc => sc.id !== id);
    setShortcuts(updated);
    localStorage.setItem("rover_shortcuts", JSON.stringify(updated));
    setMenuOpenId(null);
  };

  const openEditModal = (sc: Shortcut) => {
    setEditingShortcutId(sc.id);
    setNewShortcutName(sc.name || "");
    setNewShortcutUrl(sc.url || "");
    setIsAddingShortcut(true);
    setMenuOpenId(null);
  };


  return (
    <main className="flex min-h-[100dvh] flex-col items-center justify-center p-4 bg-[#171717] text-white relative overflow-hidden font-sans">
      {/* Premium Glow Background */}
      {enableGlowEffect && (
        <>
          <div className="desktop-glow-1 absolute top-[-20%] left-[-10%] w-[60%] h-[60%] bg-blue-600/5 blur-[120px] rounded-full transition-colors duration-700" />
          <div className="desktop-glow-2 absolute bottom-[-20%] right-[-10%] w-[60%] h-[60%] bg-cyan-600/5 blur-[120px] rounded-full transition-colors duration-700" />
        </>
      )}

      <SettingsModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />

      {/* Top-right header: Settings, Apps, User */}
      <div className="absolute top-6 right-6 sm:top-8 sm:right-10 flex items-center gap-2 sm:gap-3 text-gray-400 z-20">
        <button className="p-2 hover:bg-white/10 rounded-full transition-colors shrink-0" onClick={() => setIsSettingsOpen(true)}>
          <Settings className="w-5 h-5" />
        </button>
        <div className="relative shrink-0">
          <button
            className="p-2 hover:bg-white/10 rounded-full transition-colors flex items-center justify-center"
            onClick={(e: React.MouseEvent) => { e.stopPropagation(); setIsAppsOpen(!isAppsOpen); }}
          >
            <Grid className="w-5 h-5 pointer-events-none" />
          </button>
          <AnimatePresence>
            {isAppsOpen && (
              <motion.div
                initial={{ opacity: 0, scale: 0.95, y: 10 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95, y: 10 }}
                transition={{ duration: 0.15 }}
                className="absolute top-12 right-0 w-[240px] sm:w-[300px] bg-[#202124] border border-white/10 rounded-2xl shadow-2xl p-4 grid grid-cols-3 gap-2 z-50 origin-top-right"
                onClick={(e: React.MouseEvent) => e.stopPropagation()}
              >
                <a href="https://heuronic.co" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                  <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                    <Image src="/corporation-logo.png" alt="Heuronic" width={40} height={40} className="w-full h-full object-cover" unoptimized />
                  </div>
                  <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Heuronic</span>
                </a>
                <a href="https://commandra.net" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                  <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                    <Image src="/commandra-logo.png" alt="Commandra" width={40} height={40} className="w-full h-full object-cover" unoptimized />
                  </div>
                  <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Commandra</span>
                </a>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      <motion.div
        initial={{ opacity: 1, scale: 1 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.5 }}
        className="flex flex-col items-center gap-4 sm:gap-8 w-full max-w-2xl relative z-10"
      >
        <div className="flex flex-col items-center gap-4">
          <Link
            href="/"
            className="hover:scale-105 transition-transform cursor-pointer"
            onClick={() => {
              // Ensure we blur so the autoFocus'd search box on refresh/nav doesn't show history
              if (typeof document !== 'undefined' && document.activeElement instanceof HTMLElement) {
                document.activeElement.blur();
              }
            }}
          >
            <h1 className="rover-text text-6xl sm:text-8xl font-black tracking-tighter drop-shadow-[0_0_35px_rgba(59,130,246,0.3)] py-3 flex items-center gap-5">
              <Image src="/rover-logo.png" alt="" width={96} height={96} className="w-16 h-16 sm:w-24 sm:h-24 object-contain" unoptimized />
              {APP.name}
            </h1>
          </Link>
          {enableSlidingBar && (
          <div className="h-1.5 w-36 bg-blue-500/20 rounded-full overflow-hidden">
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: "200%" }}
              transition={{ duration: 4.5, repeat: Infinity, ease: "linear" }}
              className="h-full w-1/2 bg-blue-500 shadow-[0_0_15px_rgba(59,130,246,1)]"
            />
          </div>
          )}
        </div>

        <div className="w-full max-w-2xl flex flex-col items-center gap-4 sm:gap-8">
          <SearchBox autoFocus className="w-full shadow-2xl shadow-blue-500/10" onChange={setHomeQuery} />
        </div>

        {enableHomeSearchButtons && (
        <div className="hidden sm:flex gap-2 sm:gap-4 items-center">
          <button
            onClick={() => {
              if (homeQuery.trim()) {
                const params = generateRoverParams(homeQuery.trim());
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}${params}`);
              }
            }}
            className="group px-3 sm:px-8 py-3 rounded-2xl bg-white/5 border border-white/10 hover:bg-white/10 hover:border-white/20 transition-all text-[10px] sm:text-xs font-bold uppercase tracking-widest text-gray-400 hover:text-white whitespace-nowrap"
          >
            {APP.name} {t("search")}
          </button>
          <button
            onClick={() => {
              if (homeQuery.trim()) {
                const params = generateRoverParams(homeQuery.trim());
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}&tab=ai${params}`);
              }
            }}
            className="group flex items-center justify-center gap-2 px-3 sm:px-8 py-3 rounded-2xl bg-purple-600/10 border border-purple-500/20 hover:bg-purple-600/20 hover:border-purple-500/30 transition-all text-[10px] sm:text-xs font-bold uppercase tracking-widest text-purple-400 hover:text-purple-300 whitespace-nowrap"
          >
            <Sparkles className="w-3 h-3 sm:w-4 sm:h-4" /> {t("ai_mode")}
          </button>
          <button
            onClick={async () => {
              if (!homeQuery.trim()) return;
              const params = generateRoverParams(homeQuery.trim());
              try {
                const res = await fetch(`${API.search}?q=${encodeURIComponent(homeQuery.trim())}`);
                const data = await res.json();
                if (data.results?.[0]?.url) window.location.href = data.results[0].url;
                else router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}${params}`);
              } catch {
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}${params}`);
              }
            }}
            className="keep-blue group px-3 sm:px-8 py-3 rounded-2xl bg-blue-600/10 border border-blue-500/20 hover:bg-blue-600/20 hover:border-blue-500/30 transition-colors transition-shadow text-[10px] sm:text-xs font-bold uppercase tracking-widest text-blue-500 hover:text-blue-400 whitespace-nowrap"
          >
            {t("feeling_lucky")}
          </button>
        </div>
        )}

        {/* Shortcuts Section with Pagination */}
        <div className="w-full max-w-[340px] sm:max-w-[480px] mt-4 sm:mt-12 hidden sm:flex flex-col items-center gap-6" onClick={() => setMenuOpenId(null)}>
          <div className="relative w-full">
            <AnimatePresence mode="wait">
              <motion.div
                key={currentPage}
                className="w-full flex flex-wrap justify-center gap-4 sm:gap-6"
              >
                <AnimatePresence mode="popLayout">
                  {(() => {
                    const items = [...shortcuts];
                    // Items per page: 5 for mobile, 10 for desktop
                    const perPage = 10;

                    // Collect all items including the "Add" button
                    const allItems: Shortcut[] = [...items];
                    if (allItems.length < 100) { // arbitrary limit
                      allItems.push({ id: 'add-button-internal', isAddButton: true });
                    }

                    const start = currentPage * perPage;
                    const visibleItems = allItems.slice(start, start + perPage);

                    return visibleItems.map((sc: Shortcut) => {
                      if (sc.isAddButton) {
                        return (
                          <motion.button
                            key="add-button"
                            onClick={(e: React.MouseEvent) => { e.stopPropagation(); setIsAddingShortcut(true); }}
                            className="flex flex-col items-center gap-2 group w-11 sm:w-16"
                          >
                            <div className="w-11 h-11 sm:w-12 sm:h-12 rounded-xl sm:rounded-2xl bg-white/[0.03] border border-white/10 border-dashed flex items-center justify-center group-hover:bg-white/[0.08] group-hover:border-white/30 transition-all duration-300">
                              <Plus className="w-5 h-5 sm:w-5 sm:h-5 text-gray-500 group-hover:text-white" />
                            </div>
                            <span className="text-[10px] font-medium text-gray-500 group-hover:text-gray-300 transition-colors truncate w-full text-center">
                              {t("add_label")}
                            </span>
                          </motion.button>
                        );
                      }

                      return (
                        <ShortcutItem 
                          key={sc.id} 
                          item={sc} 
                          menuOpenId={menuOpenId}
                          setMenuOpenId={setMenuOpenId}
                          openEditModal={openEditModal}
                          handleDeleteShortcut={handleDeleteShortcut}
                          handleUpdateShortcut={handleUpdateShortcut}
                          t={t}
                        />
                      );
                    });
                  })()}
                </AnimatePresence>
              </motion.div>
            </AnimatePresence>
          </div>

          {/* Pagination Indicators */}
          {(() => {
            const itemsCount = shortcuts.length + 1;
            const perPage = 10;
            const totalPages = Math.ceil(itemsCount / perPage);

            if (totalPages <= 1) return null;

            return (
              <div className="flex items-center gap-4">
                <button
                  onClick={() => setCurrentPage((p: number) => Math.max(0, p - 1))}
                  disabled={currentPage === 0}
                  className="p-1 text-gray-600 hover:text-white disabled:opacity-20 transition-colors"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <div className="flex gap-2">
                  {Array.from({ length: totalPages }).map((_, i) => (
                    <div
                      key={i}
                      className={clsx(
                        "h-1.5 rounded-full transition-all duration-300",
                        currentPage === i ? "w-4 bg-blue-500" : "w-1.5 bg-white/10 cursor-pointer hover:bg-white/30"
                      )}
                      onClick={() => setCurrentPage(i)}
                    />
                  ))}
                </div>
                <button
                  onClick={() => setCurrentPage((p: number) => Math.min(totalPages - 1, p + 1))}
                  disabled={currentPage === totalPages - 1}
                  className="p-1 text-gray-600 hover:text-white disabled:opacity-20 transition-colors"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            );
          })()}
        </div>

        {/* News Section - Vertex API Integration */}
        <NewsSection />
      </motion.div>

      {/* Footer */}
      <footer className="absolute bottom-10 py-6 px-10 w-full flex flex-col md:flex-row justify-between items-center gap-6 border-t border-white/5 text-[10px] font-black text-gray-500 tracking-[0.3em] uppercase">
        <div className="flex flex-wrap justify-center md:justify-start gap-4 md:gap-10">
          <Link href="/privacy" className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2">
            <Lock className="hidden sm:block w-3 h-3" /> {t("privacy_label")}
          </Link>
          <Link href="/terms" className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2">
            <Shield className="hidden sm:block w-3 h-3" /> {t("terms_label")}
          </Link>
          <Link href="/developers" className="cursor-pointer hover:text-blue-500 transition-colors hidden sm:flex items-center gap-2">
            <Cpu className="hidden sm:block w-3 h-3" /> {t("developers")}
          </Link>
          <span className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2" onClick={() => setIsSettingsOpen(true)}>
            {t("settings")}
          </span>
        </div>
        <div className="hidden md:flex items-center gap-6">
          <span className="text-gray-700 font-bold" lang="en">{APP.company1.toUpperCase()}</span>
          <div className="h-0.5 w-4 bg-blue-500/20 rounded-full" />
          <span className="text-gray-700 font-bold" lang="en">{APP.name.toUpperCase()}</span>
        </div>
      </footer>



      {/* Add Shortcut Modal */}
      <AnimatePresence>
        {isAddingShortcut && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md"
            onClick={() => setIsAddingShortcut(false)}
          >
            <motion.div
              initial={{ scale: 0.9, y: 20 }}
              animate={{ scale: 1, y: 0 }}
              exit={{ scale: 0.9, y: 20 }}
              className="w-full max-w-sm bg-[#202124] border border-white/10 p-6 rounded-3xl shadow-2xl flex flex-col gap-4"
              onClick={(e) => e.stopPropagation()}
            >
              <h3 className="text-xl font-bold text-white mb-2">{editingShortcutId ? t("edit_shortcut_title") : t("add_shortcut_title")}</h3>
              <div className="flex flex-col gap-2">
                <label className="text-xs font-medium text-gray-400">{t("name_label")}</label>
                <input
                  type="text"
                  value={newShortcutName}
                  onChange={e => setNewShortcutName(e.target.value)}
                  placeholder={t("shortcut_placeholder_name")}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm text-white focus:outline-none focus:border-blue-500"
                />
              </div>
              <div className="flex flex-col gap-2">
                <label className="text-xs font-medium text-gray-400">URL</label>
                <input
                  type="text"
                  value={newShortcutUrl}
                  onChange={e => setNewShortcutUrl(e.target.value)}
                  placeholder={t("shortcut_placeholder_url")}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm text-white focus:outline-none focus:border-blue-500"
                />
              </div>
              <div className="flex justify-end gap-3 mt-4">
                <button
                  onClick={() => {
                    setIsAddingShortcut(false);
                    setEditingShortcutId(null);
                    setNewShortcutName("");
                    setNewShortcutUrl("");
                  }}
                  className="px-6 py-2.5 rounded-xl font-medium text-sm text-gray-400 hover:text-white transition-colors"
                >
                  {t("cancel")}
                </button>
                <button
                  onClick={handleAddShortcut}
                  disabled={!newShortcutName.trim() || !newShortcutUrl.trim()}
                  className="px-6 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:hover:bg-blue-600 text-white rounded-xl font-medium text-sm transition-all shadow-lg shadow-blue-600/20"
                >
                  {editingShortcutId ? t("save_label") : t("done_label")}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  );
}
