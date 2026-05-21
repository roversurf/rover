"use client";

import Link from "next/link";
import { ArrowLeft, Shield } from "lucide-react";
import { motion } from "framer-motion";
import { APP } from "../config";
import { useTranslation } from "../lib/i18n";

export default function PrivacyPage() {
    const { t } = useTranslation();

    return (
        <div className="min-h-screen bg-[#0a0a0a] text-white font-sans">
            <div className="fixed inset-0 z-0 opacity-[0.03] pointer-events-none"
                style={{ backgroundImage: 'radial-gradient(#fff 1px, transparent 1px)', backgroundSize: '32px 32px' }} />

            <nav className="relative z-10 p-6 flex justify-between items-center max-w-5xl mx-auto">
                <Link href="/" className="group flex items-center gap-2 text-gray-400 hover:text-white transition-colors">
                    <ArrowLeft className="w-4 h-4 group-hover:-translate-x-1 transition-transform" />
                    <span>{t("home_label")}</span>
                </Link>
                <div className="flex items-center gap-2 font-black text-2xl tracking-tighter uppercase">
                    <span className="text-blue-500">ROVER</span>
                </div>
            </nav>

            <main className="relative z-10 max-w-3xl mx-auto px-6 py-12">
                <motion.div
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="mb-12"
                >
                    <div className="flex items-center gap-4 mb-8">
                        <div className="p-3 rounded-2xl bg-blue-500/10 border border-blue-500/20">
                            <Shield className="w-8 h-8 text-blue-400" />
                        </div>
                        <h1 className="text-4xl md:text-5xl font-bold tracking-tight">{t("privacy_policy_title")}</h1>
                    </div>

                    <div className="space-y-8 text-gray-400 leading-relaxed text-[15px]">
                        <div className="space-y-8">
                            {[
                                { title: t("privacy_title_1"), text: t("privacy_text_1") },
                                { title: t("privacy_title_2"), text: t("privacy_text_2") },
                                { title: t("privacy_title_3"), text: t("privacy_text_3") },
                                { title: t("privacy_title_4"), text: t("privacy_text_4") },
                                { title: t("privacy_title_5"), text: t("privacy_text_5") },
                                { title: t("privacy_title_6"), text: t("privacy_text_6") },
                                { title: t("privacy_title_7"), text: t("privacy_text_7") }
                            ].map((section, index) => (
                                section.title && section.title !== `privacy_title_${index + 1}` && (
                                <div key={index} className="flex gap-4 items-start">
                                    <span className="flex-shrink-0 w-8 h-8 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 font-bold text-sm mt-0.5">{index + 1}</span>
                                    <div>
                                        <h2 className="text-white font-medium text-lg mb-2">{section.title}</h2>
                                        <p className="text-gray-400 leading-relaxed text-[15px]">{section.text.replace(/\{name\}/g, APP.name)}</p>
                                    </div>
                                </div>
                                )
                            ))}
                        </div>

                        {t("privacy_policy_date") !== "privacy_policy_date" && (
                            <div className="pt-8 mt-8 border-t border-white/[0.05] text-center">
                                <p className="text-gray-500">{t("privacy_policy_date")}</p>
                            </div>
                        )}
                    </div>
                </motion.div>
            </main>

            <footer className="mt-24 py-12 border-t border-white/[0.05] text-center text-gray-500 text-sm">
                <p lang="en">{APP.company1.toUpperCase()} — {APP.company2.toUpperCase()} — {APP.name.toUpperCase()}</p>
                <div className="flex justify-center gap-6 mt-4">
                    <Link href="/privacy" className="text-blue-400">{t("privacy_label")}</Link>
                    <Link href="/terms" className="hover:text-white transition-colors">{t("terms_label")}</Link>
                    <Link href="/developers" className="hover:text-white transition-colors">{t("developers")}</Link>
                    <Link href="/docs" className="hover:text-white transition-colors">{t("docs_nav_title")}</Link>
                    <a href="https://x.com/roveric0" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">X</a>
                    <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">GitHub</a>
                </div>
            </footer>
        </div>
    );
}
