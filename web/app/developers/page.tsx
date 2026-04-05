"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { 
  ShieldCheck, 
  Zap, 
  Key, 
  Copy, 
  Check, 
  Code2, 
  ArrowLeft,
  Github
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useTranslation } from "../lib/i18n";
import { APP } from "../config";

interface ApiKey {
  api_key: string;
  name: string;
  created_at?: string;
}

export default function DevelopersPage() {
  const { t } = useTranslation();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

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
      <nav className="relative z-10 p-6 flex justify-between items-center max-w-7xl mx-auto">
        <Link href="/" className="group flex items-center gap-2 text-gray-400 hover:text-white transition-colors">
          <ArrowLeft className="w-4 h-4 group-hover:-translate-x-1 transition-transform" />
          <span>{t("all")}</span>
        </Link>
        <div className="flex items-center gap-2 font-black text-2xl tracking-tighter uppercase">
          <span className="text-blue-500">ROVER</span>
          <span className="text-gray-600">DEV</span>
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
              icon: <Github className="w-6 h-6 text-gray-400" />, 
              title: t("open_source_title"), 
              desc: t("open_source_desc") 
            },
            { 
              icon: <div className="w-6 h-6 rounded-md overflow-hidden bg-white/5 border border-white/10 flex items-center justify-center"><Image src="/cortex-logo.png" alt="Cortex" width={24} height={24} className="object-cover" /></div>, 
              title: "Cortex", 
              desc: t("cortex_desc") 
            },
            { 
              icon: <ShieldCheck className="w-6 h-6 text-emerald-400" />, 
              title: "Privacy First", 
              desc: t("privacy_desc") 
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
                <p className="text-gray-500 font-medium">No API keys generated yet.</p>
              </div>
            )}
          </AnimatePresence>
        </section>

        <section className="p-20 rounded-[2rem] bg-white/[0.02] border border-white/5 flex flex-col items-center justify-center text-center relative overflow-hidden group">
          <div className="absolute inset-0 bg-gradient-to-br from-blue-600/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
          <Code2 className="w-16 h-16 text-gray-700 mb-6" />
          <h2 className="text-3xl font-bold mb-3">Quick Integration</h2>
          <p className="text-gray-500 font-medium tracking-widest uppercase text-sm">
            {t("docs_coming_soon")}
          </p>
        </section>
      </main>

      <footer className="mt-24 py-12 border-t border-white/[0.05] text-center text-gray-500 text-sm">
        <p>{APP.copyright}</p>
        <div className="flex justify-center gap-6 mt-4">
          <Link href="/privacy" className="hover:text-white transition-colors">Privacy</Link>
          <Link href="/terms" className="hover:text-white transition-colors">Terms</Link>
          <a href="https://x.com/roversurf0" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">X</a>
          <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">GitHub</a>
        </div>
      </footer>
    </div>
  );
}
