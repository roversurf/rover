"use client";

import Link from "next/link";
import Image from "next/image";
import { useSearchParams } from "next/navigation";
import { Settings, Grid, Globe, Sparkles, Image as ImageIcon, Film, BookOpen, ShoppingBag } from "lucide-react";
import { clsx } from "clsx";
import SearchBox from "../../components/SearchBox";
import SettingsModal from "../../components/SettingsModal";
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../../lib/i18n";

export default function SearchHeader() {
    const { t } = useTranslation();
    const searchParams = useSearchParams();
    const q = searchParams.get("q") || "";
    const [isSettingsOpen, setIsSettingsOpen] = useState(false);
    const [isAppsOpen, setIsAppsOpen] = useState(false);

    const activeTab = searchParams.get("tab") || "all";

    const tabs = [
        { id: "ai", label: t("ai"), icon: Sparkles, path: `/search?q=${encodeURIComponent(q)}&tab=ai` },
        { id: "all", label: t("tab_all"), icon: Globe, path: `/search?q=${encodeURIComponent(q)}` },
        { id: "images", label: t("images"), icon: ImageIcon, path: `/search?q=${encodeURIComponent(q)}&tab=images` },
        { id: "videos", label: t("videos"), icon: Film, path: `/search?q=${encodeURIComponent(q)}&tab=videos` },
        { id: "news", label: t("news"), icon: BookOpen, path: `/search?q=${encodeURIComponent(q)}&tab=news` },
        { id: "shopping", label: t("shopping"), icon: ShoppingBag, path: `/search?q=${encodeURIComponent(q)}&tab=shopping` },
    ];

    return (
        <header className="sticky top-0 z-40 w-full bg-[#171717]/80 backdrop-blur-xl border-b border-white/5 h-auto min-h-[130px] sm:h-[180px] flex flex-col justify-end pb-3 sm:justify-center sm:pb-0 pt-8 sm:pt-0">
            <div className="flex flex-col gap-4 sm:gap-5 w-full max-w-[1700px] mx-auto">
                {/* Top row: Logo + Search + Actions */}
                <div className="flex flex-col sm:flex-row items-center gap-4 sm:gap-6 px-4 sm:px-8 xl:px-10 w-full">
                    <div className="flex items-center justify-between w-full sm:w-auto">
                        <Link
                            href="/"
                            className="flex items-center gap-3 text-3xl sm:text-[40px] font-black tracking-tighter rover-text shrink-0 hover:scale-105 transition-transform sm:mr-4"
                            onClick={() => {
                                // Ensure the search box focus doesn't interfere with navigation
                                if (typeof document !== 'undefined' && document.activeElement instanceof HTMLElement) {
                                    document.activeElement.blur();
                                }
                            }}
                        >
                            <Image src="/rover-logo.png" alt="" width={40} height={40} className="w-8 h-8 sm:w-10 sm:h-10 object-contain" unoptimized />
                            Rover
                        </Link>

                        {/* Mobile: Settings + Apps buttons */}
                        <div className="flex sm:hidden items-center gap-1">
                            <button
                                className="p-2 hover:bg-white/10 rounded-full transition-colors text-gray-400 shrink-0"
                                onClick={() => setIsSettingsOpen(true)}
                            >
                                <Settings className="w-5 h-5" />
                            </button>
                            <div className="relative shrink-0">
                                <button
                                    className="p-2 hover:bg-white/10 rounded-full transition-colors flex items-center justify-center text-gray-400 shrink-0"
                                    onClick={(e) => { e.stopPropagation(); setIsAppsOpen(!isAppsOpen); }}
                                >
                                    <Grid className="w-5 h-5 pointer-events-none" />
                                </button>
                                <AnimatePresence>
                                    {isAppsOpen && (
                                        <>
                                            <div className="fixed inset-0 z-40" onClick={() => setIsAppsOpen(false)} />
                                            <motion.div
                                                initial={{ opacity: 0, scale: 0.95, y: 10 }}
                                                animate={{ opacity: 1, scale: 1, y: 0 }}
                                                exit={{ opacity: 0, scale: 0.95, y: 10 }}
                                                transition={{ duration: 0.15 }}
                                                className="absolute top-12 right-0 w-[240px] bg-[#202124] border border-white/10 rounded-2xl shadow-2xl p-4 grid grid-cols-3 gap-2 z-50 origin-top-right"
                                            >
                                                <a href="https://vertexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                                        <img src="/vertex-logo.png" alt="Vertex" className="w-full h-full object-cover" />
                                                    </div>
                                                    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Vertex</span>
                                                </a>
                                                <a href="https://cortexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                                        <img src="/cortex-logo.png" alt="Cortex" className="w-full h-full object-cover" />
                                                    </div>
                                                    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Cortex</span>
                                                </a>
                                                <a href="https://allyishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                                        <img src="/ally-logo.png" alt="Ally" className="w-full h-full object-cover" />
                                                    </div>
                                                    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Ally</span>
                                                </a>
                                            </motion.div>
                                        </>
                                    )}
                                </AnimatePresence>
                            </div>
                        </div>
                    </div>

                    <div className="w-full max-w-[700px]">
                        <SearchBox initialValue={q} className="w-full" />
                    </div>

                    <div className="hidden sm:flex items-center gap-3 ml-auto text-gray-400 shrink-0">
                        <button className="p-2 hover:bg-white/10 rounded-full transition-colors" onClick={() => setIsSettingsOpen(true)}>
                            <Settings className="w-5 h-5" />
                        </button>
                        <div className="relative">
                            <button
                                className="p-2 hover:bg-white/10 rounded-full transition-colors"
                                onClick={() => setIsAppsOpen(!isAppsOpen)}
                            >
                                <Grid className="w-5 h-5" />
                            </button>

                            <AnimatePresence>
                                {isAppsOpen && (
                                    <>
                                        <div className="fixed inset-0 z-40" onClick={() => setIsAppsOpen(false)} />
                                        <motion.div
                                            initial={{ opacity: 0, scale: 0.95, y: 10 }}
                                            animate={{ opacity: 1, scale: 1, y: 0 }}
                                            exit={{ opacity: 0, scale: 0.95, y: 10 }}
                                            transition={{ duration: 0.15 }}
                                            className="absolute top-12 right-0 w-[300px] bg-[#202124] border border-white/10 rounded-2xl shadow-2xl p-4 grid grid-cols-3 gap-2 z-50 origin-top-right"
                                        >
                                            <a href="https://vertexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                                    <img src="/vertex-logo.png" alt="Vertex" className="w-full h-full object-cover" />
                                                </div>
                                                <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Vertex</span>
                                            </a>
                                            <a href="https://cortexishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                                    <img src="/cortex-logo.png" alt="Cortex" className="w-full h-full object-cover" />
                                                </div>
                                                <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Cortex</span>
                                            </a>
                                            <a href="https://allyishere.com" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                                    <img src="/ally-logo.png" alt="Ally" className="w-full h-full object-cover" />
                                                </div>
                                                <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Ally</span>
                                            </a>
                                        </motion.div>
                                    </>
                                )}
                            </AnimatePresence>
                        </div>
                    </div>
                </div>

                {/* Tabs — horizontally scrollable on mobile */}
                <div className="flex items-center gap-2 px-4 sm:px-8 xl:px-10 text-[11px] font-bold uppercase tracking-[0.05em] w-full overflow-x-auto scrollbar-hide mt-2 pb-1 relative">
                    {tabs.map((tab) => (
                        <Link
                            key={tab.id}
                            href={tab.path}
                            scroll={false}
                            className={clsx(
                                "flex items-center gap-1.5 px-4 py-2.5 rounded-full transition-all whitespace-nowrap shrink-0 border border-white/10",
                                activeTab === tab.id
                                    ? "bg-blue-500/15 border-blue-500/40 text-blue-400"
                                    : "bg-[#202124]/40 backdrop-blur-md text-gray-400 hover:text-gray-200 hover:bg-[#303134]/60"
                            )}
                        >
                            <tab.icon className="w-3.5 h-3.5" />
                            {t(tab.id === "all" ? "tab_all" : tab.id)}
                        </Link>
                    ))}
                </div>
            </div>
            <SettingsModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
        </header>
    );
}
