"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { ChevronDown, HelpCircle } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import ReactMarkdown from 'react-markdown';
import { clsx } from "clsx";
import { useTranslation } from "../../lib/i18n";
import { APP, API } from "../../config";

const getFaviconUrl = (url?: string) => {
    if (!url) return `${API.favicon}?url=https://roversurf.com`;
    return `${API.favicon}?url=${encodeURIComponent(url)}`;
};

const getHostname = (url?: string) => {
    if (!url) return "";
    try {
        return new URL(url).hostname.replace('www.', '');
    } catch {
        try {
            const hostname = url.split('/')[2] || url;
            return hostname.split(/[›\s]/)[0].replace('www.', '');
        } catch {
            return url || "";
        }
    }
};

type QA = {
    question: string;
    answer: string;
    url?: string;
    title?: string;
    sources?: RichAnswer["sources"];
};

type RichAnswer = {
    overview: string;
    sources: {
        url: string;
        title: string;
        domain: string;
        snippet: string;
        image?: string;
    }[];
};

const PAA_CACHE_KEY = "rover_paa_cache";
const THIRTY_DAYS_MS = 30 * 24 * 60 * 60 * 1000;

function getPAACache() {
    if (typeof window === "undefined") return {};
    try {
        const raw = localStorage.getItem(PAA_CACHE_KEY);
        return raw ? JSON.parse(raw) : {};
    } catch { return {}; }
}

function savePAACache(cache: Record<string, { timestamp: number; qas: QA[]; richAnswers: Record<string, RichAnswer> }>) {
    if (typeof window === "undefined") return;
    try {
        // Simple cleanup for items older than 30 days
        const now = Date.now();
        const cleaned: Record<string, { timestamp: number; qas: QA[]; richAnswers: Record<string, RichAnswer> }> = {};
        for (const k in cache) {
            if (now - cache[k].timestamp < THIRTY_DAYS_MS) {
                cleaned[k] = cache[k];
            }
        }
        localStorage.setItem(PAA_CACHE_KEY, JSON.stringify(cleaned));
    } catch {}
}

// `initial` comes with the search response. When it is given the component never
// fetches or shows a loading state on its own: questions are either there with
// the results, or the box isn't shown (they are built for the next search).
// Engines put the page date in front of descriptions ("Feb 9, 2026 · The World Wide Web ...",
// "9 Şub 2026 — ..."): the supporting details show the text only.
function stripLeadingDate(text: string): string {
    return (text || "").replace(/^\s*(?:[A-Za-zÇĞİÖŞÜçğıöşü]{3,9}\.?\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-zÇĞİÖŞÜçğıöşü]{3,9}\.?\s+\d{4}|\d{4}-\d{2}-\d{2})\s*[·—–-]\s*/u, "");
}

