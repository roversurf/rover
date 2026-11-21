import React, { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { X, ChevronDown, ChevronUp, Edit2 } from "lucide-react";
import clsx from "clsx";

export interface LensData {
    id: string;
    name: string;
    description: string;
    isActive: boolean;
    isBuiltIn: boolean;
    sites: string;
    keywords: string;
    excludeSites: string;
    excludeKeywords: string;
    region: string;
    bang: string;
    fileType: string;
}

export const DEFAULT_LENSES: LensData[] = [
    { id: "news", name: "News", description: "Global and trusted news publishers from 50+ countries.", isActive: true, isBuiltIn: true, sites: "bbc.com, reuters.com, apnews.com, theguardian.com, aljazeera.com, bloomberg.com, wsj.com, nytimes.com, washingtonpost.com, npr.org, ft.com, independent.co.uk, scmp.com, nikkei.com, france24.com, dw.com, pbs.org, economictimes.indiatimes.com, hurriyet.com.tr, milliyet.com.tr, sozcu.com.tr, haberturk.com, spiegel.de, zeit.de, faz.net, elmundo.es, elpais.com, corriere.it, repubblica.it, lefigaro.fr, lemonde.fr, thehindu.com, ndtv.com, smh.com.au, theage.com.au, cbc.ca, theglobeandmail.com, asahi.com, yomiuri.co.jp, koreatimes.co.kr, straitstimes.com, thestar.com.my, thejakartapost.com, bangkokpost.com, folha.uol.com.br, globo.com, clarin.com, lanacion.com.ar, eluniversal.com.mx, allafrica.com, iol.co.za, rt.com, tass.com", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*news", fileType: "" },
    { id: "vh", name: "TurcoLabs", description: "Searches TurcoLabs, Commandra, Ally, and Conqueror Engine ecosystems.", isActive: true, isBuiltIn: true, sites: "heuronic.co, allyishere.com, commandraishere.com, conquerorishere.com, conquerorsengine.com, conquerorengine.com, roverishere.com", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*vh", fileType: "" },
    { id: "academic", name: "Academic", description: "Searches education (.edu) domains and global science academies.", isActive: true, isBuiltIn: true, sites: ".edu, scholar.google.com, researchgate.net, arxiv.org, semanticscholar.org, jstor.org, academia.edu, sciencedirect.com, nature.com, sciencemag.org, plos.org, ncbi.nlm.nih.gov, orcid.org, springer.com, wiley.com, cell.com, frontiersin.org, mdpi.com, ieee.org, acm.org, cambridge.org/core, oup.com, tandfonline.com, sagepub.com, pnas.org, royalsocietypublishing.org, scielo.org, cnki.net, cairn.info, hal.science, mpg.de, cnrs.fr, riken.jp, cern.ch, bioarxiv.org, medrxiv.org, dergipark.org.tr, yok.gov.tr", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*academic", fileType: "" },
    { id: "forums", name: "Forums", description: "Search forums from around the web.", isActive: true, isBuiltIn: true, sites: "reddit.com, quora.com, stackexchange.com, ycombinator.com, xdaforums.com, resetera.com, neogaf.com, overclockers.co.uk, macrumors.com, linustechtips.com, gbatemp.net, skyscrapercity.com, avsforum.com, bodybuilding.com/forum, studentdoctor.net, babycenter.com/community, myanimelist.net/forum, ign.com/boards, gamefaqs.gamespot.com/boards, head-fi.org, thestudentroom.co.uk, whirlpool.net.au, hardwarezone.com.sg, dpreview.com/forums, flyertalk.com, bogleheads.org, slickdeals.net, arstechnica.com/civis, hardforum.com, tenforums.com, donanimhaber.com, technopat.net/sosyal, kizlarsoruyor.com, eksisozluk.com, r10.net", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*forums", fileType: "" },
    { id: "programming", name: "Programming", description: "Official programming language websites and forums globally.", isActive: true, isBuiltIn: true, sites: "stackoverflow.com, github.com, developer.mozilla.org, docs.python.org, dev.to, hashnode.com, freecodecamp.org, geeksforgeeks.org, w3schools.com, cppreference.com, golang.org, rust-lang.org, pypi.org, npmjs.com, docker.com, kubernetes.io, csdn.net, habr.com, qiita.com, zenn.dev, velog.io, stackexchange.com, serverfault.com, dba.stackexchange.com, linux.org, kernel.org, php.net, ruby-lang.org, swift.org, kotlinlang.org, reactjs.org, angular.io, vuejs.org, laravel.com, django-project.com, spring.io, flutter.dev, android.com/develop, developer.apple.com", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*programming", fileType: "" },
    { id: "pdfs", name: "PDFs", description: "Search for PDF files.", isActive: true, isBuiltIn: true, sites: "", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*pdfs", fileType: "pdf" },
    { id: "fediverse", name: "Fediverse", description: "Search Lemmy, Mastodon & kbin fediverse globally.", isActive: false, isBuiltIn: true, sites: "lemmy.ml, lemmy.world, kbin.social, mastodon.social, sh.itjust.works, programming.dev, beehaw.org, mander.xyz, lemmy.ca, feddit.de, sopuli.xyz, hexbear.net, fedia.io, tchncs.de, infosec.exchange, mstdn.social, mas.to, mastodon.online, fosstodon.org, mastodon.cloud, vivaldi.net, mastodon.tokyo, pawoo.net, misskey.io, pleroma.site", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*fediverse", fileType: "" },
    { id: "usenet", name: "Usenet/Archive", description: "Search into the depths of Usenet Archives and Web Archives.", isActive: false, isBuiltIn: true, sites: "archive.org, groups.google.com, usenetarchives.com, eepurl.com, yahoogroups.com, waybackmachine.org, loc.gov, bl.uk, nla.gov.au, bnf.fr, dnb.de, nml.ru, ndl.go.jp, nl.go.kr", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*usenet", fileType: "" },
    { id: "cyber", name: "Cyber Security", description: "Global Cyber Security news and vulnerability databases.", isActive: false, isBuiltIn: true, sites: "thehackernews.com, bleepingcomputer.com, darkreading.com, krebsonsecurity.com, csoonline.com, securityweek.com, threatpost.com, heise.de/security, nakedsecurity.sophos.com, schneier.com, malwarebytes.com/blog, cyber.gc.ca, ncsc.gov.uk, cisa.gov, enisa.europa.eu, cert.org, sans.org, owasp.org, exploit-db.com, packetstormsecurity.com, securityfocus.com, seclists.org, virusbulletin.com, kaspersky.com/blog, securelist.com, fireeye.com/blog, paloaltonetworks.com/blog, crowdstrike.com/blog, fortinet.com/blog, xakep.ru, freebuf.com, hackernoon.com", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*cyber", fileType: "" },
    { id: "jobs", name: "Jobs", description: "Job listings from company websites globally.", isActive: false, isBuiltIn: true, sites: "linkedin.com, indeed.com, glassdoor.com, ziprecruiter.com, monster.com, dice.com, angel.co, weworkremotely.com, remote.co, flexjobs.com, simplyhired.com, reed.co.uk, xing.com, stepstone.de, viadeo.com, seek.com.au, naukri.com, zhaopin.com, 51job.com, liepin.com, dodot.jp, rikabi.com, headhunter.ru, superjob.ru, infojobs.net, catho.com.br, bumeran.com, kariyer.net, secretcv.com, yenibiris.com, roberthalf.com, michaelpage.com, hays.com", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*jobs", fileType: "" },
    { id: "smallweb", name: "Small Web", description: "Results that favor noncommercial domains and topics.", isActive: false, isBuiltIn: true, sites: "neocities.org, bearblog.dev, write.as, mataroa.blog, smol.pub, tilde.club, sdf.org, wiby.me, blogspot.com, wordpress.com, micro.blog, writefreely.org, prose.sh, txti.es, carrd.co, pika.page, tiddlywiki.com, gopher.floodgap.com, gemini.circumlunar.space, marginalia.nu", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*smallweb", fileType: "" },
    { id: "recipes", name: "Recipes", description: "Recipes without spam from high quality global recipe sites.", isActive: false, isBuiltIn: true, sites: "allrecipes.com, foodnetwork.com, bbcgoodfood.com, epicurious.com, seriouseats.com, simplyrecipes.com, thespruceeats.com, bonappetit.com, tasteofhome.com, delish.com, food.com, sallysbakingaddiction.com, nefisyemektarifleri.com, yemek.com, lezzet.com.tr, ardaninmutfagi.com, marmiton.org, cuisineaz.com, giallozafferano.it, cucchiaio.it, chefkoch.de, kochbar.de, recetasmadre.com, directoalpaladar.com, cookpad.com, kurashiru.com, xiachufang.com, meishichina.com, tudogostoso.com.br, panelinha.com.br", keywords: "", excludeSites: "", excludeKeywords: "", region: "", bang: "*recipes", fileType: "" },
];

export function useLenses() {
    const [lenses, setLenses] = useState<LensData[]>([]);

    useEffect(() => {
        try {
            const saved = localStorage.getItem("rover_lenses");
            if (saved) {
                // Built-in lenses take their name, description and rules from the code,
                // so renames (e.g. Heuronic -> TurcoLabs) reach everyone. The user's
                // on/off choice and their own lenses are kept.
                const stored: LensData[] = JSON.parse(saved);
                const merged = stored.map(l => {
                    const def = DEFAULT_LENSES.find(d => d.id === l.id);
                    return def && l.isBuiltIn ? { ...def, isActive: l.isActive } : l;
                });
                setLenses(merged);
                if (JSON.stringify(merged) !== saved) localStorage.setItem("rover_lenses", JSON.stringify(merged));
            } else {
                setLenses(DEFAULT_LENSES);
                localStorage.setItem("rover_lenses", JSON.stringify(DEFAULT_LENSES));
            }
        } catch {
            setLenses(DEFAULT_LENSES);
        }
    }, []);

    const saveLenses = (newLenses: LensData[]) => {
        setLenses(newLenses);
        localStorage.setItem("rover_lenses", JSON.stringify(newLenses));
        window.dispatchEvent(new Event("lenses_updated"));
    };

    return { lenses, saveLenses };
}

export default function LensSettingsModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
    const { lenses, saveLenses } = useLenses();
    
    // "list" | "edit" | "create"
    const [view, setView] = useState<"list" | "edit" | "create">("list");
    const [editingLens, setEditingLens] = useState<LensData | null>(null);

    // Form state for editing/creating
    const [formData, setFormData] = useState<Partial<LensData>>({});
    const [advancedOpen, setAdvancedOpen] = useState(false);
    const [excludeOpen, setExcludeOpen] = useState(false);

    useEffect(() => {
        if (!isOpen) {
            setView("list");
            setAdvancedOpen(false);
            setExcludeOpen(false);
        }
    }, [isOpen]);

    if (!isOpen) return null;

    const activeLenses = lenses.filter(l => l.isActive);
    const inactiveLenses = lenses.filter(l => !l.isActive);

    const toggleLens = (id: string) => {
        saveLenses(lenses.map(l => l.id === id ? { ...l, isActive: !l.isActive } : l));
    };

    const startEdit = (lens: LensData) => {
        setEditingLens(lens);
        setFormData(lens);
        setView("edit");
    };

    const startCreate = () => {
        setEditingLens(null);
        setFormData({
            id: "custom_" + Date.now(),
            name: "",
            description: "",
            isActive: true,
            isBuiltIn: false,
            sites: "",
            keywords: "",
            excludeSites: "",
            excludeKeywords: "",
            region: "",
            bang: "",
            fileType: ""
        });
        setView("create");
    };

    const handleSave = () => {
        if (!formData.name) return; // name is required
        
        if (view === "create") {
            saveLenses([...lenses, formData as LensData]);
        } else {
            saveLenses(lenses.map(l => l.id === formData.id ? { ...l, ...formData } : l));
        }
        setView("list");
    };

    // --- Sub-components ---
    const Switch = ({ checked, onChange }: { checked: boolean, onChange: () => void }) => (
        <button 
            onClick={onChange}
            className={clsx("w-10 h-5 rounded-full relative transition-colors", checked ? "bg-blue-600" : "bg-transparent border border-white/20")}
        >
            <div className={clsx("w-3.5 h-3.5 rounded-full absolute top-[2px] transition-all", checked ? "bg-white right-[3px]" : "bg-gray-400 left-[3px]")} />
        </button>
    );

    const LensItem = ({ lens }: { lens: LensData }) => (
        <div className="flex items-center justify-between p-4 border border-white/10 rounded-xl mb-3 hover:border-white/20 transition-colors bg-white/5">
            <div className="flex items-start gap-3">
                <div className="mt-1 text-gray-500">
                    <svg width="12" height="16" viewBox="0 0 12 16" fill="currentColor"><path d="M4 2C4 2.55228 3.55228 3 3 3C2.44772 3 2 2.55228 2 2C2 1.44772 2.44772 1 3 1C3.55228 1 4 1.44772 4 2ZM4 8C4 8.55228 3.55228 9 3 9C2.44772 9 2 8.55228 2 8C2 7.44772 2.44772 7 3 7C3.55228 7 4 7.44772 4 8ZM3 15C3.55228 15 4 14.5523 4 14C4 13.4477 3.55228 13 3 13C2.44772 13 2 13.4477 2 14C2 14.5523 2.44772 15 3 15ZM10 3C10.5523 3 11 2.55228 11 2C11 1.44772 10.5523 1 10 1C9.44772 1 9 1.44772 9 2C9 2.55228 9.44772 3 10 3ZM11 8C11 8.55228 10.5523 9 10 9C9.44772 9 9 8.55228 9 8C9 7.44772 9.44772 7 10 7C10.5523 7 11 7.44772 11 8ZM10 15C10.5523 15 11 14.5523 11 14C11 13.4477 10.5523 13 10 13C9.44772 13 9 13.4477 9 14C9 14.5523 9.44772 15 10 15Z" /></svg>
                </div>
                <div>
                    <div className="text-[14px] text-white font-medium mb-1">{lens.name}</div>
                    <div className="text-[13px] text-gray-400">{lens.description}</div>
                </div>
            </div>
            <div className="flex items-center gap-4 shrink-0 pl-4">
                <Switch checked={lens.isActive} onChange={() => toggleLens(lens.id)} />
                <button onClick={() => startEdit(lens)} className="text-gray-400 hover:text-white transition-colors">
                    <Edit2 className="w-4 h-4" />
                </button>
            </div>
        </div>
    );

    return (
        <div className="fixed inset-0 z-[99999] bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
            <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.95 }}
                transition={{ duration: 0.2 }}
                className="bg-[#1c1c1c] border border-white/10 rounded-2xl w-full max-w-[800px] max-h-[90vh] flex flex-col shadow-2xl overflow-hidden"
            >
                {/* Header */}
                <div className="flex items-center justify-between px-8 py-6 border-b border-white/10">
                    <div>
                        <h2 className="text-xl font-bold text-white mb-1">
                            {view === "list" ? "Customize your lenses" : view === "create" ? "Create a lens" : `Viewing '${editingLens?.name}'`}
                        </h2>
                        {view === "list" && (
                            <p className="text-[13px] text-gray-400">Available in the lenses dropdown on the search page. Kagi comes with built-in lenses you can try, or you can create your own!</p>
                        )}
                        {view !== "list" && (
                            <button onClick={() => setView("list")} className="text-[13px] text-blue-400 hover:text-blue-300 hover:underline flex items-center gap-1 mt-1 transition-colors">
                                ← Back to Lenses
                            </button>
                        )}
                    </div>
                    <div className="flex items-center gap-4">
                        {view === "list" && (
                            <button onClick={startCreate} className="bg-blue-600 text-white px-5 py-2 rounded-full text-[13px] font-bold hover:bg-blue-500 transition-all shadow-lg shadow-blue-600/20 hover:shadow-blue-500/30">
                                Create New
                            </button>
                        )}
                        <button onClick={onClose} className="p-2 text-gray-400 hover:text-white hover:bg-white/10 rounded-full transition-colors">
                            <X className="w-5 h-5" />
                        </button>
                    </div>
                </div>

                {/* Content */}
                <div className="flex-1 overflow-y-auto p-8 scrollbar-thin scrollbar-thumb-white/20 scrollbar-track-transparent">
                    {view === "list" ? (
                        <>
                            <div className="mb-8">
                                <h3 className="text-[13px] font-bold text-white mb-1">Active Lenses ({activeLenses.length}/20)</h3>
                                <p className="text-[12px] text-gray-400 mb-4">These are your active lenses, which will be shown in the Lenses menu on the search page.</p>
                                <div>
                                    {activeLenses.map(l => <LensItem key={l.id} lens={l} />)}
                                </div>
                            </div>

                            <div>
                                <h3 className="text-[13px] font-bold text-white mb-1">Other Lenses ({inactiveLenses.length})</h3>
                                <p className="text-[12px] text-gray-400 mb-4">These are the lenses you can activate to display on the search page.</p>
                                <div>
                                    {inactiveLenses.map(l => <LensItem key={l.id} lens={l} />)}
                                </div>
                            </div>
                        </>
                    ) : (
                        <div className="max-w-[600px] mx-auto flex flex-col gap-8">
                            <div>
                                <label className="block text-[13px] font-medium text-white mb-2">Name of the lens</label>
                                <input type="text" value={formData.name || ""} onChange={e => setFormData({...formData, name: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none placeholder:text-gray-500 transition-colors" placeholder="e.g. My Custom Lens" />
                            </div>

                            <div>
                                <label className="block text-[13px] font-medium text-white mb-1">Include only these sites in results (up to 10, comma-separated)</label>
                                <input type="text" value={formData.sites || ""} onChange={e => setFormData({...formData, sites: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none transition-colors" placeholder="e.g. wikipedia.org, github.com" />
                            </div>

                            <div>
                                <label className="block text-[13px] font-medium text-white mb-1">Include pages containing these keywords (up to 5, comma-separated)</label>
                                <input type="text" value={formData.keywords || ""} onChange={e => setFormData({...formData, keywords: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none transition-colors" />
                            </div>

                            <div className="border-b border-white/10 pb-2">
                                <button onClick={() => setAdvancedOpen(!advancedOpen)} className="w-full flex items-center justify-between text-white font-bold text-[15px]">
                                    Advanced Options
                                    {advancedOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                                </button>
                            </div>

                            {advancedOpen && (
                                <div className="flex flex-col gap-6 animate-in fade-in slide-in-from-top-2">
                                    <div>
                                        <label className="block text-[13px] font-medium text-white mb-1">Describe what the lens does, up to 300 characters.</label>
                                        <textarea value={formData.description || ""} onChange={e => setFormData({...formData, description: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none min-h-[80px] transition-colors" />
                                    </div>
                                    <div>
                                        <label className="block text-[13px] font-medium text-white mb-1">Lock search results to a specific region</label>
                                        <input type="text" value={formData.region || ""} onChange={e => setFormData({...formData, region: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none transition-colors" placeholder="International" />
                                    </div>
                                    <div>
                                        <label className="block text-[13px] font-medium text-white mb-1">The style of how results will be rendered</label>
                                        <p className="text-[12px] text-gray-400 mb-2">File type</p>
                                        <select 
                                            value={formData.fileType || ""} 
                                            onChange={e => setFormData({...formData, fileType: e.target.value})}
                                            className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none appearance-none cursor-pointer hover:border-white/30 transition-colors"
                                            style={{ backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%239ca3af' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'%3E%3C/polyline%3E%3C/svg%3E")`, backgroundRepeat: 'no-repeat', backgroundPosition: 'right 16px center' }}
                                        >
                                            <option value="">Any Format</option>
                                            <option value="pdf">Adobe Portable Document Format (.pdf)</option>
                                            <option value="ps">Adobe PostScript (.ps)</option>
                                            <option value="csv">Comma-Separated Values (.csv)</option>
                                            <option value="epub">Electronic Publication (.epub)</option>
                                            <option value="kml">Google Earth (.kml, .kmz)</option>
                                            <option value="gpx">GPS eXchange Format (.gpx)</option>
                                            <option value="hwp">Hancom Hanword (.hwp)</option>
                                            <option value="html">HTML (.htm, .html, other file extensions)</option>
                                            <option value="xls">Microsoft Excel (.xls, .xlsx)</option>
                                            <option value="ppt">Microsoft PowerPoint (.ppt, .pptx)</option>
                                            <option value="doc">Microsoft Word (.doc, .docx)</option>
                                            <option value="odp">OpenOffice presentation (.odp)</option>
                                            <option value="ods">OpenOffice spreadsheet (.ods)</option>
                                            <option value="odt">OpenOffice text (.odt)</option>
                                            <option value="rtf">Rich Text Format (.rtf)</option>
                                            <option value="svg">Scalable Vector Graphics (.svg)</option>
                                            <option value="tex">TeX/LaTeX (.tex)</option>
                                            <option value="txt">Text (.txt)</option>
                                            <option value="xml">XML (.xml)</option>
                                        </select>
                                    </div>
                                </div>
                            )}

                            <div className="border-b border-white/10 pb-2">
                                <button onClick={() => setExcludeOpen(!excludeOpen)} className="w-full flex items-center justify-between text-white font-bold text-[15px]">
                                    Exclude sites & keywords
                                    {excludeOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                                </button>
                            </div>

                            {excludeOpen && (
                                <div className="flex flex-col gap-6 animate-in fade-in slide-in-from-top-2">
                                    <div>
                                        <label className="block text-[13px] font-medium text-white mb-1">Exclude these sites in results (up to 10, comma-separated)</label>
                                        <input type="text" value={formData.excludeSites || ""} onChange={e => setFormData({...formData, excludeSites: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none transition-colors" />
                                    </div>
                                    <div>
                                        <label className="block text-[13px] font-medium text-white mb-1">Exclude pages containing these keywords (up to 5, comma-separated)</label>
                                        <input type="text" value={formData.excludeKeywords || ""} onChange={e => setFormData({...formData, excludeKeywords: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-500 focus:outline-none transition-colors" />
                                    </div>
                                </div>
                            )}

                            <div>
                                <h3 className="text-[15px] font-bold text-white mb-4">Search</h3>
                                <div className="mb-4">
                                    <label className="block text-[13px] font-medium text-white mb-1">Set a keyword to use as a bang in the search box</label>
                                    <p className="text-[12px] text-blue-400 mb-2 cursor-pointer hover:underline transition-colors">Learn more about bangs</p>
                                    <input type="text" value={formData.bang || ""} onChange={e => setFormData({...formData, bang: e.target.value})} className="w-full bg-[#303134] border border-white/20 rounded-xl px-4 py-3 text-[14px] text-white focus:border-blue-600 focus:outline-none transition-colors" placeholder="*mylens" />
                                </div>
                            </div>

                            <div className="flex items-center gap-4 justify-center mt-4 pt-4 border-t border-white/10">
                                <button onClick={() => setView("list")} className="px-10 py-3 border border-white/20 rounded-xl text-[14px] font-bold text-white hover:bg-white/10 transition-colors w-full sm:w-auto">
                                    Cancel
                                </button>
                                <button onClick={handleSave} disabled={!formData.name} className="px-10 py-3 bg-blue-600 text-white rounded-xl text-[14px] font-bold hover:bg-blue-500 transition-all shadow-lg shadow-blue-600/20 hover:shadow-blue-500/30 disabled:opacity-50 disabled:shadow-none disabled:hover:bg-blue-600 w-full sm:w-auto">
                                    Save
                                </button>
                            </div>
                        </div>
                    )}
                </div>
            </motion.div>
        </div>
    );
}
