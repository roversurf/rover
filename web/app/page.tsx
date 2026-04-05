"use client";

import React, { useState, useEffect, useMemo } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import Link from "next/link";
import SearchBox from "./components/SearchBox";
import { motion, AnimatePresence } from "framer-motion";
import { clsx } from "clsx";
import SettingsModal from "./components/SettingsModal";
import { Shield, Lock, Plus, Cpu, Brain, Sparkles, ExternalLink, Settings, Grid, X, MoreVertical, Edit2, Trash2, ChevronLeft, ChevronRight } from "lucide-react";
import { API, API_BASE_URL, APP } from "./config";
import { useTranslation } from "./lib/i18n";

export default function Home() {
  const { t } = useTranslation();
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isAppsOpen, setIsAppsOpen] = useState(false);
  const [activeInfo, setActiveInfo] = useState<"privacy" | "terms" | null>(null);
  const [homeQuery, setHomeQuery] = useState("");
  const router = useRouter();

  // Load shortcuts from localStorage directly
  const defaultShortcuts = useMemo(() => [
    { id: "vertex", name: "Vertex", url: "https://vertexishere.com", logo: "/vertex-logo.png" },
    { id: "cortex", name: "Cortex", url: "https://cortexishere.com", logo: "/cortex-logo.png" },
  ], []);
  interface Shortcut {
    id: string;
    name?: string;
    url?: string;
    icon?: string;
    logo?: string;
    color?: string;
    isAddButton?: boolean;
  }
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

    const handleClickOutside = () => setMenuOpenId(null);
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

  const IconMapping: Record<string, React.ElementType> = {
    Cpu,
    Brain
  };

  return (
    <main className="flex min-h-[100dvh] flex-col items-center justify-center p-4 bg-[#171717] text-white relative overflow-hidden font-sans">
      {/* Premium Glow Background */}
      <div className="absolute top-[-20%] left-[-10%] w-[60%] h-[60%] bg-blue-600/5 blur-[120px] rounded-full" />
      <div className="absolute bottom-[-20%] right-[-10%] w-[60%] h-[60%] bg-cyan-600/5 blur-[120px] rounded-full" />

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
                <a href="https://vertexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                  <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                    <Image src="/vertex-logo.png" alt="Vertex" width={40} height={40} className="w-full h-full object-cover" unoptimized />
                  </div>
                  <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Vertex</span>
                </a>
                <a href="https://cortexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                  <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                    <Image src="/cortex-logo.png" alt="Cortex" width={40} height={40} className="w-full h-full object-cover" unoptimized />
                  </div>
                  <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Cortex</span>
                </a>
                <a href="https://allyishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                  <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                    <Image src="/ally-logo.png" alt="Ally" width={40} height={40} className="w-full h-full object-cover" />
                  </div>
                  <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Ally</span>
                </a>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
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
            <h1 className="text-6xl sm:text-8xl font-black tracking-tighter text-blue-500 drop-shadow-[0_0_35px_rgba(59,130,246,0.3)] py-3">
              {APP.name}
            </h1>
          </Link>
          <div className="h-1.5 w-36 bg-blue-500/20 rounded-full overflow-hidden">
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: "200%" }}
              transition={{ duration: 4.5, repeat: Infinity, ease: "linear" }}
              className="h-full w-1/2 bg-blue-500 shadow-[0_0_15px_rgba(59,130,246,1)]"
            />
          </div>
        </div>

        <div className="w-full max-w-2xl flex flex-col items-center gap-4 sm:gap-8">
          <SearchBox autoFocus className="w-full shadow-2xl shadow-blue-500/10" onChange={setHomeQuery} />
        </div>

        <div className="flex gap-2 sm:gap-4 items-center">
          <button
            onClick={() => {
              if (homeQuery.trim()) {
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}`);
              }
            }}
            className="group px-3 sm:px-8 py-3 rounded-2xl bg-white/5 border border-white/10 hover:bg-white/10 hover:border-white/20 transition-all text-[10px] sm:text-xs font-bold uppercase tracking-widest text-gray-400 hover:text-white whitespace-nowrap"
          >
            {APP.name} {t("search")}
          </button>
          <button
            onClick={() => {
              if (homeQuery.trim()) {
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}&tab=ai`);
              }
            }}
            className="group flex items-center justify-center gap-2 px-3 sm:px-8 py-3 rounded-2xl bg-purple-600/10 border border-purple-500/20 hover:bg-purple-600/20 hover:border-purple-500/30 transition-all text-[10px] sm:text-xs font-bold uppercase tracking-widest text-purple-400 hover:text-purple-300 whitespace-nowrap"
          >
            <Sparkles className="w-3 h-3 sm:w-4 sm:h-4" /> {t("ai_mode")}
          </button>
          <button
            onClick={async () => {
              if (!homeQuery.trim()) return;
              try {
                const res = await fetch(`${API.search}?q=${encodeURIComponent(homeQuery.trim())}`);
                const data = await res.json();
                if (data.results?.[0]?.url) window.location.href = data.results[0].url;
                else router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}`);
              } catch {
                router.push(`/search?q=${encodeURIComponent(homeQuery.trim())}`);
              }
            }}
            className="group px-3 sm:px-8 py-3 rounded-2xl bg-blue-600/10 border border-blue-500/20 hover:bg-blue-600/20 hover:border-blue-500/30 transition-all text-[10px] sm:text-xs font-bold uppercase tracking-widest text-blue-500 hover:text-blue-400 whitespace-nowrap"
          >
            {t("feeling_lucky")}
          </button>
        </div>

        {/* Shortcuts Section with Pagination */}
        <div className="w-full max-w-[340px] sm:max-w-[480px] mt-4 sm:mt-12 flex flex-col items-center gap-6" onClick={() => setMenuOpenId(null)}>
          <div className="relative w-full">
            <AnimatePresence mode="wait">
              <motion.div
                key={currentPage}
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.98 }}
                transition={{ duration: 0.15 }}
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
                            layout
                            key="add-button"
                            initial={{ opacity: 0, scale: 0.9 }}
                            animate={{ opacity: 1, scale: 1 }}
                            transition={{ layout: { duration: 0.2 }, opacity: { duration: 0.15 }, scale: { duration: 0.15 } }}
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

                      const IconComponent = sc.icon ? IconMapping[sc.icon] : ExternalLink;
                      const isOpen = menuOpenId === sc.id;

                      return (
                        <motion.div
                          layout
                          key={sc.id}
                          initial={{ opacity: 0, scale: 0.9 }}
                          animate={{ opacity: 1, scale: 1 }}
                          exit={{ opacity: 0, scale: 0.9 }}
                          transition={{ layout: { duration: 0.2 }, opacity: { duration: 0.1 }, scale: { duration: 0.1 } }}
                          className="relative group flex flex-col items-center gap-2 w-11 sm:w-16"
                        >
                          <a
                            href={sc.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex flex-col items-center gap-2 w-full"
                          >
                            <div className={clsx(
                              "w-11 h-11 sm:w-12 sm:h-12 rounded-xl sm:rounded-2xl flex items-center justify-center shadow-lg group-hover:scale-110 transition-all duration-300 overflow-hidden bg-white/5 border border-white/10"
                            )}>
                              {(sc.id === 'vertex' || sc.id === 'cortex') ? (
                                <Image 
                                  src={sc.id === 'vertex' ? '/vertex-logo.png' : '/cortex-logo.png'} 
                                  alt={sc.name || ""} 
                                  width={48} 
                                  height={48} 
                                  className="w-full h-full object-cover" 
                                  unoptimized
                                />
                              ) : (sc.logo || sc.url) ? (
                                <Image 
                                  src={sc.logo ? sc.logo : `${API_BASE_URL}/favicon?url=${encodeURIComponent(sc.url || '')}`} 
                                  alt={sc.name || ""} 
                                  width={48} 
                                  height={48} 
                                  className="w-full h-full object-contain p-2" 
                                  unoptimized
                                />
                              ) : sc.icon && IconMapping[sc.icon] ? (
                                React.createElement(IconMapping[sc.icon], { className: "w-4 h-4 sm:w-5 sm:h-5 text-white" })
                              ) : sc.url && !sc.name ? (
                                <IconComponent className="w-4 h-4 sm:w-5 sm:h-5 text-white" />
                              ) : sc.name ? (
                                <span className="text-sm sm:text-base font-bold text-gray-400 group-hover:text-white transition-colors">
                                  {sc.name.charAt(0).toUpperCase()}
                                </span>
                              ) : (
                                <ExternalLink className="w-4 h-4 sm:w-5 sm:h-5 text-white" />
                              )}
                            </div>
                            <span className="text-[10px] font-medium text-gray-400 group-hover:text-white transition-colors truncate w-full text-center">
                              {sc.name}
                            </span>
                          </a>

                          <button
                            onClick={(e: React.MouseEvent) => {
                              e.stopPropagation();
                              e.preventDefault();
                              setMenuOpenId(isOpen ? null : sc.id);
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
                                  onClick={() => openEditModal(sc)}
                                  className="w-full px-4 py-2 text-left text-[11px] font-bold uppercase tracking-wider text-gray-400 hover:text-white hover:bg-white/5 flex items-center gap-2 transition-colors"
                                >
                                  <Edit2 className="w-3 h-3" /> {t("edit_shortcut")}
                                </button>
                                <button
                                  onClick={() => handleDeleteShortcut(sc.id)}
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
      </motion.div>

      {/* Footer */}
      <footer className="absolute bottom-10 py-6 px-10 w-full flex flex-col md:flex-row justify-between items-center gap-6 border-t border-white/5 text-[10px] font-black text-gray-600 tracking-[0.3em] uppercase">
        <div className="flex flex-wrap justify-center md:justify-start gap-4 md:gap-10">
          <span className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2" onClick={() => setActiveInfo('privacy')}>
            <Lock className="hidden sm:block w-3 h-3" /> {t("privacy_label")}
          </span>
          <span className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2" onClick={() => setActiveInfo('terms')}>
            <Shield className="hidden sm:block w-3 h-3" /> {t("terms_label")}
          </span>
          <Link href="/developers" className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2">
            <Cpu className="hidden sm:block w-3 h-3" /> {t("developers")}
          </Link>
          <span className="cursor-pointer hover:text-blue-500 transition-colors flex items-center gap-2" onClick={() => setIsSettingsOpen(true)}>
            {t("settings")}
          </span>
        </div>
        <div className="flex items-center gap-6">
          <span className="opacity-50">{APP.copyright}</span>
          <div className="h-0.5 w-4 bg-blue-500/20 rounded-full" />
          <span className="text-gray-700 font-bold">{APP.name.toUpperCase()}</span>
        </div>
      </footer>

      {/* Info Modals — styled to match Settings modal */}
      <AnimatePresence>
        {activeInfo && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
          >
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setActiveInfo(null)} />
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 20 }}
              className="relative bg-[#202124] border border-white/10 rounded-3xl w-full max-w-lg overflow-hidden shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Header — matches Settings */}
              <div className="flex items-center justify-between p-6 border-b border-white/5">
                <h2 className="text-xl font-medium text-white">
                  {activeInfo === 'privacy' ? t("privacy_policy_title") : t("terms_title")}
                </h2>
                <button onClick={() => setActiveInfo(null)} className="p-2 hover:bg-white/5 rounded-full transition-colors text-gray-400">
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* Content — matches Settings */}
              <div className="p-6 space-y-4">
                <div className="text-gray-400 text-sm leading-relaxed space-y-4 max-h-[350px] overflow-y-auto pr-2 font-medium">
                  <>
                    <p>{t("privacy_text_1", { name: APP.name })}</p>
                    <p>1. {t("privacy_text_2")}</p>
                    <p>2. {t("privacy_text_3")}</p>
                    <p>3. {t("privacy_text_4")}</p>
                    <p>{t("privacy_text_5")}</p>
                  </>
                </div>
              </div>

              {/* Footer — matches Settings */}
              <div className="p-6 bg-white/5 border-t border-white/5 flex justify-end">
                <button
                  onClick={() => setActiveInfo(null)}
                  className="px-6 py-2 rounded-xl text-sm font-medium bg-blue-600 text-white hover:bg-blue-500 shadow-lg shadow-blue-600/20 transition-all"
                >
                  {t("ok_button")}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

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
