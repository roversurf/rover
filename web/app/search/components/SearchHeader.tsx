"use client";

import Link from "next/link";
import Image from "next/image";
import { useSearchParams } from "next/navigation";
import { Settings, Grid, Globe, Sparkles, Image as ImageIcon, Film, BookOpen, ShoppingBag, MapPin } from "lucide-react";
import { clsx } from "clsx";
import SearchBox from "../../components/SearchBox";
import AccountButton from "../../components/AccountButton";
import SettingsModal from "../../components/SettingsModal";
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../../lib/i18n";
import { APP } from "../../config";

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
        { id: "maps", label: t("maps"), icon: MapPin, path: `/search?q=${encodeURIComponent(q)}&tab=maps` },
    ];

    return (
        <header className="sticky top-0 z-40 w-full bg-[#171717]/80 backdrop-blur-xl border-b border-white/5 flex flex-col">
            <div className="flex flex-col w-full max-w-[1700px] mx-auto pt-8 sm:pt-6">
                {/* Top row: Logo + Search + Actions */}
                <div className="flex flex-col sm:flex-row items-center gap-4 sm:gap-6 px-4 sm:px-8 xl:px-10 w-full pb-4">
                    <div className="flex items-center justify-between w-full sm:w-auto">
                        <Link
                            draggable={false}
                            href="/"
                            className="flex items-center gap-3 text-3xl sm:text-[40px] font-black tracking-tighter rover-text shrink-0 select-none hover:scale-105 transition-transform sm:mr-4"
                            onClick={() => {
                                // Ensure the search box focus doesn't interfere with navigation
                                if (typeof document !== 'undefined' && document.activeElement instanceof HTMLElement) {
                                    document.activeElement.blur();
                                }
                            }}
                        >
                            <Image src="/rover-logo.png" alt="" width={40} height={40} draggable={false} className="w-8 h-8 sm:w-10 sm:h-10 object-contain select-none pointer-events-none" priority unoptimized />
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
                                                {[
  { href: "/mail", logo: "/rover-mail.svg", label: "Mail" },
  { href: "/storage", logo: "/rover-storage.svg", label: "Storage" },
].map(app => (
  <a key={app.href} href={app.href} className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden p-1.5">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={app.logo} alt={`Rover ${app.label}`} className="w-full h-full object-contain" />
    </div>
    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">{app.label}</span>
  </a>
))}
<a href={APP.companyUrl} target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                                        <img src="/turcolabs.png" alt="TurcoLabs" className="w-full h-full object-cover" />
                                                    </div>
                                                    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">TurcoLabs</span>
                                                </a>
                                                <a href="https://commandra.net" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                                        <img src="/commandra-logo.png" alt="Commandra" className="w-full h-full object-cover" />
                                                    </div>
                                                    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Commandra</span>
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
                                            {[
  { href: "/mail", logo: "/rover-mail.svg", label: "Mail" },
  { href: "/storage", logo: "/rover-storage.svg", label: "Storage" },
].map(app => (
  <a key={app.href} href={app.href} className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
    <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden p-1.5">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={app.logo} alt={`Rover ${app.label}`} className="w-full h-full object-contain" />
    </div>
    <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">{app.label}</span>
  </a>
))}
<a href={APP.companyUrl} target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                                    <img src="/turcolabs.png" alt="TurcoLabs" className="w-full h-full object-cover" />
                                                </div>
                                                <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">TurcoLabs</span>
                                            </a>
                                            <a href="https://commandra.net" target="_blank" rel="noopener noreferrer" className="flex flex-col items-center gap-2 p-3 hover:bg-white/5 rounded-xl transition-colors group">
                                                <div className="w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center shrink-0 group-hover:scale-110 transition-transform shadow-lg overflow-hidden">
                                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                                    <img src="/commandra-logo.png" alt="Commandra" className="w-full h-full object-cover" />
                                                </div>
                                                <span className="text-[12px] font-medium text-gray-300 group-hover:text-white transition-colors">Commandra</span>
                                            </a>
                                        </motion.div>
                                    </>
                                )}
                            </AnimatePresence>
                        </div>
                        <AccountButton />
                    </div>
                </div>

                {/* Tabs — horizontally scrollable on mobile */}
                <div className="flex items-end gap-2 px-4 sm:px-8 xl:px-10 text-[11px] font-bold uppercase tracking-[0.05em] w-full overflow-x-auto scrollbar-hide">
                    {tabs.map((tab) => (
                        <Link
                            key={tab.id}
                            href={tab.path}
                            scroll={false}
                            className={clsx(
                                "flex items-center gap-1.5 px-4 pb-4 pt-2 transition-all whitespace-nowrap shrink-0 border-b-[3px] mb-[-1px]",
                                activeTab === tab.id
                                    ? "text-blue-400 border-blue-400"
                                    : "text-gray-400 hover:text-gray-200 border-transparent"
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
