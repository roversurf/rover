"use client";

import { useState, useEffect, useCallback, Suspense } from "react";
import { Moon, Sun, Shield, Globe, Languages, Check, Zap, ArrowLeft, BookOpen } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import { useTranslation } from "../../lib/i18n";
import { loadSettings, saveSettings, UserSettings } from "../../components/SettingsModal";

const REGIONS = [
    { id: "global", labelKey: "reg_global" },
    { id: "us", labelKey: "reg_us" },
    { id: "gb", labelKey: "reg_gb" },
    { id: "de", labelKey: "reg_de" },
    { id: "fr", labelKey: "reg_fr" },
    { id: "tr", labelKey: "reg_tr" },
    { id: "jp", labelKey: "reg_jp" },
    { id: "kr", labelKey: "reg_kr" },
    { id: "br", labelKey: "reg_br" },
    { id: "in", labelKey: "reg_in" },
];

const LANGUAGES = [
    { id: "tr", labelKey: "lang_tr" },
    { id: "it", labelKey: "lang_it" },
    { id: "es", labelKey: "lang_es" },
    { id: "nl", labelKey: "lang_nl" },
    { id: "ar", labelKey: "lang_ar" },
    { id: "ko", labelKey: "lang_ko" },
    { id: "de", labelKey: "lang_de" },
    { id: "fr", labelKey: "lang_fr" },
    { id: "ku", labelKey: "lang_ku" },
    { id: "az", labelKey: "lang_az" },
    { id: "en", labelKey: "lang_en" },
    { id: "pt", labelKey: "lang_pt" },
    { id: "ja", labelKey: "lang_ja" },
    { id: "zh", labelKey: "lang_zh" },
    { id: "hi", labelKey: "lang_hi" },
    { id: "id", labelKey: "lang_id" },
];

function Toggle({ enabled, onChange, colorClass = "bg-emerald-500" }: { enabled: boolean; onChange: (v: boolean) => void; colorClass?: string }) {
    return (
        <button
            onClick={() => onChange(!enabled)}
            className={`relative w-12 h-6 rounded-full transition-colors duration-200 ${enabled ? colorClass : "bg-white/10"}`}
        >
            <motion.div
                animate={{ x: enabled ? 24 : 2 }}
                transition={{ type: "spring", stiffness: 500, damping: 30 }}
                className="absolute top-1 w-4 h-4 bg-white rounded-full shadow-md"
            />
        </button>
    );
}

function Selector({ value, options, onChange, colorClass = "text-emerald-500" }: { value: string; options: { id: string; labelKey?: string; label?: string }[]; onChange: (id: string) => void; colorClass?: string }) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const selected = options.find(o => o.id === value) || options[0];
    const displayLabel = selected.labelKey ? t(selected.labelKey) : (selected.label || selected.id);

    return (
        <div className="relative">
            <button
                onClick={() => setOpen(!open)}
                className={`text-sm ${colorClass} hover:opacity-80 transition-colors cursor-pointer font-medium`}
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
                            className="absolute right-0 top-full mt-2 min-w-[160px] bg-[#111111] border border-white/10 rounded-2xl shadow-[0_8px_40px_rgba(0,0,0,0.7)] overflow-hidden z-[120] max-h-[300px] overflow-y-auto"
                        >
                            {options.map(opt => (
                                <button
                                    key={opt.id}
                                    onClick={() => { onChange(opt.id); setOpen(false); }}
                                    className="w-full flex items-center justify-between px-4 py-2.5 text-left text-[13px] hover:bg-white/5 transition-colors"
                                >
                                    <span className={`font-medium ${opt.id === value ? colorClass : "text-gray-300"}`}>
                                        {opt.labelKey ? t(opt.labelKey) : (opt.label || opt.id)}
                                    </span>
                                    {opt.id === value && <Check className={`w-3.5 h-3.5 ${colorClass}`} />}
                                </button>
                            ))}
                        </motion.div>
                    </>
                )}
            </AnimatePresence>
        </div>
    );
}

