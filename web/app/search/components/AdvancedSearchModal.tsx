"use client";

import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import { REGIONS } from "../../components/SettingsModal";
import { useTranslation } from "../../lib/i18n";

export default function AdvancedSearchModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    const { t } = useTranslation();

    const [allWords, setAllWords] = useState("");
    const [exactPhrase, setExactPhrase] = useState("");
    const [anyWords, setAnyWords] = useState("");
    const [noneWords, setNoneWords] = useState("");

    const [region, setRegion] = useState("global");
    const [lastUpdate, setLastUpdate] = useState("anytime");
    const [fromDate, setFromDate] = useState("");
    const [toDate, setToDate] = useState("");
    const [siteOrDomain, setSiteOrDomain] = useState("");
    const [termsAppearing, setTermsAppearing] = useState("anywhere");
    const [fileType, setFileType] = useState("any");

    useEffect(() => {
        if (!isOpen) return;
        
        const q = searchParams.get("q") || "";
        let remainingQ = q;

        const exactMatch = remainingQ.match(/"([^"]+)"/);
        if (exactMatch) {
            setExactPhrase(exactMatch[1]);
            remainingQ = remainingQ.replace(exactMatch[0], "").trim();
        }

        const siteMatch = remainingQ.match(/site:([^\s]+)/);
        if (siteMatch) {
            setSiteOrDomain(siteMatch[1]);
            remainingQ = remainingQ.replace(siteMatch[0], "").trim();
        }

        const noneMatches = remainingQ.match(/-\w+/g);
        if (noneMatches) {
            setNoneWords(noneMatches.map(m => m.substring(1)).join(" "));
            remainingQ = remainingQ.replace(/-\w+/g, "").trim();
        }

        setAllWords(remainingQ);

        try {
            const s = JSON.parse(localStorage.getItem("rover_settings") || "{}");
            setRegion(s.region || "global");
        } catch {
            setRegion("global");
        }

        setLastUpdate(searchParams.get("date_filter") || "anytime");

    }, [isOpen, searchParams]);

    if (!isOpen) return null;

    const handleSearch = () => {
        let newQ = allWords.trim();
        if (exactPhrase.trim()) {
            newQ += ` "${exactPhrase.trim()}"`;
        }
        if (anyWords.trim()) {
            newQ += ` ${anyWords.split(" ").join(" OR ")}`;
        }
        if (noneWords.trim()) {
            const excluded = noneWords.split(" ").map(w => `-${w}`).join(" ");
            newQ += ` ${excluded}`;
        }
        if (siteOrDomain.trim()) {
            newQ += ` site:${siteOrDomain.trim()}`;
        }

        const params = new URLSearchParams(searchParams.toString());
        if (newQ.trim()) params.set("q", newQ.trim());
        
        if (lastUpdate !== "anytime") {
            params.set("date_filter", lastUpdate);
        } else {
            params.delete("date_filter");
        }

        if (fromDate && toDate) {
            params.set("date_filter", "custom");
            params.set("from_date", fromDate);
            params.set("to_date", toDate);
        } else {
            params.delete("from_date");
            params.delete("to_date");
        }

        try {
            const s = JSON.parse(localStorage.getItem("rover_settings") || "{}");
            s.region = region;
            localStorage.setItem("rover_settings", JSON.stringify(s));
            window.dispatchEvent(new Event("storage"));
        } catch {}

        params.delete("page");
        router.push(`${pathname}?${params.toString()}`);
        onClose();
        
        setTimeout(() => {
            window.location.reload();
        }, 100);
    };

    return (
        <div className="fixed inset-0 z-[99999] flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
            <div className="bg-[#202124] text-gray-200 rounded-3xl w-full max-w-[800px] max-h-[90vh] flex flex-col shadow-2xl border border-white/10">
                <div className="flex items-center justify-between p-6 border-b border-white/10 shrink-0">
                    <h2 className="text-2xl font-bold text-white">{t("adv_search_title")}</h2>
                    <button onClick={onClose} className="p-2 hover:bg-white/10 rounded-full transition">
                        <X className="w-5 h-5 text-gray-400" />
                    </button>
                </div>

                <div className="p-8 flex flex-col gap-8 overflow-y-auto scrollbar-thin scrollbar-thumb-white/20 scrollbar-track-transparent pr-4">
                    <div>
                        <h3 className="text-lg font-medium text-white mb-6">{t("adv_find_pages")}</h3>
                        
                        <div className="flex flex-col gap-4">
                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_all_words")}</label>
                                <input type="text" value={allWords} onChange={e => setAllWords(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500" placeholder={t("adv_all_words_ph")} />
                            </div>
                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_exact_word")}</label>
                                <input type="text" value={exactPhrase} onChange={e => setExactPhrase(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500" placeholder={t("adv_exact_word_ph")} />
                            </div>
                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_any_words")}</label>
                                <input type="text" value={anyWords} onChange={e => setAnyWords(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500" placeholder={t("adv_any_words_ph")} />
                            </div>
                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_none_words")}</label>
                                <input type="text" value={noneWords} onChange={e => setNoneWords(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500" placeholder={t("adv_none_words_ph")} />
                            </div>
                        </div>
                    </div>

                    <div className="h-px bg-white/10 w-full shrink-0" />

                    <div>
                        <h3 className="text-lg font-medium text-white mb-6">{t("adv_narrow_results")}</h3>
                        
                        <div className="flex flex-col gap-4">
                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_region")}</label>
                                <select value={region} onChange={e => setRegion(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none appearance-none">
                                    <option value="global">{t("reg_global")}</option>
                                    {REGIONS.map(r => (
                                        <option key={r.id} value={r.id}>{t(r.labelKey)}</option>
                                    ))}
                                </select>
                            </div>

                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_last_update")}</label>
                                <select value={lastUpdate} onChange={e => setLastUpdate(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none appearance-none">
                                    <option value="anytime">Anytime</option>
                                    <option value="day">Past 24 hours</option>
                                    <option value="week">Past week</option>
                                    <option value="month">Past month</option>
                                    <option value="year">Past year</option>
                                </select>
                            </div>

                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_date")}</label>
                                <div className="flex-1 flex gap-4">
                                    <div className="flex flex-col flex-1 gap-1">
                                        <span className="text-[11px] text-gray-400">{t("adv_from_date")}</span>
                                        <input type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} className="w-full bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none color-scheme-dark" style={{ colorScheme: "dark" }} />
                                    </div>
                                    <div className="flex flex-col flex-1 gap-1">
                                        <span className="text-[11px] text-gray-400">{t("adv_to_date")}</span>
                                        <input type="date" value={toDate} onChange={e => setToDate(e.target.value)} className="w-full bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none color-scheme-dark" style={{ colorScheme: "dark" }} />
                                    </div>
                                </div>
                            </div>

                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_site")}</label>
                                <input type="text" value={siteOrDomain} onChange={e => setSiteOrDomain(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500" placeholder={t("adv_site_ph")} />
                            </div>

                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_terms")}</label>
                                <select value={termsAppearing} onChange={e => setTermsAppearing(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none appearance-none">
                                    <option value="anywhere">{t("adv_terms_anywhere")}</option>
                                    <option value="title">{t("adv_terms_title")}</option>
                                    <option value="url">{t("adv_terms_url")}</option>
                                </select>
                            </div>

                            <div className="flex items-center">
                                <label className="w-[200px] text-[13px] text-gray-300">{t("adv_file_type")}</label>
                                <select value={fileType} onChange={e => setFileType(e.target.value)} className="flex-1 bg-[#303134] border border-white/20 rounded-md px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none appearance-none">
                                    <option value="any">{t("adv_any_format")}</option>
                                    <option value="pdf">{t("adv_pdf")}</option>
                                    <option value="doc">{t("adv_word")}</option>
                                    <option value="xls">{t("adv_excel")}</option>
                                    <option value="ppt">{t("adv_ppt")}</option>
                                </select>
                            </div>
                        </div>
                    </div>
                </div>

                <div className="p-6 bg-[#2a2b2e] border-t border-white/10 flex justify-end gap-4 rounded-b-3xl shrink-0">
                    <button onClick={onClose} className="px-6 py-2 rounded-full text-sm font-medium text-white hover:bg-white/10 transition">
                        {t("cancel")}
                    </button>
                    <button onClick={handleSearch} className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-bold transition shadow-lg shadow-blue-600/20">
                        {t("adv_build_search")}
                    </button>
                </div>
            </div>
        </div>
    );
}
