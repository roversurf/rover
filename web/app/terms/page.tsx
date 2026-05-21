"use client";

import Link from "next/link";
import { ArrowLeft, FileText } from "lucide-react";
import { motion } from "framer-motion";
import { APP } from "../config";
import { useTranslation } from "../lib/i18n";

export default function TermsPage() {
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
                        <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20">
                            <FileText className="w-8 h-8 text-emerald-400" />
                        </div>
                        <h1 className="text-4xl md:text-5xl font-bold tracking-tight">{t("terms_title")}</h1>
                    </div>

                    <div className="space-y-8 text-gray-400 leading-relaxed text-[15px]">
                        <div className="p-6 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
                            <p className="text-white/80 font-medium leading-relaxed">
                                {t("terms_intro").replace(/\{name\}/g, APP.name)}
                            </p>
                        </div>

                        <div className="space-y-8">
                            {[
                                { title: t("terms_title_1"), text: t("terms_text_1") },
                                { title: t("terms_title_2"), text: t("terms_text_2") },
                                { title: t("terms_title_3"), text: t("terms_text_3") },
                                { title: t("terms_title_4"), text: t("terms_text_4") },
                                { title: t("terms_title_5"), text: t("terms_text_5") },
                                { title: t("terms_title_6"), text: t("terms_text_6") },
                                { title: t("terms_title_7"), text: t("terms_text_7") },
                                { title: t("terms_title_8"), text: t("terms_text_8") }
                            ].map((section, index) => (
                                section.title && section.title !== `terms_title_${index + 1}` && (
                                <div key={index} className="flex gap-4 items-start">
                                    <span className="flex-shrink-0 w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 font-bold text-sm mt-0.5">{index + 1}</span>
                                    <div>
                                        <h2 className="text-white font-medium text-lg mb-2">{section.title}</h2>
                                        <p className="text-gray-400 leading-relaxed text-[15px]">{section.text.replace(/\{name\}/g, APP.name)}</p>
                                    </div>
                                </div>
                                )
                            ))}
                        </div>

                        <div className="p-6 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
                            <h3 className="text-white font-bold mb-3">{t("terms_license_title")}</h3>
                            <p className="leading-relaxed">
                                {t("terms_license_desc").replace(/\{name\}/g, APP.name)}
                            </p>
                        </div>

                        {t("terms_date") !== "terms_date" && (
                            <div className="mt-8 pt-8 border-t border-white/[0.05] text-center">
                                <p className="text-gray-500">{t("terms_date")}</p>
                            </div>
                        )}
                    </div>
                </motion.div>
            </main>

            <footer className="mt-24 py-12 border-t border-white/[0.05] text-center text-gray-500 text-sm">
                <p lang="en">{APP.company1.toUpperCase()} — {APP.company2.toUpperCase()} — {APP.name.toUpperCase()}</p>
                <div className="flex justify-center gap-6 mt-4">
                    <Link href="/privacy" className="hover:text-white transition-colors">{t("privacy_label")}</Link>
                    <Link href="/terms" className="text-blue-400">{t("terms_label")}</Link>
                    <Link href="/developers" className="hover:text-white transition-colors">{t("developers")}</Link>
                    <Link href="/docs" className="hover:text-white transition-colors">{t("docs_nav_title")}</Link>
                    <a href="https://x.com/roveric0" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">X</a>
                    <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">GitHub</a>
                </div>
            </footer>
        </div>
    );
}
