"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { ArrowLeft, Palette, Search, Layout, Bot, Zap, Code, ChevronRight, Shield, Globe } from "lucide-react";
import Link from "next/link";
import { loadSettings, saveSettings, UserSettings, REGIONS, LANGUAGES, DEFAULT_SETTINGS } from "../components/SettingsModal";
import { useTranslation } from "../lib/i18n";

const CATEGORIES = [
  { id: "appearance", icon: Palette, labelKey: "settings_cat_appearance" },
  { id: "behavior", icon: Search, labelKey: "settings_cat_behavior" },
  { id: "results", icon: Layout, labelKey: "settings_cat_results" },
  { id: "ai", icon: Bot, labelKey: "settings_cat_ai" },
  { id: "performance", icon: Zap, labelKey: "settings_cat_performance" },
  { id: "privacy", icon: Shield, labelKey: "privacy_safety" },
  { id: "language", icon: Globe, labelKey: "region_lang" },
  { id: "developer", icon: Code, labelKey: "settings_cat_developer" },
];

const ROVER_COLORS = [
  { id: "blue", hex: "#3b82f6" },
  { id: "purple", hex: "#8b5cf6" },
  { id: "pink", hex: "#ec4899" },
  { id: "red", hex: "#ef4444" },
  { id: "orange", hex: "#f97316" },
  { id: "yellow", hex: "#eab308" },
  { id: "green", hex: "#22c55e" },
  { id: "teal", hex: "#14b8a6" },
  { id: "white", hex: "#ffffff" },
  { id: "black", hex: "#000000" },
];

function SettingToggle({ label, description, state, color = "bg-blue-600", onChange }: { label: string; description?: string; state: boolean; color?: string; onChange?: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between p-4 bg-white/5 border border-white/5 rounded-2xl hover:bg-white/10 transition-colors">
      <div className="pr-4">
        <span className="text-sm font-medium text-gray-200 block">{label}</span>
        {description && <p className="text-xs text-gray-500 mt-1">{description}</p>}
      </div>
      <button onClick={() => onChange?.(!state)} className={`relative shrink-0 w-12 h-6 rounded-full transition-colors duration-200 ${state ? color : "bg-white/10"}`}>
        <div className={`absolute top-1 w-4 h-4 bg-white rounded-full shadow-md transition-all ${state ? "left-7" : "left-1"}`} />
      </button>
    </div>
  );
}

type Option = string | { id: string; label: string };

function SettingSelect({ label, description, options, selected, onChange }: { label: string; description?: string; options: Option[]; selected: string; onChange?: (id: string) => void }) {
  return (
    <div className="flex items-center justify-between p-4 bg-white/5 border border-white/5 rounded-2xl hover:bg-white/10 transition-colors">
      <div className="pr-4">
        <span className="text-sm font-medium text-gray-200 block">{label}</span>
        {description && <p className="text-xs text-gray-500 mt-1">{description}</p>}
      </div>
      <select value={selected} onChange={(e) => onChange?.(e.target.value)} className="bg-[#1a1a1a] border border-white/10 text-gray-300 text-sm rounded-xl px-4 py-2 outline-none focus:border-blue-500/50 appearance-none min-w-[140px] text-center cursor-pointer hover:bg-white/5 transition-colors">
        {options.map((opt: Option) => {
          const id = typeof opt === 'string' ? opt : opt.id;
          const displayLabel = typeof opt === 'string' ? opt : opt.label;
          return <option key={id} value={id}>{displayLabel}</option>;
        })}
      </select>
    </div>
  );
}

