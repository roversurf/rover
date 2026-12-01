"use client";

import { useEffect, useCallback, useRef } from "react";

export default function SettingsListener() {
    const isApplyingRef = useRef(false);

    const applySettings = useCallback((settings: { theme?: string; darkMode?: boolean; language?: string; accentColor?: string; fontFamily?: string; pageWidth?: string; cornerRounding?: string; glassmorphism?: boolean; customCSS?: string }) => {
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
            }

            const htmlElement = document.documentElement;
            if (isDark) {
                htmlElement.classList.add("dark");
            } else {
                htmlElement.classList.remove("dark");
            }

            // Remove previous theme classes
            const themes = ['midnight', 'graphite', 'nordic', 'terminal', 'high-contrast', 'frosted', 'twilight', 'tokyo-night', 'mars', 'sun', 'dracula', 'monokai', 'gruvbox-dark', 'cyberpunk', 'synthwave', 'solarized-dark', 'solarized-light', 'oceanic', 'onedark', 'rose-pine', 'github-dark', 'matrix', 'blood-moon', 'forest', 'amethyst', 'ice', 'coffee'];
            themes.forEach(t => htmlElement.classList.remove('theme-' + t));
            
            // Add new theme class
            if (settings?.theme && themes.includes(settings.theme)) {
                htmlElement.classList.add('theme-' + settings.theme);
            }

            // Update language attribute
            if (settings?.language) {
                htmlElement.lang = settings.language;
            }

            // Update Accent Color
            const isRovericPath = window.location.pathname.startsWith("/roveric");
            const defaultAccent = isRovericPath ? 'emerald' : 'blue';
            const ac = settings?.accentColor || defaultAccent;
            const cmap: Record<string, string> = {
                blue: "#3b82f6", purple: "#8b5cf6", pink: "#ec4899", red: "#ef4444", 
                orange: "#f97316", yellow: "#eab308", green: "#22c55e", teal: "#14b8a6", 
                emerald: "#10b981", white: "#ffffff", black: "#000000"
            };
            htmlElement.style.setProperty('--accent-color', cmap[ac] || ac);

            // Update Font Family
            const font = settings?.fontFamily || 'Inter';
            const fmap: Record<string, string> = {
                "Inter": "var(--font-geist-sans), arial, sans-serif",
                "Roboto": "'Roboto', arial, sans-serif",
                "Open Sans": "'Open Sans', arial, sans-serif",
                "Lato": "'Lato', arial, sans-serif",
                "Montserrat": "'Montserrat', arial, sans-serif",
                "Poppins": "'Poppins', arial, sans-serif",
                "Oswald": "'Oswald', arial, sans-serif",
                "Source Sans Pro": "'Source Sans Pro', arial, sans-serif",
                "Slabo 27px": "'Slabo 27px', serif",
                "Raleway": "'Raleway', arial, sans-serif",
                "PT Sans": "'PT Sans', arial, sans-serif",
                "Merriweather": "'Merriweather', serif",
                "Nunito": "'Nunito', arial, sans-serif",
                "Playfair Display": "'Playfair Display', serif",
                "Rubik": "'Rubik', arial, sans-serif",
                "Lora": "'Lora', serif",
                "Work Sans": "'Work Sans', arial, sans-serif",
                "Fira Sans": "'Fira Sans', arial, sans-serif",
                "Quicksand": "'Quicksand', arial, sans-serif",
                "Karla": "'Karla', arial, sans-serif",
                "Serif": "ui-serif, Georgia, Cambria, 'Times New Roman', Times, serif",
                "Monospace": "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
                "Comic Sans MS": "'Comic Sans MS', 'Chalkboard SE', 'Comic Neue', cursive"
            };
            htmlElement.style.setProperty('--user-font', fmap[font] || fmap["Inter"]);

            // Layout Settings
            if (settings?.pageWidth === "full") {
                htmlElement.setAttribute("data-width", "full");
            } else {
                htmlElement.removeAttribute("data-width");
            }

            if (settings?.cornerRounding === "sharp") {
                htmlElement.setAttribute("data-radius", "sharp");
            } else if (settings?.cornerRounding === "round") {
                htmlElement.setAttribute("data-radius", "round");
            } else {
                htmlElement.removeAttribute("data-radius"); // soft
            }

            if (settings?.glassmorphism === false) {
                htmlElement.setAttribute("data-glass", "false");
            } else {
                htmlElement.removeAttribute("data-glass");
            }

            // Apply Custom CSS
            let styleTag = document.getElementById("rover-custom-css");
            if (settings?.customCSS) {
                if (!styleTag) {
                    styleTag = document.createElement("style");
                    styleTag.id = "rover-custom-css";
                    document.head.appendChild(styleTag);
                }
                styleTag.innerHTML = settings.customCSS;
            } else if (styleTag) {
                styleTag.remove();
            }
        } finally {
            isApplyingRef.current = false;
        }
    }, []);

    useEffect(() => {
        const isRoveric = window.location.pathname.startsWith("/roveric");
        if (isRoveric) {
            // Roveric applies no settings: fixed dark look, nothing to listen to.
            applySettings({ theme: "dark" });
            return;
        }
        const storageKey = "rover_settings";
        const eventName = "rover-settings-changed";

        // Initial settings apply
        try {
            const raw = localStorage.getItem(storageKey);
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
                const raw = localStorage.getItem(storageKey);
                if (raw) {
                    const settings = JSON.parse(raw);
                    if (settings.theme === "system") {
                        applySettings(settings);
                    }
                }
            } catch {}
        };

        // Add listeners
        window.addEventListener(eventName, listener);
        mq.addEventListener("change", mqListener);
        
        // Cleanup
        return () => {
            window.removeEventListener(eventName, listener);
            mq.removeEventListener("change", mqListener);
        };
    }, [applySettings]);

    return null;
}
