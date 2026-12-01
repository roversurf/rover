"use client";

import { useEffect, useState, useCallback, useMemo } from "react";
import Image from "next/image";
import { Image as ImageIcon, ExternalLink, X, ChevronRight, ChevronLeft } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion } from "framer-motion";
import { API } from "../../config";
import FilterBar, { IMAGE_FILTERS } from "./FilterBar";
import { useTranslation } from "../../lib/i18n";
import { loadSettings } from "../../components/SettingsModal";
import { Shield } from "lucide-react";

type ImageResult = {
    url: string;
    alt: string;
    page_url: string;
    page_title: string;
    is_adult?: boolean;
    thumbnail_url?: string;
    source?: string;
    width?: number | null;
    height?: number | null;
};

// Row height of the justified grid. Each tile keeps the image's real aspect
// ratio: width = ROW_HEIGHT * (w / h), and rows stretch to fill the line.
const ROW_HEIGHT = 190;
const ROW_HEIGHT_MOBILE = 130;

function ImagePagination({ total, query, currentPage }: { total: number, query: string, currentPage: number }) {
    const itemsPerPage = 100;
    const maxPages = Math.ceil(total / itemsPerPage) || 1;
    if (maxPages <= 1) return null;
    const startPage = Math.max(1, currentPage - 2);
    const endPage = Math.min(maxPages, startPage + 4);
    const pages = [];
    for (let i = startPage; i <= endPage; i++) pages.push(i);

    return (
        <div className="flex justify-center items-center gap-3 mt-20 mb-32">
            <Link
                href={currentPage > 1 ? `/search?q=${encodeURIComponent(query)}&tab=images&page=${currentPage - 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage > 1 ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4 rotate-180" />
            </Link>
            {pages.map(p => (
                <Link
                    key={p}
                    href={`/search?q=${encodeURIComponent(query)}&tab=images&page=${p}`}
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
                href={currentPage < maxPages ? `/search?q=${encodeURIComponent(query)}&tab=images&page=${currentPage + 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage < maxPages ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4" />
            </Link>
        </div>
    );
}

// Image component with loading state + error handling + Brave fallback
function LazyImage({ src, fallbackSrc, alt, className, onError, onSize }: { src: string; fallbackSrc?: string; alt: string; className?: string; onError?: () => void; onSize?: (w: number, h: number) => void }) {
    const [currentSrc, setCurrentSrc] = useState(src);
    const [state, setState] = useState<'loading' | 'loaded' | 'error'>('loading');

    useEffect(() => {
        setCurrentSrc(src);
        setState('loading');
    }, [src]);

    return (
        <>
            {state === 'loading' && (
                <div className="absolute inset-0 bg-tertiary animate-pulse" />
            )}
            {state !== 'error' ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                    src={currentSrc}
                    alt={alt}
                    loading="lazy"
                    decoding="async"
                    className={clsx(className, state === 'loading' && 'opacity-0')}
                    onLoad={(e) => {
                        setState('loaded');
                        const el = e.currentTarget;
                        if (el.naturalWidth && el.naturalHeight) onSize?.(el.naturalWidth, el.naturalHeight);
                    }}
                    onError={() => {
                        if (fallbackSrc && currentSrc !== fallbackSrc) {
                            setCurrentSrc(fallbackSrc);
                        } else {
                            setState('error');
                            onError?.();
                        }
                    }}
                />
            ) : (
                <div className="absolute inset-0 bg-tertiary flex items-center justify-center">
                    <ImageIcon className="w-8 h-8 text-gray-700" />
                </div>
            )}
        </>
    );
}
const hostOf = (url: string) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; } };

