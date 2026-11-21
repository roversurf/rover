"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { Camera, Image as ImageIcon } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { API } from "../../config";
import { useTranslation } from "../../lib/i18n";

type ImageResult = {
    url: string;
    alt: string;
    page_url: string;
    page_title: string;
};

// Validate if URL is safe for Next.js Image
function isValidImageUrl(url: string): boolean {
    try {
        const urlObj = new URL(url);
        // Only HTTPS is safe for Next.js Image optimization
        if (urlObj.protocol !== 'https:') return false;
        // Check for spaces or non-ASCII characters in URL
        if (url.includes(' ') || url.match(/[^\x00-\x7F]/)) return false;
        return true;
    } catch {
        return false;
    }
}

export default function ReverseImageSearch() {
    const { t } = useTranslation();
    const searchParams = useSearchParams();
    const imageName = searchParams.get("image_name") || "uploaded_image.jpg";
    const q = searchParams.get("q") || "photo";
    const [results, setResults] = useState<ImageResult[]>([]);
    const [loading, setLoading] = useState(true);
    const [searchQuery, setSearchQuery] = useState(q);
    const [previewUrl, setPreviewUrl] = useState<string | null>(null);

    useEffect(() => {
        let active = true;
        setLoading(true);

        // Try to get the stored file from sessionStorage (base64)
        const storedImage = sessionStorage.getItem("rover_reverse_image");
        const storedFilename = sessionStorage.getItem("rover_reverse_image_name");

        if (storedImage && storedFilename) {
            // Show preview
            setPreviewUrl(storedImage);

            // Convert base64 back to File and upload
            fetch(storedImage)
                .then(res => res.blob())
                .then(async blob => {
                    const file = new File([blob], storedFilename, { type: blob.type });
                    const formData = new FormData();
                    formData.append("file", file);

                    try {
                        const res = await fetch(`${API.reverseImage}`, {
                            method: "POST",
                            body: formData,
                        });
                        const data = await res.json();
                        if (active) {
                            setResults(data.results || []);
                            setSearchQuery(data.query || q);
                        }
                    } catch (error) {
                        console.error("Reverse image search failed:", error);
                        // Fallback: use text-based search
                        await fallbackSearch(active);
                    } finally {
                        if (active) setLoading(false);
                    }
                })
                .catch(async () => {
                    await fallbackSearch(active);
                    if (active) setLoading(false);
                });
        } else {
            // No stored image — fallback to text-based search using q parameter
            fallbackSearch(active).then(() => {
                if (active) setLoading(false);
            });
        }

        async function fallbackSearch(isActive: boolean) {
            try {
                const res = await fetch(`${API.images}?q=${encodeURIComponent(q)}&size=large`);
                const data = await res.json();
                if (isActive) {
                    setResults(data.results || []);
                }
            } catch (error) {
                console.error("Fallback image search failed:", error);
            }
        }

        return () => { active = false; };
    }, [q, imageName]);

    if (loading) {
        return (
            <div className="flex justify-center py-20">
                <div className="flex flex-col items-center gap-4 text-blue-400">
                    <Camera className="w-8 h-8 animate-pulse" />
                    <span className="text-sm font-medium tracking-wide">{t("analyzing_image")}</span>
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center gap-4 bg-[#202124] p-4 rounded-2xl border border-white/5 inline-flex w-fit max-w-full">
                <div className="w-16 h-16 bg-[#303134] rounded-xl flex items-center justify-center shrink-0 overflow-hidden">
                    {previewUrl ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                            src={previewUrl} 
                            alt="Uploaded" 
                            width={64} 
                            height={64} 
                            className="w-full h-full object-cover rounded-xl" 
                        />
                    ) : (
                        <ImageIcon className="w-8 h-8 text-gray-400" />
                    )}
                </div>
                <div>
                    <h3 className="text-sm font-medium text-white line-clamp-1">{imageName}</h3>
                    <p className="text-xs text-blue-400 mt-1">
                        {results.length > 0
                            ? t("found_similar_images")
                                .replace("{count}", results.length.toString())
                                .replace("{query}", searchQuery)
                            : t("no_similar_images")}
                    </p>
                </div>
            </div>

            {results.length > 0 ? (
                <div className="columns-2 sm:columns-3 md:columns-4 lg:columns-5 gap-4 space-y-4">
                    {results.map((result) => (
                        <div key={result.url} className="break-inside-avoid shadow-lg rounded-2xl overflow-hidden bg-[#202124] group relative cursor-pointer border border-white/5 hover:border-white/20 transition-all">
                            {isValidImageUrl(result.url) ? (
                                <Image
                                    src={result.url}
                                    alt={result.alt || t("similar_image")}
                                    width={300}
                                    height={200}
                                    className="w-full h-auto object-cover group-hover:scale-105 transition-transform duration-500 ease-in-out"
                                    onError={(e) => {
                                        e.currentTarget.style.display = 'none';
                                    }}
                                />
                            ) : (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img
                                    src={result.url}
                                    alt={result.alt || t("similar_image")}
                                    className="w-full h-auto object-cover group-hover:scale-105 transition-transform duration-500 ease-in-out"
                                    onError={(e) => {
                                        e.currentTarget.style.display = 'none';
                                    }}
                                />
                            )}
                            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 via-black/40 to-transparent p-4 pt-12 opacity-0 group-hover:opacity-100 transition-opacity duration-300">
                                <span className="text-xs font-medium text-white line-clamp-2">{result.page_title || result.alt}</span>
                            </div>
                        </div>
                    ))}
                </div>
            ) : (
                <div className="min-h-[30vh] flex flex-col items-center justify-center text-center w-full">
                    <ImageIcon className="w-10 h-10 text-gray-700 mb-4" />
                    <h2 className="text-base font-semibold text-gray-600 mb-1">{t("no_similar_images")}</h2>
                    <p className="text-xs text-gray-700">{t("try_different_image")}</p>
                </div>
            )}
        </div>
    );
}
