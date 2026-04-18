"use client";

import { useEffect, useCallback, useRef } from "react";

export default function SettingsListener() {
    const isApplyingRef = useRef(false);

    const applySettings = useCallback((settings: { theme?: string; darkMode?: boolean; language?: string }) => {
        if (isApplyingRef.current) return;
        isApplyingRef.current = true;

        try {
            let isDark = true; // default
            
            // Handle legacy settings
            if (settings?.theme === undefined && settings?.darkMode !== undefined) {
                isDark = settings.darkMode;
            } else if (settings?.theme === "light") {
                isDark = false;
            } else if (settings?.theme === "system") {
                isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
            } else if (settings?.theme === "dark") {
                isDark = true;
            }

            const htmlElement = document.documentElement;
            if (isDark) {
                htmlElement.classList.add("dark");
            } else {
                htmlElement.classList.remove("dark");
            }

            // Update language attribute
            if (settings?.language) {
                htmlElement.lang = settings.language;
            }
        } finally {
            isApplyingRef.current = false;
        }
    }, []);

    useEffect(() => {
        // Initial settings apply
        try {
            const raw = localStorage.getItem("rover_settings");
            if (raw) {
                applySettings(JSON.parse(raw));
            } else {
                applySettings({ theme: "system" });
            }
        } catch {
            applySettings({ theme: "system" });
        }

        // Settings change listener
        const listener = (event: Event | CustomEvent) => {
            const detail = (event as CustomEvent).detail;
            if (detail) {
                applySettings(detail);
            }
        };

        // System theme change listener
        const mq = window.matchMedia("(prefers-color-scheme: dark)");
        const mqListener = () => {
            try {
                const raw = localStorage.getItem("rover_settings");
                if (raw) {
                    const settings = JSON.parse(raw);
                    if (settings.theme === "system") {
                        applySettings(settings);
                    }
                }
            } catch {}
        };

        // Add listeners
        window.addEventListener("rover-settings-changed", listener);
        mq.addEventListener("change", mqListener);
        
        // Cleanup
        return () => {
            window.removeEventListener("rover-settings-changed", listener);
            mq.removeEventListener("change", mqListener);
        };
    }, [applySettings]);

    return null;
}
