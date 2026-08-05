"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, FlaskConical } from "lucide-react";

import { useTranslation } from "../lib/i18n";

export default function BetaBanner() {
    const [show, setShow] = useState(false);
    const { t } = useTranslation();
    const [mounted, setMounted] = useState(false);

    useEffect(() => {
        setMounted(true);
        const seen = localStorage.getItem("rover_beta_seen");
        if (!seen) {
            setShow(true);
        }
    }, []);

    if (!mounted) return null;

    const dismiss = () => {
        setShow(false);
        localStorage.setItem("rover_beta_seen", "true");
    };

    return (
        <AnimatePresence>
            {show && (
                <motion.div
                    initial={{ opacity: 0, y: -20, x: "-50%" }}
                    animate={{ opacity: 1, y: 0, x: "-50%" }}
                    exit={{ opacity: 0, y: -20, x: "-50%" }}
                    transition={{ duration: 0.3 }}
                    className="fixed top-4 left-1/2 z-[100] flex items-center gap-4 px-5 py-2.5 rounded-full bg-gradient-to-r from-blue-600/90 via-blue-500/90 to-cyan-500/90 backdrop-blur-md border border-white/10 shadow-xl shadow-blue-500/20"
                >
                    <div className="flex items-center gap-2 text-white text-xs font-bold whitespace-nowrap">
                        <FlaskConical className="w-3.5 h-3.5 shrink-0" />
                        <span>{t("beta_message")}</span>
                    </div>
                    <button
                        onClick={dismiss}
                        className="p-1 text-white/70 hover:text-white transition-colors rounded-full hover:bg-white/10 shrink-0"
                    >
                        <X className="w-3.5 h-3.5" />
                    </button>
                </motion.div>
            )}
        </AnimatePresence>
    );
}