export default function PeopleAlsoAsk({ query, initial }: { query: string; initial?: QA[] | null }) {
    const { t, lang } = useTranslation();
    // Questions and answers come in the interface language, so the cache is per language.
    const qKey = `${lang}:${query.toLowerCase().trim()}`;
    const [qas, setQas] = useState<QA[]>([]);
    const [loading, setLoading] = useState(initial === undefined);
    const [openIndex, setOpenIndex] = useState<number | null>(null);
    const [showAll, setShowAll] = useState(false);
    const [richAnswers, setRichAnswers] = useState<Record<string, RichAnswer>>({});
    const [fetchingRich, setFetchingRich] = useState<Record<string, boolean>>({});
    const [expandedIndices, setExpandedIndices] = useState<Set<number>>(new Set());

    useEffect(() => {
        const abort = new AbortController();
        const signal = abort.signal;

        const fetchPAA = async () => {
            const cache = getPAACache();
            const cachedItem = cache[qKey];

            if (initial !== undefined) {
                setQas(initial || []);
                setRichAnswers(cachedItem?.richAnswers || {});
                setLoading(false);
                return;
            }

            if (cachedItem && Date.now() - cachedItem.timestamp < THIRTY_DAYS_MS) {
                setQas(cachedItem.qas || []);
                setRichAnswers(cachedItem.richAnswers || {});
                setLoading(false);
                return;
            }

            setLoading(true);
            try {
                const res = await fetch(`${API.relatedQuestions}?q=${encodeURIComponent(query)}&lang=${lang}`, { signal });
                if (!res.ok) throw new Error("PAA API failed");

                const reader = res.body?.getReader();
                if (!reader) return;

                const decoder = new TextDecoder();
                let buffer = "";
                let finalQAs: QA[] = [];

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');

                    for (let i = 0; i < lines.length - 1; i++) {
                        const line = lines[i].trim();
                        if (!line || line === "null") continue;

                        try {
                            const parsed = JSON.parse(line);
                            if (parsed.type === "initial" && Array.isArray(parsed.data)) {
                                const newQas = parsed.data;
                                setQas(newQas);
                                finalQAs = [...newQas];
                                if (newQas.length > 0) setLoading(false);
                            } else if (parsed.type === "initial_ai" && Array.isArray(parsed.data)) {
                                // We now know the titles of the 8 AI questions. Fill placeholders.
                                const aiTitles = parsed.data;
                                setQas(prev => {
                                    const next = [...prev];
                                    aiTitles.forEach((title: string) => {
                                        const exists = next.find(q => q.question.toLowerCase().trim() === title.toLowerCase().trim());
                                        if (!exists) {
                                            next.push({ question: title, answer: "", url: "", title: "" });
                                        }
                                    });
                                    finalQAs = [...next];
                                    return next;
                                });
                                setLoading(false);
                            } else if (parsed.type === "item_update" && parsed.data) {
                                const updatedItem = parsed.data;
                                setQas(prev => {
                                    const exists = prev.findIndex(q => q.question.toLowerCase().trim() === updatedItem.question.toLowerCase().trim());
                                    let next;
                                    if (exists !== -1) {
                                        next = [...prev];
                                        next[exists] = { ...next[exists], ...updatedItem };
                                    } else {
                                        next = [...prev, updatedItem];
                                    }
                                    finalQAs = [...next];
                                    return next;
                                });
                                setLoading(false);
                            } else if (parsed.type === "update" && Array.isArray(parsed.data)) {
                                setQas(parsed.data);
                                finalQAs = [...parsed.data];
                                setLoading(false);
                            }
                        } catch { }
                    }
                    buffer = lines[lines.length - 1];
                }

                if (signal.aborted) return;

                // Initial cache save
                // Only remember real answers: an empty list means the server is still
                // building them, and they must show up on the next search.
                if (finalQAs.length > 0) {
                    const currentCache = getPAACache();
                    currentCache[qKey] = {
                        timestamp: Date.now(),
                        qas: finalQAs,
                        richAnswers: {}
                    };
                    savePAACache(currentCache);
                }

            } catch (error) {
                if (error instanceof Error && error.name !== 'AbortError') {
                    console.error("PAA stream error:", error);
                }
            } finally {
                if (!signal.aborted) setLoading(false);
            }
        };

        fetchPAA();
        return () => abort.abort();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [query, qKey, initial]);

    const triggerRecursion = async (index: number, qa: QA | { url: string, answer: string }) => {
        if (expandedIndices.has(index)) return;

        const newIndices = new Set(expandedIndices);
        newIndices.add(index);
        setExpandedIndices(newIndices);

        try {
            const res = await fetch(
                `${API.relatedQuestions}/expand?url=${encodeURIComponent(qa.url || "")}&context=${encodeURIComponent('answer' in qa ? qa.answer : "")}&q=${encodeURIComponent(query)}`
            );
            if (!res.ok) return;

            const reader = res.body?.getReader();
            if (!reader) return;

            const decoder = new TextDecoder();
            let buffer = "";
            let updatedQAs: QA[] = [];

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n');

                for (let i = 0; i < lines.length - 1; i++) {
                    const line = lines[i].trim();
                    if (!line || line === "null") continue;

                    try {
                        const parsed = JSON.parse(line);
                        const newItems = Array.isArray(parsed) ? parsed : (parsed.data || []);
                        if (Array.isArray(newItems) && newItems.length > 0) {
                            setQas(prev => {
                                const existing = new Set(prev.map(q => q.question.toLowerCase().trim()));
                                const filtered = newItems.filter((item: QA) =>
                                    item.question && !existing.has(item.question.toLowerCase().trim())
                                );
                                if (filtered.length === 0) {
                                    updatedQAs = prev;
                                    return prev;
                                }
                                updatedQAs = [...prev, ...filtered];
                                return updatedQAs;
                            });
                        }
                    } catch { }
                }
                buffer = lines[lines.length - 1];
            }

            // Sync cache with expanded items
            if (updatedQAs.length > 0) {
                const currentCache = getPAACache();
                if (currentCache[qKey]) {
                    currentCache[qKey].qas = updatedQAs;
                    savePAACache(currentCache);
                }
            }

        } catch { }
    };

    const fetchRichAnswer = async (question: string) => {
        if (richAnswers[question] || fetchingRich[question]) return;

        setFetchingRich(prev => ({ ...prev, [question]: true }));
        try {
            let region = "global";
            try { region = JSON.parse(localStorage.getItem("rover_settings") || "{}").region || "global"; } catch { }
            const res = await fetch(`${API.relatedQuestions}/rich-answer?q=${encodeURIComponent(question)}&lang=${lang}&parent=${encodeURIComponent(query)}&region=${region}`);
            if (!res.ok) throw new Error("Fetch failed");

            const reader = res.body?.getReader();
            if (!reader) return;

            const decoder = new TextDecoder();
            let buffer = "";
            let finalRich: RichAnswer | null = null;

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n');

                for (let i = 0; i < lines.length - 1; i++) {
                    const line = lines[i].trim();
                    if (!line || line === "null") continue;

                    try {
                        const parsed = JSON.parse(line);
                        if (parsed.type === "sources") {
                            setRichAnswers(prev => {
                                const updated = {
                                    ...prev,
                                    [question]: { overview: prev[question]?.overview || "", sources: parsed.data }
                                };
                                finalRich = updated[question];
                                return updated;
                            });
                        } else if (parsed.type === "token") {
                            setRichAnswers(prev => {
                                const current = prev[question] || { overview: "", sources: [] };
                                const updated = {
                                    ...prev,
                                    [question]: { ...current, overview: (current.overview || "") + parsed.data }
                                };
                                finalRich = updated[question];
                                return updated;
                            });
                        } else if (parsed.type === "final_sources") {
                            setRichAnswers(prev => {
                                const current = prev[question] || { overview: "", sources: [] };
                                const updated = {
                                    ...prev,
                                    [question]: { ...current, sources: parsed.data }
                                };
                                finalRich = updated[question];
                                return updated;
                            });
                        }
                    } catch { }
                }
                buffer = lines[lines.length - 1];
            }

            // Sync rich answer to cache
            if (finalRich) {
                const currentCache = getPAACache();
                if (currentCache[qKey]) {
                    currentCache[qKey].richAnswers = {
                        ...(currentCache[qKey].richAnswers || {}),
                        [question]: finalRich
                    };
                    savePAACache(currentCache);
                }
            }

        } catch (e: unknown) {
            console.error("Failed to fetch rich answer:", e);
        } finally {
            setFetchingRich(prev => ({ ...prev, [question]: false }));
        }
    };

    const buildFragmentUrl = (url: string, text: string, question?: string) => {
        try {
            if (!text || text.length < 10) return url;
            let cleanText = text.trim();
            
            // Skip question if at start
            if (question) {
                const qClean = question.toLowerCase().trim().replace(/[?.!]/g, '');
                if (cleanText.toLowerCase().startsWith(qClean)) {
                    cleanText = cleanText.substring(question.length).trim();
                }
            }

            // Use the same targetSegment logic as HighlightedText
            let targetSegment = "";
            const colonIdx = cleanText.indexOf(':');
            const dotAfterColon = colonIdx !== -1 ? cleanText.indexOf('.', colonIdx) : -1;
            if (colonIdx !== -1 && dotAfterColon !== -1 && dotAfterColon > colonIdx + 3) {
                targetSegment = cleanText.substring(colonIdx + 1, dotAfterColon).trim();
            }
            if (!targetSegment) {
                const commaIdx = cleanText.indexOf(',');
                const dotAfterComma = commaIdx !== -1 ? cleanText.indexOf('.', commaIdx) : -1;
                if (commaIdx !== -1 && dotAfterComma !== -1 && dotAfterComma > commaIdx + 3) {
                    targetSegment = cleanText.substring(commaIdx + 1, dotAfterComma).trim();
                }
            }
            if (!targetSegment) {
                const openParen = cleanText.indexOf('(');
                const closeParen = openParen !== -1 ? cleanText.indexOf(')', openParen) : -1;
                if (openParen !== -1 && closeParen !== -1 && closeParen > openParen + 3) {
                    const inner = cleanText.substring(openParen + 1, closeParen).trim();
                    if (inner.includes(' ')) targetSegment = inner;
                }
            }
            if (!targetSegment) {
                const dblQuoteMatch = cleanText.match(/"([^"]{8,})"/);
                if (dblQuoteMatch) targetSegment = dblQuoteMatch[1].trim();
            }
            if (!targetSegment) {
                const sglQuoteMatch = cleanText.match(/'([^']{8,})'/);
                if (sglQuoteMatch) targetSegment = sglQuoteMatch[1].trim();
            }
            if (!targetSegment) {
                const firstDot = cleanText.indexOf('.');
                if (firstDot > 10) targetSegment = cleanText.substring(0, firstDot).trim();
            }
            if (!targetSegment) {
                targetSegment = cleanText.split(/\s+/).slice(0, 6).join(' ');
            }

            // Cap words for URL safety
            const finalWords = targetSegment.split(/\s+/).slice(0, 8).join(' ');
            
            if (!finalWords) return url;
            
            const encoded = encodeURIComponent(finalWords);
            const hashIdx = url.indexOf('#');
            const baseUrl = hashIdx >= 0 ? url.substring(0, hashIdx) : url;
            return `${baseUrl}#:~:text=${encoded}`;
        } catch {
            return url;
        }
    };

    const handleExpand = async (index: number, qa: QA) => {
        const isOpen = openIndex === index;
        setOpenIndex(isOpen ? null : index);
        if (!isOpen) {
            if (index < 4) {
                fetchRichAnswer(qa.question);
            }
            triggerRecursion(index, qa);
        }
    };

    // Debug: Always render container to see if it's empty or stuck
    const isVisible = loading || qas.length > 0;
    if (!isVisible && !loading) return null;

    const HighlightedText = ({ text, question }: { text: string; question?: string }) => {
        if (!text) return null;
        
        let cleanText = text.trim();
        if (question) {
            const qClean = question.toLowerCase().trim().replace(/[?.!]/g, '');
            if (cleanText.toLowerCase().startsWith(qClean)) {
                cleanText = cleanText.substring(question.length).trim();
            }
        }

        // Global guard: need at least 2 sentences (2+ dots) for ANY highlighting
        const dotCount = (cleanText.match(/\./g) || []).length;
        if (dotCount < 2) {
            return <>{cleanText}</>;
        }

        let targetSegment = "";

        // 1. Priority: Between ":" and "."
        const colonIdx = cleanText.indexOf(':');
        const dotAfterColon = colonIdx !== -1 ? cleanText.indexOf('.', colonIdx) : -1;
        if (colonIdx !== -1 && dotAfterColon !== -1 && dotAfterColon > colonIdx + 3) {
            targetSegment = cleanText.substring(colonIdx + 1, dotAfterColon).trim();
        }

        // 2. Priority: Between "," and "."
        if (!targetSegment) {
            const commaIdx = cleanText.indexOf(',');
            const dotAfterComma = commaIdx !== -1 ? cleanText.indexOf('.', commaIdx) : -1;
            if (commaIdx !== -1 && dotAfterComma !== -1 && dotAfterComma > commaIdx + 3) {
                targetSegment = cleanText.substring(commaIdx + 1, dotAfterComma).trim();
            }
        }

        // 3. Priority: Between "(" and ")" - but ONLY if 2+ words inside
        if (!targetSegment) {
            const openParen = cleanText.indexOf('(');
            const closeParen = openParen !== -1 ? cleanText.indexOf(')', openParen) : -1;
            if (openParen !== -1 && closeParen !== -1 && closeParen > openParen + 3) {
                const inner = cleanText.substring(openParen + 1, closeParen).trim();
                if (inner.includes(' ')) {
                    targetSegment = inner;
                }
            }
        }

        // 4. Priority: Inside double or single quotes (8+ chars)
        if (!targetSegment) {
            const dblQuoteMatch = cleanText.match(/"([^"]{8,})"/);
            if (dblQuoteMatch) { targetSegment = dblQuoteMatch[1].trim(); }
        }
        if (!targetSegment) {
            const sglQuoteMatch = cleanText.match(/'([^']{8,})'/);
            if (sglQuoteMatch) { targetSegment = sglQuoteMatch[1].trim(); }
        }

        // 5. Fallback: Up to the first "." — BUT if this is the ONLY rule that
        //    matches AND the text is short (single sentence), skip highlighting entirely.
        if (!targetSegment) {
            const firstDot = cleanText.indexOf('.');
            const dotCount = (cleanText.match(/\./g) || []).length;
            if (firstDot > 10) {
                // Single sentence (only 1 dot or less than 12 words) → NO highlight
                if (dotCount <= 1 || cleanText.split(/\s+/).length <= 12) {
                    return <>{cleanText}</>;
                }
                targetSegment = cleanText.substring(0, firstDot).trim();
                // matchedRule = "firstdot";
            }
        }

        // 6. Final Fallback: No delimiter found at all → NO highlight
        if (!targetSegment) {
            return <>{cleanText}</>;
        }

        if (!targetSegment || !cleanText.includes(targetSegment)) {
            return <>{cleanText}</>;
        }

        const parts = cleanText.split(targetSegment);
        return (
            <>
                {parts[0]}
                <span className="bg-blue-500/20 text-blue-300 font-medium px-1.5 py-0.5 rounded-md border border-blue-500/30">
                    {targetSegment}
                </span>
                {parts.slice(1).join(targetSegment)}
            </>
        );
    };

    const renderQAItem = (qa: QA, index: number) => {
        const isOpen = openIndex === index;
        return (
            <div
                key={index}
                className={clsx(
                    "transition-all duration-300 border rounded-2xl overflow-hidden",
                    isOpen
                        ? "bg-white/[0.03] border-white/10 shadow-lg"
                        : "hover:bg-white/[0.02] border-white/5 bg-white/[0.01]"
                )}
            >
                <button
                    onClick={() => handleExpand(index, qa)}
                    className="w-full text-left px-4 py-3 flex items-center justify-between gap-4 outline-none group"
                >
                    <span className={clsx(
                        "text-[15px] font-medium leading-snug transition-colors",
                        isOpen ? "text-white" : "text-gray-300 group-hover:text-gray-100"
                    )}>
                        {qa.question}
                    </span>
                    <div className={clsx(
                        "w-6 h-6 rounded-full flex items-center justify-center shrink-0 transition-all duration-300 border border-transparent",
                        isOpen ? "bg-blue-500/10 rotate-180 border-blue-500/20" : "bg-white/5"
                    )}>
                        <ChevronDown className={clsx(
                            "w-3 h-3",
                            isOpen ? "text-blue-400" : "text-gray-500"
                        )} />
                    </div>
                </button>

                <AnimatePresence>
                    {isOpen && (
                        <motion.div
                            initial={{ height: 0 }}
                            animate={{ height: "auto" }}
                            exit={{ height: 0 }}
                            transition={{ duration: 0.15, ease: "easeInOut" }}
                            className="overflow-hidden"
                        >
                            <div className="px-5 pb-5 pt-0">
                                {fetchingRich[qa.question] && !richAnswers[qa.question] ? (
                                    <div className="grid grid-cols-1 md:grid-cols-12 gap-6 py-2 animate-pulse">
                                        <div className="md:col-span-7 flex flex-col gap-4">
                                            <div className="h-2.5 bg-blue-500/10 rounded w-24 mb-1" />
                                            <div className="flex flex-col gap-2.5">
                                                <div className="h-3.5 bg-white/5 rounded w-full" />
                                                <div className="h-3.5 bg-white/5 rounded w-[95%]" />
                                                <div className="h-3.5 bg-white/5 rounded w-[90%]" />
                                                <div className="h-3.5 bg-white/5 rounded w-[85%]" />
                                            </div>
                                        </div>
                                        <div className="md:col-span-1 border-r border-white/5 hidden md:block" />
                                        <div className="md:col-span-4 flex flex-col gap-5">
                                            <div className="h-2 bg-white/5 rounded w-20" />
                                            <div className="flex flex-col gap-4">
                                                {[1, 2, 3].map(s => (
                                                    <div key={s} className="flex flex-col gap-2">
                                                        <div className="h-2.5 bg-white/5 rounded w-full" />
                                                        <div className="h-2 bg-white/5 rounded w-24" />
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    </div>
                                ) : richAnswers[qa.question] ? (
                                    <div className="grid grid-cols-1 md:grid-cols-12 gap-6 animate-in fade-in duration-500">
                                        <div className="md:col-span-7 prose prose-invert prose-sm max-w-none prose-p:my-1.5 prose-ul:my-2 prose-li:my-0.5">
                                            <div className="flex items-center gap-1.5 mb-2.5">
                                                <span className="text-[11px] font-extrabold uppercase tracking-[0.25em] text-blue-400">{t("ai_overview", { name: APP.aiName })}</span>
                                            </div>
                                            <div className="text-[15.5px] text-gray-200 leading-relaxed font-normal min-h-[1.5em]">
                                                {richAnswers[qa.question].overview ? (
                                                    <ReactMarkdown>
                                                        {richAnswers[qa.question].overview}
                                                    </ReactMarkdown>
                                                ) : !fetchingRich[qa.question] ? (
                                                    <span className="text-gray-500 italic">{t("no_results", { query: "" }).replace('""', '') || "No summary available."}</span>
                                                ) : null}
                                                {fetchingRich[qa.question] && (
                                                    <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-blue-500 animate-pulse align-middle" />
                                                )}
                                            </div>
                                        </div>

                                        <div className="md:col-span-1 border-r border-white/5 hidden md:block" />

                                        <div className="md:col-span-4 flex flex-col gap-5">
                                            <span className="text-[9px] font-bold text-gray-500 uppercase tracking-widest">{t("supporting_details")}</span>
                                            <div className="flex flex-col gap-5">
                                                {richAnswers[qa.question].sources.map((src, si) => (
                                                    <div key={si} className="flex flex-col gap-1.5 group">
                                                        <div className="text-[12.5px] text-gray-400 leading-normal italic group-hover:text-gray-200 transition-colors line-clamp-2">
                                                            {stripLeadingDate(src.snippet)}
                                                        </div>
                                                        <a
                                                            href={buildFragmentUrl(src.url, src.snippet, qa.question)}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            onClick={(e) => {
                                                                e.stopPropagation();
                                                                setShowAll(true);
                                                                triggerRecursion(index, { url: src.url, answer: src.snippet });
                                                            }}
                                                            className="flex items-center gap-2"
                                                        >
                                                            <Image
                                                                src={getFaviconUrl(src.url)}
                                                                alt=""
                                                                width={14}
                                                                height={14}
                                                                className="opacity-60"
                                                            />
                                                            <span className="text-[11px] font-bold text-blue-400/80 truncate group-hover:text-blue-400 transition-colors uppercase tracking-wider">
                                                                {src.domain}
                                                            </span>
                                                        </a>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    </div>
                                ) : (index < 4 && qa.sources && qa.sources.length > 0) ? (
                                    <div className="grid grid-cols-1 md:grid-cols-12 gap-6 animate-in fade-in duration-500">
                                        <div className="md:col-span-7 prose prose-invert prose-sm max-w-none prose-p:my-1.5 prose-ul:my-2 prose-li:my-0.5">
                                            <div className="flex items-center gap-1.5 mb-2.5">
                                                <span className="text-[11px] font-extrabold uppercase tracking-[0.25em] text-blue-400">{t("from_sources")}</span>
                                            </div>
                                            <div className="text-[15.5px] text-gray-200 leading-relaxed font-normal">
                                                <HighlightedText text={qa.answer || qa.sources[0]?.snippet} question={qa.question} />
                                            </div>
                                        </div>

                                        <div className="md:col-span-1 border-r border-white/5 hidden md:block" />

                                        <div className="md:col-span-4 flex flex-col gap-5">
                                            <span className="text-[9px] font-bold text-gray-500 uppercase tracking-widest">{t("sources")}</span>
                                            <div className="flex flex-col gap-5">
                                                {qa.sources.map((src, si) => (
                                                    <div key={si} className="flex flex-col gap-1.5 group">
                                                        <div className="text-[12.5px] text-gray-400 leading-normal italic group-hover:text-gray-200 transition-colors line-clamp-2">
                                                            {src.snippet}
                                                        </div>
                                                        <a
                                                            href={buildFragmentUrl(src.url, src.snippet, qa.question)}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            onClick={(e) => {
                                                                e.stopPropagation();
                                                                setShowAll(true);
                                                                triggerRecursion(index, { url: src.url, answer: src.snippet });
                                                            }}
                                                            className="flex items-center gap-2"
                                                        >
                                                                {/* eslint-disable-next-line @next/next/no-img-element */}
                                                                <img
                                                                    src={getFaviconUrl(src.url)}
                                                                    alt=""
                                                                    width={14}
                                                                    height={14}
                                                                    className="opacity-60 object-contain"
                                                                />
                                                            <span className="text-[11px] font-bold text-blue-400/80 truncate group-hover:text-blue-400 transition-colors uppercase tracking-wider">
                                                                {src.domain}
                                                            </span>
                                                        </a>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    </div>
                                ) : (
                                    <div className="animate-in fade-in duration-300 px-1">
                                        {!qa.answer ? (
                                            <div className="flex flex-col gap-3 py-1 animate-pulse">
                                                <div className="h-3 bg-white/5 rounded w-full" />
                                                <div className="h-3 bg-white/5 rounded w-[90%]" />
                                                <div className="h-3 bg-white/5 rounded w-[40%]" />
                                            </div>
                                        ) : (
                                            <>
                                                <div className="text-[14.5px] text-gray-300 leading-relaxed py-1">
                                                    <HighlightedText text={qa.answer} question={qa.question} />
                                                </div>
                                                {qa.url && (
                                                    <div className="mt-4">
                                                        <a
                                                            href={buildFragmentUrl(qa.url, qa.answer || "", qa.question)}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            className="flex flex-col gap-1.5 p-3.5 bg-white/[0.04] border border-white/10 rounded-xl hover:bg-white/[0.07] transition-all group shadow-sm"
                                                        >
                                                            <div className="flex items-center gap-2">
                                                                <Image
                                                                    src={getFaviconUrl(qa.url)}
                                                                    alt=""
                                                                    width={16}
                                                                    height={16}
                                                                    className="opacity-80"
                                                                />
                                                                <span className="text-[13px] font-semibold text-blue-400 group-hover:underline decoration-blue-400/30 underline-offset-4 truncate">
                                                                    {qa.title || getHostname(qa.url)}
                                                                </span>
                                                            </div>
                                                            <span className="text-[11px] font-medium text-gray-500 uppercase tracking-widest pl-6">
                                                                {getHostname(qa.url)}
                                                            </span>
                                                        </a>
                                                    </div>
                                                )}
                                            </>
                                        )}
                                    </div>
                                )}
                            </div>
                        </motion.div>
                    )}
                </AnimatePresence>
            </div>
        );
    };

    return (
        <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="w-full max-w-4xl my-12"
        >
            <div className="flex items-center gap-2 mb-4 text-[#dadce0]">
                <HelpCircle className="w-5 h-5 text-gray-500" />
                <h3 className="text-[18px] font-medium">{t("people_ask")}</h3>
            </div>

            {loading ? (
                <div className="flex flex-col gap-3">
                    {[1, 2, 3, 4].map((_, i) => (
                        <div
                            key={i}
                            className="px-5 py-4 flex items-center justify-between gap-4 h-[60px] border border-white/5 rounded-2xl bg-white/[0.02] animate-pulse"
                        >
                            <div className="h-2.5 bg-white/5 rounded w-[60%]" />
                            <div className="w-6 h-6 rounded-full bg-white/5" />
                        </div>
                    ))}
                </div>
            ) : (
                <div className="flex flex-col gap-2">
                    {/* As many rows as there are questions (up to 4): no placeholder rows that never fill. */}
                    {qas.slice(0, 4).map((qa, i) => renderQAItem(qa, i))}

                    {qas.length > 4 && (
                        <AnimatePresence initial={false}>
                            {showAll && (
                                <motion.div
                                    key="extra-results"
                                    initial={{ height: 0, opacity: 0 }}
                                    animate={{ height: "auto", opacity: 1 }}
                                    exit={{ height: 0, opacity: 0 }}
                                    transition={{ duration: 0.3, ease: "easeInOut" }}
                                    className="overflow-hidden"
                                >
                                    <div className="flex flex-col gap-2">
                                        {/* Show actual items for index 4+ */}
                                        {qas.slice(4).map((qa, i) => renderQAItem(qa, i + 4))}
                                        {/* If we know more are coming (from initial_ai) but not yet rendered in slice(4) */}
                                        {/* (This part could be refined further but slice handles existing ones) */}
                                    </div>
                                </motion.div>
                            )}
                        </AnimatePresence>
                    )}

                    {qas.length > 4 && (
                        <div className="pt-2">
                            <motion.button
                                onClick={() => setShowAll(!showAll)}
                                className="w-full py-5 border border-white/5 rounded-2xl bg-white/[0.02] hover:bg-white/[0.04] transition-all group flex items-center justify-center active:scale-[0.98]"
                            >
                                <span className="text-[12px] font-bold text-blue-400/90 group-hover:text-blue-400 uppercase tracking-[0.3em] pointer-events-none">
                                    {showAll ? t("show_less_results") : t("show_more_results")}
                                </span>
                            </motion.button>
                        </div>
                    )}
                </div>
            )}
        </motion.div>
    );
}
