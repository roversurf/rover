"use client";

import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { useCallback } from "react";
import { ChevronDown, SlidersHorizontal } from "lucide-react";
import { useState, useRef, useEffect } from "react";
import { clsx } from "clsx";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../../lib/i18n";
import { REGIONS } from "../../components/SettingsModal";
import AdvancedSearchModal from "./AdvancedSearchModal";
import LensSettingsModal, { useLenses } from "./LensSettingsModal";

// ─── Helpers ────────────────────────────────────────────────
const getTranslationKey = (id: string, param: string): string => {
    // Map IDs to i18n keys
    if (id === "anytime" || id === "any") {
        if (param === "date_filter") return "any_time";
        if (param === "size") return "any_size";
        if (param === "color") return "any_color";
        if (param === "image_type") return "all_types";
        if (param === "duration") return "any_duration";
        if (param === "price") return "any_price";
        if (param === "condition") return "any_condition";
    }
    const map: Record<string, string> = {
        "day": "past_24h",
        "week": "past_week",
        "month": "past_month",
        "year": "past_year",
        "relevance": "relevance",
        "newest": "newest_first",
        "small": "small",
        "medium": "medium",
        "large": "large",
        "icon": "icon",
        "color": "full_color",
        "grayscale": "black_white",
        "transparent": "transparent",
        "photo": "photo",
        "clipart": "clip_art",
        "gif": "gif",
        "short": "short",
        "long": "long",
        "under25": "under_25",
        "25to50": "price_25_50",
        "50to100": "price_50_100",
        "100to200": "price_100_200",
        "over200": "over_200",
        "new": "new_condition",
        "used": "used_condition",
        "refurbished": "refurbished",
        "price_low": "price_low_high",
        "price_high": "price_high_low"
    };
    return map[id] || id;
};

const getLabelKey = (param: string): string => {
    const map: Record<string, string> = {
        "date_filter": "any_time",
        "sort": "relevance",
        "size": "any_size",
        "color": "any_color",
        "image_type": "all_types",
        "duration": "any_duration",
        "price": "any_price",
        "condition": "any_condition",
        "region": "reg_global"
    };
    return map[param] || param;
};

const REGION_FILTER_DEF: FilterDef = {
    param: "region",
    label: "reg_global",
    options: REGIONS.map(r => ({ id: r.id, label: r.labelKey }))
};

// ─── Types ───────────────────────────────────────────────────
interface FilterOption {
    id: string;
    label: string;
}

interface FilterDef {
    param: string;       // URL query param name
    label: string;       // Display label when nothing selected
    options: FilterOption[];
}

// ─── Per-tab filter definitions ─────────────────────────────
export const ALL_FILTERS: FilterDef[] = [
    REGION_FILTER_DEF,
    {
        param: "date_filter",
        label: "Any time",
        options: [
            { id: "anytime", label: "Any time" },
            { id: "day", label: "Past 24 hours" },
            { id: "week", label: "Past week" },
            { id: "month", label: "Past month" },
            { id: "year", label: "Past year" },
        ],
    },
    {
        param: "sort",
        label: "Sort: Relevance",
        options: [
            { id: "relevance", label: "Relevance" },
            { id: "newest", label: "Newest first" },
        ],
    },
];

export const IMAGE_FILTERS: FilterDef[] = [
    REGION_FILTER_DEF,
    {
        param: "size",
        label: "Any size",
        options: [
            { id: "any", label: "Any size" },
            { id: "small", label: "Small" },
            { id: "medium", label: "Medium" },
            { id: "large", label: "Large" },
            { id: "icon", label: "Icon" },
        ],
    },
    {
        param: "color",
        label: "Any color",
        options: [
            { id: "any", label: "Any color" },
            { id: "color", label: "Full color" },
            { id: "grayscale", label: "Black & white" },
            { id: "transparent", label: "Transparent" },
        ],
    },
    {
        param: "image_type",
        label: "All types",
        options: [
            { id: "any", label: "All types" },
            { id: "photo", label: "Photo" },
            { id: "clipart", label: "Clip art" },
            { id: "gif", label: "GIF" },
            { id: "icon", label: "Icon" },
        ],
    },
    {
        param: "date_filter",
        label: "Any time",
        options: [
            { id: "anytime", label: "Any time" },
            { id: "day", label: "Past 24 hours" },
            { id: "week", label: "Past week" },
            { id: "month", label: "Past month" },
            { id: "year", label: "Past year" },
        ],
    },
];