function SettingsContent() {
    const { t } = useTranslation();
    const [settings, setSettings] = useState<UserSettings | null>(null);
    const [saved, setSaved] = useState(false);

    useEffect(() => {
        setSettings(loadSettings());
    }, []);

    const update = useCallback((partial: Partial<UserSettings>) => {
        setSettings(prev => {
            if (!prev) return prev;
            const next = { ...prev, ...partial };
            setSaved(true);
            saveSettings(next);
            setTimeout(() => setSaved(false), 2000);
            return next;
        });
    }, []);

    if (!settings) return <div className="min-h-screen bg-[#0a0a0a] flex items-center justify-center text-gray-500">Loading...</div>;

    return (
        <div className="min-h-screen bg-[#0a0a0a] text-white flex flex-col items-center py-12 px-4 relative overflow-hidden">
            {/* Minimalist Emerald Glow */}
            <div className="absolute top-[10%] left-[10%] w-[40%] h-[40%] bg-emerald-500/5 blur-[120px] rounded-full pointer-events-none" />

            <div className="w-full max-w-2xl relative z-10 flex flex-col gap-8">
                {/* Header */}
                <div className="flex items-center gap-4 border-b border-white/5 pb-6">
                    <Link href="/roveric" className="p-2 hover:bg-white/5 rounded-full transition-colors">
                        <ArrowLeft className="w-6 h-6 text-gray-400 hover:text-emerald-500 transition-colors" />
                    </Link>
                    <h1 className="text-3xl font-bold tracking-tight text-white">{t("settings")}</h1>
                </div>

                <div className="bg-[#111111] border border-white/5 rounded-3xl p-6 md:p-8 space-y-10 shadow-2xl">
                    
                    {/* Appearance */}
                    <div className="space-y-6">
                        <h3 className="text-sm font-bold text-gray-500 uppercase tracking-widest">{t("appearance")}</h3>
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    {settings.theme === "light" ? <Sun className="w-5 h-5 text-emerald-500" /> : <Moon className="w-5 h-5 text-emerald-400" />}
                                </div>
                                <span className="text-gray-200 font-medium">{t("theme")}</span>
                            </div>
                            <Selector
                                value={settings.theme}
                                options={[
                                    { id: "system", label: t("device_theme") },
                                    { id: "dark", label: t("dark") },
                                    { id: "light", label: t("light") }
                                ]}
                                onChange={(v) => update({ theme: v as UserSettings["theme"] })}
                                colorClass="text-emerald-500"
                            />
                        </div>
                    </div>

                    {/* Privacy */}
                    <div className="space-y-6">
                        <h3 className="text-sm font-bold text-gray-500 uppercase tracking-widest">{t("privacy_safety")}</h3>
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <Shield className={`w-5 h-5 ${settings.safeSearch ? "text-emerald-500" : "text-gray-500"}`} />
                                </div>
                                <div>
                                    <span className="text-gray-200 font-medium">{t("safe_search")}</span>
                                    <p className="text-[12px] text-gray-500 mt-1">{t("safe_search_desc")}</p>
                                </div>
                            </div>
                            <Toggle enabled={settings.safeSearch} onChange={(v) => update({ safeSearch: v })} colorClass="bg-emerald-500" />
                        </div>
                    </div>

                    {/* Language */}
                    <div className="space-y-6">
                        <h3 className="text-sm font-bold text-gray-500 uppercase tracking-widest">{t("region_lang")}</h3>
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <Globe className="w-5 h-5 text-emerald-400" />
                                </div>
                                <span className="text-gray-200 font-medium">{t("region")}</span>
                            </div>
                            <Selector value={settings.region} options={REGIONS} onChange={(id) => update({ region: id })} colorClass="text-emerald-500" />
                        </div>
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <Languages className="w-5 h-5 text-emerald-400" />
                                </div>
                                <span className="text-gray-200 font-medium">{t("interface_lang")}</span>
                            </div>
                            <Selector value={settings.language} options={LANGUAGES} onChange={(id) => update({ language: id })} colorClass="text-emerald-500" />
                        </div>
                    </div>

                    {/* Advanced Features */}
                    <div className="space-y-6">
                        <h3 className="text-sm font-bold text-gray-500 uppercase tracking-widest">{t("advanced_features")}</h3>
                        
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <Zap className={`w-5 h-5 ${settings.advancedFeatures ? "text-emerald-500" : "text-gray-500"}`} />
                                </div>
                                <div>
                                    <span className="text-gray-200 font-medium">{t("advanced_features")}</span>
                                    <p className="text-[12px] text-gray-500 mt-1">{t("advanced_features_desc")}</p>
                                </div>
                            </div>
                            <Toggle enabled={settings.advancedFeatures} onChange={(v) => update({ advancedFeatures: v })} colorClass="bg-emerald-500" />
                        </div>
                        
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <Zap className={`w-5 h-5 ${settings.enableAiAnswers ? "text-emerald-500" : "text-gray-500"}`} />
                                </div>
                                <div>
                                    <span className="text-gray-200 font-medium">AI Answers (Cortex)</span>
                                    <p className="text-[12px] text-gray-500 mt-1">Show AI generated summaries on search</p>
                                </div>
                            </div>
                            <Toggle enabled={settings.enableAiAnswers} onChange={(v) => update({ enableAiAnswers: v })} colorClass="bg-emerald-500" />
                        </div>

                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-4">
                                <div className="w-10 h-10 rounded-full bg-emerald-500/10 flex items-center justify-center">
                                    <BookOpen className={`w-5 h-5 ${settings.enableKnowledgePanels ? "text-emerald-500" : "text-gray-500"}`} />
                                </div>
                                <div>
                                    <span className="text-gray-200 font-medium">Knowledge Panels (Wikipedia)</span>
                                    <p className="text-[12px] text-gray-500 mt-1">Show rich information panels</p>
                                </div>
                            </div>
                            <Toggle enabled={settings.enableKnowledgePanels} onChange={(v) => update({ enableKnowledgePanels: v })} colorClass="bg-emerald-500" />
                        </div>

                    </div>
                </div>

                <AnimatePresence>
                    {saved && (
                        <motion.div
                            initial={{ opacity: 0, y: 10 }}
                            animate={{ opacity: 1, y: 0 }}
                            exit={{ opacity: 0, y: 10 }}
                            className="fixed bottom-10 right-10 bg-emerald-500 text-[#0a0a0a] px-6 py-3 rounded-full font-bold shadow-2xl flex items-center gap-2"
                        >
                            <Check className="w-5 h-5" />
                            {t("saved")}
                        </motion.div>
                    )}
                </AnimatePresence>
            </div>
        </div>
    );
}

export default function RovericSettingsPage() {
    return (
        <Suspense fallback={<div className="min-h-screen bg-[#0a0a0a]" />}>
            <SettingsContent />
        </Suspense>
    );
}
