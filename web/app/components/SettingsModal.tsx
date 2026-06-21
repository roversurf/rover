"use client";

import { X, Moon, Sun, Shield, Globe, Languages, Check, Zap, ArrowRight, Newspaper } from "lucide-react";
import { useState, useEffect, useCallback, useRef } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../lib/i18n";

// Settings stored in localStorage
export interface UserSettings {
    theme: "system" | "dark" | "light" | "midnight" | "graphite" | "nordic" | "terminal" | "high-contrast" | "frosted" | "twilight";
    accentColor: string;
    fontFamily?: string;
    pageWidth?: string;
    cornerRounding?: string;
    glassmorphism?: boolean;
    infiniteScroll?: boolean;
    keyboardShortcuts?: boolean;
    autoFocus?: boolean;
    autoComplete?: boolean;
    openInNewTab?: boolean;
    snippetStyle?: string;
    faviconStyle?: string;
    urlStyle?: string;
    linkUnderlineStyle?: string;
    resultSeparatorStyle?: string;
    safeSearch: boolean;
    region: string;
    language: string;
    advancedFeatures: boolean;
    enableAiAnswers: boolean;
    aiTone: string;
    aiTypingEffect: boolean;
    enableKnowledgePanels: boolean;
    enableSmartTranslation: boolean;
    enablePAA: boolean;
    dataSaver: boolean;
    prefetchLinks: boolean;
    uiAnimations: boolean;
    autoPlayVideos: boolean;
    developerMode?: boolean;
    customCSS?: string;
    enableNews: boolean;
    enableSlidingBar: boolean;
    enableHomeSearchButtons: boolean;
    enableGlowEffect: boolean;
}

export const DEFAULT_SETTINGS: UserSettings = {
    theme: "system",
    accentColor: "blue", // This will be handled uniquely depending on if it's Rover or Roveric
    fontFamily: "Inter",
    pageWidth: "standard",
    cornerRounding: "soft",
    glassmorphism: true,
    infiniteScroll: false,
    keyboardShortcuts: false,
    autoFocus: false,
    autoComplete: true,
    openInNewTab: false,
    snippetStyle: "normal",
    faviconStyle: "normal",
    urlStyle: "breadcrumb",
    linkUnderlineStyle: "hover",
    resultSeparatorStyle: "hidden",
    safeSearch: false,
    region: "global",
    language: "tr",
    enableSlidingBar: false,
    enableHomeSearchButtons: false,
    enableGlowEffect: true,
    enableAiAnswers: true,
    aiTone: "balanced",
    aiTypingEffect: true,
    enableKnowledgePanels: true,
    enableSmartTranslation: true,
    enablePAA: true,
    dataSaver: false,
    prefetchLinks: false,
    uiAnimations: true,
    autoPlayVideos: true,
    developerMode: false,
    customCSS: "",
    enableNews: false
};

export function loadSettings(): UserSettings {
    if (typeof window === "undefined") return DEFAULT_SETTINGS;
    try {
        const raw = localStorage.getItem("rover_settings");
        if (!raw) {
            // Automatic detection for first-time users
            const browserLang = navigator.language.split("-")[0];
            const initialLang = ["tr", "it", "es", "nl", "ar", "ko", "de", "fr", "az", "en", "pt", "ja", "zh", "ru", "hi", "id"].includes(browserLang) 
                ? (browserLang as UserSettings["language"])
                : "en";
            
            return { ...DEFAULT_SETTINGS, language: initialLang };
        }
        const parsed = JSON.parse(raw);
        if (parsed.theme === undefined && parsed.darkMode !== undefined) {
            parsed.theme = parsed.darkMode ? "dark" : "light";
            delete parsed.darkMode;
        }
        return { ...DEFAULT_SETTINGS, ...parsed };
    } catch {
        return DEFAULT_SETTINGS;
    }
}

export function saveSettings(settings: UserSettings): void {
    if (typeof window === "undefined") return;
    localStorage.setItem("rover_settings", JSON.stringify(settings));
    // Dispatch custom event so other components can react
    window.dispatchEvent(new CustomEvent("rover-settings-changed", { detail: settings }));
}

export const ROVERIC_DEFAULT_SETTINGS: UserSettings = {
    ...DEFAULT_SETTINGS,
    accentColor: "emerald",
    enableAiAnswers: false,
    enableKnowledgePanels: false,
    safeSearch: true,
};

