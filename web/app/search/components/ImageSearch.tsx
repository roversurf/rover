"use client";

import { useEffect, useState, useCallback } from "react";
import Image from "next/image";
import { Image as ImageIcon, Globe, ExternalLink, X, ChevronRight } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion, AnimatePresence } from "framer-motion";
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
export default function ImageSearch({ q, pageParam, results, stats, loading }: { 
    q: string, 
    pageParam: number, 
    results: ImageResult[], 
    stats: { total: number, time: number }, 
    loading: boolean 
}) {
    const { t, isRtl } = useTranslation();
    const [selectedImage, setSelectedImage] = useState<ImageResult | null>(null);
    const [relatedImages, setRelatedImages] = useState<ImageResult[]>([]);
    const [loadingRelated, setLoadingRelated] = useState(false);
    const [failedImages, setFailedImages] = useState<Set<string>>(new Set());
    const [unblurredImages, setUnblurredImages] = useState<Set<string>>(new Set());
    const [safeSearch, setSafeSearch] = useState(true);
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

    const openImageModal = async (img: ImageResult) => {
        setSelectedImage(img);
        setRelatedImages([]);
        setLoadingRelated(true);
        try {
            const rawText = img.alt || img.page_title || t("image");
            const terms = rawText.replace(/[^\w\s]/gi, '').split(/\s+/).slice(0, 4).join(" ");
            const res = await fetch(`${API.images}?q=${encodeURIComponent(terms)}`);
            if (res.ok) {
                const data = await res.json();
                const filtered = (data.results || []).filter((r: ImageResult) => r.url !== img.url).slice(0, 8);
                setRelatedImages(filtered);
            }
        } catch (e) {
            console.error(e);
        } finally {
            setLoadingRelated(false);
        }
    };

    // Filter out failed images from display
    const visibleImages = results.filter(img => !failedImages.has(img.url));

    return (
        <div className={clsx("w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
            <FilterBar
                filters={IMAGE_FILTERS}
                total={stats.total}
                timeSecs={stats.time / 1000}
            />

            {loading ? (
                <div className="flex flex-wrap gap-2 animate-pulse mt-8">
                    {[1.5, 0.75, 1.33, 1, 1.78, 0.8, 1.2, 1.5, 0.67, 1.33, 1.78, 1].map((ar, i) => (
                        <div key={i} style={{ flexGrow: ar * 100, flexBasis: `${ar * rowHeight}px`, height: rowHeight }} className="bg-white/5 rounded-xl" />
                    ))}
                    <div style={{ flexGrow: 1e6 }} />
                </div>
            ) : visibleImages.length > 0 ? (
                <>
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
                                    className="group relative bg-tertiary rounded-xl overflow-hidden cursor-pointer border border-white/5 hover:border-blue-500/40 transition-colors"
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
                                            safeSearch && img.is_adult && !unblurredImages.has(img.url) && "blur-xl scale-125"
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
                </>
            ) : (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full">
                    <ImageIcon className="w-10 h-10 text-gray-700 mb-4" />
                    <h2 className="text-base font-semibold text-gray-600 mb-1">{t("no_images_found")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
            )}

            <AnimatePresence>
                {selectedImage && (
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="fixed inset-0 z-50 flex items-center justify-center bg-black/95 backdrop-blur-xl p-4 sm:p-8"
                        onClick={() => setSelectedImage(null)}
                    >
                        <motion.div
                            initial={{ scale: 0.95, opacity: 0 }}
                            animate={{ scale: 1, opacity: 1 }}
                            exit={{ scale: 0.95, opacity: 0 }}
                            transition={{ duration: 0.2 }}
                            className="bg-tertiary rounded-3xl w-full max-w-5xl max-h-[90vh] overflow-hidden flex flex-col md:flex-row border border-white/10 shadow-2xl relative"
                            onClick={(e: React.MouseEvent) => e.stopPropagation()}
                        >
                            <button
                                onClick={() => setSelectedImage(null)}
                                className="absolute top-3 right-3 z-10 p-2 bg-black/60 hover:bg-black/80 rounded-full text-white transition-colors border border-white/10"
                            >
                                <X className="w-4 h-4" />
                            </button>

                            {/* Image area */}
                            <div className="flex-1 bg-black/50 p-4 flex items-center justify-center min-h-[300px] md:min-h-[60vh]">
                                <div className="relative w-full h-full flex items-center justify-center">
                                    <LazyImage
                                        src={selectedImage.url}
                                        fallbackSrc={selectedImage.source === 'braveapi' ? selectedImage.thumbnail_url : undefined}
                                        alt={selectedImage.alt || ""}
                                        className="max-w-full max-h-[80vh] object-contain rounded-lg"
                                    />
                                </div>
                            </div>

                            {/* Sidebar */}
                            <div className="w-full md:w-[340px] border-l border-white/5 bg-tertiary flex flex-col max-h-[40vh] md:max-h-[90vh] overflow-y-auto" style={{ scrollbarWidth: 'none' }}>
                                <div className="p-6 border-b border-white/5 shrink-0">
                                    <div className="flex items-center gap-2.5 mb-3">
                                        <div className="w-7 h-7 rounded-full bg-white/5 flex items-center justify-center border border-white/10">
                                            <Globe className="w-3.5 h-3.5 text-gray-400" />
                                        </div>
                                        <span className="text-[11px] font-semibold text-gray-400">{(() => { try { return new URL(selectedImage.page_url).hostname; } catch { return ''; } })()}</span>
                                    </div>
                                    <h2 className="text-lg font-bold text-white leading-snug mb-4 line-clamp-3">{selectedImage.alt || selectedImage.page_title || t("image")}</h2>

                                    <a
                                        href={selectedImage.page_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="w-full flex items-center justify-center gap-2 py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-bold text-xs tracking-wide transition-all"
                                    >
                                        {t("visit_page")}
                                        <ExternalLink className="w-3.5 h-3.5" />
                                    </a>
                                </div>

                                <div className="p-6">
                                    <h3 className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-4 flex items-center gap-2">
                                        <ImageIcon className="w-3 h-3" />
                                        {t("related_images")}
                                    </h3>

                                    {loadingRelated ? (
                                        <div className="grid grid-cols-2 gap-3">
                                            {[1, 2, 3, 4].map(i => (
                                                <div key={i} className="aspect-square bg-white/5 rounded-xl animate-pulse" />
                                            ))}
                                        </div>
                                    ) : relatedImages.length > 0 ? (
                                        <div className="grid grid-cols-2 gap-3">
                                            {relatedImages.map((img: ImageResult, i: number) => (
                                                <div
                                                    key={i}
                                                    className="aspect-square rounded-xl overflow-hidden cursor-pointer hover:ring-2 hover:ring-blue-500/50 hover:scale-[1.02] transition-all relative group bg-[#111]"
                                                    onClick={() => openImageModal(img)}
                                                >
                                                    <LazyImage
                                                        src={img.url}
                                                        fallbackSrc={img.source === 'braveapi' ? img.thumbnail_url : undefined}
                                                        alt={img.alt || ""}
                                                        className="w-full h-full object-cover"
                                                    />
                                                </div>
                                            ))}
                                        </div>
                                    ) : (
                                        <div className="py-8 text-center">
                                            <p className="text-xs text-gray-600">{t("no_related_images")}</p>
                                        </div>
                                    )}
                                </div>
                            </div>
                        </motion.div>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}
