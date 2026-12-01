"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import Image from "next/image";
import { Loader2, ChevronRight } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { API, APP } from "../../config";
import { useTranslation } from "../../lib/i18n";

import { aiSharedMemory } from "./AiSharedMemory";

export default function AiSearch({ q }: { q: string }) {
    const { t, lang } = useTranslation();
    const [aiFailed, setAiFailed] = useState(false);
    const qKey = q.trim().toLowerCase();
    const prevQKeyRef = useRef<string>("");

    // Check if we already have this query in shared memory
    const mem = aiSharedMemory.get(qKey);
    const hasMemory = !!mem && !!mem.response;

    const [aiResponse, setAiResponse] = useState<string | null>(hasMemory ? mem!.response : null);
    const [aiLoading, setAiLoading] = useState(!hasMemory && !mem?.isComplete);
    const [commandraInput, setCommandraInput] = useState("");
    const [commandraHistory, setCommandraHistory] = useState<{ q: string; a: string }[]>(hasMemory ? mem!.history : []);
    const [commandraLoading, setCommandraLoading] = useState(false);
    const bottomRef = useRef<HTMLDivElement>(null);

    const scrollToBottom = useCallback(() => {
        if (typeof window !== "undefined") {
            window.scrollTo({
                top: document.documentElement.scrollHeight,
                behavior: "smooth"
            });
        }
    }, []);

    // Auto-scroll ONLY when a new message is added to history, not on every chunk.
    // We prevent scrolling on initial mount so switching tabs doesn't throw you to the bottom.
    const historyLength = commandraHistory.length;
    const isFirstMount = useRef(true);
    useEffect(() => {
        if (isFirstMount.current) {
            isFirstMount.current = false;
            return;
        }
        if (historyLength > 0) {
            scrollToBottom();
        }
    }, [historyLength, scrollToBottom]);

    // Save state to shared memory whenever response/history changes
    useEffect(() => {
        if (aiResponse) {
            aiSharedMemory.set(qKey, {
                response: aiResponse,
                history: commandraHistory,
                // If it's no longer loading, generation is complete
                isComplete: !aiLoading
            });
        }
    }, [qKey, aiResponse, commandraHistory, aiLoading]);

    // Chat submit
    const handleCommandraSubmit = async () => {
        if (!commandraInput.trim() || commandraLoading) return;
        const userQ = commandraInput.trim();
        setCommandraInput("");
        setCommandraHistory(prev => [...prev, { q: userQ, a: "" }]);
        setCommandraLoading(true);
        scrollToBottom();
        try {
            // The AI tab is the user asking Commandra directly: explicit=1 (no safety gate).
            const res = await fetch(`${API.ai}?q=${encodeURIComponent(userQ)}&lang=${lang}&explicit=1`, { signal: AbortSignal.timeout(30000) });
            if (!res.ok || res.headers.get("content-type")?.includes("text/html")) {
                setCommandraHistory(prev => {
                    const updated = [...prev];
                    updated[updated.length - 1] = { q: userQ, a: "Error: AI API returned an invalid response." };
                    return updated;
                });
                return;
            }
            const reader = res.body?.getReader();
            if (reader) {
                const decoder = new TextDecoder();
                let accumulatedA = "";

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    const chunk = decoder.decode(value, { stream: true });
                    accumulatedA += chunk;

                    setCommandraHistory(prev => {
                        const updated = [...prev];
                        updated[updated.length - 1] = { q: userQ, a: accumulatedA };
                        return updated;
                    });
                    scrollToBottom();
                }
                // final state flush
                setCommandraHistory(prev => {
                    const updated = [...prev];
                    updated[updated.length - 1] = { q: userQ, a: accumulatedA };
                    return updated;
                });
            }
        } catch (err) { console.error(err); }
        finally { setCommandraLoading(false); }
    };

    // Fetch AI response when query changes
    useEffect(() => {
        if (!q) return;
        const currentQKey = q.trim().toLowerCase();

        // If query changed, clear old memory for other queries
        if (prevQKeyRef.current && prevQKeyRef.current !== currentQKey) {
            aiSharedMemory.delete(prevQKeyRef.current);
        }
        prevQKeyRef.current = currentQKey;

        // If we already have memory for this query (tab switch), don't re-fetch
        const existing = aiSharedMemory.get(currentQKey);
        if (existing && existing.response) {
            setAiResponse(existing.response);
            setCommandraHistory(existing.history);
            setAiLoading(false);
            return;
        }

        // New query — full reset and fresh fetch
        setAiLoading(true);
        setAiResponse("");
        setCommandraHistory([]);
        setCommandraInput("");

        const controller = new AbortController();
        // Never spin forever: give the models 30 s, then say so.
        const timeout = setTimeout(() => controller.abort(), 30000);
        setAiFailed(false);
        let region = "global";
        try { region = JSON.parse(localStorage.getItem("rover_settings") || "{}").region || "global"; } catch { }

        fetch(`${API.ai}?q=${encodeURIComponent(q)}&lang=${lang}&region=${region}&explicit=1`, { signal: controller.signal })
            .then(async res => {
                if (controller.signal.aborted) return;
                if (!res.ok || res.headers.get("content-type")?.includes("text/html")) {
                    setAiLoading(false);
                    return;
                }
                const reader = res.body?.getReader();
                if (!reader) {
                    setAiLoading(false);
                    return;
                }
                const decoder = new TextDecoder();
                let fullResponse = "";
                while (true) {
                    const { done, value } = await reader.read();
                    if (done || controller.signal.aborted) break;
                    const chunk = decoder.decode(value, { stream: true });
                    fullResponse += chunk;
                    setAiResponse(prev => (prev || "") + chunk);

                    // Keep shared memory in sync as we stream
                    aiSharedMemory.set(currentQKey, {
                        response: fullResponse,
                        history: [],
                        isComplete: false
                    });
                }
                setAiLoading(false);
                clearTimeout(timeout);
                if (!fullResponse.trim()) setAiFailed(true);
                // Mark complete
                aiSharedMemory.set(currentQKey, {
                    response: fullResponse,
                    history: [],
                    isComplete: true
                });
            })
            .catch(() => {
                clearTimeout(timeout);
                setAiLoading(false);
                setAiFailed(true);
            });

        return () => { clearTimeout(timeout); controller.abort(); };
    }, [q]);

    return (
        <div className="w-full flex flex-col" style={{ minHeight: "calc(100vh - 200px)" }}>
            {/* Messages area */}
            <div className="flex-1 pb-40 px-4 sm:px-8 xl:px-10">
                {/* Commandra Header */}
                <div className="flex items-center gap-5 mb-10 mt-6">
                    <div className="w-16 h-16 rounded-2xl overflow-hidden shadow-2xl shadow-blue-500/20 border border-white/10 shrink-0 relative">
                        <Image 
                            src="/commandra-logo.png" 
                            alt={APP.aiName} 
                            width={64} 
                            height={64} 
                            className="object-cover" 
                        />
                    </div>
                    <div>
                        <h1 className="text-3xl font-black tracking-tighter text-white">{APP.aiName}</h1>
                        <p className="text-[11px] text-blue-400/80 uppercase tracking-[0.25em] font-bold mt-0.5">{APP.aiTagline}</p>
                    </div>
                </div>

                {/* Answer from initial search query */}
                {(aiLoading || aiResponse) && (
                    <div className="bg-[#1a1a1a] border border-white/5 rounded-[24px] p-6 sm:p-8 mb-8 shadow-2xl">
                        <p className="text-[11px] text-blue-400 font-bold uppercase tracking-[0.2em] mb-4">↳ {q}</p>
                        {aiLoading && (!aiResponse || aiResponse.length < 50) ? (
                            <div className="space-y-4">
                                {aiResponse ? (
                                     <div className="text-[#dadce0] text-[14px] leading-relaxed font-medium prose prose-invert max-w-none">
                                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{aiResponse}</ReactMarkdown>
                                        <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-blue-500 animate-pulse align-middle" />
                                     </div>
                                ) : (
                                    <div className="space-y-3 animate-pulse">
                                        <div className="h-4 w-full bg-white/5 rounded-lg" />
                                        <div className="h-4 w-5/6 bg-white/5 rounded-lg" />
                                        <div className="h-4 w-2/3 bg-white/5 rounded-lg" />
                                    </div>
                                )}
                                <div className="flex items-center gap-3 text-blue-400/60 mt-6">
                                    <Loader2 className="w-4 h-4 animate-spin" />
                                    <span className="text-[9px] font-bold uppercase tracking-widest italic">{t("ai_is_thinking")}</span>
                                </div>
                            </div>
                        ) : (
                            <div className="text-[#dadce0] text-[14px] leading-relaxed font-medium prose prose-invert max-w-none [&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:mb-1 [&_strong]:text-white [&_h1]:text-lg [&_h2]:text-base [&_h3]:text-sm">
                                <ReactMarkdown remarkPlugins={[remarkGfm]}>{aiResponse}</ReactMarkdown>
                                {aiLoading && (
                                    <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-blue-500 animate-pulse align-middle" />
                                )}
                            </div>
                        )}
                    </div>
                )}

                {/* Conversation history from chat input */}
                {commandraHistory.map((item, i) => (
                    <div key={`${i}-${item.q.slice(0, 10)}`} className="mb-8">
                        <div className="flex justify-end mb-3">
                            <div className="bg-blue-600/10 border border-blue-500/20 rounded-[24px] px-5 py-3 inline-block max-w-[85%]">
                                <p className="text-white font-semibold text-[14px]">{item.q}</p>
                            </div>
                        </div>
                        {item.a && (
                            <div className="bg-[#1a1a1a] border border-white/5 rounded-[24px] p-6 sm:p-8 shadow-2xl">
                                <div className="text-[#dadce0] text-[14px] leading-relaxed font-medium prose prose-invert max-w-none [&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:mb-1 [&_strong]:text-white [&_h1]:text-lg [&_h2]:text-base [&_h3]:text-sm">
                                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{item.a}</ReactMarkdown>
                                    {commandraLoading && i === commandraHistory.length - 1 && (
                                        <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-blue-500 animate-pulse align-middle" />
                                    )}
                                </div>
                            </div>
                        )}
                    </div>
                ))}

                {aiFailed && !aiResponse && !aiLoading && (
                    <p className="mb-8 text-[14px] text-gray-500">{t("ai_unavailable")}</p>
                )}

                {/* The first answer has its own skeleton above; this one is only for follow-up questions. */}
                {commandraLoading && commandraHistory.length > 0 && !commandraHistory[commandraHistory.length - 1]?.a && (
                    <div className="bg-[#1e1e1e] rounded-2xl p-6 mb-8 border border-[#333]">
                        <div className="flex items-center gap-3 text-blue-400 text-sm font-medium animate-pulse">
                            <Loader2 className="w-5 h-5 animate-spin" />
                            <span>{t("ai_is_thinking").toUpperCase()}</span>
                        </div>
                    </div>
                )}

                {/* Bottom sentinel for auto-scroll */}
                <div ref={bottomRef} className="h-4" />
            </div>

            {/* Chat Input — FIXED at viewport bottom, never scrolls, width matches main content */}
            <div className="fixed bottom-0 left-0 right-0 z-50 bg-[#171717] pb-safe">
                {/* Very subtle fade to blend with scrollable content */}
                <div className="absolute -top-12 left-0 right-0 h-12 bg-gradient-to-t from-[#171717] via-[#171717]/80 to-transparent pointer-events-none" />
                <div className="px-4 sm:px-8 xl:px-10 max-w-[1700px] pb-6 pt-2 relative mx-auto">
                    <div className="bg-[#1e1e1e] border border-white/10 rounded-[24px] flex items-center gap-4 px-6 py-4 shadow-2xl shadow-black/80">
                        <input
                            type="text"
                            value={commandraInput}
                            onChange={e => setCommandraInput(e.target.value)}
                            onKeyDown={e => {
                                if (e.key === "Enter") handleCommandraSubmit();
                            }}
                            placeholder={t("ask_ai_anything").replace("{name}", APP.aiName)}
                            className="flex-1 bg-transparent text-white placeholder-gray-600 text-[15px] outline-none font-medium"
                        />
                        <button
                            disabled={!commandraInput.trim() || commandraLoading}
                            onClick={handleCommandraSubmit}
                            className="w-10 h-10 rounded-full bg-blue-600 hover:bg-blue-500 disabled:bg-white/5 disabled:text-gray-700 flex items-center justify-center transition-all shrink-0 text-white shadow-lg shadow-blue-500/20"
                        >
                            <ChevronRight className="w-5 h-5" />
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
}