export function loadRovericSettings(): UserSettings {
    if (typeof window === "undefined") return ROVERIC_DEFAULT_SETTINGS;
    try {
        const raw = localStorage.getItem("roveric_settings");
        if (!raw) {
            const browserLang = navigator.language.split("-")[0];
            const initialLang = ["tr", "it", "es", "nl", "ar", "ko", "de", "fr", "az", "en", "pt", "ja", "zh", "ru", "hi", "id"].includes(browserLang)
                ? (browserLang as UserSettings["language"])
                : "en";
            return { ...ROVERIC_DEFAULT_SETTINGS, language: initialLang };
        }
        const parsed = JSON.parse(raw);
        if (parsed.theme === undefined && parsed.darkMode !== undefined) {
            parsed.theme = parsed.darkMode ? "dark" : "light";
            delete parsed.darkMode;
        }
        return { ...ROVERIC_DEFAULT_SETTINGS, ...parsed };
    } catch {
        return ROVERIC_DEFAULT_SETTINGS;
    }
}

export function saveRovericSettings(settings: UserSettings): void {
    if (typeof window === "undefined") return;
    localStorage.setItem("roveric_settings", JSON.stringify(settings));
    window.dispatchEvent(new CustomEvent("roveric-settings-changed", { detail: settings }));
}


