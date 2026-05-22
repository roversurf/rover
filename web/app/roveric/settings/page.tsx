"use client";

import { useState, useEffect, useCallback } from "react";
import { ArrowLeft, Palette, Search, Layout, Bot, Zap, Code, ChevronRight } from "lucide-react";
import Link from "next/link";
import { loadSettings, saveSettings, UserSettings } from "../../components/SettingsModal";

const CATEGORIES = [
  { id: "appearance", icon: Palette, label: "Görünüm ve Renkler" },
  { id: "behavior", icon: Search, label: "Arama Deneyimi" },
  { id: "results", icon: Layout, label: "Sonuç Tasarımı" },
  { id: "ai", icon: Bot, label: "Yapay Zeka ve Diğer" },
  { id: "performance", icon: Zap, label: "Medya ve Performans" },
  { id: "developer", icon: Code, label: "Geliştirici ve Özel" },
];

const ROVERIC_COLORS = [
  { id: "emerald", hex: "#10b981" },
  { id: "blue", hex: "#3b82f6" },
  { id: "purple", hex: "#8b5cf6" },
  { id: "pink", hex: "#ec4899" },
  { id: "red", hex: "#ef4444" },
  { id: "orange", hex: "#f97316" },
  { id: "yellow", hex: "#eab308" },
  { id: "teal", hex: "#14b8a6" },
  { id: "white", hex: "#ffffff" },
  { id: "black", hex: "#000000" },
];

function SettingToggle({ label, description, state, color = "bg-emerald-600", onChange }: { label: string; description?: string; state: boolean; color?: string; onChange?: (v: boolean) => void }) {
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
      <select value={selected} onChange={(e) => onChange?.(e.target.value)} className="bg-[#111111] border border-white/10 text-gray-300 text-sm rounded-xl px-4 py-2 outline-none focus:border-emerald-500/50 appearance-none min-w-[140px] text-center cursor-pointer hover:bg-white/5 transition-colors">
        {options.map((opt: Option) => {
          const id = typeof opt === 'string' ? opt : opt.id;
          const displayLabel = typeof opt === 'string' ? opt : opt.label;
          return <option key={id} value={id}>{displayLabel}</option>;
        })}
      </select>
    </div>
  );
}

function SettingColorPicker({ label, description, colors, selected, onChange, originalId = "emerald" }: { label: string; description?: string; colors: {id: string, hex: string}[]; selected: string; onChange: (id: string) => void; originalId?: string }) {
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
          Orijinal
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
             title="Özel Renk Seç"
           />
           <div className="w-full h-full rounded-full" style={{ background: selected.startsWith('#') ? selected : 'transparent' }} />
           {!selected.startsWith('#') && <span className="absolute text-white/50 text-lg leading-none mb-0.5">+</span>}
        </div>
      </div>
    </div>
  );
}