export const VIDEO_FILTERS: FilterDef[] = [
    REGION_FILTER_DEF,
    {
        param: "date_filter",
        label: "Any time",
        options: [
            { id: "anytime", label: "Any time" },
            { id: "day", label: "Past 24 hours" },
            { id: "week", label: "Past week" },
            { id: "month", label: "Past month" },
            { id: "year", label: "Past year" },
        ],
    },
    {
        param: "duration",
        label: "Any duration",
        options: [
            { id: "any", label: "Any duration" },
            { id: "short", label: "Short (< 4 min)" },
            { id: "medium", label: "Medium (4–20 min)" },
            { id: "long", label: "Long (> 20 min)" },
        ],
    },
];

export const NEWS_FILTERS: FilterDef[] = [
    REGION_FILTER_DEF,
    {
        param: "date_filter",
        label: "Any time",
        options: [
            { id: "anytime", label: "Any time" },
            { id: "day", label: "Past 24 hours" },
            { id: "week", label: "Past week" },
            { id: "month", label: "Past month" },
            { id: "year", label: "Past year" },
        ],
    },
    {
        param: "sort",
        label: "Sort: Relevance",
        options: [
            { id: "relevance", label: "Relevance" },
            { id: "newest", label: "Newest first" },
        ],
    },
];

export const SHOPPING_FILTERS: FilterDef[] = [
    REGION_FILTER_DEF,
    {
        param: "price",
        label: "Any price",
        options: [
            { id: "any", label: "Any price" },
            { id: "under25", label: "Under $25" },
            { id: "25to50", label: "$25 to $50" },
            { id: "50to100", label: "$50 to $100" },
            { id: "100to200", label: "$100 to $200" },
            { id: "over200", label: "Over $200" },
        ],
    },
    {
        param: "condition",
        label: "Any condition",
        options: [
            { id: "any", label: "Any condition" },
            { id: "new", label: "New" },
            { id: "used", label: "Used" },
            { id: "refurbished", label: "Refurbished" },
        ],
    },
    {
        param: "sort",
        label: "Sort: Relevance",
        options: [
            { id: "relevance", label: "Relevance" },
            { id: "price_low", label: "Price: Low to High" },
            { id: "price_high", label: "Price: High to Low" },
            { id: "newest", label: "Newest first" },
        ],
    },
];