export const REGIONS = [
    { id: "global", labelKey: "reg_global" },
    { id: "af", labelKey: "reg_af" },
    { id: "al", labelKey: "reg_al" },
    { id: "dz", labelKey: "reg_dz" },
    { id: "ad", labelKey: "reg_ad" },
    { id: "ao", labelKey: "reg_ao" },
    { id: "ar", labelKey: "reg_ar" },
    { id: "am", labelKey: "reg_am" },
    { id: "au", labelKey: "reg_au" },
    { id: "at", labelKey: "reg_at" },
    { id: "az", labelKey: "reg_az" },
    { id: "bs", labelKey: "reg_bs" },
    { id: "bh", labelKey: "reg_bh" },
    { id: "bd", labelKey: "reg_bd" },
    { id: "bb", labelKey: "reg_bb" },
    { id: "by", labelKey: "reg_by" },
    { id: "be", labelKey: "reg_be" },
    { id: "bz", labelKey: "reg_bz" },
    { id: "bj", labelKey: "reg_bj" },
    { id: "bt", labelKey: "reg_bt" },
    { id: "bo", labelKey: "reg_bo" },
    { id: "ba", labelKey: "reg_ba" },
    { id: "bw", labelKey: "reg_bw" },
    { id: "br", labelKey: "reg_br" },
    { id: "bn", labelKey: "reg_bn" },
    { id: "bg", labelKey: "reg_bg" },
    { id: "bf", labelKey: "reg_bf" },
    { id: "bi", labelKey: "reg_bi" },
    { id: "kh", labelKey: "reg_kh" },
    { id: "cm", labelKey: "reg_cm" },
    { id: "ca", labelKey: "reg_ca" },
    { id: "cv", labelKey: "reg_cv" },
    { id: "cf", labelKey: "reg_cf" },
    { id: "td", labelKey: "reg_td" },
    { id: "cl", labelKey: "reg_cl" },
    { id: "cn", labelKey: "reg_cn" },
    { id: "co", labelKey: "reg_co" },
    { id: "km", labelKey: "reg_km" },
    { id: "cg", labelKey: "reg_cg" },
    { id: "cd", labelKey: "reg_cd" },
    { id: "cr", labelKey: "reg_cr" },
    { id: "hr", labelKey: "reg_hr" },
    { id: "cu", labelKey: "reg_cu" },
    { id: "cy", labelKey: "reg_cy" },
    { id: "cz", labelKey: "reg_cz" },
    { id: "dk", labelKey: "reg_dk" },
    { id: "dj", labelKey: "reg_dj" },
    { id: "dm", labelKey: "reg_dm" },
    { id: "do", labelKey: "reg_do" },
    { id: "ec", labelKey: "reg_ec" },
    { id: "eg", labelKey: "reg_eg" },
    { id: "sv", labelKey: "reg_sv" },
    { id: "gq", labelKey: "reg_gq" },
    { id: "er", labelKey: "reg_er" },
    { id: "ee", labelKey: "reg_ee" },
    { id: "sz", labelKey: "reg_sz" },
    { id: "et", labelKey: "reg_et" },
    { id: "fj", labelKey: "reg_fj" },
    { id: "fi", labelKey: "reg_fi" },
    { id: "fr", labelKey: "reg_fr" },
    { id: "ga", labelKey: "reg_ga" },
    { id: "gm", labelKey: "reg_gm" },
    { id: "ge", labelKey: "reg_ge" },
    { id: "de", labelKey: "reg_de" },
    { id: "gh", labelKey: "reg_gh" },
    { id: "gr", labelKey: "reg_gr" },
    { id: "gd", labelKey: "reg_gd" },
    { id: "gt", labelKey: "reg_gt" },
    { id: "gn", labelKey: "reg_gn" },
    { id: "gw", labelKey: "reg_gw" },
    { id: "gy", labelKey: "reg_gy" },
    { id: "ht", labelKey: "reg_ht" },
    { id: "hn", labelKey: "reg_hn" },
    { id: "hu", labelKey: "reg_hu" },
    { id: "is", labelKey: "reg_is" },
    { id: "in", labelKey: "reg_in" },
    { id: "id", labelKey: "reg_id" },
    { id: "ir", labelKey: "reg_ir" },
    { id: "iq", labelKey: "reg_iq" },
    { id: "ie", labelKey: "reg_ie" },
    { id: "il", labelKey: "reg_il" },
    { id: "it", labelKey: "reg_it" },
    { id: "jm", labelKey: "reg_jm" },
    { id: "jp", labelKey: "reg_jp" },
    { id: "jo", labelKey: "reg_jo" },
    { id: "kz", labelKey: "reg_kz" },
    { id: "ke", labelKey: "reg_ke" },
    { id: "ki", labelKey: "reg_ki" },
    { id: "kp", labelKey: "reg_kp" },
    { id: "kr", labelKey: "reg_kr" },
    { id: "kw", labelKey: "reg_kw" },
    { id: "kg", labelKey: "reg_kg" },
    { id: "la", labelKey: "reg_la" },
    { id: "lv", labelKey: "reg_lv" },
    { id: "lb", labelKey: "reg_lb" },
    { id: "ls", labelKey: "reg_ls" },
    { id: "lr", labelKey: "reg_lr" },
    { id: "ly", labelKey: "reg_ly" },
    { id: "li", labelKey: "reg_li" },
    { id: "lt", labelKey: "reg_lt" },
    { id: "lu", labelKey: "reg_lu" },
    { id: "mg", labelKey: "reg_mg" },
    { id: "mw", labelKey: "reg_mw" },
    { id: "my", labelKey: "reg_my" },
    { id: "mv", labelKey: "reg_mv" },
    { id: "ml", labelKey: "reg_ml" },
    { id: "mt", labelKey: "reg_mt" },
    { id: "mh", labelKey: "reg_mh" },
    { id: "mr", labelKey: "reg_mr" },
    { id: "mu", labelKey: "reg_mu" },
    { id: "mx", labelKey: "reg_mx" },
    { id: "fm", labelKey: "reg_fm" },
    { id: "md", labelKey: "reg_md" },
    { id: "mc", labelKey: "reg_mc" },
    { id: "mn", labelKey: "reg_mn" },
    { id: "me", labelKey: "reg_me" },
    { id: "ma", labelKey: "reg_ma" },
    { id: "mz", labelKey: "reg_mz" },
    { id: "mm", labelKey: "reg_mm" },
    { id: "na", labelKey: "reg_na" },
    { id: "nr", labelKey: "reg_nr" },
    { id: "np", labelKey: "reg_np" },
    { id: "nl", labelKey: "reg_nl" },
    { id: "nz", labelKey: "reg_nz" },
    { id: "ni", labelKey: "reg_ni" },
    { id: "ne", labelKey: "reg_ne" },
    { id: "ng", labelKey: "reg_ng" },
    { id: "mk", labelKey: "reg_mk" },
    { id: "no", labelKey: "reg_no" },
    { id: "om", labelKey: "reg_om" },
    { id: "pk", labelKey: "reg_pk" },
    { id: "pw", labelKey: "reg_pw" },
    { id: "pa", labelKey: "reg_pa" },
    { id: "pg", labelKey: "reg_pg" },
    { id: "py", labelKey: "reg_py" },
    { id: "pe", labelKey: "reg_pe" },
    { id: "ph", labelKey: "reg_ph" },
    { id: "pl", labelKey: "reg_pl" },
    { id: "pt", labelKey: "reg_pt" },
    { id: "qa", labelKey: "reg_qa" },
    { id: "ro", labelKey: "reg_ro" },
    { id: "ru", labelKey: "reg_ru" },
    { id: "rw", labelKey: "reg_rw" },
    { id: "ws", labelKey: "reg_ws" },
    { id: "sm", labelKey: "reg_sm" },
    { id: "st", labelKey: "reg_st" },
    { id: "sa", labelKey: "reg_sa" },
    { id: "sn", labelKey: "reg_sn" },
    { id: "rs", labelKey: "reg_rs" },
    { id: "sc", labelKey: "reg_sc" },
    { id: "sl", labelKey: "reg_sl" },
    { id: "sg", labelKey: "reg_sg" },
    { id: "sk", labelKey: "reg_sk" },
    { id: "si", labelKey: "reg_si" },
    { id: "sb", labelKey: "reg_sb" },
    { id: "so", labelKey: "reg_so" },
    { id: "za", labelKey: "reg_za" },
    { id: "ss", labelKey: "reg_ss" },
    { id: "es", labelKey: "reg_es" },
    { id: "lk", labelKey: "reg_lk" },
    { id: "sd", labelKey: "reg_sd" },
    { id: "sr", labelKey: "reg_sr" },
    { id: "se", labelKey: "reg_se" },
    { id: "ch", labelKey: "reg_ch" },
    { id: "sy", labelKey: "reg_sy" },
    { id: "tw", labelKey: "reg_tw" },
    { id: "tj", labelKey: "reg_tj" },
    { id: "tz", labelKey: "reg_tz" },
    { id: "th", labelKey: "reg_th" },
    { id: "tg", labelKey: "reg_tg" },
    { id: "to", labelKey: "reg_to" },
    { id: "tt", labelKey: "reg_tt" },
    { id: "tn", labelKey: "reg_tn" },
    { id: "tr", labelKey: "reg_tr" },
    { id: "tm", labelKey: "reg_tm" },
    { id: "tv", labelKey: "reg_tv" },
    { id: "ug", labelKey: "reg_ug" },
    { id: "ua", labelKey: "reg_ua" },
    { id: "ae", labelKey: "reg_ae" },
    { id: "gb", labelKey: "reg_gb" },
    { id: "us", labelKey: "reg_us" },
    { id: "uy", labelKey: "reg_uy" },
    { id: "uz", labelKey: "reg_uz" },
    { id: "vu", labelKey: "reg_vu" },
    { id: "va", labelKey: "reg_va" },
    { id: "ve", labelKey: "reg_ve" },
    { id: "vn", labelKey: "reg_vn" },
    { id: "ye", labelKey: "reg_ye" },
    { id: "zm", labelKey: "reg_zm" },
    { id: "zw", labelKey: "reg_zw" },
];

