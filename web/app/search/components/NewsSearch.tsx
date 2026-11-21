"use client";

import Image from "next/image";
import { BookOpen, ChevronRight } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion } from "framer-motion";
import FilterBar, { NEWS_FILTERS } from "./FilterBar";
import { useTranslation } from "../../lib/i18n";
import { API } from "../../config";

type NewsResult = {
    title: string;
    url: string;
    snippet: string;
    date: string;
    source: string;
    favicon_url?: string;
};

// "5 saat önce", "2 gün önce"… for the last month; a plain date before that.
function relativeTime(raw: string, lang: string): string {
    if (!raw) return "";
    const d = new Date(raw);
    if (isNaN(d.getTime())) return raw;
    const sec = (Date.now() - d.getTime()) / 1000;
    const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
    if (sec < 0) return d.toLocaleDateString(lang, { day: "numeric", month: "short" });
    if (sec < 3600) return rtf.format(-Math.max(1, Math.round(sec / 60)), "minute");
    if (sec < 86400) return rtf.format(-Math.round(sec / 3600), "hour");
    if (sec < 30 * 86400) return rtf.format(-Math.round(sec / 86400), "day");
    return d.toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" });
}

// Validate if URL is safe for Next.js Image
function isValidImageUrl(url: string): boolean {
    try {
        const urlObj = new URL(url);
        // Check protocol
        if (!['http:', 'https:'].includes(urlObj.protocol)) return false;
        // Check for spaces or non-ASCII characters
        if (url.includes(' ') || url.match(/[^\x00-\x7F]/)) return false;
        return true;
    } catch {
        return false;
    }
}

function NewsPagination({ total, query, currentPage }: { total: number, query: string, currentPage: number }) {
    const itemsPerPage = 20;
    const maxPages = Math.ceil(total / itemsPerPage) || 1;
    if (maxPages <= 1) return null;
    const startPage = Math.max(1, currentPage - 2);
    const endPage = Math.min(maxPages, startPage + 4);
    const pages = [];
    for (let i = startPage; i <= endPage; i++) pages.push(i);

    return (
        <div className="flex justify-center items-center gap-3 mt-20 mb-32">
            <Link
                href={currentPage > 1 ? `/search?q=${encodeURIComponent(query)}&tab=news&page=${currentPage - 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage > 1 ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4 rotate-180" />
            </Link>
            {pages.map(p => (
                <Link
                    key={p}
                    href={`/search?q=${encodeURIComponent(query)}&tab=news&page=${p}`}
                    className={clsx(
                        "w-12 h-12 flex items-center justify-center rounded-2xl font-black text-sm transition-all duration-300",
                        p === currentPage
                            ? "bg-blue-600 text-white shadow-xl shadow-blue-600/30 scale-110"
                            : "bg-tertiary border border-white/10 text-gray-500 hover:border-blue-500/50 hover:bg-blue-600/10 hover:text-white hover:-translate-y-1 hover:shadow-xl hover:shadow-blue-500/20"
                    )}
                >
                    {p}
                </Link>
            ))}
            <Link
                href={currentPage < maxPages ? `/search?q=${encodeURIComponent(query)}&tab=news&page=${currentPage + 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage < maxPages ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4" />
            </Link>
        </div>
    );
}
export default function NewsSearch({ q, pageParam, results, stats, loading }: { 
    q: string, 
    pageParam: number, 
    results: NewsResult[], 
    stats: { total: number, time: number }, 
    loading: boolean 
}) {
    const { t, isRtl, lang } = useTranslation();

    return (
        <div className={clsx("w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
            <FilterBar
                filters={NEWS_FILTERS}
                total={stats.total}
                timeSecs={stats.time / 1000}
            />

            {loading ? (
                <div className="space-y-4 max-w-3xl">
                    {[1, 2, 3, 4, 5].map(i => (
                        <div key={i} className="animate-pulse p-5 bg-white/3 rounded-2xl border border-white/5">
                            <div className="h-3 w-24 bg-white/5 rounded-full mb-3"></div>
                            <div className="h-5 w-full bg-white/5 rounded-xl mb-3"></div>
                            <div className="h-4 w-3/4 bg-white/5 rounded-lg"></div>
                        </div>
                    ))}
                </div>
            ) : results.length > 0 ? (
                <>
                    <div className="space-y-3 max-w-3xl">
                        {results.map((news, index) => {
                            const cleanSource = news.source.replace(/^www\./i, '');
                            const faviconUrl = news.favicon_url || `${API.favicon}?url=${encodeURIComponent(news.url.startsWith('http') ? news.url : `https://${news.url}`)}`;
                            return (
                                <motion.a
                                    key={news.url}
                                    href={news.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    initial={{ opacity: 0, y: 6 }}
                                    animate={{ opacity: 1, y: 0 }}
                                    transition={{ delay: Math.min(index * 0.03, 0.3) }}
                                    className="block p-5 rounded-2xl border border-white/5 hover:border-white/15 hover:bg-white/[0.02] transition-all group"
                                >
                                    {/* Source + Date */}
                                    <div className="flex items-center gap-2.5 mb-2.5">
                                        <div className="relative w-4 h-4 shrink-0">
                                            {/* eslint-disable-next-line @next/next/no-img-element */}
                                            <img
                                                src={faviconUrl}
                                                alt=""
                                                width={16}
                                                height={16}
                                                className="rounded-sm object-contain"
                                                onError={(e) => {
                                                    e.currentTarget.style.display = 'none';
                                                }}
                                            />
                                        </div>
                                        <span className="text-[12px] font-semibold text-blue-500 uppercase tracking-wide">{news.source}</span>
                                        <span className="text-gray-600">·</span>
                                        <span className="text-[12px] text-gray-500" title={news.date}>{relativeTime(news.date, lang)}</span>
                                    </div>

                                    {/* Title */}
                                    <h3 className="text-[16px] font-semibold text-[#8ab4f8] group-hover:text-blue-300 transition-colors leading-snug mb-2 line-clamp-2">
                                        {news.title}
                                    </h3>

                                    {/* Snippet */}
                                    <p className="text-[13px] text-gray-500 line-clamp-2 leading-relaxed">
                                        {news.snippet}
                                    </p>
                                </motion.a>
                            );
                        })}
                    </div>
                    <NewsPagination total={stats.total} query={q} currentPage={pageParam} />
                </>
            ) : (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full max-w-2xl">
                    <BookOpen className="w-12 h-12 text-gray-700 mb-5" />
                    <h2 className="text-lg font-bold text-gray-600 mb-1">{t("no_news_found")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
            )}
        </div>
    );
}
