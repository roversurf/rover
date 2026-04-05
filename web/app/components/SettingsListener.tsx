"use client";

import { useEffect } from "react";

export default function SettingsListener() {
    useEffect(() => {

        const applySettings = (settings: { theme?: string; darkMode?: boolean; language?: string }) => {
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

            if (isDark) {
                document.documentElement.classList.add("dark");
            } else {
                document.documentElement.classList.remove("dark");
            }

            // Update language attribute
            if (settings?.language) {
                document.documentElement.lang = settings.language;
            }
        };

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

        const listener = (event: Event | CustomEvent) => {
            const detail = (event as CustomEvent).detail;
            applySettings(detail);
        };
        window.addEventListener("rover-settings-changed", listener);
        
        // Listen to system theme changes specifically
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
        mq.addEventListener("change", mqListener);
        
        return () => {
            window.removeEventListener("rover-settings-changed", listener);
            mq.removeEventListener("change", mqListener);
        };
    }, []);

    return null;
}