export const LANGUAGES = [
    { id: "tr", labelKey: "lang_tr" },
    { id: "it", labelKey: "lang_it" },
    { id: "es", labelKey: "lang_es" },
    { id: "nl", labelKey: "lang_nl" },
    { id: "ar", labelKey: "lang_ar" },
    { id: "ko", labelKey: "lang_ko" },
    { id: "de", labelKey: "lang_de" },
    { id: "fr", labelKey: "lang_fr" },
    { id: "az", labelKey: "lang_az" },
    { id: "en", labelKey: "lang_en" },
    { id: "pt", labelKey: "lang_pt" },
    { id: "ja", labelKey: "lang_ja" },
    { id: "zh", labelKey: "lang_zh" },
    { id: "hi", labelKey: "lang_hi" },
    { id: "id", labelKey: "lang_id" },
];

interface SettingsModalProps {
    isOpen: boolean;
    onClose: () => void;
}

function Toggle({ enabled, onChange }: { enabled: boolean; onChange: (v: boolean) => void }) {
    const isRoveric = typeof window !== "undefined" && window.location.pathname.includes("/roveric");
    const bgClass = isRoveric ? "bg-emerald-600" : "bg-blue-600";
    return (
        <button
            type="button"
            role="switch"
            aria-checked={enabled}
            onClick={() => onChange(!enabled)}
            className={`relative w-12 h-6 rounded-full transition-colors duration-200 ${enabled ? bgClass : "bg-gray-600"}`}
        >
            <motion.div
                animate={{ x: enabled ? 24 : 2 }}
                transition={{ type: "spring", stiffness: 500, damping: 30 }}
                className="absolute top-1 w-4 h-4 bg-white rounded-full shadow-md"
            />
        </button>
    );
}

