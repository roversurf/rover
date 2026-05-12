"use client";

import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { useCallback } from "react";
import { ChevronDown, Check, SlidersHorizontal } from "lucide-react";
import { useState, useRef, useEffect } from "react";
import { clsx } from "clsx";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../../lib/i18n";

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
        "condition": "any_condition"
    };
    return map[param] || param;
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

    const selected = def.options.find(o => o.id === currentValue) ?? def.options[0];
    const isActive = selected.id !== "any" && selected.id !== "anytime" && selected.id !== "relevance";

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
        <>
            <button
                ref={btnRef}
                onClick={() => setOpen(!open)}
                className={clsx(
                    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold transition-all border whitespace-nowrap",
                    isActive || open
                        ? "bg-blue-500/15 border-blue-500/40 text-blue-400"
                        : "bg-white/5 border-white/8 text-gray-400 hover:text-white hover:bg-white/10 hover:border-white/15"
                )}
            >
                {isActive ? t(getTranslationKey(selected.id, def.param)) : t(getLabelKey(def.param))}
                <ChevronDown className={clsx("w-3 h-3 transition-transform", open && "rotate-180")} />
            </button>

            {/* Menu Rendered outside normal flow using fixed positioning to escape overflow-hidden */}
            <AnimatePresence>
                {open && (
                    <motion.div
                        ref={menuRef}
                        key={`dropdown-${def.param}`}
                        initial={{ opacity: 0, y: -4, scale: 0.97 }}
                        animate={{ opacity: 1, y: 0, scale: 1 }}
                        exit={{ opacity: 0, y: -4, scale: 0.97 }}
                        transition={{ duration: 0.12 }}
                        style={{
                            position: "fixed",
                            top: `${coords.top}px`,
                            right: `${coords.right}px`,
                        }}
                        className="min-w-[160px] bg-[#1c1c1c] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] overflow-hidden z-[9999]"
                    >
                        {def.options.map(opt => (
                            <button
                                key={opt.id}
                                onClick={() => { onChange(def.param, opt.id); setOpen(false); }}
                                className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors"
                            >
                                <span className={clsx("font-medium", opt.id === currentValue ? "text-blue-400" : "text-gray-300")}>
                                    {t(getTranslationKey(opt.id, def.param))}
                                </span>
                                {opt.id === currentValue && <Check className="w-3.5 h-3.5 text-blue-500" />}
                            </button>
                        ))}
                    </motion.div>
                )}
            </AnimatePresence>
        </>
    );
}

// ─── Main FilterBar ──────────────────────────────────────────
export default function FilterBar({
    filters,
    total,
    timeSecs,
}: {
    filters: FilterDef[];
    total: number;
    timeSecs: number;
}) {
    const { t } = useTranslation();
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();

    const handleChange = useCallback((param: string, value: string) => {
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
    });

    const clearAll = () => {
        const params = new URLSearchParams(searchParams.toString());
        filters.forEach(f => params.delete(f.param));
        params.delete("page");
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

            {/* Filters — right side */}
            <div className="flex flex-wrap items-center gap-2 sm:justify-end w-full sm:w-auto pb-1 sm:pb-0">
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
                {filters.map(f => (
                    <FilterDropdown
                        key={f.param}
                        def={f}
                        currentValue={searchParams.get(f.param) ?? (f.options[0]?.id ?? "")}
                        onChange={handleChange}
                    />
                ))}
            </div>
        </div>
    );
}