export default function RovericSettingsPage() {
  const [activeTab, setActiveTab] = useState("appearance");
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [settings, setSettings] = useState<UserSettings | null>(null);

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

  const renderContent = () => {
    switch (activeTab) {
      case "appearance":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Görünüm ve Renkler</h3>
              <p className="text-sm text-gray-500 mb-6">Arama motorunun tüm görsel arayüzünü kişiselleştirin.</p>
            </div>
            <div className="space-y-3">
              <SettingSelect 
                label="Tema" 
                options={[
                  { id: "system", label: "Sistem Teması" },
                  { id: "dark", label: "Karanlık" },
                  { id: "light", label: "Aydınlık" },
                  { id: "midnight", label: "Gece Yarısı (OLED)" },
                  { id: "graphite", label: "Grafit" },
                  { id: "nordic", label: "Kutup Gecesi" },
                  { id: "terminal", label: "Terminal" },
                  { id: "high-contrast", label: "Yüksek Karşıtlık" },
                  { id: "frosted", label: "Buzlu Cam" },
                  { id: "twilight", label: "Alacakaranlık" }
                ]} 
                selected={settings?.theme || "system"} 
                onChange={(v) => update({ theme: v as UserSettings["theme"] })}
              />
              
              <SettingColorPicker 
                label="Vurgu Rengi" 
                description="Düğmeler, linkler ve efektler için renk" 
                colors={ROVERIC_COLORS} 
                selected={settings?.accentColor || "emerald"} 
                onChange={(v) => update({ accentColor: v })} 
                originalId="emerald"
              />
              <SettingSelect 
                label="Yazı Tipi" 
                options={["Inter", "Roboto", "Open Sans", "Lato", "Montserrat", "Poppins", "Oswald", "Source Sans Pro", "Slabo 27px", "Raleway", "PT Sans", "Merriweather", "Nunito", "Playfair Display", "Rubik", "Lora", "Work Sans", "Fira Sans", "Quicksand", "Karla", "Serif", "Monospace", "Comic Sans MS"]} 
                selected={settings?.fontFamily || "Inter"} 
                onChange={(v) => update({ fontFamily: v })}
              />
              <SettingSelect 
                label="Sayfa Genişliği" 
                options={["Ortalanmış (Standart)", "Tam Ekran"]} 
                selected={settings?.pageWidth || "Ortalanmış (Standart)"} 
                onChange={(v) => update({ pageWidth: v })}
              />
              <SettingSelect 
                label="Köşe Yuvarlama" 
                options={["Hafif Oval (8px)", "Keskin (0px)", "Çok Oval (24px)"]} 
                selected={settings?.cornerRounding || "Hafif Oval (8px)"} 
                onChange={(v) => update({ cornerRounding: v })}
              />
              <SettingToggle 
                label="Cam Efekti (Glassmorphism)" 
                description="Menülerde arkaplan bulanıklığı kullan." 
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
              <h3 className="text-xl font-bold text-white mb-2">Arama Deneyimi</h3>
              <p className="text-sm text-gray-500 mb-6">Arama motoru davranışlarını ve gezinme özelliklerini ayarlayın.</p>
            </div>
            <div className="space-y-3">
              <SettingToggle 
                label="Sonsuz Kaydırma" 
                description="Sayfa numaraları yerine aşağı indikçe sonuçları yükle." 
                state={settings?.infiniteScroll ?? false} 
                onChange={(v) => update({ infiniteScroll: v })} 
              />
              <SettingToggle 
                label="Klavye Kısayolları" 
                description="Sonuçlar arasında gezinmek için J/K gibi klavye tuşlarını kullan." 
                state={settings?.keyboardShortcuts ?? false} 
                onChange={(v) => update({ keyboardShortcuts: v })} 
              />
              <SettingToggle 
                label="Otomatik Odaklanma" 
                description="Sayfa açıldığında imleci arama kutusuna yerleştir." 
                state={settings?.autoFocus ?? true} 
                onChange={(v) => update({ autoFocus: v })} 
              />
              <SettingToggle 
                label="Otomatik Tamamlama" 
                description="Yazarken arama önerilerini göster." 
                state={settings?.autoComplete ?? true} 
                onChange={(v) => update({ autoComplete: v })} 
              />
              <SettingToggle 
                label="Yeni Sekmede Aç" 
                description="Sonuç bağlantılarını yeni bir sekmede aç." 
                state={settings?.openInNewTab ?? false} 
                onChange={(v) => update({ openInNewTab: v })} 
              />
            </div>
          </div>
        );
      case "results":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Sonuç Tasarımı</h3>
              <p className="text-sm text-gray-500 mb-6">Arama sonuç kartlarının nasıl görüneceğini belirleyin.</p>
            </div>
            <div className="space-y-3">
              <SettingSelect 
                label="Sonuç Açıklaması (Snippet)" 
                options={["Normal (2-3 satır)", "Sadece Başlık", "Detaylı (4-5 satır)"]} 
                selected={settings?.snippetStyle || "Normal (2-3 satır)"} 
                onChange={(v) => update({ snippetStyle: v })} 
              />
              <SettingSelect 
                label="Favicon Görünümü" 
                options={["Normal", "Büyük", "Gizle"]} 
                selected={settings?.faviconStyle || "Normal"} 
                onChange={(v) => update({ faviconStyle: v })} 
              />
              <SettingSelect 
                label="URL Görünümü" 
                options={["Breadcrumb (site.com > sayfa)", "Tam Link", "Gizle"]} 
                selected={settings?.urlStyle || "Breadcrumb (site.com > sayfa)"} 
                onChange={(v) => update({ urlStyle: v })} 
              />
              <SettingSelect 
                label="Link Alt Çizgisi" 
                options={["Sadece Hover", "Her Zaman", "Hiçbir Zaman"]} 
                selected={settings?.linkUnderlineStyle || "Sadece Hover"} 
                onChange={(v) => update({ linkUnderlineStyle: v })} 
              />
              <SettingSelect 
                label="Sonuçları Ayıran Çizgi" 
                options={["Gizli (Boşluk)", "İnce Çizgi", "Kutu İçinde"]} 
                selected={settings?.resultSeparatorStyle || "Gizli (Boşluk)"} 
                onChange={(v) => update({ resultSeparatorStyle: v })} 
              />
            </div>
          </div>
        );
      case "ai":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Yapay Zeka ve Diğer</h3>
              <p className="text-sm text-gray-500 mb-6">Cortex ve diğer akıllı widget ayarlarını yapılandırın.</p>
            </div>
            <div className="space-y-3">
              <SettingToggle label="AI Arama Özetleri (Cortex)" description="Sonuçların en üstünde yapay zeka özetleri oluştur." state={settings?.enableAiAnswers ?? true} onChange={(v) => update({ enableAiAnswers: v })} />
              <SettingSelect label="AI Cevap Tonu" options={["Dengeli", "Kısa ve Öz", "Akademik"]} selected={settings?.aiTone || "Dengeli"} onChange={(v) => update({ aiTone: v })} />
              <SettingToggle label="Yazı Makinesi Efekti" description="AI cevabını kelime kelime yazdırarak göster." state={settings?.aiTypingEffect ?? true} onChange={(v) => update({ aiTypingEffect: v })} />
              <SettingToggle label="Bilgi Panelleri (Wikipedia)" description="Ekranın sağında detaylı kişi/kurum kartları göster." state={settings?.enableKnowledgePanels ?? true} onChange={(v) => update({ enableKnowledgePanels: v })} />
              <SettingToggle label="Akıllı Çeviri Algılaması" description="Yabancı kelimelerde otomatik sözlük ve çeviri göster." state={settings?.enableSmartTranslation ?? true} onChange={(v) => update({ enableSmartTranslation: v })} />
              <SettingToggle label="İnsanlar Bunları da Sordu (PAA)" description="Benzer arama sorgularını sonuçlar arasına ekle." state={settings?.enablePAA ?? true} onChange={(v) => update({ enablePAA: v })} />
            </div>
          </div>
        );
      case "performance":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Medya ve Performans</h3>
              <p className="text-sm text-gray-500 mb-6">Ağ kullanımını ve animasyon performansını optimize edin.</p>
            </div>
            <div className="space-y-3">
              <SettingToggle label="Veri Tasarrufu Modu" description="Resim önizlemelerini devre dışı bırakıp sayfayı hızlandırır." state={settings?.dataSaver ?? false} onChange={(v) => update({ dataSaver: v })} />
              <SettingToggle label="Arka Planda Önyükleme (Prefetch)" description="Tıklamadan önce linkleri yükleyerek geçiş hızını arttırır." state={settings?.prefetchLinks ?? false} onChange={(v) => update({ prefetchLinks: v })} />
              <SettingToggle label="Arayüz Animasyonları" description="Tüm sayfa geçişleri ve pürüzsüz animasyonları aç/kapat." state={settings?.uiAnimations ?? true} onChange={(v) => update({ uiAnimations: v })} />
              <SettingToggle label="Videoları Otomatik Oynat" description="Fareyle üzerine gelince videoları sessiz oynatmaya başla." state={settings?.autoPlayVideos ?? true} onChange={(v) => update({ autoPlayVideos: v })} />
            </div>
          </div>
        );
      case "developer":
        return (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Geliştirici ve Özel</h3>
              <p className="text-sm text-gray-500 mb-6">Sistemin sınırlarını zorlayan güç-kullanıcısı ayarları.</p>
            </div>
            <div className="space-y-4">
              <SettingToggle label="Geliştirici Modu (Debug)" description="Sonuçların JSON verilerini ve skorlarını ekranda göster." state={settings?.developerMode ?? false} onChange={(v) => update({ developerMode: v })} />
              
              <div className="bg-white/5 border border-white/5 rounded-2xl p-4 space-y-3">
                <span className="text-sm font-medium text-gray-200">Özel CSS (Custom CSS)</span>
                <p className="text-xs text-gray-500">Kendi stil kodunuzu yazarak arayüzü tamamen değiştirin.</p>
                <textarea 
                  className="w-full h-32 bg-black/40 border border-white/10 rounded-xl p-3 text-sm text-gray-300 font-mono outline-none focus:border-white/30 resize-none placeholder:text-gray-700 transition-colors" 
                  placeholder="/* Örnek: body { background: red !important; } */"
                  value={settings?.customCSS || ""}
                  onChange={(e) => update({ customCSS: e.target.value })}
                />
              </div>

              <div className="flex gap-4 pt-4">
                <button className="flex-1 py-3 bg-white/5 hover:bg-white/10 border border-white/10 rounded-xl text-sm font-medium transition-colors">
                  Ayarları Dışa Aktar (.json)
                </button>
                <button className="flex-1 py-3 bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/10 rounded-xl text-sm font-medium transition-colors">
                  Fabrika Ayarlarına Dön
                </button>
              </div>
            </div>
          </div>
        );
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white flex flex-col md:flex-row relative">
      {/* Minimalist Emerald Glow */}
      <div className="fixed top-[10%] left-[10%] w-[40%] h-[40%] bg-emerald-500/5 blur-[120px] rounded-full pointer-events-none" />

      {/* Mobile Header */}
      <div className="md:hidden flex items-center justify-between p-4 border-b border-white/5 bg-[#0a0a0a]/80 backdrop-blur-md sticky top-0 z-50">
        <Link href="/roveric" className="p-2 hover:bg-white/5 rounded-full transition-colors">
          <ArrowLeft className="w-5 h-5 text-gray-400 hover:text-emerald-500 transition-colors" />
        </Link>
        <span className="font-bold text-white">Gelişmiş Ayarlar</span>
        <button onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)} className="p-2 hover:bg-white/5 rounded-full transition-colors">
          <Layout className="w-5 h-5 text-gray-400 hover:text-emerald-500 transition-colors" />
        </button>
      </div>

      {/* Sidebar */}
      <div className={`fixed md:sticky top-0 left-0 h-screen w-full md:w-80 bg-[#0a0a0a] md:bg-transparent border-r border-white/5 p-6 flex-col gap-2 z-40 transition-transform duration-300 ${isMobileMenuOpen ? 'flex translate-x-0' : 'hidden md:flex'}`}>
        <div className="hidden md:flex items-center gap-4 mb-10 mt-4">
          <Link href="/roveric" className="p-2 hover:bg-white/5 rounded-full transition-colors">
            <ArrowLeft className="w-6 h-6 text-gray-400 hover:text-emerald-500 transition-colors" />
          </Link>
          <h1 className="text-2xl font-black tracking-tight text-white">Gelişmiş</h1>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5 pr-2">
          {CATEGORIES.map((cat) => {
            const Icon = cat.icon;
            const isActive = activeTab === cat.id;
            return (
              <button
                key={cat.id}
                onClick={() => { setActiveTab(cat.id); setIsMobileMenuOpen(false); }}
                className={`w-full flex items-center gap-4 px-4 py-3.5 rounded-2xl transition-all duration-200 text-left ${isActive ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-600/20' : 'text-gray-400 hover:bg-white/5 hover:text-white'}`}
              >
                <Icon className={`w-5 h-5 ${isActive ? 'text-white' : 'text-gray-500'}`} />
                <span className="font-medium text-[15px]">{cat.label}</span>
                {isActive && <ChevronRight className="w-4 h-4 ml-auto opacity-50" />}
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 max-w-4xl w-full p-4 md:p-12 z-10 mx-auto">
        <div className="bg-[#111111] border border-white/5 rounded-3xl p-6 md:p-10 shadow-2xl min-h-[600px]">
          {renderContent()}
        </div>
      </div>
    </div>
  );
}