function Selector({ value, options, onChange }: { value: string; options: { id: string; labelKey?: string; label?: string }[]; onChange: (id: string) => void }) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const containerRef = useRef<HTMLDivElement>(null);
    const selected = options.find(o => o.id === value) || options[0];
    const displayLabel = selected.labelKey ? t(selected.labelKey) : (selected.label || selected.id);

    const isRoveric = typeof window !== "undefined" && window.location.pathname.includes("/roveric");
    const textClass = isRoveric ? "text-emerald-400 hover:text-emerald-300" : "text-blue-400 hover:text-blue-300";
    const checkClass = isRoveric ? "text-emerald-500" : "text-blue-500";
    const selectedTextClass = isRoveric ? "text-emerald-400" : "text-blue-400";

    return (
        <div className="relative" ref={containerRef}>
            <button
                onClick={() => setOpen(!open)}
                className={`text-sm transition-colors cursor-pointer font-medium ${textClass}`}
            >
                {displayLabel}
            </button>
            <AnimatePresence>
                {open && (
                    <>
                        <div className="fixed inset-0 z-[110]" onClick={() => setOpen(false)} />
                        <motion.div
                            initial={{ opacity: 0, y: 4, scale: 0.97 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 4, scale: 0.97 }}
                            transition={{ duration: 0.12 }}
                            className="absolute right-0 top-full mt-2 min-w-[160px] bg-[#1c1c1c] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] overflow-hidden z-[120] max-h-[300px] overflow-y-auto"
                        >
                            {options.map(opt => (
                                <button
                                    key={opt.id}
                                    onClick={() => { onChange(opt.id); setOpen(false); }}
                                    className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors"
                                >
                                    <span className={`font-medium ${opt.id === value ? selectedTextClass : "text-gray-300"}`}>
                                        {opt.labelKey ? t(opt.labelKey) : (opt.label || opt.id)}
                                    </span>
                                    {opt.id === value && <Check className={`w-3.5 h-3.5 ${checkClass}`} />}
                                </button>
                            ))}
                        </motion.div>
                    </>
                )}
            </AnimatePresence>
        </div>
    );
}

