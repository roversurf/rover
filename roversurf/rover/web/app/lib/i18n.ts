"use client";

import { useState, useEffect } from "react";

import tr from "./locales/tr.json";
import en from "./locales/en.json";
import it from "./locales/it.json";
import es from "./locales/es.json";
import nl from "./locales/nl.json";
import de from "./locales/de.json";
import fr from "./locales/fr.json";
import pt from "./locales/pt.json";
import ru from "./locales/ru.json";
import ja from "./locales/ja.json";
import zh from "./locales/zh.json";
import ko from "./locales/ko.json";
import ar from "./locales/ar.json";
import az from "./locales/az.json";
import hi from "./locales/hi.json";
import id from "./locales/id.json";

export type LanguageCode = "tr" | "it" | "es" | "nl" | "ar" | "ko" | "de" | "fr" | "az" | "en" | "pt" | "ja" | "zh" | "ru" | "hi" | "id";

export const translations: Record<LanguageCode, Record<string, string>> = {
    tr,
    en,
    it,
    es,
    nl,
    de,
    fr,
    pt,
    ru,
    ja,
    zh,
    ko,
    ar,
    az,
    hi,
    id,
};

export function useTranslation() {
    const [lang, setLang] = useState<LanguageCode>("tr");

    useEffect(() => {
        const saved = localStorage.getItem("lang") as LanguageCode;
        if (saved && saved in translations) setLang(saved);
    }, []);

    const t = (key: string, params?: Record<string, string | number>): string => {
        let value = translations[lang]?.[key] || translations["en"]?.[key] || key;
        if (params) {
            for (const [k, v] of Object.entries(params)) {
                value = value.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
            }
        }
        return value;
    };

    const switchLanguage = (newLang: LanguageCode) => {
        setLang(newLang);
        localStorage.setItem("lang", newLang);
    };

    const isRtl = lang === "ar";

    return { lang, t, switchLanguage, isRtl };
}
