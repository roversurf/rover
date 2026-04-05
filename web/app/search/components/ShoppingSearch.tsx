"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { ShoppingBag, ChevronRight, ExternalLink } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion } from "framer-motion";
import { API } from "../../config";
import FilterBar, { SHOPPING_FILTERS } from "./FilterBar";
import { useSearchParams } from "next/navigation";
import { useTranslation } from "../../lib/i18n";

type ShoppingResult = {
    title: string;
    url: string;
    snippet: string;
    score: number;
    domain: string;
    price?: number;
    favicon_url?: string;
};

function ShoppingPagination({ total, query, currentPage }: { total: number, query: string, currentPage: number }) {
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
                href={currentPage > 1 ? `/search?q=${encodeURIComponent(query)}&tab=shopping&page=${currentPage - 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage > 1 ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4 rotate-180" />
            </Link>
            {pages.map(p => (
                <Link
                    key={p}
                    href={`/search?q=${encodeURIComponent(query)}&tab=shopping&page=${p}`}
                    className={clsx(
                        "w-12 h-12 flex items-center justify-center rounded-2xl font-black text-sm transition-all duration-300",
                        p === currentPage
                            ? "bg-blue-600 text-white shadow-xl shadow-blue-600/30 scale-110"
                            : "bg-tertiary border border-white/10 text-gray-500 hover:border-blue-500/50 hover:bg-blue-600/10 hover:text-white hover:-translate-y-1"
                    )}
                >
                    {p}
                </Link>
            ))}
            <Link
                href={currentPage < maxPages ? `/search?q=${encodeURIComponent(query)}&tab=shopping&page=${currentPage + 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage < maxPages ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4" />
            </Link>
        </div>
    );
}

export default function ShoppingSearch({ q, pageParam }: { q: string, pageParam: number }) {
    const { t, isRtl } = useTranslation();
    const [results, setResults] = useState<ShoppingResult[]>([]);
    const [loading, setLoading] = useState(false);
    const [stats, setStats] = useState({ total: 0, time: 0 });
    const searchParams = useSearchParams();

    const priceFilter = searchParams.get("price") || "";
    const conditionFilter = searchParams.get("condition") || "";
    const sort = searchParams.get("sort") || "";

    useEffect(() => {
        if (!q) return;
        let active = true;
        setLoading(true);

        const params = new URLSearchParams({ q, page: String(pageParam) });
        if (priceFilter && priceFilter !== "any") params.set("price", priceFilter);
        if (conditionFilter && conditionFilter !== "any") params.set("condition", conditionFilter);
        if (sort && sort !== "relevance") params.set("sort", sort);

        fetch(`${API.shopping}?${params.toString()}`)
            .then(res => res.json())
            .then(data => {
                if (active) {
                    setResults(data.results || []);
                    setStats({ total: data.total_results, time: data.took_ms });
                }
            })
            .catch(console.error)
            .finally(() => { if (active) setLoading(false); });

        return () => { active = false; };
    }, [q, pageParam, priceFilter, conditionFilter, sort]);

    return (
        <div className={clsx("w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
            <FilterBar
                filters={SHOPPING_FILTERS}
                total={stats.total}
                timeSecs={stats.time / 1000}
            />

            {loading ? (
                <div className="space-y-6 max-w-3xl">
                    {[1, 2, 3, 4, 5].map(i => (
                        <div key={i} className="animate-pulse flex gap-5 p-5 bg-white/3 rounded-3xl border border-white/5">
                            <div className="w-20 h-20 rounded-2xl bg-white/5 shrink-0" />
                            <div className="flex-1 space-y-3">
                                <div className="h-4 w-3/4 bg-white/5 rounded-full" />
                                <div className="h-3 w-1/3 bg-white/5 rounded-full" />
                                <div className="h-3 w-full bg-white/5 rounded-full" />
                                <div className="h-3 w-2/3 bg-white/5 rounded-full" />
                            </div>
                        </div>
                    ))}
                </div>
            ) : results.length > 0 ? (
                <>
                    <div className="space-y-4 max-w-3xl">
                        {results.map((result, index) => {
                            const faviconUrl = result.favicon_url || `https://${result.domain}/favicon.ico`;
                            return (
                                <motion.div
                                    key={result.url}
                                    initial={{ opacity: 0, y: 8 }}
                                    animate={{ opacity: 1, y: 0 }}
                                    transition={{ delay: Math.min(index * 0.04, 0.4) }}
                                >
                                    <a
                                        href={result.url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="flex items-start gap-5 p-5 bg-[#161616] border border-white/8 rounded-3xl hover:border-blue-500/30 hover:bg-tertiary transition-all group"
                                    >
                                        {/* Favicon / Store logo */}
                                        <div className="w-14 h-14 shrink-0 rounded-2xl bg-[#1e1e1e] border border-white/5 flex items-center justify-center overflow-hidden relative">
                                            <Image
                                                src={faviconUrl}
                                                alt=""
                                                width={32}
                                                height={32}
                                                className="object-contain"
                                                onLoadingComplete={(img) => {
                                                    if (img.naturalWidth === 0) {
                                                        // Handle error
                                                    }
                                                }}
                                            />
                                        </div>

                                        <div className="flex-1 min-w-0">
                                            {/* Store name */}
                                            <div className="flex items-center gap-2 mb-1.5">
                                                <span className="text-[11px] font-black text-emerald-500/80 uppercase tracking-widest">
                                                    {result.domain}
                                                </span>
                                                <ExternalLink className="w-3 h-3 text-gray-600 opacity-0 group-hover:opacity-100 transition-opacity" />
                                            </div>

                                            {/* Title */}
                                            <h3 className="text-[16px] font-semibold text-[#8ab4f8] group-hover:text-blue-300 transition-colors leading-snug mb-2 line-clamp-2">
                                                {result.title}
                                            </h3>

                                            {/* Price */}
                                            {result.price != null && (
                                                <div className="mb-2">
                                                    <span className="text-[18px] font-black text-emerald-400">
                                                        ${result.price.toFixed(2)}
                                                    </span>
                                                </div>
                                            )}

                                            {/* Snippet */}
                                            <p className="text-[13px] text-gray-500 line-clamp-2 leading-relaxed">
                                                {result.snippet}
                                            </p>

                                            {/* Visit store badge */}
                                            <div className="mt-3 inline-flex items-center gap-1.5 text-[11px] font-bold text-gray-600 group-hover:text-blue-400 transition-colors">
                                                <ShoppingBag className="w-3.5 h-3.5" />
                                                {t("visit_store")}
                                            </div>
                                        </div>
                                    </a>
                                </motion.div>
                            );
                        })}
                    </div>
                    <ShoppingPagination total={stats.total} query={q} currentPage={pageParam} />
                </>
            ) : (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full max-w-2xl">
                    <ShoppingBag className="w-12 h-12 text-gray-700 mb-5" />
                    <h2 className="text-lg font-bold text-gray-600 mb-1">{t("no_shopping_results")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
            )}
        </div>
    );
}