export default function SettingsModal({ isOpen, onClose }: SettingsModalProps) {
    const { t } = useTranslation();
    const pathname = usePathname();
    const isRoveric = pathname?.includes("/roveric") || false;
    const [settings, setSettings] = useState<UserSettings>(DEFAULT_SETTINGS);
    const [saved, setSaved] = useState(false);
    const [mounted, setMounted] = useState(false);

    useEffect(() => {
        setMounted(true);
    }, []);

    const update = useCallback((partial: Partial<UserSettings>) => {
        setSettings(prev => {
            const next = { ...prev, ...partial };
            setSaved(false);
            if (isRoveric) {
                saveRovericSettings(next);
            } else {
                saveSettings(next);
            }
            return next;
        });
    }, [isRoveric]);

    useEffect(() => {
        if (isOpen) {
            setSettings(isRoveric ? loadRovericSettings() : loadSettings());
            setSaved(false);
        }
    }, [isOpen, isRoveric]);

    // Region detection on first open if still global
    useEffect(() => {
        if (isOpen && settings.region === "global" && !localStorage.getItem("rover_region_autodetected")) {
            fetch("https://ipapi.co/json/")
                .then(res => res.json())
                .then(data => {
                    if (data.country_code) {
                        const code = data.country_code.toLowerCase();
                        if (REGIONS.some(r => r.id === code)) {
                            const updates: Partial<UserSettings> = { region: code };
                            // If language is still default or matches first-time detection, try to sync it with region
                            if (LANGUAGES.some(l => l.id === code)) {
                                updates.language = code;
                            }
                            update(updates);
                        }
                    }
                })
                .catch(() => {})
                .finally(() => {
                    localStorage.setItem("rover_region_autodetected", "true");
                });
        }
    }, [isOpen, settings.region, update]);

    const handleSave = () => {
        if (isRoveric) {
            saveRovericSettings(settings);
        } else {
            saveSettings(settings);
        }
        setSaved(true);
        setTimeout(() => onClose(), 400);
    };

    const modalContent = (
        <AnimatePresence>
            {isOpen && (
                <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4">
                    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
                    <motion.div initial={{ opacity: 0, scale: 0.95, y: 20 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.95, y: 20 }} className="relative bg-[#202124] border border-white/10 rounded-3xl w-full max-w-lg overflow-visible shadow-2xl">
                        <div className="flex items-center justify-between p-6 border-b border-white/5">
                            <h2 className="text-xl font-medium text-white flex items-center gap-2">
                                {t("settings")}
                            </h2>
                            <button onClick={onClose} className="p-2 hover:bg-white/5 rounded-full transition-colors text-gray-400">
                                <X className="w-5 h-5" />
                            </button>
                        </div>

                        <div className="p-6 space-y-8">
                            {/* Appearance */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">{t("appearance")}</h3>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        {settings.theme === "light" ? <Sun className="w-5 h-5 text-yellow-400" /> : <Moon className={`w-5 h-5 ${isRoveric ? 'text-emerald-400' : 'text-blue-400'}`} />}
                                        <span className="text-gray-200">{t("theme")}</span>
                                    </div>
                                    <Selector
                                        value={settings.theme}
                                        options={[
                                            { id: "system", label: t("device_theme") },
                                            { id: "dark", label: t("dark") },
                                            { id: "light", label: t("light") },
                                            { id: "midnight", label: t("settings_theme_midnight") },
                                            { id: "graphite", label: t("settings_theme_graphite") },
                                            { id: "nordic", label: t("settings_theme_nordic") },
                                            { id: "terminal", label: t("settings_theme_terminal") },
                                            { id: "high-contrast", label: t("settings_theme_high_contrast") },
                                            { id: "frosted", label: t("settings_theme_frosted") },
                                            { id: "twilight", label: t("settings_theme_twilight") }
                                        ]}
                                        onChange={(id) => update({ theme: id as UserSettings["theme"] })}
                                    />
                                </div>
                            </div>

                            {/* Privacy */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">{t("privacy_safety")}</h3>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <Shield className={`w-5 h-5 ${settings.safeSearch ? (isRoveric ? "text-emerald-400" : "text-green-400") : "text-gray-500"}`} />
                                        <div>
                                            <span className="text-gray-200">{t("safe_search")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("safe_search_desc")}</p>
                                        </div>
                                    </div>
                                    <Toggle enabled={settings.safeSearch} onChange={(v) => update({ safeSearch: v })} />
                                </div>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <Newspaper className={`w-5 h-5 ${settings.enableNews ? (isRoveric ? "text-emerald-400" : "text-blue-400") : "text-gray-500"}`} />
                                        <div>
                                            <span className="text-gray-200">{t("settings_news_label")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("settings_news_desc")}</p>
                                        </div>
                                    </div>
                                    <Toggle enabled={settings.enableNews} onChange={(v) => update({ enableNews: v })} />
                                </div>
                            </div>

                            {/* Home Features */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">{t("appearance")}</h3>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <div className={`w-5 h-5 flex items-center justify-center rounded-md ${settings.enableGlowEffect ? (isRoveric ? 'bg-emerald-500/20' : 'bg-blue-500/20') : 'bg-gray-800'}`}>
                                            <Sun className={`w-3.5 h-3.5 ${settings.enableGlowEffect ? (isRoveric ? 'text-emerald-400' : 'text-blue-400') : 'text-gray-500'}`} />
                                        </div>
                                        <div>
                                            <span className="text-gray-200">{t("settings_glow_effect")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("settings_glow_effect_desc")}</p>
                                        </div>
                                    </div>
                                    <Toggle enabled={settings.enableGlowEffect ?? true} onChange={(v) => update({ enableGlowEffect: v })} />
                                </div>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <div className={`w-5 h-5 flex items-center justify-center rounded-md ${settings.enableSlidingBar ? (isRoveric ? 'bg-emerald-500/20' : 'bg-blue-500/20') : 'bg-gray-800'}`}>
                                            <Zap className={`w-3.5 h-3.5 ${settings.enableSlidingBar ? (isRoveric ? 'text-emerald-400' : 'text-blue-400') : 'text-gray-500'}`} />
                                        </div>
                                        <div>
                                            <span className="text-gray-200">{t("settings_sliding_bar")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("settings_sliding_bar_desc")}</p>
                                        </div>
                                    </div>
                                    <Toggle enabled={settings.enableSlidingBar ?? false} onChange={(v) => update({ enableSlidingBar: v })} />
                                </div>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <div className={`w-5 h-5 flex items-center justify-center rounded-md ${settings.enableHomeSearchButtons ? (isRoveric ? 'bg-emerald-500/20' : 'bg-blue-500/20') : 'bg-gray-800'}`}>
                                            <Newspaper className={`w-3.5 h-3.5 ${settings.enableHomeSearchButtons ? (isRoveric ? 'text-emerald-400' : 'text-blue-400') : 'text-gray-500'}`} />
                                        </div>
                                        <div>
                                            <span className="text-gray-200">{t("settings_home_buttons")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("settings_home_buttons_desc")}</p>
                                        </div>
                                    </div>
                                    <Toggle enabled={settings.enableHomeSearchButtons ?? false} onChange={(v) => update({ enableHomeSearchButtons: v })} />
                                </div>
                            </div>

                            {/* Language */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">{t("region_lang")}</h3>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <Globe className="w-5 h-5 text-purple-400" />
                                        <span className="text-gray-200">{t("region")}</span>
                                    </div>
                                    <Selector value={settings.region} options={REGIONS} onChange={(id) => update({ region: id })} />
                                </div>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <Languages className="w-5 h-5 text-orange-400" />
                                        <span className="text-gray-200">{t("interface_lang")}</span>
                                    </div>
                                    <Selector value={settings.language} options={LANGUAGES} onChange={(id) => update({ language: id })} />
                                </div>
                            </div>

                            <Link href={isRoveric ? "/roveric/settings" : "/settings"} className="block mt-6" onClick={onClose}>
                                <div className="bg-white/5 hover:bg-white/10 transition-colors border border-white/5 rounded-2xl p-4 flex items-center justify-between group cursor-pointer">
                                    <div className="flex items-center gap-4">
                                        <div className={`w-10 h-10 rounded-full flex items-center justify-center ${isRoveric ? 'bg-emerald-500/10' : 'bg-blue-500/10'}`}>
                                            <Zap className={`w-5 h-5 ${isRoveric ? 'text-emerald-400' : 'text-blue-400'}`} />
                                        </div>
                                        <div>
                                            <span className="text-sm font-medium text-gray-200">{t("settings_advanced_title")}</span>
                                            <p className="text-[11px] text-gray-500 mt-0.5">{t("settings_advanced_desc")}</p>
                                        </div>
                                    </div>
                                    <ArrowRight className="w-5 h-5 text-gray-500 group-hover:text-white transition-colors" />
                                </div>
                            </Link>
                        </div>

                        <div className="p-6 bg-white/5 border-t border-white/5 flex justify-between items-center rounded-b-3xl">
                            <AnimatePresence>
                                {saved && (
                                    <motion.span initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} className="text-sm text-green-400 font-medium flex items-center gap-1.5">
                                        <Check className="w-4 h-4" /> {t("saved")}
                                    </motion.span>
                                )}
                            </AnimatePresence>
                            <div className="flex gap-3 ml-auto">
                                <button onClick={onClose} className="px-6 py-2 rounded-xl text-sm font-medium text-gray-400 hover:text-white transition-colors">
                                    {t("cancel")}
                                </button>
                                <button onClick={handleSave} className={`keep-blue px-6 py-2 rounded-xl text-sm font-medium text-white shadow-lg transition-colors transition-shadow ${isRoveric ? 'bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/20' : 'bg-blue-600 hover:bg-blue-500 shadow-blue-600/20'}`}>
                                    {t("save_changes")}
                                </button>
                            </div>
                        </div>
                    </motion.div>
                </div>
            )}
        </AnimatePresence>
    );

    if (!mounted || typeof document === "undefined") return null;

    return createPortal(modalContent, document.body);
}
