"use client";

import { useState, useEffect, useRef } from "react";
import { Search, ChevronDown } from "lucide-react";
import { SUPPORTED_LANGUAGES } from "../config";
import { clsx } from "clsx";
import { useTranslation } from "../lib/i18n";

export default function LanguageDropdown({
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
