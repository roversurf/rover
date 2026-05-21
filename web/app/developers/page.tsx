"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { 
  Zap, 
  Key, 
  Copy, 
  Check, 
  Code2, 
  ArrowLeft,
  PackageOpen,
  GitFork,
  Plus
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useTranslation } from "../lib/i18n";
import { APP, API } from "../config";

interface ApiKey {
  api_key: string;
  name: string;
  created_at?: string;
}

export default function DevelopersPage() {
  const { t } = useTranslation();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [isAddSiteOpen, setIsAddSiteOpen] = useState(false);
  const [newSiteUrl, setNewSiteUrl] = useState("");

  // Load keys from localStorage on mount
  useEffect(() => {
    const savedKeys = localStorage.getItem("rover_api_keys");
    if (savedKeys) {
      try {
        setKeys(JSON.parse(savedKeys));
      } catch (e) {
        console.error("Failed to parse saved keys", e);
      }
    }
  }, []);

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(text);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white selection:bg-blue-500/30 selection:text-blue-200 font-sans">
      {/* Grid Pattern Background */}
      <div className="fixed inset-0 z-0 opacity-[0.03] pointer-events-none" 
           style={{ backgroundImage: 'radial-gradient(#fff 1px, transparent 1px)', backgroundSize: '32px 32px' }} />

      {/* Hero Section */}
      <nav className="sticky top-0 z-30 bg-[#0a0a0a]/80 backdrop-blur-xl border-b border-white/[0.05] p-4">
        <div className="max-w-6xl mx-auto flex justify-between items-center">
          <Link href="/" className="group flex items-center gap-2 text-gray-400 hover:text-white transition-colors">
            <ArrowLeft className="w-4 h-4 group-hover:-translate-x-1 transition-transform" />
            <span>{t("home_label")}</span>
          </Link>
          <div className="flex items-center gap-2 font-black text-xl tracking-tighter uppercase">
            <Code2 className="w-5 h-5 text-blue-500" />
            <span className="text-blue-500">ROVER</span>
            <span className="text-gray-600">DEV</span>
          </div>
        </div>
      </nav>

      <main className="relative z-10 max-w-5xl mx-auto px-6 py-12">
        <header className="mb-20 text-center">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/20 text-blue-400 text-xs font-medium mb-6"
          >
            <Zap className="w-3 h-3 fill-current" />
            {t("currently_free").toUpperCase()}
          </motion.div>
          
          <motion.h1 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1 }}
            className="text-5xl md:text-7xl font-bold tracking-tight mb-6 bg-gradient-to-b from-white to-white/60 bg-clip-text text-transparent"
          >
            {t("dev_portal_title")}
          </motion.h1>
          
          <motion.p 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="text-xl text-gray-400 max-w-2xl mx-auto leading-relaxed"
          >
            {t("dev_portal_header")}
          </motion.p>
        </header>

        {/* Features Grid */}
        <div className="grid md:grid-cols-3 gap-6 mb-24">
          {[
            { 
              icon: <PackageOpen className="w-6 h-6 text-blue-400" />, 
              title: t("open_source_title"), 
              desc: t("open_source_desc") 
            },
            { 
              icon: <div className="w-6 h-6 rounded-md overflow-hidden bg-white/5 border border-white/10 flex items-center justify-center"><Image src="/cortex-logo.png" alt="Cortex" width={24} height={24} className="object-cover" /></div>, 
              title: "Cortex", 
              desc: t("cortex_desc") 
            },
            { 
              icon: <GitFork className="w-6 h-6 text-emerald-400" />, 
              title: t("forkability"), 
              desc: t("forkability_desc") 
            }
          ].map((feature, i) => (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.3 + (i * 0.1) }}
              className="p-8 rounded-3xl bg-white/[0.03] border border-white/[0.06] hover:bg-white/[0.05] hover:border-white/[0.1] transition-all group"
            >
              <div className="mb-4 p-3 rounded-2xl bg-white/[0.05] w-fit group-hover:scale-110 transition-transform">
                {feature.icon}
              </div>
              <h3 className="text-xl font-bold mb-2">{feature.title}</h3>
              <p className="text-gray-500 leading-relaxed">{feature.desc}</p>
            </motion.div>
          ))}
        </div>

        {/* API Key Management */}
        <section className="mb-24">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-6 mb-8">
            <div>
              <h2 className="text-3xl font-bold mb-2">{t("api_keys_label")}</h2>
              <p className="text-gray-500">Generate and manage your secret keys to authenticate requests.</p>
            </div>
            
            <div className="flex items-center gap-3 bg-blue-600/5 border border-blue-500/20 rounded-2xl px-6 py-4 text-blue-400/80 font-medium">
              <span>{t("registration_closed_notice")}</span>
            </div>
          </div>

          <AnimatePresence mode="popLayout">
            {keys.length > 0 ? (
              <motion.div 
                layout
                className="space-y-4"
              >
                {keys.map((key) => (
                  <motion.div
                    key={key.api_key}
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.95 }}
                    className="p-6 rounded-2xl bg-white/[0.02] border border-white/[0.05] flex flex-col md:flex-row justify-between items-start md:items-center gap-4 group"
                  >
                    <div>
                      <h4 className="font-bold text-gray-300 mb-1">{key.name}</h4>
                      <div className="flex items-center gap-3 font-mono text-sm text-gray-500 bg-black/40 px-3 py-1.5 rounded-lg border border-white/[0.05]">
                        <span className="truncate max-w-[200px] md:max-w-none">{key.api_key}</span>
                        <button 
                          onClick={() => copyToClipboard(key.api_key)}
                          className="hover:text-blue-400 transition-colors"
                        >
                          {copiedKey === key.api_key ? <Check className="w-4 h-4 text-emerald-500" /> : <Copy className="w-4 h-4" />}
                        </button>
                      </div>
                    </div>
                    
                    <div className="flex gap-2">
                       <div className="px-3 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-500 text-xs font-bold uppercase tracking-wider">
                         {t("active")}
                       </div>
                    </div>
                  </motion.div>
                ))}
              </motion.div>
            ) : (
              <div className="p-12 rounded-3xl border-2 border-dashed border-white/[0.05] text-center">
                <div className="p-4 rounded-full bg-white/[0.02] w-fit mx-auto mb-4">
                  <Key className="w-8 h-8 text-gray-600" />
                </div>
                <p className="text-gray-500 font-medium">{t("no_api_keys_yet")}</p>
              </div>
            )}
          </AnimatePresence>
        </section>

        <section className="p-10 md:p-12 rounded-[2rem] bg-white/[0.02] border border-white/5 flex flex-col md:flex-row items-center justify-between text-left relative overflow-hidden group gap-12">
          <div className="absolute inset-0 bg-gradient-to-br from-blue-600/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
          <div className="flex-1 relative z-10 w-full">
            <div className="mb-4 p-3 rounded-2xl bg-white/[0.05] w-fit">
              <Code2 className="w-8 h-8 text-blue-400" />
            </div>
            <h2 className="text-3xl font-bold mb-4">{t("quick_integration_title")}</h2>
            <p className="text-gray-400 max-w-md text-lg leading-relaxed">
              {t("quick_integration_desc")}
            </p>
          </div>
          
          <div className="w-full md:w-[500px] relative z-10 shrink-0">
            <div className="rounded-xl overflow-hidden bg-[#1e1e1e] border border-white/10 shadow-2xl">
              <div className="bg-[#2d2d2d] px-4 py-3 flex items-center gap-2 border-b border-white/10">
                <div className="w-3 h-3 rounded-full bg-red-500" />
                <div className="w-3 h-3 rounded-full bg-yellow-500" />
                <div className="w-3 h-3 rounded-full bg-green-500" />
                <span className="ml-4 text-xs font-mono text-gray-400 select-none">terminal</span>
              </div>
              <div className="p-5 font-mono text-sm overflow-x-auto text-gray-300">
                <div className="text-blue-400 mb-2"># {t("api_example_comment") || "Get search results"}</div>
                <div className="flex">
                  <span className="text-pink-400 mr-2">curl</span>
                  <span>-X GET &quot;http://127.0.0.1:8000/api/search?q=vertex&quot; \</span>
                </div>
                <div className="pl-6 mt-1 text-gray-400">
                  -H &quot;Authorization: Bearer YOUR_API_KEY&quot;
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="mt-24 py-12 border-t border-white/[0.05] text-center text-gray-500 text-sm">
        <p lang="en">{APP.company1.toUpperCase()} — {APP.company2.toUpperCase()} — {APP.name.toUpperCase()}</p>
        <div className="flex justify-center gap-6 mt-4">
          <Link href="/privacy" className="hover:text-white transition-colors">{t("privacy_label")}</Link>
          <Link href="/terms" className="hover:text-white transition-colors">{t("terms_label")}</Link>
          <Link href="/developers" className="text-blue-400">{t("developers")}</Link>
          <Link href="/docs" className="hover:text-white transition-colors">{t("docs_nav_title")}</Link>
          <a href="https://x.com/roveric0" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">X</a>
          <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">GitHub</a>
          <button 
            onClick={() => setIsAddSiteOpen(true)}
            className="hover:text-blue-400 transition-colors"
          >
            {t("add_site")}
          </button>
        </div>
      </footer>

      {/* Add Site Modal */}
      <AnimatePresence>
        {isAddSiteOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md"
            onClick={() => setIsAddSiteOpen(false)}
          >
            <motion.div
              initial={{ scale: 0.9, y: 20 }}
              animate={{ scale: 1, y: 0 }}
              exit={{ scale: 0.9, y: 20 }}
              className="w-full max-w-md bg-[#202124] border border-blue-500/20 p-8 rounded-3xl shadow-2xl shadow-blue-500/10 flex flex-col gap-6"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3">
                <div className="p-3 rounded-2xl bg-blue-500/10 border border-blue-500/20">
                  <Plus className="w-6 h-6 text-blue-400" />
                </div>
                <div>
                  <h3 className="text-2xl font-bold text-white">{t("add_site_title")}</h3>
                  <p className="text-sm text-gray-400 mt-1">{t("add_site_desc")}</p>
                </div>
              </div>
              
              <div className="flex flex-col gap-2">
                <label className="text-xs font-bold uppercase tracking-wider text-gray-400">URL</label>
                <input
                  type="url"
                  value={newSiteUrl}
                  onChange={e => setNewSiteUrl(e.target.value)}
                  placeholder={t("site_url_placeholder")}
                  className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm text-white placeholder:text-gray-600 focus:outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 transition-all select-text"
                  autoFocus
                />
              </div>
              
              <div className="flex justify-end gap-3 mt-2">
                <button
                  onClick={() => {
                    setIsAddSiteOpen(false);
                    setNewSiteUrl("");
                  }}
                  className="px-6 py-2.5 rounded-xl font-medium text-sm text-gray-400 hover:text-white hover:bg-white/5 transition-all"
                >
                  {t("cancel")}
                </button>
                <button
                  onClick={async () => {
                    if (newSiteUrl.trim()) {
                      // Close popup immediately
                      setIsAddSiteOpen(false);
                      const urlToSubmit = newSiteUrl.trim();
                      setNewSiteUrl("");
                      
                      try {
                        const response = await fetch(API.submitUrl, {
                          method: 'POST',
                          headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify({ url: urlToSubmit })
                        });
                        
                        const data = await response.json();
                        
                        if (response.ok) {
                          alert(data.message || 'Site successfully submitted for crawling!');
                        } else {
                          alert(data.detail || 'Failed to submit URL');
                        }
                      } catch (error) {
                        console.error('Submit error:', error);
                        alert('Network error. Please try again.');
                      }
                    }
                  }}
                  disabled={!newSiteUrl.trim()}
                  className="px-6 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:hover:bg-blue-600 text-white rounded-xl font-bold text-sm transition-all shadow-lg shadow-blue-600/30 hover:shadow-blue-500/40 disabled:shadow-none"
                >
                  {t("add_site_button")}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
