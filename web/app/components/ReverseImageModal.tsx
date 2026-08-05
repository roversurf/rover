"use client";

import { X, Upload, Image as ImageIcon, Loader2 } from "lucide-react";
import { useState, useRef, useEffect } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "framer-motion";
import { useTranslation } from "../lib/i18n";

interface ReverseImageModalProps {
    isOpen: boolean;
    onClose: () => void;
    onImageSearched: (file: File) => void;
}

export default function ReverseImageModal({ isOpen, onClose, onImageSearched }: ReverseImageModalProps) {
    const { t } = useTranslation();
    const [isDragging, setIsDragging] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [mounted, setMounted] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);

    useEffect(() => setMounted(true), []);

    if (!isOpen || !mounted) return null;

    const handleFile = (file: File | null) => {
        if (!file) return;
        if (!file.type.startsWith("image/")) {
            alert(t("upload_image_only"));
            return;
        }
        setIsLoading(true);
        // Simulate a small delay before navigating to the search page with this file
        setTimeout(() => {
            setIsLoading(false);
            onImageSearched(file);
            onClose();
        }, 500);
    };

    const modalContent = (
        <AnimatePresence>
            {isOpen && (
                <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4">
                    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
                    <motion.div initial={{ opacity: 0, scale: 0.95, y: 20 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.95, y: 20 }} className="relative bg-[#202124] border border-white/10 rounded-3xl w-full max-w-lg overflow-hidden shadow-2xl">
                        <div className="flex items-center justify-between p-6 border-b border-white/5">
                            <h2 className="text-xl font-medium text-white flex items-center gap-2">
                                <ImageIcon className="w-5 h-5 text-blue-400" />
                                {t("search_any_image")}
                            </h2>
                            <button onClick={onClose} className="p-2 hover:bg-white/5 rounded-full transition-colors text-gray-400">
                                <X className="w-5 h-5" />
                            </button>
                        </div>

                        <div className="p-8 pb-10">
                            <div
                                className={`border-2 border-dashed rounded-2xl p-10 flex flex-col items-center justify-center text-center transition-colors
                                ${isDragging ? "border-blue-500 bg-blue-500/10" : "border-white/20 hover:border-white/40 hover:bg-white/5"}`}
                                onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
                                onDragLeave={() => setIsDragging(false)}
                                onDrop={(e) => {
                                    e.preventDefault();
                                    setIsDragging(false);
                                    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                                        handleFile(e.dataTransfer.files[0]);
                                    }
                                }}
                            >
                                {isLoading ? (
                                    <>
                                        <Loader2 className="w-12 h-12 text-blue-500 animate-spin mb-4" />
                                        <p className="text-gray-300 font-medium text-sm">{t("processing_image")}</p>
                                    </>
                                ) : (
                                    <>
                                        <div className="w-16 h-16 bg-[#303134] rounded-full flex items-center justify-center mb-4 text-gray-400">
                                            <Upload className="w-8 h-8" />
                                        </div>
                                        <p className="text-gray-300 font-medium mb-2">{t("drag_image_here")}</p>
                                        <p className="text-xs text-gray-500 mb-6">- {t("or")} -</p>
                                        <button
                                            onClick={() => fileInputRef.current?.click()}
                                            className="px-6 py-2.5 bg-[#303134] hover:bg-[#3c4043] rounded-full text-sm font-medium text-blue-400 transition-colors"
                                        >
                                            {t("upload_file")}
                                        </button>
                                        <input
                                            type="file"
                                            ref={fileInputRef}
                                            className="hidden"
                                            accept="image/*"
                                            onChange={(e) => {
                                                if (e.target.files && e.target.files.length > 0) {
                                                    handleFile(e.target.files[0]);
                                                }
                                            }}
                                        />
                                    </>
                                )}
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