// The picture opened next to the grid (Google-style). The small thumbnail shows at
// once and the full picture replaces it when loaded, so the panel never sits empty.
function ImagePanel({ img, related, onSelect, onClose, onPrev, onNext }: {
    img: ImageResult; related: ImageResult[]; onSelect: (i: ImageResult) => void;
    onClose: () => void; onPrev?: () => void; onNext?: () => void;
}) {
    const { t } = useTranslation();
    const [full, setFull] = useState<"loading" | "ok" | "error">("loading");
    useEffect(() => setFull("loading"), [img.url]);
    const host = hostOf(img.page_url);
    const title = img.alt || img.page_title || t("image");
    const btn = "w-8 h-8 rounded-full flex items-center justify-center text-gray-400 hover:text-white hover:bg-white/[0.08] transition-colors disabled:opacity-30";
    return (
        <div className="flex flex-col h-full rounded-2xl border border-white/[0.08] bg-[#161616] overflow-hidden">
            <div className="flex items-center gap-2 pl-4 pr-2 h-12 border-b border-white/[0.06] shrink-0">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`${API.favicon}?url=${encodeURIComponent(host)}`} alt="" className="w-4 h-4 rounded-sm shrink-0" />
                <span className="text-[13px] text-gray-300 truncate">{host}</span>
                <div className="ml-auto flex items-center gap-0.5">
                    <button className={btn} onClick={onPrev} disabled={!onPrev} aria-label="previous"><ChevronLeft className="w-4 h-4" /></button>
                    <button className={btn} onClick={onNext} disabled={!onNext} aria-label="next"><ChevronRight className="w-4 h-4" /></button>
                    <button className={btn} onClick={onClose} aria-label="close"><X className="w-4 h-4" /></button>
                </div>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto" style={{ scrollbarWidth: "thin" }}>
                {/* The picture fills the panel's width (small ones are scaled up) and is at most
                    half the screen tall: empty space only at the sides of tall pictures, never
                    above or below. The thumbnail sets the size at once; the full picture covers it. */}
                <a href={img.page_url} target="_blank" rel="noopener noreferrer" className="relative block bg-black/40 overflow-hidden">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img key={`b-${img.url}`} src={img.thumbnail_url || img.url} alt={title} decoding="async"
                        className="block w-full h-auto max-h-[52vh] object-contain" />
                    {img.thumbnail_url && img.thumbnail_url !== img.url && full !== "error" && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img key={img.url} src={img.url} alt="" decoding="async"
                            onLoad={() => setFull("ok")} onError={() => setFull("error")}
                            className={clsx("absolute inset-0 w-full h-full object-contain", full !== "ok" && "opacity-0")} />
                    )}
                </a>
                <div className="px-5 pt-4 pb-5">
                    <h2 className="text-[17px] leading-snug text-gray-100 line-clamp-3">{title}</h2>
                    {img.width && img.height ? <p className="mt-1 text-[12px] text-gray-500">{img.width} × {img.height}</p> : null}
                    <a href={img.page_url} target="_blank" rel="noopener noreferrer"
                        className="mt-4 inline-flex items-center gap-2 h-9 px-4 rounded-full bg-blue-600 hover:bg-blue-500 text-white text-[13px] font-medium transition-colors">
                        {t("visit_page")} <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                </div>
                {related.length > 0 && (
                    <div className="px-5 pb-5">
                        <h3 className="text-[13px] text-gray-400 mb-3">{t("related_images")}</h3>
                        <div className="grid grid-cols-3 gap-2">
                            {related.map(r => (
                                <button key={r.url} onClick={() => onSelect(r)}
                                    className="relative aspect-square rounded-lg overflow-hidden bg-white/[0.04] hover:ring-2 hover:ring-blue-500/50 transition-shadow">
                                    <LazyImage src={r.thumbnail_url || r.url} fallbackSrc={r.thumbnail_url ? r.url : undefined} alt=""
                                        className="absolute inset-0 w-full h-full object-cover" />
                                </button>
                            ))}
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}

export default function ImageSearch({ q, pageParam, results, stats, loading, safety }: { 
    q: string, 
    pageParam: number, 
    results: ImageResult[], 
    stats: { total: number, time: number }, 
    loading: boolean,
    safety?: "safe" | "unsafe" | null
}) {
    const { t, isRtl } = useTranslation();
    const [selectedUrl, setSelectedUrl] = useState<string | null>(null);
    const [failedImages, setFailedImages] = useState<Set<string>>(new Set());
    const [unblurredImages, setUnblurredImages] = useState<Set<string>>(new Set());
    const [safeSearch, setSafeSearch] = useState(true);
    // Google-style "Blur": for a query a model finds explicit, every picture starts blurred
    // until the viewer chooses to see them.
    const [blurExplicit, setBlurExplicit] = useState(true);
    const [revealed, setRevealed] = useState(false);
    useEffect(() => setRevealed(false), [q]);
    const blurAll = blurExplicit && !safeSearch && safety === "unsafe" && !revealed;
    // Real sizes learned when an image without known dimensions loads.
    const [learnedSizes, setLearnedSizes] = useState<Record<string, number>>({});
    const [rowHeight, setRowHeight] = useState(ROW_HEIGHT);
    useEffect(() => {
        const update = () => setRowHeight(window.innerWidth < 640 ? ROW_HEIGHT_MOBILE : ROW_HEIGHT);
        update();
        window.addEventListener("resize", update);
        return () => window.removeEventListener("resize", update);
    }, []);
    const aspectOf = (img: ImageResult) => {
        if (img.width && img.height) return Math.min(3, Math.max(0.4, img.width / img.height));
        return learnedSizes[img.url] ?? 1.33;
    };


    useEffect(() => {
        setSafeSearch(loadSettings().safeSearch);
        setBlurExplicit(loadSettings().blurExplicit !== false);
        const handler = (e: Event) => {
            const detail = (e as CustomEvent).detail;
            if (detail && typeof detail.safeSearch === 'boolean') {
                setSafeSearch(detail.safeSearch);
            }
        };
        window.addEventListener("rover-settings-changed", handler);
        return () => window.removeEventListener("rover-settings-changed", handler);
    }, []);

    const handleImageError = useCallback((url: string) => {
        setFailedImages((prev: Set<string>) => new Set(prev).add(url));
    }, []);

    const openImageModal = (img: ImageResult) => setSelectedUrl(img.url);

    // Filter out failed images from display
    const visibleImages = results.filter(img => !failedImages.has(img.url));
    const selIndex = selectedUrl ? visibleImages.findIndex(i => i.url === selectedUrl) : -1;
    const selected = selIndex >= 0 ? visibleImages[selIndex] : null;
    // Related: more pictures from the same site first, then the ones after it in the results.
    const related = useMemo(() => {
        if (!selected) return [];
        const host = hostOf(selected.page_url);
        const others = visibleImages.filter(i => i.url !== selected.url);
        const same = others.filter(i => hostOf(i.page_url) === host);
        const after = [...visibleImages.slice(selIndex + 1), ...visibleImages.slice(0, selIndex)].filter(i => !same.includes(i));
        return [...same, ...after].slice(0, 9);
    }, [selected, selIndex, visibleImages]);
    const go = (d: number) => {
        const n = visibleImages[selIndex + d];
        if (n) setSelectedUrl(n.url);
    };
    useEffect(() => {
        if (!selected) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape") setSelectedUrl(null);
            else if (e.key === "ArrowRight") go(1);
            else if (e.key === "ArrowLeft") go(-1);
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    });
    useEffect(() => setSelectedUrl(null), [q, pageParam]);
    const panel = selected && (
        <ImagePanel img={selected} related={related} onSelect={i => setSelectedUrl(i.url)} onClose={() => setSelectedUrl(null)}
            onPrev={selIndex > 0 ? () => go(-1) : undefined} onNext={selIndex < visibleImages.length - 1 ? () => go(1) : undefined} />
    );

    return (
        <div className={clsx("w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
            <FilterBar
                filters={IMAGE_FILTERS}
                total={stats.total}
                timeSecs={stats.time / 1000}
            />

            {blurAll && visibleImages.length > 0 && (
                <div className="mb-4 flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.03] px-4 py-3 text-[13px] text-gray-300">
                    <Shield className="w-4 h-4 text-gray-400 shrink-0" />
                    <span className="flex-1">{t("blur_notice")}</span>
                    <button onClick={() => setRevealed(true)} className="h-8 px-3 rounded-full bg-white/[0.08] hover:bg-white/[0.14] text-white">{t("blur_show")}</button>
                </div>
            )}
            {loading ? (
                <div className="flex flex-wrap gap-2 animate-pulse mt-8">
                    {[1.5, 0.75, 1.33, 1, 1.78, 0.8, 1.2, 1.5, 0.67, 1.33, 1.78, 1].map((ar, i) => (
                        <div key={i} style={{ flexGrow: ar * 100, flexBasis: `${ar * rowHeight}px`, height: rowHeight }} className="bg-white/5 rounded-xl" />
                    ))}
                    <div style={{ flexGrow: 1e6 }} />
                </div>
            ) : visibleImages.length > 0 ? (
                <div className="flex items-start gap-5">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap gap-2">
                        {visibleImages.map((img, index) => {
                            const ar = aspectOf(img);
                            const displayTitle = img.alt || img.page_title || '';
                            let hostname = '';
                            try { hostname = new URL(img.page_url).hostname; } catch { hostname = ''; }

                            return (
                                <motion.div
                                    key={img.url}
                                    initial={{ opacity: 0, scale: 0.95 }}
                                    animate={{ opacity: 1, scale: 1 }}
                                    transition={{ delay: Math.min(index * 0.02, 0.3) }}
                                    onClick={(e: React.MouseEvent) => {
                                        if (blurAll) { e.stopPropagation(); setRevealed(true); return; }
                                        if (safeSearch && img.is_adult && !unblurredImages.has(img.url)) {
                                            e.stopPropagation();
                                            if (window.confirm(t("confirm_unblur"))) {
                                                setUnblurredImages((prev: Set<string>) => new Set(prev).add(img.url));
                                            }
                                            return;
                                        }
                                        openImageModal(img);
                                    }}
                                    style={{ flexGrow: ar * 100, flexBasis: `${ar * rowHeight}px`, maxWidth: `${ar * rowHeight * 1.6}px` }}
                                    className={clsx("group relative bg-tertiary rounded-xl overflow-hidden cursor-pointer border transition-colors",
                                        img.url === selectedUrl ? "border-blue-500 ring-2 ring-blue-500/40" : "border-white/5 hover:border-blue-500/40")}
                                >
                                    <i className="block" style={{ paddingBottom: `${100 / ar}%` }} />
                                    {/* Grid shows the small thumbnail (fast CDN); the modal shows the original. */}
                                    <LazyImage
                                        src={img.thumbnail_url || img.url}
                                        fallbackSrc={img.thumbnail_url ? img.url : undefined}
                                        alt={img.alt}
                                        onSize={(w, h) => {
                                            if (!img.width || !img.height) {
                                                setLearnedSizes(prev => ({ ...prev, [img.url]: Math.min(3, Math.max(0.4, w / h)) }));
                                            }
                                        }}
                                        className={clsx(
                                            "absolute inset-0 w-full h-full object-cover transition-transform duration-500 group-hover:scale-105",
                                            ((safeSearch && img.is_adult && !unblurredImages.has(img.url)) || blurAll) && "blur-xl scale-125"
                                        )}
                                        onError={() => handleImageError(img.url)}
                                    />
                                    {safeSearch && img.is_adult && !unblurredImages.has(img.url) && (
                                        <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-black/40 backdrop-blur-2xl hover:bg-black/30 transition-all">
                                            <Shield className="w-8 h-8 text-white/80 mb-3 drop-shadow-xl" />
                                            <span className="text-[10px] font-bold text-white tracking-widest uppercase bg-black/60 px-3 py-1.5 rounded-full border border-white/20 shadow-lg">{t("sensitive_content")}</span>
                                            <span className="text-[9px] text-white/70 mt-3 text-center px-4 font-medium tracking-wide">{t("click_to_view")}</span>
                                        </div>
                                    )}
                                    <div className="absolute inset-x-0 bottom-0 z-20 bg-gradient-to-t from-black/90 via-black/40 to-transparent p-4 translate-y-2 group-hover:translate-y-0 transition-transform">
                                        {displayTitle && (
                                            <p className="text-[11px] font-semibold text-white/90 truncate mb-0.5">{displayTitle}</p>
                                        )}
                                        {hostname && (
                                            <p className="text-[9px] text-blue-400/70 font-medium truncate">{hostname}</p>
                                        )}
                                    </div>
                                </motion.div>
                            );
                        })}
                        {/* Absorbs the leftover space so the last row keeps natural sizes. */}
                        <div style={{ flexGrow: 1e6 }} />
                    </div>
                    <ImagePagination total={stats.total} query={q} currentPage={pageParam} />
                  </div>
                  {/* Opened picture: next to the grid on wide screens (sticky under the header). */}
                  {panel && (
                      <aside className="hidden lg:block w-[42%] max-w-[620px] shrink-0 sticky top-[148px] h-[calc(100vh-164px)]">
                          {panel}
                      </aside>
                  )}
                </div>
            ) : (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full">
                    <ImageIcon className="w-10 h-10 text-gray-700 mb-4" />
                    <h2 className="text-base font-semibold text-gray-600 mb-1">{t("no_images_found")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
            )}

            {/* Narrow screens have no room beside the grid: the same panel full screen. */}
            {panel && (
                <div className="lg:hidden fixed inset-0 z-50 bg-black/80 p-3 flex" onClick={() => setSelectedUrl(null)}>
                    <div className="w-full h-full" onClick={e => e.stopPropagation()}>{panel}</div>
                </div>
            )}
        </div>
    );
}
