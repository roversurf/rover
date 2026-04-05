"use client";

import { useState, useEffect, useRef } from "react";
import { Loader2, ArrowRightLeft, Copy, Check, Volume2, Search, ChevronDown } from "lucide-react";
import { API, SUPPORTED_LANGUAGES } from "../../config";
import { LANGUAGE_ALIASES } from "./languageMap";
import { clsx } from "clsx";
import { useTranslation } from "../../lib/i18n";

function LanguageDropdown({
    selected,
    onSelect,
    isSource
}: {
    selected: string,
    onSelect: (val: string) => void,
    isSource: boolean
}) {
    const [open, setOpen] = useState(false);
    const [search, setSearch] = useState("");
    const dropdownRef = useRef<HTMLDivElement>(null);
    const { t } = useTranslation();

    useEffect(() => {
        function handleClickOutside(e: MouseEvent) {
            if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        }
        document.addEventListener("mousedown", handleClickOutside);
        return () => document.removeEventListener("mousedown", handleClickOutside);
    }, []);

    const filtered = SUPPORTED_LANGUAGES.filter(l => l.name.toLowerCase().includes(search.toLowerCase()));

    return (
        <div className="relative z-[100]" ref={dropdownRef}>
            <button
                onClick={() => setOpen(!open)}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg hover:bg-white/10 transition-colors"
                title={selected}
            >
                <span className={clsx("font-bold text-sm truncate max-w-[120px] sm:max-w-[200px]", isSource ? "text-gray-300" : "text-blue-400")}>
                    {selected}
                </span>
                <ChevronDown className={clsx("w-4 h-4", isSource ? "text-gray-500" : "text-blue-500/50")} />
            </button>

            {open && (
                <div className={clsx(
                    "absolute top-full mt-2 w-[280px] bg-[#1a1a1b] border border-white/10 rounded-2xl shadow-xl overflow-hidden z-[1000]",
                    isSource ? "left-0" : "left-0 sm:left-auto sm:right-0"
                )}>
                    <div className="p-3 border-b border-white/10 bg-[#151515]">
                        <div className="relative">
                            <Search className="w-4 h-4 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
                            <input
                                autoFocus
                                type="text"
                                placeholder={t("search_languages")}
                                value={search}
                                onChange={e => setSearch(e.target.value)}
                                className="w-full bg-[#111111] border border-white/5 rounded-lg py-2 pl-9 pr-3 text-sm text-white outline-none focus:border-blue-500/50"
                            />
                        </div>
                    </div>
                    <div className="max-h-[300px] overflow-y-auto p-1" style={{ scrollbarWidth: 'thin', scrollbarColor: '#3c4043 transparent' }}>
                        <div className="flex flex-col">
                            {isSource && (
                                <button
                                    onClick={() => { onSelect("auto"); setOpen(false); }}
                                    className={clsx(
                                        "w-full text-left px-3 py-2 rounded-lg text-sm transition-colors shrink-0",
                                        selected === t("detect_language") ? "bg-blue-500/10 text-blue-400 font-bold" : "text-white"
                                    )}
                                >
                                    {t("detect_language")}
                                </button>
                            )}
                            {filtered.map(lang => {
                                const localizedName = t(`lang_${lang.code}`) !== `lang_${lang.code}` ? t(`lang_${lang.code}`) : lang.name;
                                return (
                                    <button
                                        key={lang.code}
                                        onClick={() => { onSelect(lang.name); setOpen(false); }}
                                        className={clsx(
                                            "w-full text-left px-3 py-2 rounded-lg text-sm transition-colors truncate",
                                            (selected === localizedName || selected === `${localizedName} - ${t("detected")}`) ? "bg-blue-500/10 text-blue-400 font-bold" : "text-[#dadce0]"
                                        )}
                                        title={localizedName}
                                    >
                                        {localizedName}
                                    </button>
                                );
                            })}
                        </div>
                        {filtered.length === 0 && (
                            <div className="p-8 text-center text-gray-500 text-sm">{t("no_languages_found")}</div>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}

const matchLangName = (query?: string) => {
    if (!query) return null;
    return LANGUAGE_ALIASES[query.toLowerCase()] || null;
};

export default function TranslateWidget({
    initialQuery,
    initialSourceLang,
    initialTargetLang
}: {
    initialQuery: string,
    initialSourceLang?: string,
    initialTargetLang?: string
}) {
    const { t } = useTranslation();
    const [sourceText, setSourceText] = useState(initialQuery || "");
    const [translatedText, setTranslatedText] = useState("");
    const [sourceLang, setSourceLang] = useState<string>(() => matchLangName(initialSourceLang) || "auto"); // "auto" or name
    const [targetLang, setTargetLang] = useState<string>(() => matchLangName(initialTargetLang) || "English");
    const [detectedLang, setDetectedLang] = useState("");
    const [isTranslating, setIsTranslating] = useState(false);
    const [copiedSource, setCopiedSource] = useState(false);
    const [copiedTarget, setCopiedTarget] = useState(false);

    const typingTimeoutRef = useRef<NodeJS.Timeout | null>(null);

    useEffect(() => {
        // Find browser language safely to set default target if not forced by intent
        if (!initialTargetLang && typeof navigator !== "undefined") {
            const browserLangCode = navigator.language.split("-")[0];
            const browserLangObj = SUPPORTED_LANGUAGES.find(l => l.code === browserLangCode);
            if (browserLangObj && browserLangObj.name !== "English") {
                setTargetLang(browserLangObj.name);
            }
        }
    }, [initialTargetLang]);

    useEffect(() => {
        setSourceText(initialQuery || "");
        setSourceLang(matchLangName(initialSourceLang) || "auto");
        setTargetLang(matchLangName(initialTargetLang) || "English");
    }, [initialQuery, initialSourceLang, initialTargetLang]);

    useEffect(() => {
        if (!sourceText.trim()) {
            setTranslatedText("");
            setIsTranslating(false);
            setDetectedLang("");
            return;
        }

        if (typingTimeoutRef.current) clearTimeout(typingTimeoutRef.current);

        setIsTranslating(true);
        typingTimeoutRef.current = setTimeout(() => {
            fetch(`${API.translateText}?q=${encodeURIComponent(sourceText)}&sl=${encodeURIComponent(sourceLang)}&tl=${encodeURIComponent(targetLang)}`)
                .then(r => r.json())
                .then(data => {
                    if (data) {
                        setTranslatedText(data.translation || "");
                        if (sourceLang === "auto" && data.detected_source_language && data.detected_source_language !== "Unknown") {
                            setDetectedLang(data.detected_source_language);
                        } else {
                            setDetectedLang("");
                        }
                    }
                })
                .catch(() => { })
                .finally(() => setIsTranslating(false));
        }, 800); // 800ms debounce

        return () => {
            if (typingTimeoutRef.current) clearTimeout(typingTimeoutRef.current);
        };
    }, [sourceText, sourceLang, targetLang]);

    const swapLanguages = () => {
        let actualSource = sourceLang === "auto" ? detectedLang : sourceLang;
        if (!actualSource) actualSource = "English"; // Fallback if swapping before detection

        setSourceLang(targetLang);
        setTargetLang(actualSource);
        setSourceText(translatedText);
        setTranslatedText(sourceText);
        setDetectedLang("");
    };

    const handleCopy = (text: string, isSource: boolean) => {
        navigator.clipboard.writeText(text);
        if (isSource) {
            setCopiedSource(true);
            setTimeout(() => setCopiedSource(false), 2000);
        } else {
            setCopiedTarget(true);
            setTimeout(() => setCopiedTarget(false), 2000);
        }
    };

    const handleSpeak = (text: string, langName: string) => {
        const u = new SpeechSynthesisUtterance(text);
        let code = "en-US";
        if (langName === "auto" && detectedLang) {
            const l = SUPPORTED_LANGUAGES.find(x => x.name === detectedLang);
            if (l) code = l.code;
        } else {
            const l = SUPPORTED_LANGUAGES.find(x => x.name === langName);
            if (l) code = l.code;
        }
        u.lang = code;
        window.speechSynthesis.speak(u);
    };

    const getLocalizedLangName = (name: string) => {
        if (name === "auto") return t("detect_language");
        const lang = SUPPORTED_LANGUAGES.find(l => l.name === name);
        if (!lang) return name;
        const localized = t(`lang_${lang.code}`);
        return localized !== `lang_${lang.code}` ? localized : lang.name;
    };

    const displaySourceLang = sourceLang === "auto"
        ? (detectedLang ? `${getLocalizedLangName(detectedLang)} - ${t("detected")}` : t("detect_language"))
        : getLocalizedLangName(sourceLang);

    const displayTargetLang = getLocalizedLangName(targetLang);

    return (
        <div className="w-full mb-12">
            <div className="bg-tertiary border border-white/10 rounded-3xl overflow-visible shadow-2xl flex flex-col md:flex-row relative z-10 w-full max-w-5xl">

                {/* Source Column */}
                <div className="flex-1 flex flex-col min-h-[220px] pb-6 border-b md:border-b-0 md:border-r border-white/10 relative group">
                    {/* Header bar */}
                    <div className="h-14 border-b border-white/5 flex items-center px-4 justify-between bg-black/20">
                        <LanguageDropdown
                            selected={displaySourceLang}
                            onSelect={(val) => { setSourceLang(val); setDetectedLang(""); }}
                            isSource={true}
                        />

                        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                            {sourceText && (
                                <>
                                    <button onClick={() => handleSpeak(sourceText, sourceLang)} className="p-2 hover:bg-white/10 rounded-md text-gray-400 hover:text-white transition-colors" title={t("listen")}>
                                        <Volume2 className="w-4 h-4" />
                                    </button>
                                    <button onClick={() => handleCopy(sourceText, true)} className="p-2 hover:bg-white/10 rounded-md text-gray-400 hover:text-white transition-colors" title={t("copy")}>
                                        {copiedSource ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                                    </button>
                                </>
                            )}
                        </div>
                    </div>
                    {/* Input area */}
                    <div className="px-6 pt-5 pb-2 flex-1 flex flex-col">
                        <textarea
                            value={sourceText}
                            onChange={(e) => setSourceText(e.target.value)}
                            placeholder={t("enter_text")}
                            className="w-full flex-1 bg-transparent text-xl md:text-2xl font-normal text-white placeholder-gray-600 outline-none resize-none leading-relaxed"
                            spellCheck={false}
                        />
                    </div>
                </div>

                {/* Swap Button */}
                <div className="absolute left-[50%] top-[3.5rem] md:top-[50%] -translate-x-1/2 -translate-y-1/2 z-20">
                    <button
                        onClick={swapLanguages}
                        className={clsx(
                            "w-10 h-10 rounded-full bg-[#1e1e1e] border-2 border-[#1a1a1a] flex items-center justify-center text-gray-400 hover:text-white hover:bg-white/5 transition-all shadow-[0_0_15px_rgba(0,0,0,0.5)]",
                            sourceLang === "auto" && !detectedLang && "opacity-50 cursor-not-allowed hidden md:flex"
                        )}
                        title={t("swap_languages")}
                    >
                        <ArrowRightLeft className="w-4 h-4" />
                    </button>
                </div>

                {/* Target Column */}
                <div className="flex-1 flex flex-col min-h-[220px] pb-6 bg-[#1d1d1d] rounded-b-3xl md:rounded-r-3xl md:rounded-bl-none relative group">
                    {/* Header bar */}
                    <div className="h-14 border-b border-white/5 flex items-center px-4 justify-between bg-[#151515] rounded-tr-3xl">
                        <LanguageDropdown
                            selected={displayTargetLang}
                            onSelect={setTargetLang}
                            isSource={false}
                        />
                        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                            {isTranslating ? (
                                <Loader2 className="w-4 h-4 animate-spin text-blue-500 mr-2" />
                            ) : null}
                            {translatedText && (
                                <>
                                    <button onClick={() => handleSpeak(translatedText, targetLang)} className="p-2 hover:bg-white/10 rounded-md text-gray-400 hover:text-white transition-colors" title={t("listen")}>
                                        <Volume2 className="w-4 h-4" />
                                    </button>
                                    <button onClick={() => handleCopy(translatedText, false)} className="p-2 hover:bg-white/10 rounded-md text-gray-400 hover:text-white transition-colors" title={t("copy")}>
                                        {copiedTarget ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                                    </button>
                                </>
                            )}
                        </div>
                    </div>
                    {/* Output area */}
                    <div className="px-6 pt-5 pb-2 flex-1 flex flex-col">
                        <textarea
                            readOnly
                            value={translatedText}
                            placeholder={t("translation")}
                            className="w-full flex-1 bg-transparent text-xl md:text-2xl font-normal text-blue-100 placeholder-gray-700/50 outline-none resize-none leading-relaxed"
                        />
                    </div>
                </div>

            </div>
        </div>
    );
}
