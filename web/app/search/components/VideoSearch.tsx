"use client";

import { useState, useEffect } from "react";
import Image from "next/image";
import { Film, ChevronRight } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion } from "framer-motion";
import FilterBar, { VIDEO_FILTERS } from "./FilterBar";
import { useTranslation } from "../../lib/i18n";
import { UserSettings } from "../../components/SettingsModal";

type VideoResult = {
    url: string;
    title: string;
    thumbnail_url?: string;
    page_url: string;
    duration?: string;
};

function formatDuration(raw?: string): string | null {
    if (!raw) return null;
    let secs = 0;

    // Check for ISO 8601 durations like PT1H23M45S or PT3M2S
    const isoMatch = raw.match(/PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/);
    if (isoMatch) {
        const h = parseInt(isoMatch[1] || '0', 10);
        const m = parseInt(isoMatch[2] || '0', 10);
        const s = parseInt(isoMatch[3] || '0', 10);
        secs = h * 3600 + m * 60 + s;
    }
    // If already in mm:ss or hh:mm:ss format
    else if (/^\d{1,2}:\d{2}(:\d{2})?$/.test(raw)) {
        return raw;
    }
    // If it's just seconds (e.g. "120" or "3600" or float)
    else {
        secs = parseInt(raw, 10);
    }

    if (isNaN(secs) || secs <= 0) return null;
    const h = Math.floor(secs / 3600);
    const m = Math.floor((secs % 3600) / 60);
    const s = secs % 60;
    if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
    return `${m}:${s.toString().padStart(2, '0')}`;
}

