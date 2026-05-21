"use client";

import Link from "next/link";
import { ArrowLeft, Book, Terminal, Globe, Key, Code2, Zap, Server, Copy, Check, PackageOpen, Settings2, Palette, ShieldCheck } from "lucide-react";
import { motion } from "framer-motion";
import { useState } from "react";
import { APP } from "../config";
import { useTranslation } from "../lib/i18n";

function CodeBlock({ code, lang = "bash" }: { code: string; lang?: string }) {
    const [copied, setCopied] = useState(false);
    const copy = () => {
        navigator.clipboard.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };
    return (
        <div className="relative group rounded-xl overflow-hidden border border-white/[0.08] bg-[#0d0d0d]">
            <div className="flex items-center justify-between px-4 py-2 bg-white/[0.03] border-b border-white/[0.06]">
                <span className="text-[11px] font-mono text-gray-500 uppercase tracking-wider">{lang}</span>
                <button onClick={copy} className="text-gray-500 hover:text-white transition-colors p-1">
                    {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                </button>
            </div>
            <pre className="p-4 text-sm font-mono text-gray-300 overflow-x-auto leading-relaxed">
                <code>{code}</code>
            </pre>
        </div>
    );
}
function SimpleCode({ code }: { code: string }) {
    const [copied, setCopied] = useState(false);
    const copy = () => {
        navigator.clipboard.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };
    return (
        <div className="flex items-start gap-2 bg-white/[0.03] p-2 rounded-lg border border-white/[0.05] group">
            <code className="text-[13px] font-mono text-blue-400/90 break-all leading-relaxed flex-1">
                {code}
            </code>
            <button onClick={copy} className="shrink-0 text-gray-500 hover:text-white transition-colors pt-0.5">
                {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 transition-opacity" />}
            </button>
        </div>
    );
}

function DocSection({ id, icon, title, children }: { id: string; icon: React.ReactNode; title: string; children: React.ReactNode }) {
    return (
        <motion.section
            id={id}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="scroll-mt-24"
        >
            <div className="flex items-center gap-3 mb-6">
                <div className="p-2.5 rounded-xl bg-white/[0.05] border border-white/[0.08]">
                    {icon}
                </div>
                <h2 className="text-2xl font-bold">{title}</h2>
            </div>
            <div className="space-y-6 text-gray-400 leading-relaxed text-[15px]">
                {children}
            </div>
        </motion.section>
    );
}

export default function DocsPage() {
    const { t } = useTranslation();

    const NAV_ITEMS = [
        { id: "rover", label: "Rover", icon: <PackageOpen className="w-4 h-4" /> },
        { id: "rsec", label: t("docs_rsec_title").split("—")[0].trim(), icon: <Server className="w-4 h-4" /> },
        { id: "cli", label: "Rover-SCLI", icon: <Terminal className="w-4 h-4" /> },
        { id: "api-common", label: "R-Protocol", icon: <ShieldCheck className="w-4 h-4" /> },
        { id: "api-search", label: t("api_search"), icon: <Globe className="w-4 h-4" /> },
        { id: "api-favicon", label: t("api_favicon_title"), icon: <Palette className="w-4 h-4" /> },
        { id: "api-fetch", label: t("api_fetch_title"), icon: <Zap className="w-4 h-4" /> },
        { id: "api-keys", label: t("api_keys_title"), icon: <Key className="w-4 h-4" /> },
    ];

    return (
        <div className="min-h-screen bg-[#0a0a0a] text-white font-sans">
            <div className="fixed inset-0 z-0 opacity-[0.03] pointer-events-none"
                style={{ backgroundImage: 'radial-gradient(#fff 1px, transparent 1px)', backgroundSize: '32px 32px' }} />

            <nav className="sticky top-0 z-30 bg-[#0a0a0a]/80 backdrop-blur-xl border-b border-white/[0.05] p-4">
                <div className="max-w-6xl mx-auto flex justify-between items-center">
                    <Link href="/" className="group flex items-center gap-2 text-gray-400 hover:text-white transition-colors">
                        <ArrowLeft className="w-4 h-4 group-hover:-translate-x-1 transition-transform" />
                        <span>{t("home_label")}</span>
                    </Link>
                    <div className="flex items-center gap-2 font-black text-xl tracking-tighter uppercase">
                        <Book className="w-5 h-5 text-blue-500" />
                        <span className="text-blue-500">ROVER</span>
                        <span className="text-gray-600">DOCS</span>
                    </div>
                </div>
            </nav>

            <div className="relative z-10 max-w-6xl mx-auto px-6 py-12 flex gap-12">
                {/* Sidebar Navigation */}
                <aside className="hidden lg:block w-56 shrink-0">
                    <div className="sticky top-24 space-y-1">
                        <p className="text-[10px] font-bold text-gray-600 uppercase tracking-[0.2em] mb-4 px-3">{t("docs_nav_title")}</p>
                        {NAV_ITEMS.map((item) => (
                            <a
                                key={item.id}
                                href={`#${item.id}`}
                                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-gray-500 hover:text-white hover:bg-white/[0.05] transition-all"
                            >
                                {item.icon}
                                {item.label}
                            </a>
                        ))}
                    </div>
                </aside>

                {/* Main Content */}
                <main className="flex-1 min-w-0 space-y-16">
                    {/* Hero */}
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
                        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/20 text-blue-400 text-xs font-medium mb-6">
                            <Code2 className="w-3 h-3" />
                            {t("docs_license_badge")}
                        </div>
                        <h1 className="text-4xl md:text-5xl font-bold tracking-tight mb-4 bg-gradient-to-b from-white to-white/60 bg-clip-text text-transparent">
                            {t("docs_title")}
                        </h1>
                        <p className="text-lg text-gray-400 max-w-2xl leading-relaxed">
                            {t("docs_subtitle")}
                        </p>
                        <p className="mt-6 text-sm text-gray-500">
                            {t("docs_rsec_license_1")} <a href="https://www.mozilla.org/en-US/MPL/2.0/" target="_blank" rel="noopener noreferrer" className="text-blue-400 hover:text-blue-300 underline underline-offset-2">MPL-2.0</a>{t("docs_rsec_license_2")}
                        </p>
                    </motion.div>

                    <hr className="border-white/[0.05]" />

                    {/* Rover Section */}
                    <DocSection id="rover" icon={<PackageOpen className="w-5 h-5 text-blue-400" />} title="Rover">
                        <p>
                            <strong className="text-white">Rover</strong> {t("docs_rover_desc")}
                        </p>
                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                            <h4 className="text-white font-semibold text-sm">{t("docs_rover_repo")}</h4>
                            <CodeBlock lang="text" code={`rover/
├── api/            # FastAPI application & routers
├── crawler/        # Web spider & content extraction
├── indexer/        # Core indexing engine architecture
├── lib/            # Core libraries (DB, search engine, AI)
├── tools/          # Administrative & maintenance tools
├── web/            # Next.js web interface & frontend
└── requirements.txt`} />
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* RSEC Section */}
                    <DocSection id="rsec" icon={<Server className="w-5 h-5 text-purple-400" />} title={t("docs_rsec_title")}>
                        <p>
                            <strong className="text-white">RSEC</strong> {t("docs_rsec_desc").replace("RSEC", "")}
                        </p>
                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                            <h4 className="text-white font-semibold text-sm">{t("docs_rsec_repo")}</h4>
                            <CodeBlock lang="text" code={`rsec/
├── api/            # FastAPI application & routers
├── crawler/        # Web spider & content extraction
├── indexer/        # Core indexing engine architecture
├── lib/            # Core libraries (DB, search engine, AI)
├── tools/          # Administrative & maintenance tools
└── requirements.txt`} />
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* Rover-SCLI Section */}
                    <DocSection id="cli" icon={<Terminal className="w-5 h-5 text-emerald-400" />} title={t("docs_scli_title")}>
                        <p>
                            <strong className="text-white">Rover-SCLI</strong> {t("docs_scli_desc").replace("Rover Search CLI", "")}
                        </p>
                        <h4 className="text-white font-semibold text-sm">{t("docs_install")}</h4>
                        <CodeBlock code={`# Clone the SCLI repository
git clone https://github.com/roversurf/rover-scli.git
cd rover-scli

# Install dependencies
pip install requests rich`} />

                        <h4 className="text-white font-semibold text-sm">{t("docs_usage")}</h4>
                        <CodeBlock code={`# Basic search
python rover_search.py "your search query"

# Search in a specific category
python rover_search.py "latest tech news" --tab news

# Interactive mode
python rover_search.py --interactive

# Specify region
python rover_search.py "weather" --region tr`} />

                        <div className="p-4 rounded-xl bg-emerald-500/5 border border-emerald-500/15 text-emerald-300/80 text-sm">
                            <strong>{t("docs_tip")}</strong> {t("docs_scli_tip_desc")}
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />
                    
                    {/* Common Parameters / R-Protocol */}
                    <DocSection id="api-common" icon={<ShieldCheck className="w-5 h-5 text-emerald-400" />} title={t("api_protocol_title")}>
                        <p>
                            {t("api_protocol_desc")}
                        </p>
                        
                        <div className="grid grid-cols-1 gap-4">
                            {[
                                { name: "r_src", desc: t("api_favicon_param_r_src_desc"), example: t("api_favicon_param_r_src_example") },
                                { name: "r_ua", desc: t("api_favicon_param_r_ua_desc"), example: t("api_favicon_param_r_ua_example") },
                                { name: "r_cli", desc: t("api_favicon_param_r_cli_desc"), example: t("api_favicon_param_r_cli_example") },
                                { name: "r_sv", desc: t("api_favicon_param_r_sv_desc"), example: t("api_favicon_param_r_sv_example") },
                                { name: "r_csrf", desc: t("api_favicon_param_r_csrf_desc"), example: t("api_favicon_param_r_csrf_example") }
                            ].map((p) => (
                                <div key={p.name} className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] flex flex-col md:flex-row gap-4">
                                    <div className="md:w-32">
                                        <code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded">{p.name}</code>
                                    </div>
                                    <div className="flex-1 space-y-2">
                                        <div className="text-sm text-white/60">{p.desc}</div>
                                        <div className="text-[10px] text-white/30 uppercase font-semibold">{t("example_label")} {p.name}={p.example}</div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* Search API */}
                    <DocSection id="api-search" icon={<Globe className="w-5 h-5 text-purple-400" />} title={t("api_search")}>
                        <p>
                            {t("api_search_desc")}
                        </p>

                        <h4 className="text-white font-semibold text-sm">{t("api_search_web")}</h4>
                        <CodeBlock code={`curl -X GET "https://roversurf.com/api/search?q=hello+world&region=global" \\
  -H "Accept: application/json"`} />

                        <h4 className="text-white font-semibold text-sm">{t("api_search_res")}</h4>
                        <CodeBlock lang="json" code={`{
  "results": [
    {
      "title": "Hello, World! - Wikipedia",
      "url": "https://en.wikipedia.org/wiki/Hello_World",
      "snippet": "A \"Hello, World!\" program is generally a simple...",
      "favicon_url": "https://en.wikipedia.org/favicon.ico"
    }
  ],
  "total": 150,
  "query": "hello world"
}`} />

                        <h4 className="text-white font-semibold text-sm">{t("api_search_img")}</h4>
                        <CodeBlock code={`curl -X GET "https://roversurf.com/api/search/images?q=aurora+borealis&size=large"`} />

                        <h4 className="text-white font-semibold text-sm">{t("api_search_vid")}</h4>
                        <CodeBlock code={`curl -X GET "https://roversurf.com/api/search/videos?q=rust+programming"`} />

                        <h4 className="text-white font-semibold text-sm">{t("api_search_news")}</h4>
                        <CodeBlock code={`curl -X GET "https://roversurf.com/api/search/news?q=technology&region=us"`} />

                        <h4 className="text-white font-semibold text-sm">{t("api_search_ai")}</h4>
                        <CodeBlock code={`curl -X GET "https://roversurf.com/api/search/ai?q=explain+quantum+computing"`} />

                        <div className="space-y-6">
                            <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
                                <h4 className="text-white font-semibold text-sm mb-3">{t("api_search_params")}</h4>
                                <div className="space-y-2 text-sm">
                                    <div className="flex gap-3"><code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded">q</code><span>{t("api_search_param_q")}</span></div>
                                    <div className="flex gap-3"><code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded">region</code><span>{t("api_search_param_region")}</span></div>
                                    <div className="flex gap-3"><code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded">lang</code><span>{t("api_search_param_lang")}</span></div>
                                    <div className="flex gap-3"><code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded">safe</code><span>{t("api_search_param_safe")}</span></div>
                                </div>
                            </div>

                            <div className="p-5 rounded-2xl bg-indigo-500/5 border border-indigo-500/15">
                                <h4 className="text-indigo-400 font-semibold text-sm mb-3 flex items-center gap-2">
                                    <Palette className="w-4 h-4" />
                                    {t("api_search_analytic_title")}
                                </h4>
                                <div className="space-y-2 text-sm text-white/50">
                                    <p className="mb-3 text-xs italic">{t("api_search_analytic_desc")}</p>
                                    <div className="flex gap-3"><code className="text-indigo-300 font-mono text-[10px] bg-indigo-500/10 px-1.5 py-0.5 rounded">r_ei</code><span>{t("api_param_r_ei")}</span></div>
                                    <div className="flex gap-3"><code className="text-indigo-300 font-mono text-[10px] bg-indigo-500/10 px-1.5 py-0.5 rounded">r_sig</code><span>{t("api_param_r_sig")}</span></div>
                                    <div className="flex gap-3"><code className="text-indigo-300 font-mono text-[10px] bg-indigo-500/10 px-1.5 py-0.5 rounded">r_vid</code><span>{t("api_param_r_vid")}</span></div>
                                    <div className="flex gap-3"><code className="text-indigo-300 font-mono text-[10px] bg-indigo-500/10 px-1.5 py-0.5 rounded">r_oq</code><span>{t("api_param_r_oq")}</span></div>
                                    <div className="flex gap-3"><code className="text-indigo-300 font-mono text-[10px] bg-indigo-500/10 px-1.5 py-0.5 rounded">r_lp</code><span>{t("api_param_r_lp")}</span></div>
                                </div>
                            </div>
                        </div>

                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* Favicon API */}
                    <DocSection id="api-favicon" icon={<Palette className="w-5 h-5 text-amber-400" />} title={t("api_favicon_title")}>
                        <p>
                            {t("api_favicon_desc")}
                        </p>

                        <h4 className="text-white font-semibold text-sm">{t("docs_usage")}</h4>
                        <CodeBlock code={`# Get high-res favicon (returns redirect or direct bytes)
curl -L "https://roversurf.com/api/favicon?url=vertexishere.com"

# Get metadata with all Rover tracking parameters
curl "https://roversurf.com/api/favicon?url=vertexishere.com&metadata=true&r_sv=12345&r_csrf=abcde&r_src=hp&r_ua=windows_web&r_cli=r_sapi"

# Get only color & URL info
curl "https://roversurf.com/api/favicon/color?url=vertexishere.com"`} />

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-4">
                            <h4 className="text-white font-semibold text-sm flex items-center gap-2">
                                <Palette className="w-4 h-4 text-blue-400" />
                                {t("api_favicon_color_endpoint_title")}
                            </h4>
                            <p className="text-sm text-white/60">
                                {t("api_favicon_color_endpoint_desc")}
                            </p>
                            <CodeBlock lang="json" code={`{
  "status": "success",
  "url": "https://github.com",
  "best_favicon_url": "https://github.githubassets.com/favicons/favicon.svg",
  "color": "#24292e"
}`} />
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                                <h4 className="text-white font-semibold text-sm flex items-center gap-2">
                                    <Settings2 className="w-4 h-4 text-blue-400" />
                                    {t("api_favicon_logic_title")}
                                </h4>
                                <ul className="space-y-2 text-sm text-white/60 list-disc list-inside">
                                    <li>{t("api_favicon_priority_desc")}</li>
                                    <li>{t("api_favicon_svg_desc")}</li>
                                </ul>
                            </div>

                            <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                                <h4 className="text-white font-semibold text-sm flex items-center gap-2">
                                    <Palette className="w-4 h-4 text-amber-400" />
                                    {t("api_favicon_color_title")}
                                </h4>
                                <p className="text-sm text-white/60">
                                    {t("api_favicon_color_desc")}
                                </p>
                            </div>
                        </div>

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                             <h4 className="text-white font-semibold text-sm flex items-center gap-2">
                                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                                {t("api_favicon_cors_title")}
                            </h4>
                            <p className="text-sm text-white/60">
                                {t("api_favicon_cors_desc")}
                            </p>
                        </div>

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
                            <h4 className="text-white font-semibold text-sm mb-3">{t("api_search_params")}</h4>
                            <div className="space-y-4 text-sm">
                                <div className="grid grid-cols-[100px_1fr] gap-4 items-start pb-4 border-b border-white/[0.03]">
                                    <div className="flex flex-col gap-1">
                                        <code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded w-fit">url</code>
                                        <span className="text-[10px] text-emerald-400/80 uppercase tracking-wider font-medium">{t("api_param_required")}</span>
                                    </div>
                                    <div>
                                        <div className="text-white/60 mb-3">{t("api_favicon_param_url_desc")}</div>
                                        <div className="space-y-2">
                                            <div className="text-[10px] text-white/30 uppercase tracking-tight font-semibold">{t("example_label")}</div>
                                            <SimpleCode code={`curl -L "https://roversurf.com/api/favicon?url=${t("api_favicon_param_url_example")}"`} />
                                        </div>
                                    </div>
                                </div>
                                <div className="grid grid-cols-[100px_1fr] gap-4 items-start pb-4 border-b border-white/[0.03]">
                                    <div className="flex flex-col gap-1">
                                        <code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded w-fit">metadata</code>
                                        <span className="text-[10px] text-white/40 uppercase tracking-wider font-medium">{t("api_param_optional")}</span>
                                    </div>
                                    <div>
                                        <div className="text-white/60 mb-3">{t("api_favicon_param_metadata_desc")}</div>
                                        <div className="space-y-2">
                                            <div className="text-[10px] text-white/30 uppercase tracking-tight font-semibold">{t("example_label")}</div>
                                            <SimpleCode code={`curl "https://roversurf.com/api/favicon?url=vertexishere.com&metadata=${t("api_favicon_param_metadata_example")}"`} />
                                        </div>
                                    </div>
                                </div>
                                <div className="grid grid-cols-[100px_1fr] gap-4 items-start pb-4 border-b border-white/[0.03]">
                                    <div className="flex flex-col gap-1">
                                        <code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded w-fit">proxy</code>
                                        <span className="text-[10px] text-white/40 uppercase tracking-wider font-medium">{t("api_param_optional")}</span>
                                    </div>
                                    <div>
                                        <div className="text-white/60 mb-3">{t("api_favicon_param_proxy_desc")}</div>
                                        <div className="space-y-2">
                                            <div className="text-[10px] text-white/30 uppercase tracking-tight font-semibold">{t("example_label")}</div>
                                            <SimpleCode code={`curl -L "https://roversurf.com/api/favicon?url=https://example.com/favicon.ico&proxy=true"`} />
                                        </div>
                                    </div>
                                </div>
                                <div className="p-3 rounded-lg bg-blue-500/5 border border-blue-500/10 text-xs text-blue-300">
                                    {t("note")}: {t("api_favicon_common_note")}
                                </div>
                            </div>
                        </div>


                        <div className="p-4 rounded-xl bg-amber-500/5 border border-amber-500/15 text-amber-300/80 text-sm">
                            <strong>{t("note")}</strong> {t("api_favicon_note_desc")}
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* Fetch API */}
                    <DocSection id="api-fetch" icon={<Zap className="w-5 h-5 text-cyan-400" />} title={t("api_fetch_title")}>
                        <p>
                            {t("api_fetch_desc")}
                        </p>

                        <h4 className="text-white font-semibold text-sm">{t("docs_usage")}</h4>
                        <CodeBlock code={`# Fetch JSON data
curl "https://roversurf.com/api/fetch?url=https://api.github.com/users/octocat"

# Fetch HTML page
curl "https://roversurf.com/api/fetch?url=https://example.com"

# Fetch image (save to file)
curl "https://roversurf.com/api/fetch?url=https://httpbin.org/image/png" -o image.png

# With tracking parameters
curl "https://roversurf.com/api/fetch?url=https://api.github.com/users/octocat&r_src=hp&r_ua=linux_web"`} />

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-3">
                            <h4 className="text-white font-semibold text-sm">{t("api_fetch_features_title")}</h4>
                            <ul className="space-y-2 text-sm text-white/60 list-disc list-inside">
                                <li>{t("api_fetch_feature_cors")}</li>
                                <li>{t("api_fetch_feature_types")}</li>
                                <li>{t("api_fetch_feature_redirect")}</li>
                                <li>{t("api_fetch_feature_analytics")}</li>
                            </ul>
                        </div>

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
                            <h4 className="text-white font-semibold text-sm mb-3">{t("api_search_params")}</h4>
                            <div className="space-y-4 text-sm">
                                <div className="grid grid-cols-[100px_1fr] gap-4 items-start pb-4 border-b border-white/[0.03]">
                                    <div className="flex flex-col gap-1">
                                        <code className="text-blue-400 font-mono text-xs bg-blue-500/10 px-2 py-0.5 rounded w-fit">url</code>
                                        <span className="text-[10px] text-emerald-400/80 uppercase tracking-wider font-medium">{t("api_param_required")}</span>
                                    </div>
                                    <div>
                                        <div className="text-white/60 mb-3">{t("api_fetch_param_url_desc")}</div>
                                        <div className="space-y-2">
                                            <div className="text-[10px] text-white/30 uppercase tracking-tight font-semibold">{t("example_label")}</div>
                                            <SimpleCode code={`curl "https://roversurf.com/api/fetch?url=https://api.github.com/users/octocat"`} />
                                        </div>
                                    </div>
                                </div>
                                <div className="p-3 rounded-lg bg-blue-500/5 border border-blue-500/10 text-xs text-blue-300">
                                    {t("note")}: {t("api_fetch_common_note")}
                                </div>
                            </div>
                        </div>
                    </DocSection>

                    <hr className="border-white/[0.05]" />

                    {/* API Keys */}
                    <DocSection id="api-keys" icon={<Key className="w-5 h-5 text-rose-400" />} title={t("api_keys_title")}>
                        <p>
                            {t("api_keys_desc")}
                        </p>

                        <div className="p-5 rounded-2xl bg-white/[0.03] border border-white/[0.06] space-y-4">
                            <h4 className="text-white font-semibold text-sm">{t("api_keys_how")}</h4>
                            <ol className="list-decimal list-inside space-y-2 text-sm">
                                <li>{t("api_keys_how_1").replace("Developer Portal", "").trim()} <Link href="/developers" className="text-blue-400 hover:text-blue-300 underline underline-offset-2">{t("dev_portal_title")}</Link>.</li>
                                <li>{t("api_keys_how_2")}</li>
                                <li>{t("api_keys_how_3")}</li>
                            </ol>
                        </div>

                        <h4 className="text-white font-semibold text-sm">{t("api_keys_using")}</h4>
                        <CodeBlock code={`# Include your API key in the request header
curl -X GET "https://roversurf.com/api/search?q=hello" \\
  -H "Authorization: Bearer YOUR_API_KEY"`} />

                        <div className="p-4 rounded-xl bg-rose-500/5 border border-rose-500/15 text-rose-300/80 text-sm">
                            <strong>{t("security")}</strong> {t("api_keys_sec_desc")}
                        </div>
                    </DocSection>
                </main>
            </div>

            <footer className="mt-24 py-12 border-t border-white/[0.05] text-center text-gray-500 text-sm">
                <p lang="en">{APP.company1.toUpperCase()} — {APP.company2.toUpperCase()} — {APP.name.toUpperCase()}</p>
                <div className="flex justify-center gap-6 mt-4">
                    <Link href="/privacy" className="hover:text-white transition-colors">{t("privacy_label")}</Link>
                    <Link href="/terms" className="hover:text-white transition-colors">{t("terms_label")}</Link>
                    <Link href="/developers" className="hover:text-white transition-colors">{t("developers")}</Link>
                    <Link href="/docs" className="text-blue-400">{t("docs_nav_title")}</Link>
                    <a href="https://x.com/roveric0" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">X</a>
                    <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors">GitHub</a>
                </div>
            </footer>
        </div>
    );
}
