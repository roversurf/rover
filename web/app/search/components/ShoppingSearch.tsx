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
    price?: number | null;
    price_text?: string;
    old_price_text?: string;
    image?: string;
    store?: string;
    rating?: number | null;
    reviews?: number | null;
    delivery?: string;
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

        let region = "global", language = "tr";
        try {
            const st = JSON.parse(localStorage.getItem("rover_settings") || "{}");
            region = st.region || "global"; language = st.language || "tr";
        } catch { }
        const params = new URLSearchParams({ q, page: String(pageParam), region, language });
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
                    {/* Product cards: picture, title, price, store, rating. */}
                    <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
                        {results.map(result => {
                            const store = result.store || result.domain;
                            return (
                                <a key={result.url} href={result.url} target="_blank" rel="noopener noreferrer"
                                    className="group flex flex-col rounded-2xl border border-white/[0.08] bg-white/[0.02] hover:bg-white/[0.04] transition-colors overflow-hidden">
                                    <div className="aspect-square bg-white flex items-center justify-center p-3">
                                        {result.image ? (
                                            // eslint-disable-next-line @next/next/no-img-element
                                            <img src={result.image} alt="" loading="lazy" decoding="async" className="max-w-full max-h-full object-contain" />
                                        ) : (
                                            // eslint-disable-next-line @next/next/no-img-element
                                            <img src={result.favicon_url || `${API.favicon}?url=${encodeURIComponent(result.domain)}`} alt="" className="w-10 h-10 object-contain" />
                                        )}
                                    </div>
                                    <div className="p-3 flex-1 flex flex-col">
                                        <h3 className="text-[14px] leading-snug text-gray-100 line-clamp-2 group-hover:underline">{result.title}</h3>
                                        {(result.price_text || result.price != null) && (
                                            <div className="mt-2 flex items-baseline gap-2">
                                                <span className="text-[16px] font-semibold text-white">{result.price_text || result.price?.toLocaleString()}</span>
                                                {result.old_price_text && <span className="text-[12px] text-gray-500 line-through">{result.old_price_text}</span>}
                                            </div>
                                        )}
                                        <div className="mt-auto pt-2 flex items-center gap-1.5 text-[12px] text-gray-400 min-w-0">
                                            {/* eslint-disable-next-line @next/next/no-img-element */}
                                            <img src={`${API.favicon}?url=${encodeURIComponent(result.domain || store)}`} alt="" className="w-3.5 h-3.5 rounded-sm shrink-0" />
                                            <span className="truncate">{store}</span>
                                        </div>
                                        {result.rating != null && (
                                            <div className="mt-1 text-[12px] text-gray-400">
                                                <span className="text-amber-300">★</span> {result.rating}{result.reviews ? ` (${result.reviews.toLocaleString()})` : ""}
                                            </div>
                                        )}
                                        {result.delivery && <div className="mt-1 text-[11px] text-emerald-400/80 truncate">{result.delivery}</div>}
                                    </div>
                                </a>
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