// ─── Single Dropdown ─────────────────────────────────────────
function FilterDropdown({
    def,
    currentValue,
    onChange,
}: {
    def: FilterDef;
    currentValue: string;
    onChange: (param: string, value: string) => void;
}) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const [coords, setCoords] = useState({ top: 0, right: 0, width: 0 });
    const btnRef = useRef<HTMLButtonElement>(null);
    const menuRef = useRef<HTMLDivElement>(null);
    
    // Region list: searchable, common countries first, never taller than the screen.
    const [regionQuery, setRegionQuery] = useState("");
    useEffect(() => { if (open) setRegionQuery(""); }, [open]);

    // For custom dates
    const [fromDate, setFromDate] = useState("");
    const [toDate, setToDate] = useState("");

    const selected = def.options.find(o => o.id === currentValue) ?? def.options[0];
    let isActive = selected.id !== "any" && selected.id !== "anytime" && selected.id !== "relevance" && selected.id !== "global";
    
    // Disable active state (blue highlight) specifically for region
    if (def.param === "region") {
        isActive = false;
    }
    
    // Custom handling for custom dates
    let displayLabel = def.param === "region" ? t(selected.label) : (isActive ? t(getTranslationKey(selected.id, def.param)) : t(getLabelKey(def.param)));
    
    if (def.param === "date_filter" && currentValue === "custom") {
        isActive = true;
        const searchParams = new URLSearchParams(typeof window !== "undefined" ? window.location.search : "");
        const fd = searchParams.get("from_date");
        const td = searchParams.get("to_date");
        if (fd && td) {
            displayLabel = `${fd.split("-").reverse().join(".")} - ${td.split("-").reverse().join(".")}`;
        } else if (fd) {
            displayLabel = `> ${fd.split("-").reverse().join(".")}`;
        } else if (td) {
            displayLabel = `< ${td.split("-").reverse().join(".")}`;
        } else {
            displayLabel = t("custom_range");
        }
    }

    const updateCoords = useCallback(() => {
        if (btnRef.current) {
            const rect = btnRef.current.getBoundingClientRect();
            // We want it to align to the right edge of the button
            const right = window.innerWidth - rect.right;
            setCoords({ top: rect.bottom + 6, right, width: rect.width });
        }
    }, []);

    useEffect(() => {
        if (open) {
            updateCoords();
            window.addEventListener('scroll', updateCoords, true); // capture scroll
            window.addEventListener('resize', updateCoords);
        }
        return () => {
            window.removeEventListener('scroll', updateCoords, true);
            window.removeEventListener('resize', updateCoords);
        };
    }, [open, updateCoords]);

    useEffect(() => {
        function handler(e: MouseEvent) {
            // Check if click was outside both the button and the menu
            const target = e.target as Node;
            if (
                btnRef.current && !btnRef.current.contains(target) &&
                menuRef.current && !menuRef.current.contains(target)
            ) {
                setOpen(false);
            }
        }
        document.addEventListener("mousedown", handler);
        return () => document.removeEventListener("mousedown", handler);
    }, []);

    return (
        <div className="relative" ref={menuRef}>
            <button
                ref={btnRef}
                onClick={() => setOpen(!open)}
                className={clsx(
                    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[12px] font-bold transition-all border whitespace-nowrap outline-none",
                    isActive
                        ? "bg-blue-500/15 border-blue-500/40 text-blue-400"
                        : "bg-white/5 border-white/8 text-gray-400 hover:text-white hover:bg-white/10 hover:border-white/15"
                )}
            >
                {displayLabel}
                <ChevronDown className={clsx("w-3 h-3 transition-transform", open && "rotate-180")} />
            </button>

            <AnimatePresence>
                {open && (
                    <motion.div
                        initial={{ opacity: 0, y: -5 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -5 }}
                        transition={{ duration: 0.15 }}
                        style={{ top: coords.top, right: coords.right, width: def.param === "region" ? 280 : coords.width,
                                 maxHeight: `calc(100vh - ${coords.top + 16}px)` }}
                        className="min-w-[220px] bg-[#1c1c1c] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] z-[9999] overflow-y-auto scrollbar-thin scrollbar-thumb-white/10 scrollbar-track-transparent fixed"
                    >
                        {def.param === "region" ? (() => {
                            const POPULAR = ["global", "tr", "us", "gb", "de", "fr", "az", "nl"];
                            const fold = (x: string) => x.toLocaleLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
                            const named = def.options.map(o => ({ ...o, name: t(o.label) }));
                            const qq = fold(regionQuery.trim());
                            const match = (o: { name: string; id: string }) => !qq || fold(o.name).includes(qq) || o.id === qq;
                            const popular = POPULAR.map(id => named.find(o => o.id === id)).filter((o): o is typeof named[number] => !!o && match(o));
                            const rest = named.filter(o => !POPULAR.includes(o.id) && match(o)).sort((a, b) => a.name.localeCompare(b.name));
                            const item = (o: typeof named[number]) => (
                                <button key={o.id} onClick={() => { onChange(def.param, o.id); setOpen(false); }}
                                    className="w-full flex items-center justify-between px-4 py-2 text-left text-[13px] hover:bg-white/5 transition-colors">
                                    <span className={clsx("font-medium truncate", o.id === currentValue ? "text-blue-400" : "text-gray-300")}>{o.name}</span>
                                </button>
                            );
                            return (
                                <>
                                    <div className="sticky top-0 bg-[#1c1c1c] p-2 border-b border-white/10 z-10">
                                        <input autoFocus value={regionQuery} onChange={e => setRegionQuery(e.target.value)} placeholder={t("region_search")}
                                            className="w-full h-9 px-3 rounded-xl bg-white/5 border border-white/10 text-[13px] text-white placeholder:text-gray-500 outline-none focus:border-blue-500/50" />
                                    </div>
                                    {popular.length > 0 && <div className="px-4 pt-2 pb-1 text-[11px] text-gray-500">{t("region_popular")}</div>}
                                    {popular.map(item)}
                                    {rest.length > 0 && <div className="px-4 pt-3 pb-1 text-[11px] text-gray-500 border-t border-white/5 mt-1">{t("region_all")}</div>}
                                    {rest.map(item)}
                                    {!popular.length && !rest.length && <div className="px-4 py-3 text-[13px] text-gray-500">—</div>}
                                </>
                            );
                        })() : def.options.map(opt => (
                            <button
                                key={opt.id}
                                onClick={() => { onChange(def.param, opt.id); setOpen(false); }}
                                className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors first:rounded-t-2xl last:rounded-b-2xl"
                            >
                                <span className={clsx("font-medium", opt.id === currentValue ? "text-blue-400" : "text-gray-300")}>
                                    {def.param === "region" ? t(opt.label) : t(getTranslationKey(opt.id, def.param))}
                                </span>
                            </button>
                        ))}
                        
                        {def.param === "date_filter" && (
                            <div className="px-4 py-3 border-t border-white/10 flex flex-col gap-2 mt-1">
                                <div className="text-[11px] font-bold text-gray-400 uppercase tracking-wider mb-1">{t("custom_range")}</div>
                                <div className="flex flex-col gap-1.5">
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="text-[12px] text-gray-300 min-w-[75px]">{t("from")}</span>
                                        <input type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white focus:outline-none focus:border-blue-500 color-scheme-dark flex-1" style={{colorScheme: 'dark'}} />
                                    </div>
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="text-[12px] text-gray-300 min-w-[75px]">{t("to")}</span>
                                        <input type="date" value={toDate} onChange={e => setToDate(e.target.value)} className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white focus:outline-none focus:border-blue-500 color-scheme-dark flex-1" style={{colorScheme: 'dark'}} />
                                    </div>
                                    <button 
                                        onClick={() => {
                                            if (fromDate || toDate) {
                                                const urlParams = new URLSearchParams(window.location.search);
                                                urlParams.set("date_filter", "custom");
                                                if (fromDate) urlParams.set("from_date", fromDate);
                                                if (toDate) urlParams.set("to_date", toDate);
                                                window.location.href = `${window.location.pathname}?${urlParams.toString()}`;
                                            }
                                        }}
                                        className="mt-2 w-full bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold py-1.5 rounded transition-colors"
                                    >
                                        {t("apply")}
                                    </button>
                                </div>
                            </div>
                        )}
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}

function LensDropdown({ searchParams, onOpenSettings }: { searchParams: URLSearchParams, onOpenSettings: () => void }) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const [coords, setCoords] = useState({ top: 0, left: 0, width: 0 });
    const btnRef = useRef<HTMLButtonElement>(null);
    const menuRef = useRef<HTMLDivElement>(null);
    const { lenses } = useLenses();
    
    const activeLenses = lenses.filter(l => l.isActive);
    const currentLensId = searchParams.get("lens") || "all";
    const currentLens = activeLenses.find(l => l.id === currentLensId);
    
    const isActive = currentLensId !== "all";
    const displayLabel = currentLens ? currentLens.name : t("lens");

    const updateCoords = useCallback(() => {
        if (btnRef.current) {
            const rect = btnRef.current.getBoundingClientRect();
            setCoords({
                top: rect.bottom + 8,
                left: rect.left,
                width: 220
            });
        }
    }, []);

    useEffect(() => {
        if (open) {
            updateCoords();
            window.addEventListener("resize", updateCoords);
            window.addEventListener("scroll", updateCoords, true);
        }
        return () => {
            window.removeEventListener("resize", updateCoords);
            window.removeEventListener("scroll", updateCoords, true);
        };
    }, [open, updateCoords]);

    useEffect(() => {
        const handleOutside = (e: MouseEvent) => {
            if (open && menuRef.current && !menuRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        };
        document.addEventListener("mousedown", handleOutside);
        return () => document.removeEventListener("mousedown", handleOutside);
    }, [open]);

    const setLens = (id: string) => {
        const urlParams = new URLSearchParams(window.location.search);
        if (id === "all") {
            urlParams.delete("lens");
        } else {
            urlParams.set("lens", id);
        }
        window.location.href = `${window.location.pathname}?${urlParams.toString()}`;
    };

    return (
        <div className="relative" ref={menuRef}>
            <button
                ref={btnRef}
                onClick={() => setOpen(!open)}
                className={clsx(
                    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold transition-all border whitespace-nowrap",
                    isActive
                        ? "bg-[#8ab4f8]/15 border-[#8ab4f8]/40 text-[#8ab4f8]"
                        : "bg-white/5 border-white/8 text-gray-400 hover:text-white hover:bg-white/10 hover:border-white/15"
                )}
            >
                {displayLabel}
                <ChevronDown className={clsx("w-3 h-3 transition-transform", open && "rotate-180")} />
            </button>

            <AnimatePresence>
                {open && (
                    <motion.div
                        initial={{ opacity: 0, y: -5 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -5 }}
                        transition={{ duration: 0.15 }}
                        style={{ top: coords.top, left: coords.left, minWidth: coords.width }}
                        className="bg-[#1c1c1c] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] z-[9999] scrollbar-thin scrollbar-thumb-white/10 scrollbar-track-transparent fixed max-h-[60vh] overflow-y-auto flex flex-col py-1"
                    >
                        <button
                            onClick={() => setLens("all")}
                            className="w-full flex items-center justify-between px-4 py-2 text-left text-[13px] hover:bg-white/5 transition-colors"
                        >
                            <span className={clsx("font-bold", currentLensId === "all" ? "text-white" : "text-gray-300")}>All</span>
                        </button>
                        
                        <div className="my-1 border-t border-white/10" />

                        {activeLenses.map(opt => (
                            <button
                                key={opt.id}
                                onClick={() => setLens(opt.id)}
                                className="w-full flex items-center justify-between px-4 py-2 text-left text-[13px] hover:bg-white/5 transition-colors"
                            >
                                <span className={clsx("font-medium", opt.id === currentLensId ? "text-white" : "text-gray-300")}>
                                    {opt.name}
                                </span>
                            </button>
                        ))}

                        <div className="my-1 border-t border-white/10" />
                        
                        <button
                            onClick={() => {
                                setOpen(false);
                                onOpenSettings();
                            }}
                            className="w-full flex items-center px-4 py-2 text-left text-[13px] text-gray-300 hover:text-white hover:bg-white/5 transition-colors"
                        >
                            Edit
                        </button>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}

function OptionsDropdown({ searchParams }: { searchParams: URLSearchParams }) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const [coords, setCoords] = useState({ top: 0, right: 0, width: 0 });
    const btnRef = useRef<HTMLButtonElement>(null);
    const menuRef = useRef<HTMLDivElement>(null);
    
    const currentMode = searchParams.get("mode") || "personalized";
    const isActive = currentMode !== "personalized";

    const updateCoords = useCallback(() => {
        if (btnRef.current) {
            const rect = btnRef.current.getBoundingClientRect();
            // Dropdown goes below the button, aligned right to the button or left
            setCoords({
                top: rect.bottom + 8,
                right: window.innerWidth - rect.right,
                width: 160
            });
        }
    }, []);

    useEffect(() => {
        if (open) {
            updateCoords();
            window.addEventListener("resize", updateCoords);
            window.addEventListener("scroll", updateCoords, true);
        }
        return () => {
            window.removeEventListener("resize", updateCoords);
            window.removeEventListener("scroll", updateCoords, true);
        };
    }, [open, updateCoords]);

    useEffect(() => {
        const handleOutside = (e: MouseEvent) => {
            if (open && menuRef.current && !menuRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        };
        document.addEventListener("mousedown", handleOutside);
        return () => document.removeEventListener("mousedown", handleOutside);
    }, [open]);

    const setMode = (mode: string) => {
        const urlParams = new URLSearchParams(window.location.search);
        if (mode === "personalized") {
            urlParams.delete("mode");
        } else {
            urlParams.set("mode", mode);
        }
        window.location.href = `${window.location.pathname}?${urlParams.toString()}`;
    };

    return (
        <div className="relative" ref={menuRef}>
            <button
                ref={btnRef}
                onClick={() => setOpen(!open)}
                className={clsx(
                    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold transition-all border whitespace-nowrap",
                    isActive
                        ? "bg-blue-500/15 border-blue-500/40 text-blue-400"
                        : "bg-white/5 border-white/8 text-gray-400 hover:text-white hover:bg-white/10 hover:border-white/15"
                )}
            >
                {t("options")}
                <ChevronDown className={clsx("w-3 h-3 transition-transform", open && "rotate-180")} />
            </button>

            <AnimatePresence>
                {open && (
                    <motion.div
                        initial={{ opacity: 0, y: -5 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -5 }}
                        transition={{ duration: 0.15 }}
                        style={{ top: coords.top, right: coords.right }}
                        className="min-w-[160px] bg-[#1c1c1c] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] z-[9999] py-1 fixed"
                    >
                        <button
                            onClick={() => setMode("verbatim")}
                            className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors first:rounded-t-2xl last:rounded-b-2xl"
                        >
                            <span className={clsx("font-medium", currentMode === "verbatim" ? "text-blue-400" : "text-gray-300")}>
                                {t("opt_verbatim") || "Verbatim"}
                            </span>
                        </button>
                        
                        <div className="border-t border-dashed border-white/10 my-1 mx-3" />
                        
                        <button
                            onClick={() => setMode("personalized")}
                            className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors first:rounded-t-2xl last:rounded-b-2xl"
                        >
                            <span className={clsx("font-medium", currentMode === "personalized" ? "text-blue-400" : "text-gray-300")}>
                                {t("opt_personalized") || "Personalized"}
                            </span>
                        </button>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}

// ─── Main FilterBar ──────────────────────────────────────────
export default function FilterBar({
    filters,
    total,
    timeSecs,
    metasearch,
}: {
    filters: FilterDef[];
    total: number;
    timeSecs: number;
    metasearch?: boolean;
}) {
    const { t } = useTranslation();
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    
    const [showAdvanced, setShowAdvanced] = useState(false);
    const [showLensSettings, setShowLensSettings] = useState(false);

    const handleChange = useCallback((param: string, value: string) => {
        if (param === "region") {
            try {
                const s = JSON.parse(localStorage.getItem("rover_settings") || "{}");
                s.region = value;
                localStorage.setItem("rover_settings", JSON.stringify(s));
                window.dispatchEvent(new Event("storage"));
            } catch {}
            window.location.reload();
            return;
        }

        const params = new URLSearchParams(searchParams.toString());
        // Reset page on filter change
        params.delete("page");
        if (value === "any" || value === "anytime" || value === "relevance") {
            params.delete(param);
        } else {
            params.set(param, value);
        }
        router.push(`${pathname}?${params.toString()}`);
    }, [router, pathname, searchParams]);

    const hasActiveFilters = filters.some(f => {
        const val = searchParams.get(f.param);
        return val && val !== "any" && val !== "anytime" && val !== "relevance";
    }) || searchParams.get("mode") === "verbatim" || searchParams.has("lens");

    const clearAll = () => {
        const params = new URLSearchParams(searchParams.toString());
        filters.forEach(f => params.delete(f.param));
        params.delete("page");
        params.delete("mode");
        params.delete("lens");
        router.push(`${pathname}?${params.toString()}`);
    };

    return (
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between mb-6 sm:mb-10 gap-3 sm:gap-4 min-h-[32px]">
            {/* Stats — left side */}
            <div className="flex flex-col gap-1.5">
                <div className="text-[10px] uppercase font-black text-gray-500 tracking-[0.3em] flex items-center gap-3 shrink-0">
                    <div className="w-6 h-[1px] bg-blue-500/30 hidden sm:block" />
                    <span>{t("results_count", { total: total.toLocaleString() })}</span>
                    <span className="text-gray-700">•</span>
                    <span>{timeSecs.toFixed(3)}s</span>
                </div>
            </div>

            {/* Filters — right side (hidden on mobile) */}
            <div className="hidden sm:flex flex-wrap items-center gap-2 sm:justify-end w-full sm:w-auto pb-1 sm:pb-0">
                {hasActiveFilters && (
                    <button
                        onClick={clearAll}
                        className="flex items-center gap-1 px-2.5 py-1.5 rounded-full text-[11px] font-bold text-gray-500 hover:text-red-400 transition-colors border border-white/5 hover:border-red-500/20 shrink-0"
                    >
                        {t("clear_filters")}
                    </button>
                )}
                <div className="w-px h-4 bg-white/10 hidden sm:block" />
                <SlidersHorizontal className="w-3.5 h-3.5 text-gray-600 shrink-0 hidden sm:block" />
                <LensDropdown searchParams={searchParams} onOpenSettings={() => setShowLensSettings(true)} />

                {filters.map(f => {
                    let currentValue = searchParams.get(f.param) ?? (f.options[0]?.id ?? "");
                    if (f.param === "region") {
                        try {
                            const s = JSON.parse(localStorage.getItem("rover_settings") || "{}");
                            currentValue = s.region || "global";
                        } catch {
                            currentValue = "global";
                        }
                    }
                    return (
                        <FilterDropdown
                            key={f.param}
                            def={f}
                            currentValue={currentValue}
                            onChange={handleChange}
                        />
                    );
                })}

                <OptionsDropdown searchParams={searchParams} />

                <button
                    onClick={() => setShowAdvanced(true)}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold transition-all border whitespace-nowrap bg-white/5 border-white/8 text-gray-400 hover:text-white hover:bg-white/10 hover:border-white/15"
                >
                    {t("advanced")}
                </button>
            </div>
            
            <AdvancedSearchModal 
                isOpen={showAdvanced}
                onClose={() => setShowAdvanced(false)}
            />

            <LensSettingsModal
                isOpen={showLensSettings}
                onClose={() => setShowLensSettings(false)}
            />
        </div>
    );
}