function SettingColorPicker({ label, description, colors, selected, onChange, originalId = "blue", originalLabel = "Original", customLabel = "Custom Color" }: { label: string; description?: string; colors: {id: string, hex: string}[]; selected: string; onChange: (id: string) => void; originalId?: string, originalLabel?: string, customLabel?: string }) {
  return (
    <div className="flex flex-col p-4 bg-white/5 border border-white/5 rounded-2xl hover:bg-white/10 transition-colors gap-4">
      <div>
        <span className="text-sm font-medium text-gray-200 block">{label}</span>
        {description && <p className="text-xs text-gray-500 mt-1">{description}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {/* Original Button */}
        <button 
          onClick={() => onChange(originalId)}
          className={`px-4 py-2 rounded-full text-xs font-medium border-2 transition-all ${selected === originalId ? 'border-white text-white bg-white/10' : 'border-white/20 text-gray-300 hover:border-white/50'}`}
        >
          {originalLabel}
        </button>
        
        {/* Color Circles */}
        {colors.map((c) => {
          if (c.id === originalId) return null; // Don't show original color again in circles
          return (
            <button
              key={c.id}
              onClick={() => onChange(c.id)}
              className={`w-8 h-8 rounded-full border-2 transition-all ${selected === c.id ? 'border-white scale-110 shadow-[0_0_15px_rgba(255,255,255,0.3)]' : 'border-transparent hover:scale-110'}`}
              style={{ backgroundColor: c.hex }}
              title={c.id}
            />
          );
        })}

        {/* Custom Color Picker */}
        <div className={`relative w-8 h-8 rounded-full border-2 flex items-center justify-center overflow-hidden transition-all ${selected.startsWith('#') ? 'border-white scale-110 shadow-[0_0_15px_rgba(255,255,255,0.3)]' : 'border-dashed border-white/40 hover:border-white'}`}>
           <input 
             type="color" 
             value={selected.startsWith('#') ? selected : '#000000'}
             onChange={(e) => onChange(e.target.value)}
             className="absolute inset-[-20px] w-16 h-16 cursor-pointer opacity-0"
             title={customLabel}
           />
           <div className="w-full h-full rounded-full" style={{ background: selected.startsWith('#') ? selected : 'transparent' }} />
           {!selected.startsWith('#') && <span className="absolute text-white/50 text-lg leading-none mb-0.5">+</span>}
        </div>
      </div>
    </div>
  );
}

export default function RoverSettingsPage() {
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState("appearance");
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setSettings(loadSettings());
  }, []);

  const update = useCallback((partial: Partial<UserSettings>) => {
    setSettings(prev => {
      if (!prev) return prev;
      const next = { ...prev, ...partial };
      saveSettings(next);
      return next;
    });
  }, []);

  const handleExportJson = () => {
    if (!settings) return;
    const blob = new Blob([JSON.stringify(settings, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "rover_settings.json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleImportJson = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (event) => {
      try {
        const parsed = JSON.parse(event.target?.result as string);
        if (typeof parsed === "object" && parsed !== null) {
          update(parsed);
          alert("Ayarlar başarıyla içe aktarıldı!");
        }
      } catch {
        alert("Geçersiz JSON dosyası!");
      }
      // Reset input
      if (fileInputRef.current) fileInputRef.current.value = "";
    };
    reader.readAsText(file);
  };

  const handleFactoryReset = () => {
    if (confirm("Tüm ayarları sıfırlamak istediğinize emin misiniz?")) {
      setSettings(DEFAULT_SETTINGS);
      saveSettings(DEFAULT_SETTINGS);
    }
  };

  const renderContent = () => {
    switch (activeTab) {
      case "appearance":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_appearance")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_appearance_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingSelect 
                label={t("settings_theme_label")} 
                options={[
                  { id: "system", label: t("settings_theme_system") },
                  { id: "dark", label: t("settings_theme_dark") },
                  { id: "light", label: t("settings_theme_light") },
                  { id: "midnight", label: t("settings_theme_midnight") },
                  { id: "graphite", label: t("settings_theme_graphite") },
                  { id: "nordic", label: t("settings_theme_nordic") },
                  { id: "terminal", label: t("settings_theme_terminal") },
                  { id: "high-contrast", label: t("settings_theme_high_contrast") },
                  { id: "frosted", label: t("settings_theme_frosted") },
                  { id: "twilight", label: t("settings_theme_twilight") },
                  { id: "tokyo-night", label: t("settings_theme_tokyo_night") },
                  { id: "mars", label: t("settings_theme_mars") },
                  { id: "sun", label: t("settings_theme_sun") },
                  { id: "dracula", label: t("settings_theme_dracula") },
                  { id: "monokai", label: t("settings_theme_monokai") },
                  { id: "gruvbox-dark", label: t("settings_theme_gruvbox_dark") },
                  { id: "cyberpunk", label: t("settings_theme_cyberpunk") },
                  { id: "synthwave", label: t("settings_theme_synthwave") },
                  { id: "solarized-dark", label: t("settings_theme_solarized_dark") },
                  { id: "solarized-light", label: t("settings_theme_solarized_light") },
                  { id: "oceanic", label: t("settings_theme_oceanic") },
                  { id: "onedark", label: t("settings_theme_onedark") },
                  { id: "rose-pine", label: t("settings_theme_rose_pine") },
                  { id: "github-dark", label: t("settings_theme_github_dark") },
                  { id: "matrix", label: t("settings_theme_matrix") },
                  { id: "blood-moon", label: t("settings_theme_blood_moon") },
                  { id: "forest", label: t("settings_theme_forest") },
                  { id: "amethyst", label: t("settings_theme_amethyst") },
                  { id: "ice", label: t("settings_theme_ice") },
                  { id: "coffee", label: t("settings_theme_coffee") }
                ]} 
                selected={settings?.theme || "system"} 
                onChange={(v) => update({ theme: v as UserSettings["theme"] })}
              />
              
              <SettingColorPicker 
                label={t("settings_accent_label")} 
                description={t("settings_accent_desc")} 
                colors={ROVER_COLORS} 
                selected={settings?.accentColor || "blue"} 
                onChange={(v) => update({ accentColor: v })} 
                originalId="blue"
                originalLabel={t("settings_accent_original")}
                customLabel={t("settings_accent_custom")}
              />
              <SettingSelect 
                label={t("settings_font_label")} 
                options={["Inter", "Roboto", "Open Sans", "Lato", "Montserrat", "Poppins", "Oswald", "Source Sans Pro", "Slabo 27px", "Raleway", "PT Sans", "Merriweather", "Nunito", "Playfair Display", "Rubik", "Lora", "Work Sans", "Fira Sans", "Quicksand", "Karla", "Serif", "Monospace", "Comic Sans MS"]} 
                selected={settings?.fontFamily || "Inter"} 
                onChange={(v) => update({ fontFamily: v })}
              />
              <SettingSelect 
                label={t("settings_page_width_label")} 
                options={[{id: "standard", label: t("settings_width_standard")}, {id: "full", label: t("settings_width_full")}]} 
                selected={settings?.pageWidth || "standard"} 
                onChange={(v) => update({ pageWidth: v })}
              />
              <SettingSelect 
                label={t("settings_corners_label")} 
                options={[{id: "soft", label: t("settings_corners_soft")}, {id: "sharp", label: t("settings_corners_sharp")}, {id: "round", label: t("settings_corners_round")}]} 
                selected={settings?.cornerRounding || "soft"} 
                onChange={(v) => update({ cornerRounding: v })}
              />
              <SettingToggle 
                label={t("settings_glass_label")} 
                description={t("settings_glass_desc")} 
                state={settings?.glassmorphism ?? true} 
                onChange={(v) => update({ glassmorphism: v })}
              />
            </div>
          </div>
        );
      case "behavior":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_behavior")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_behavior_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingToggle 
                label={t("settings_infinite_scroll_label")} 
                description={t("settings_infinite_scroll_desc")} 
                state={settings?.infiniteScroll ?? false} 
                onChange={(v) => update({ infiniteScroll: v })} 
              />
              <SettingToggle 
                label={t("settings_shortcuts_label")} 
                description={t("settings_shortcuts_desc")} 
                state={settings?.keyboardShortcuts ?? false} 
                onChange={(v) => update({ keyboardShortcuts: v })} 
              />
              <SettingToggle 
                label={t("settings_autofocus_label")} 
                description={t("settings_autofocus_desc")} 
                state={settings?.autoFocus ?? true} 
                onChange={(v) => update({ autoFocus: v })} 
              />
              <SettingToggle 
                label={t("settings_autocomplete_label")} 
                description={t("settings_autocomplete_desc")} 
                state={settings?.autoComplete ?? true} 
                onChange={(v) => update({ autoComplete: v })} 
              />
              <SettingToggle 
                label={t("settings_newtab_label")} 
                description={t("settings_newtab_desc")} 
                state={settings?.openInNewTab ?? false} 
                onChange={(v) => update({ openInNewTab: v })} 
              />
              <SettingToggle 
                label={t("settings_news_label")} 
                description={t("settings_news_desc")} 
                state={settings?.enableNews ?? false} 
                onChange={(v) => update({ enableNews: v })} 
              />
              <SettingToggle 
                label={t("settings_smart_research_label")} 
                description={t("settings_smart_research_desc")} 
                state={settings?.enableSmartResearch ?? false} 
                onChange={(v) => update({ enableSmartResearch: v })} 
              />
            </div>
          </div>
        );
      case "results":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_results")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_results_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingSelect 
                label={t("settings_snippet_label")} 
                options={[{id: "normal", label: t("settings_snippet_normal")}, {id: "title_only", label: t("settings_snippet_title")}, {id: "detailed", label: t("settings_snippet_detailed")}]} 
                selected={settings?.snippetStyle || "normal"} 
                onChange={(v) => update({ snippetStyle: v })} 
              />
              <SettingSelect 
                label={t("settings_favicon_label")} 
                options={[{id: "normal", label: t("settings_favicon_normal")}, {id: "large", label: t("settings_favicon_large")}, {id: "hide", label: t("settings_favicon_hide")}]} 
                selected={settings?.faviconStyle || "normal"} 
                onChange={(v) => update({ faviconStyle: v })} 
              />
              <SettingSelect 
                label={t("settings_url_label")} 
                options={[{id: "breadcrumb", label: t("settings_url_breadcrumb")}, {id: "full", label: t("settings_url_full")}, {id: "hide", label: t("settings_url_hide")}]} 
                selected={settings?.urlStyle || "breadcrumb"} 
                onChange={(v) => update({ urlStyle: v })} 
              />
              <SettingSelect 
                label={t("settings_link_underline_label")} 
                options={[{id: "hover", label: t("settings_underline_hover")}, {id: "always", label: t("settings_underline_always")}, {id: "never", label: t("settings_underline_never")}]} 
                selected={settings?.linkUnderlineStyle || "hover"} 
                onChange={(v) => update({ linkUnderlineStyle: v })} 
              />
              <div className="hidden md:block">
                <SettingSelect 
                  label={t("settings_separator_label")} 
                  options={[{id: "hidden", label: t("settings_sep_hidden")}, {id: "line", label: t("settings_sep_line")}, {id: "box", label: t("settings_sep_box")}]} 
                  selected={settings?.resultSeparatorStyle || "hidden"} 
                  onChange={(v) => update({ resultSeparatorStyle: v })} 
                />
              </div>
            </div>
          </div>
        );
      case "ai":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_ai")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_ai_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingToggle label={t("settings_ai_answers_label")} description={t("settings_ai_answers_desc")} state={settings?.enableAiAnswers ?? true} onChange={(v) => update({ enableAiAnswers: v })} />
              <SettingSelect label={t("settings_ai_tone_label")} options={[{id: "balanced", label: t("settings_ai_tone_balanced")}, {id: "concise", label: t("settings_ai_tone_concise")}, {id: "academic", label: t("settings_ai_tone_academic")}]} selected={settings?.aiTone || "balanced"} onChange={(v) => update({ aiTone: v })} />
              <SettingToggle label={t("settings_ai_typing_label")} description={t("settings_ai_typing_desc")} state={settings?.aiTypingEffect ?? true} onChange={(v) => update({ aiTypingEffect: v })} />
              <SettingToggle label={t("settings_knowledge_panels_label")} description={t("settings_knowledge_panels_desc")} state={settings?.enableKnowledgePanels ?? true} onChange={(v) => update({ enableKnowledgePanels: v })} />
              <SettingToggle label={t("settings_smart_translation_label")} description={t("settings_smart_translation_desc")} state={settings?.enableSmartTranslation ?? true} onChange={(v) => update({ enableSmartTranslation: v })} />
              <SettingToggle label={t("settings_paa_label")} description={t("settings_paa_desc")} state={settings?.enablePAA ?? true} onChange={(v) => update({ enablePAA: v })} />
            </div>
          </div>
        );
      case "performance":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_performance")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_perf_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingToggle label={t("settings_data_saver_label")} description={t("settings_data_saver_desc")} state={settings?.dataSaver ?? false} onChange={(v) => update({ dataSaver: v })} />
              <SettingToggle label={t("settings_prefetch_label")} description={t("settings_prefetch_desc")} state={settings?.prefetchLinks ?? false} onChange={(v) => update({ prefetchLinks: v })} />
              <SettingToggle label={t("settings_animations_label")} description={t("settings_animations_desc")} state={settings?.uiAnimations ?? true} onChange={(v) => update({ uiAnimations: v })} />
              <SettingToggle label={t("settings_autoplay_label")} description={t("settings_autoplay_desc")} state={settings?.autoPlayVideos ?? true} onChange={(v) => update({ autoPlayVideos: v })} />
            </div>
          </div>
        );
      case "privacy":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("privacy_safety")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("safe_search_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingToggle 
                label={t("safe_search")} 
                description={t("safe_search_desc")} 
                state={settings?.safeSearch ?? false} 
                onChange={(v) => update({ safeSearch: v })} 
                color="bg-green-500"
              />
              <SettingToggle
                label={t("blur_explicit")}
                description={t("blur_explicit_desc")}
                state={settings?.blurExplicit ?? true}
                onChange={(v) => update({ blurExplicit: v })}
                color="bg-green-500"
              />
            </div>
          </div>
        );
      case "language":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("region_lang")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_region_desc")}</p>
            </div>
            <div className="space-y-3">
              <SettingSelect 
                label={t("region")} 
                options={REGIONS.map(r => ({ id: r.id, label: t(r.labelKey) }))} 
                selected={settings?.region || "global"} 
                onChange={(v) => update({ region: v })} 
              />
              <SettingSelect 
                label={t("interface_lang")} 
                options={LANGUAGES.map(l => ({ id: l.id, label: t(l.labelKey) }))} 
                selected={settings?.language || "tr"} 
                onChange={(v) => update({ language: v as UserSettings["language"] })} 
              />
            </div>
          </div>
        );
      case "developer":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">{t("settings_cat_developer")}</h3>
              <p className="text-sm text-gray-500 mb-6">{t("settings_dev_desc")}</p>
            </div>
            <div className="space-y-4">
              <SettingToggle label={t("settings_dev_mode_label")} description={t("settings_dev_mode_desc")} state={settings?.developerMode ?? false} onChange={(v) => update({ developerMode: v })} />
              
              <div className="bg-white/5 border border-white/5 rounded-2xl p-4 space-y-3">
                <span className="text-sm font-medium text-gray-200">{t("settings_custom_css_label")}</span>
                <p className="text-xs text-gray-500">{t("settings_custom_css_desc")}</p>
                <textarea 
                  className="w-full h-32 bg-black/40 border border-white/10 rounded-xl p-3 text-sm text-gray-300 font-mono outline-none focus:border-white/30 resize-none placeholder:text-gray-700 transition-colors" 
                  placeholder={t("settings_custom_css_placeholder")}
                  value={settings?.customCSS || ""}
                  onChange={(e) => update({ customCSS: e.target.value })}
                />
              </div>

              <div className="bg-white/5 border border-white/5 rounded-2xl p-4 space-y-3">
                <span className="text-sm font-medium text-gray-200">{t("settings_redirects_label")}</span>
                <p className="text-xs text-gray-500">{t("settings_redirects_desc")}</p>
                <textarea
                  className="w-full h-28 bg-black/40 border border-white/10 rounded-xl p-3 text-sm text-gray-300 font-mono outline-none focus:border-white/30 resize-none placeholder:text-gray-700 transition-colors"
                  placeholder={"reddit.com => old.reddit.com\ntwitter.com => x.com"}
                  value={settings?.urlRedirects || ""}
                  onChange={(e) => update({ urlRedirects: e.target.value })}
                />
              </div>

              <div className="flex gap-4 pt-4">
                <input 
                  type="file" 
                  accept=".json" 
                  ref={fileInputRef} 
                  onChange={handleImportJson} 
                  className="hidden" 
                />
                <button onClick={() => fileInputRef.current?.click()} className="flex-1 py-3 bg-white/5 hover:bg-white/10 border border-white/10 rounded-xl text-sm font-medium transition-colors">
                  {t("settings_import_json")}
                </button>
                <button onClick={handleExportJson} className="flex-1 py-3 bg-white/5 hover:bg-white/10 border border-white/10 rounded-xl text-sm font-medium transition-colors">
                  {t("settings_export_json")}
                </button>
                <button onClick={handleFactoryReset} className="flex-1 py-3 bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/10 rounded-xl text-sm font-medium transition-colors">
                  {t("settings_factory_reset")}
                </button>
              </div>
            </div>
          </div>
        );
    }
  };

  return (
    <div className="min-h-screen bg-[#171717] text-white flex flex-col md:flex-row relative">
      {/* Mobile Header */}
      <div className="md:hidden flex items-center justify-between p-4 border-b border-white/5 bg-[#171717]/80 backdrop-blur-md sticky top-0 z-50">
        <Link href="/" className="p-2 hover:bg-white/10 rounded-full transition-colors">
          <ArrowLeft className="w-5 h-5 text-gray-300" />
        </Link>
        <span className="font-bold">{t("settings_advanced_title")}</span>
        <button onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)} className="p-2 hover:bg-white/10 rounded-full transition-colors">
          <Layout className="w-5 h-5 text-gray-300" />
        </button>
      </div>

      {/* Sidebar */}
      <div className={`fixed md:sticky top-0 left-0 h-screen w-full md:w-80 bg-[#171717] md:bg-transparent border-r border-white/5 p-6 flex-col gap-2 z-40 transition-transform duration-300 ${isMobileMenuOpen ? 'flex translate-x-0' : 'hidden md:flex'}`}>
        <div className="hidden md:flex items-center gap-4 mb-10 mt-4">
          <Link href="/" className="p-2 hover:bg-white/10 rounded-full transition-colors">
            <ArrowLeft className="w-6 h-6 text-gray-400 hover:text-white" />
          </Link>
          <h1 className="text-2xl font-black tracking-tight text-white">{t("settings")}</h1>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5 pr-2">
          {CATEGORIES.map((cat) => {
            const Icon = cat.icon;
            const isActive = activeTab === cat.id;
            return (
              <button
                key={cat.id}
                onClick={() => { setActiveTab(cat.id); setIsMobileMenuOpen(false); }}
                className={`w-full flex items-center gap-4 px-4 py-3.5 rounded-2xl transition-all duration-200 text-left ${isActive ? 'bg-blue-600 text-white shadow-lg shadow-blue-600/20' : 'text-gray-400 hover:bg-white/5 hover:text-white'}`}
              >
                <Icon className={`w-5 h-5 ${isActive ? 'text-white' : 'text-gray-500'}`} />
                <span className="font-medium text-[15px]">{t(cat.labelKey)}</span>
                {isActive && <ChevronRight className="w-4 h-4 ml-auto opacity-50" />}
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 max-w-4xl w-full p-4 md:p-12 z-10 mx-auto">
        <div className="bg-[#1c1c1c] border border-white/5 rounded-3xl p-6 md:p-10 shadow-2xl min-h-[600px]">
          {renderContent()}
        </div>
      </div>
    </div>
  );
}