function VideoPagination({ total, query, currentPage }: { total: number, query: string, currentPage: number }) {
    const itemsPerPage = 30;
    const maxPages = Math.ceil(total / itemsPerPage) || 1;
    if (maxPages <= 1) return null;
    const startPage = Math.max(1, currentPage - 2);
    const endPage = Math.min(maxPages, startPage + 4);
    const pages = [];
    for (let i = startPage; i <= endPage; i++) pages.push(i);

    return (
        <div className="flex justify-center items-center gap-3 mt-20 mb-32">
            <Link
                href={currentPage > 1 ? `/search?q=${encodeURIComponent(query)}&tab=videos&page=${currentPage - 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage > 1 ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4 rotate-180" />
            </Link>
            {pages.map(p => (
                <Link
                    key={p}
                    href={`/search?q=${encodeURIComponent(query)}&tab=videos&page=${p}`}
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
                href={currentPage < maxPages ? `/search?q=${encodeURIComponent(query)}&tab=videos&page=${currentPage + 1}` : '#'}
                className={clsx("p-4 rounded-2xl bg-tertiary border border-white/10 text-gray-600 transition-all duration-300", currentPage < maxPages ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
            >
                <ChevronRight className="w-4 h-4" />
            </Link>
        </div>
    );
}
function VideoCard({ video, settings }: { video: VideoResult, settings: UserSettings | null }) {
    const [isHovered, setIsHovered] = useState(false);
    const [showIframe, setShowIframe] = useState(false);
    
    const getEmbedInfo = (url1: string, url2: string) => {
        const checkUrl = (url: string) => {
            if (!url) return null;
            const yt = url.match(/(?:youtu\.be\/|youtube\.com\/(?:embed\/|v\/|watch\?v=|watch\?.+&v=))([^&?]+)/);
            if (yt) return { type: 'youtube', id: yt[1] };
            const vimeo = url.match(/(?:vimeo\.com\/|player\.vimeo\.com\/video\/)(\d+)/);
            if (vimeo) return { type: 'vimeo', id: vimeo[1] };
            const dm = url.match(/(?:dailymotion\.com\/video\/|dai\.ly\/)([a-zA-Z0-9]+)/);
            if (dm) return { type: 'dailymotion', id: dm[1] };
            if (url.match(/\.(mp4|webm)$/i)) return { type: 'direct', id: url };
            return null;
        };
        return checkUrl(url1) || checkUrl(url2);
    };
    
    const embedInfo = getEmbedInfo(video.url, video.page_url);

    useEffect(() => {
        let timeout: NodeJS.Timeout;
        if (isHovered && settings?.autoPlayVideos !== false && embedInfo) {
            timeout = setTimeout(() => setShowIframe(true), 600);
        } else {
            setShowIframe(false);
        }
        return () => clearTimeout(timeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isHovered, settings?.autoPlayVideos]);

    return (
        <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            onMouseEnter={() => setIsHovered(true)}
            onMouseLeave={() => setIsHovered(false)}
            onClick={() => window.open(video.url, '_blank')}
            className="group bg-tertiary border border-white/10 rounded-[32px] overflow-hidden hover:border-blue-500/50 transition-all shadow-2xl cursor-pointer"
        >
            <div className="relative aspect-video bg-white/5">
                {/* Always render thumbnail unless dataSaver is on */}
                {video.thumbnail_url && settings?.dataSaver !== true && (
                    <div className="relative w-full h-full">
                        <Image
                            src={video.thumbnail_url}
                            alt={video.title}
                            width={480}
                            height={270}
                            className="w-full h-full object-cover"
                            unoptimized
                        />
                    </div>
                )}
                
                {/* Fallback film icon if no thumbnail and no iframe */}
                {!video.thumbnail_url && !showIframe && (
                    <div className="w-full h-full flex items-center justify-center">
                        <Film className="w-12 h-12 text-gray-800" />
                    </div>
                )}

                {/* Layer the iframe/video on top if triggered */}
                {showIframe && embedInfo && (
                    <div className="absolute inset-0 w-full h-full z-10">
                        {embedInfo.type === 'youtube' ? (
                            <iframe
                                src={`https://www.youtube.com/embed/${embedInfo.id}?autoplay=1&mute=1&controls=0&modestbranding=1&loop=1&playlist=${embedInfo.id}`}
                                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                                className="w-full h-full border-none pointer-events-none"
                            />
                        ) : embedInfo.type === 'vimeo' ? (
                            <iframe
                                src={`https://player.vimeo.com/video/${embedInfo.id}?autoplay=1&muted=1&loop=1&autopause=0&controls=0&background=1`}
                                allow="autoplay; fullscreen; picture-in-picture"
                                className="w-full h-full border-none pointer-events-none"
                            />
                        ) : embedInfo.type === 'dailymotion' ? (
                            <iframe
                                src={`https://www.dailymotion.com/embed/video/${embedInfo.id}?autoplay=1&mute=1&controls=0`}
                                allow="autoplay"
                                className="w-full h-full border-none pointer-events-none"
                            />
                        ) : embedInfo.type === 'direct' ? (
                            <video
                                src={embedInfo.id}
                                autoPlay
                                muted
                                loop
                                playsInline
                                className="w-full h-full object-cover"
                            />
                        ) : null}
                    </div>
                )}
                
                {!showIframe && (
                    <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/40">
                        <div className="w-16 h-16 rounded-full bg-blue-500 flex items-center justify-center shadow-xl shadow-blue-500/50">
                            <div className="w-0 h-0 border-t-[8px] border-t-transparent border-l-[12px] border-l-white border-b-[8px] border-b-transparent ml-1" />
                        </div>
                    </div>
                )}
                
                {!showIframe && formatDuration(video.duration) && (
                    <div className="absolute bottom-2 right-2 bg-black/80 backdrop-blur-md px-2 py-1 rounded-md text-[10px] font-bold text-white tracking-wider border border-white/10">
                        {formatDuration(video.duration)}
                    </div>
                )}
            </div>
            <div className="p-6">
                <h3 className="text-lg font-black text-white mb-2 line-clamp-2 leading-tight tracking-tighter">{video.title}</h3>
                <p className="text-[10px] font-bold text-blue-500/60 uppercase tracking-widest">
                    {(() => {
                        try {
                            return new URL(video.page_url).hostname;
                        } catch {
                            return "";
                        }
                    })()}
                </p>
            </div>
        </motion.div>
    );
}

export default function VideoSearch({ q, pageParam, results, stats, loading }: { 
    q: string, 
    pageParam: number, 
    results: VideoResult[], 
    stats: { total: number, time: number }, 
    loading: boolean 
}) {
    const { t, isRtl } = useTranslation();
    const [settings, setSettings] = useState<UserSettings | null>(null);

    useEffect(() => {
        import("../../components/SettingsModal").then(m => {
            setSettings(m.loadSettings());
        });
    }, []);

    return (
        <div className={clsx("w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
            <FilterBar
                filters={VIDEO_FILTERS}
                total={stats.total}
                timeSecs={stats.time / 1000}
            />

            {loading ? (
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-8">
                    {[1, 2, 3, 4, 5, 6].map(i => (
                        <div key={i} className="aspect-video bg-white/5 rounded-[32px] animate-pulse" />
                    ))}
                </div>
            ) : results.length > 0 ? (
                <>
                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-8 w-full">
                        {results.map((video, index) => (
                            <VideoCard key={index} video={video} settings={settings} />
                        ))}
                    </div>
                    <VideoPagination total={stats.total} query={q} currentPage={pageParam} />
                </>
            ) : (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full max-w-2xl">
                    <Film className="w-12 h-12 text-gray-700 mb-5" />
                    <h2 className="text-lg font-bold text-gray-600 mb-1">{t("no_videos_found")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
            )}
        </div>

    );
}
