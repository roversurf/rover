"use client";

import { useSearchParams, useRouter } from "next/navigation";
import { useEffect, useState, Suspense, useRef, useMemo } from "react";
import { Search as SearchIcon, Loader2, ExternalLink, ChevronRight, EyeOff, Languages, Shield, MoreVertical, Globe, Lock, X, Zap, Info, ShieldBan, ArrowDownCircle, ArrowUpCircle, Pin, LayoutDashboard } from "lucide-react";
import Link from "next/link";
import { clsx } from "clsx";
import { motion, MotionConfig } from "framer-motion";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { aiSharedMemory } from "./components/AiSharedMemory";
import { API, APP, SUPPORTED_LANGUAGES, LANG_NAME_MAP } from "../config";

// Tab components
import ImageSearch from "./components/ImageSearch";
import VideoSearch from "./components/VideoSearch";
import NewsSearch from "./components/NewsSearch";
import AiSearch from "./components/AiSearch";
import TranslateWidget from "./components/TranslateWidget";
import { LANGUAGE_ALIASES } from "./components/languageMap";
import FilterBar, { ALL_FILTERS } from "./components/FilterBar";
import ShoppingSearch from "./components/ShoppingSearch";
import PeopleAlsoAsk from "./components/PeopleAlsoAsk";
import ReverseImageSearch from "./components/ReverseImageSearch";
import MapView from "../components/MapView";
import { useTranslation } from "../lib/i18n";
import { loadSettings, UserSettings } from "../components/SettingsModal";
import { DEFAULT_LENSES } from "./components/LensSettingsModal";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
const checkIsQuestion = (text: string) => {
  const lower = text.trim().toLowerCase();
  return lower.endsWith("?") || /^(what|how|why|who|where|when|can|is|are|do|does) /.test(lower);
};

const isKnownLanguage = (val: string) => {
  const lower = val.trim().toLowerCase();
  if (!lower) return false;
  return !!LANGUAGE_ALIASES[lower];
};

type Result = {
  title: string;
  url: string;
  snippet: string;
  score: number;
  favicon_url?: string;
  sitelinks?: { title: string; url: string; snippet?: string }[];
  favicon?: string | null; // data: URI shipped with the response when the server has the icon
  thumbnail?: string | null; // a real picture of the page (never a logo)
  video?: { duration?: string | number | null; views?: number | string | null; publisher?: string | null; date?: string | null; platform?: string | null } | null;
  sections?: { title: string; anchor: string }[];
};

type NewsItem = { title: string; url: string; source?: string; date?: string | null; thumbnail?: string | null };

type StripImage = { url: string; thumbnail: string; page_url?: string; title?: string; width?: number | null; height?: number | null };
type StripVideo = { url: string; title: string; thumbnail?: string | null; duration?: string | number | null; publisher?: string | null; date?: string | null; views?: number | string | null };

// "PT7M23S" / 443 / "7:23" -> "7:23"
function fmtDuration(d?: string | number | null): string {
  if (d == null || d === "") return "";
  if (typeof d === "number") return `${Math.floor(d / 60)}:${String(Math.floor(d % 60)).padStart(2, "0")}`;
  const m = /^P?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/i.exec(d.trim());
  if (m && (m[1] || m[2] || m[3])) {
    const h = +(m[1] || 0), min = +(m[2] || 0), sec = +(m[3] || 0);
    return h ? `${h}:${String(min).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${min}:${String(sec).padStart(2, "0")}`;
  }
  return d.replace(/^00:/, "");
}

function fmtViews(v: number | string | null | undefined, lang: string): string {
  const n = typeof v === "string" ? Number(v.replace(/[^\d]/g, "")) : v;
  if (!n) return "";
  try { return new Intl.NumberFormat(lang, { notation: "compact", maximumFractionDigits: 1 }).format(n); } catch { return String(n); }
}

function ago(raw: string | null | undefined, lang: string): string {
  if (!raw) return "";
  const ts = Date.parse(raw);
  if (isNaN(ts)) return /\d/.test(raw) && raw.length < 30 ? raw : "";
  const sec = (Date.now() - ts) / 1000;
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  const steps: [number, Intl.RelativeTimeFormatUnit][] = [[60, "second"], [3600, "minute"], [86400, "hour"], [604800, "day"], [2629800, "week"], [31557600, "month"], [Infinity, "year"]];
  const div: Record<string, number> = { second: 1, minute: 60, hour: 3600, day: 86400, week: 604800, month: 2629800, year: 31557600 };
  for (const [limit, unit] of steps) if (sec < limit) return rtf.format(-Math.round(sec / div[unit]), unit);
  return "";
}

// Images row inside the results (only sent for visual queries).
function ImagesStrip({ items, query, blur }: { items: StripImage[]; query: string; blur?: boolean }) {
  const { t } = useTranslation();
  if (!items || items.length < 5) return null;
  const href = `/search?q=${encodeURIComponent(query)}&tab=images`;
  return (
    <section className="my-10">
      <Link href={href} className="inline-flex items-center gap-1 text-[20px] text-gray-100 mb-4 hover:underline">
        {t("strip_images")} <ChevronRight className="w-5 h-5 text-gray-400" />
      </Link>
      <div className="flex gap-2 h-[140px] overflow-hidden rounded-xl">
        {items.slice(0, 10).map(i => {
          const ar = i.width && i.height ? Math.min(2, Math.max(0.6, i.width / i.height)) : 1.33;
          return (
            <Link key={i.url} href={href} className="h-full shrink-0 rounded-lg overflow-hidden bg-white/[0.05]" style={{ aspectRatio: String(ar) }}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={i.thumbnail} alt={i.title || ""} loading="lazy" className={clsx("w-full h-full object-cover", blur && "blur-2xl scale-110")}
                onError={e => { (e.currentTarget.parentElement as HTMLElement).style.display = "none"; }} />
            </Link>
          );
        })}
      </div>
    </section>
  );
}

// Videos row inside the results (only sent when the query or the results are about videos).
function VideosStrip({ items }: { items: StripVideo[] }) {
  const { t, lang } = useTranslation();
  if (!items || items.length < 2) return null;
  return (
    <section className="my-10">
      <h3 className="text-[20px] text-gray-100 mb-4">{t("strip_videos")}</h3>
      <div className="grid gap-4 grid-cols-1 sm:grid-cols-3">
        {items.slice(0, 3).map(v => (
          <a key={v.url} href={v.url} target="_blank" rel="noopener noreferrer" className="group min-w-0">
            <div className="relative aspect-video rounded-xl overflow-hidden bg-white/[0.05]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" className="w-full h-full object-cover" />}
              {fmtDuration(v.duration) && (
                <span className="absolute bottom-2 right-2 px-1.5 py-0.5 rounded bg-black/80 text-[11px] font-medium text-white">{fmtDuration(v.duration)}</span>
              )}
            </div>
            <div className="mt-2 text-[14px] leading-snug text-gray-100 line-clamp-2 group-hover:underline">{v.title}</div>
            <div className="mt-1 text-[12px] text-gray-500 truncate">
              {[v.publisher, fmtViews(v.views, lang) && `${fmtViews(v.views, lang)} ${t("views_short")}`, ago(v.date, lang)].filter(Boolean).join(" · ")}
            </div>
          </a>
        ))}
      </div>
    </section>
  );
}

// An author's books, scrolling sideways (Google's "Books" row). Covers come inside
// the response (made on the server ahead of time), so they show with the page.
function BooksStrip({ books, author }: { books?: KnowledgePanelData["books"]; author: string }) {
  const { t } = useTranslation();
  const row = useRef<HTMLDivElement>(null);
  const [edge, setEdge] = useState({ start: true, end: false });
  const onScroll = () => {
    const el = row.current;
    if (el) setEdge({ start: el.scrollLeft < 4, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 4 });
  };
  useEffect(onScroll, [books]);
  if (!books || books.length < 3) return null;
  const scroll = (dir: number) => row.current?.scrollBy({ left: dir * 380, behavior: "smooth" });
  const arrow = "hidden md:flex absolute top-[64px] w-9 h-9 rounded-full bg-[#2a2a2a]/95 border border-white/15 items-center justify-center text-gray-100 hover:bg-[#3a3a3a] shadow-lg z-10";
  return (
    <section className="my-10">
      <h3 className="text-[20px] text-gray-100 mb-4">{t("books_title")}</h3>
      <div className="relative">
        <div ref={row} onScroll={onScroll} className="flex gap-4 overflow-x-auto pb-2 snap-x" style={{ scrollbarWidth: "none" }}>
          {books.map(b => (
            <a key={b.title} href={`/search?q=${encodeURIComponent(`${b.title} ${author}`)}`} className="w-[112px] shrink-0 snap-start group">
              <div className="w-[112px] h-[168px] rounded-lg overflow-hidden bg-white/[0.05]">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={b.cover} alt="" className="w-full h-full object-cover" />
              </div>
              <div className="mt-2 text-[13px] leading-snug text-gray-200 line-clamp-2 group-hover:underline">{b.title}</div>
              {b.year ? <div className="text-[12px] text-gray-500">{b.year}</div> : null}
            </a>
          ))}
        </div>
        {!edge.start && <button aria-label="previous" onClick={() => scroll(-1)} className={clsx(arrow, "left-1")}><ChevronRight className="w-5 h-5 rotate-180" /></button>}
        {!edge.end && <button aria-label="next" onClick={() => scroll(1)} className={clsx(arrow, "right-1")}><ChevronRight className="w-5 h-5" /></button>}
      </div>
    </section>
  );
}

// "Month day" from Google Events ("28 Kas" / "Nov 28") -> [month, day].
function eventDate(raw?: string): [string, string] {
  const parts = (raw || "").split(/\s+/).filter(Boolean);
  if (parts.length < 2) return [raw || "", ""];
  return /^\d+$/.test(parts[0]) ? [parts[1], parts[0]] : [parts[0], parts[1]];
}

// Recent news about the query (only sent when there are at least two from the last 48 hours).
function NewsBlock({ items, query }: { items?: NewsItem[]; query: string }) {
  const { t, lang } = useTranslation();
  if (!items || items.length < 2) return null;
  return (
    <section className="my-10 max-w-2xl">
      <h3 className="text-[20px] text-gray-100 mb-1">{t("top_news_title")}</h3>
      <div className="divide-y divide-white/[0.07]">
        {items.map(n => (
          <a key={n.url} href={n.url} target="_blank" rel="noopener noreferrer" className="flex items-start gap-4 py-4 group">
            <div className="min-w-0 flex-1">
              <div className="text-[12px] text-gray-400 truncate">{n.source}</div>
              <div className="mt-1 text-[16px] leading-snug text-blue-400 group-hover:underline line-clamp-2">{n.title}</div>
              <div className="mt-1.5 text-[12px] text-gray-500">{ago(n.date, lang)}</div>
            </div>
            {n.thumbnail && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={n.thumbnail} alt="" className="w-[92px] h-[92px] shrink-0 rounded-xl object-cover bg-white/[0.05]"
                onError={e => { e.currentTarget.style.display = "none"; }} />
            )}
          </a>
        ))}
      </div>
      <Link href={`/search?q=${encodeURIComponent(query)}&tab=news`}
        className="mt-3 mx-auto flex w-fit items-center gap-1 h-9 px-5 rounded-full bg-white/[0.06] hover:bg-white/[0.1] text-[13px] text-gray-200">
        {t("more_news")} <ChevronRight className="w-4 h-4" />
      </Link>
    </section>
  );
}

// A row of related people / works across the top ("X / Related"), opened from the panel.
function RelatedStrip({ title, items, kind, onClose }: { title: string; items: NonNullable<KnowledgePanelData["related"]>; kind?: string | null; onClose: () => void }) {
  const { t } = useTranslation();
  const row = useRef<HTMLDivElement>(null);
  const label = t(kind === "series" ? "kp_related_series" : kind === "people" ? "kp_related_people" : kind === "similar" ? "kp_related_similar" : "kp_related");
  return (
    <section className="mb-8">
      <div className="flex items-center gap-2 text-[20px] mb-4">
        <span className="text-gray-400">{title}</span><span className="text-gray-500">/</span><span className="text-gray-100">{label}</span>
        <button onClick={onClose} aria-label="close" className="ml-auto w-8 h-8 rounded-full text-gray-400 hover:text-white hover:bg-white/[0.06]">×</button>
      </div>
      <div className="relative">
        <div ref={row} className="flex gap-4 overflow-x-auto pb-2 snap-x" style={{ scrollbarWidth: "none" }}>
          {items.map(r => (
            <a key={r.title} href={`/search?q=${encodeURIComponent(r.title)}`} className="w-[120px] shrink-0 snap-start group">
              <div className="w-[120px] h-[120px] rounded-xl overflow-hidden bg-white/[0.05]">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {r.image && <img src={r.image} alt="" className="w-full h-full object-cover" style={{ objectPosition: "center 22%" }} />}
              </div>
              <div className="mt-2 text-[13px] text-gray-200 truncate group-hover:underline">{r.title}</div>
              {r.year && <div className="text-[12px] text-gray-500">{r.year}</div>}
            </a>
          ))}
        </div>
        {items.length > 7 && (
          <button aria-label="next" onClick={() => row.current?.scrollBy({ left: 520, behavior: "smooth" })}
            className="hidden md:flex absolute right-1 top-[40px] w-9 h-9 rounded-full bg-[#2a2a2a]/95 border border-white/15 items-center justify-center text-gray-100 hover:bg-[#3a3a3a] shadow-lg">
            <ChevronRight className="w-5 h-5" />
          </button>
        )}
      </div>
    </section>
  );
}

// A musician's songs (2 columns, more on demand).
function SongsBlock({ songs }: { songs?: KnowledgePanelData["songs"] }) {
  const { t } = useTranslation();
  const [all, setAll] = useState(false);
  if (!songs || songs.length < 3) return null;
  const shown = all ? songs : songs.slice(0, 6);
  return (
    <section className="my-10 max-w-2xl">
      <h3 className="text-[20px] text-gray-100 mb-3">{t("songs_title")}</h3>
      <div className="grid sm:grid-cols-2 gap-x-6">
        {shown.map(s => (
          <a key={s.title} href={`/search?q=${encodeURIComponent(s.title)}`} className="flex items-center gap-3 py-2.5 border-b border-white/[0.07] group min-w-0">
            <div className="w-[56px] h-[56px] shrink-0 rounded-lg overflow-hidden bg-white/[0.05]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {s.cover && <img src={s.cover} alt="" loading="lazy" className="w-full h-full object-cover" />}
            </div>
            <div className="min-w-0">
              <div className="text-[15px] text-gray-100 truncate group-hover:underline">{s.title}</div>
              <div className="text-[12px] text-gray-500 truncate">{[s.album, s.year].filter(Boolean).join(" · ")}</div>
            </div>
          </a>
        ))}
      </div>
      {songs.length > 6 && (
        <button onClick={() => setAll(!all)} className="mt-4 mx-auto block h-9 px-5 rounded-full bg-white/[0.06] hover:bg-white/[0.1] text-[13px] text-gray-200">
          {all ? t("show_less_items") : `${t("show_more_items")} (${songs.length - 6})`}
        </button>
      )}
    </section>
  );
}

// Upcoming concerts (only when there are any).
function EventsBlock({ events }: { events?: KnowledgePanelData["events"] }) {
  const { t } = useTranslation();
  const [all, setAll] = useState(false);
  if (!events || events.length === 0) return null;
  const shown = all ? events : events.slice(0, 3);
  return (
    <section className="my-10 max-w-2xl">
      <h3 className="text-[20px] text-gray-100 mb-3">{t("events_title")}</h3>
      <div className="divide-y divide-white/[0.07]">
        {shown.map((e, i) => {
          const [mon, day] = eventDate(e.start);
          const ticket = e.tickets && e.tickets[0];
          return (
            <a key={i} href={ticket?.link || e.link} target="_blank" rel="noopener noreferrer" className="flex items-center gap-4 py-3 group">
              <div className="w-[52px] h-[56px] shrink-0 rounded-xl bg-white/[0.06] flex flex-col items-center justify-center">
                <span className="text-[11px] text-gray-400 leading-none">{mon}</span>
                <span className="text-[20px] text-gray-100 leading-tight">{day}</span>
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-[15px] text-gray-100 truncate">{e.city || e.title}</div>
                <div className="text-[13px] text-gray-400 truncate">{[e.when, e.venue].filter(Boolean).join(" · ")}</div>
                {ticket?.source && <div className="text-[12px] text-emerald-400/90 mt-0.5">{t("tickets_at", { source: ticket.source })}</div>}
              </div>
              <ChevronRight className="w-4 h-4 text-gray-500 shrink-0 group-hover:text-gray-300" />
            </a>
          );
        })}
      </div>
      {events.length > 3 && (
        <button onClick={() => setAll(!all)} className="mt-3 mx-auto block h-9 px-5 rounded-full bg-white/[0.06] hover:bg-white/[0.1] text-[13px] text-gray-200">
          {all ? t("show_less_items") : `${t("show_more_items")} (${events.length - 3})`}
        </button>
      )}
    </section>
  );
}

type FeaturedData = { text: string; url: string; title: string; source?: string };

type SearchData = {
  results: Result[];
  total_results: number;
  took_ms: number;
  knowledge?: KnowledgePanelData | null;
  featured?: FeaturedData | null;
  has_more?: boolean;
  people_also_ask?: { question: string; answer: string; url: string; title: string }[];
  discussions?: Thread[];
  safety?: "safe" | "unsafe" | null;
  images_strip?: StripImage[];
  videos_strip?: StripVideo[];
  top_news?: NewsItem[];
  spellcheck?: { correction: string | null; originalQuery: string; isAutoCorrected: boolean } | null;
  backend_timings?: Record<string, unknown>;
  metasearch?: boolean;
};

interface ImageResult {
  url: string;
  alt: string;
  page_url: string;
  page_title: string;
  is_adult?: boolean;
}

interface VideoResult {
  url: string;
  title: string;
  thumbnail_url?: string;
  page_url: string;
  duration?: string;
  source?: string;
}

interface NewsResult {
  url: string;
  title: string;
  snippet: string;
  source: string;
  date: string;
}

interface DictionaryMeaning {
  partOfSpeech: string;
  definition: string;
  example?: string;
  synonyms?: string[];
}

interface DictionaryPanel {
  word: string;
  phonetic?: string;
  lang_code?: string;
  meanings: DictionaryMeaning[];
  etymology?: string;
}

interface KnowledgePanelData {
  title: string;
  url: string;
  description?: string;
  image_url?: string;
  facts?: Record<string, string[]>;
  subtitle?: string | null;
  lang?: string | null;
  images?: string[];
  human?: boolean;
  profiles?: { name: string; url: string }[];
  related?: { title: string; image?: string | null; year?: string | null; description?: string | null }[];
  related_kind?: "series" | "people" | "related" | "similar" | null;
  related_types?: string[];
  books?: { title: string; year?: number | null; cover: string }[];
  tiles?: Tile[];
  music?: boolean;
  listen?: { name: string; url: string }[];
  songs?: { title: string; album?: string | null; year?: string | null; cover?: string | null; url?: string | null }[];
  events?: { title?: string; start?: string; when?: string; venue?: string | null; city?: string | null; link?: string; tickets?: { source?: string; link?: string }[] }[];
}

type Tile = { kind: "photo" | "video" | "post"; src: string; source?: string | null; url?: string; title?: string; ar?: number | null;
  duration?: string | number | null; publisher?: string | null; date?: string | null; text?: string };

// Kagi-style URL rewrite rules from settings: one "from.host => to.host" per line.
// Only the host is replaced, the path stays, so reddit.com/r/x -> old.reddit.com/r/x.
function applyRedirects(url: string, rules?: string): string {
  if (!rules) return url;
  try {
    const u = new URL(url);
    const host = u.hostname.replace(/^www\./, "");
    for (const line of rules.split("\n")) {
      const [from, to] = line.split("=>").map(x => x?.trim().toLowerCase());
      if (!from || !to || !/^[a-z0-9.-]+$/.test(to)) continue;
      if (host === from || host.endsWith("." + from)) {
        u.hostname = to;
        return u.toString();
      }
    }
  } catch { }
  return url;
}

const FORUM_HOSTS = ["reddit.com", "stackoverflow.com", "superuser.com", "serverfault.com", "askubuntu.com", "quora.com",
  "eksisozluk.com", "eksisozluk1923.com", "technopat.net", "r10.net", "news.ycombinator.com", "forum.donanimhaber.com"];

function isDiscussion(url: string): boolean {
  try {
    const u = new URL(url);
    const host = u.hostname.replace(/^www\./, "");
    if (host === "github.com") return /\/(issues|discussions)\//.test(u.pathname);
    if (FORUM_HOSTS.some(h => host === h || host.endsWith("." + h)) || host.endsWith("stackexchange.com")) return true;
    return /^(forum|forums|community|discourse)\./.test(host);
  } catch {
    return false;
  }
}

function forumName(url: string): string {
  try {
    const u = new URL(url);
    const host = u.hostname.replace(/^www\./, "");
    if (host.endsWith("reddit.com")) {
      const m = u.pathname.match(/^\/r\/([^/]+)/);
      return m ? `r/${m[1]}` : "Reddit";
    }
    return host;
  } catch {
    return "";
  }
}

// Brave-style "Discussions": forum and Q&A threads from the results, in one place.
type Thread = { title: string; url: string; snippet?: string; forum?: string };

// Reddit threads (searched for every query) first, then forum pages from the results.
function DiscussionsBlock({ results, extra }: { results: Result[]; extra?: Thread[] }) {
  const { t } = useTranslation();
  const seen = new Set<string>();
  const threads: Thread[] = [...(extra || []), ...results.filter(r => isDiscussion(r.url))]
    .filter(r => { const k = r.url.replace(/[?#].*$/, "").replace(/\/$/, ""); if (seen.has(k)) return false; seen.add(k); return true; })
    .slice(0, 5);
  if (threads.length < 2) return null;
  return (
    <section className="max-w-2xl my-10 rounded-xl border border-white/[0.08]">
      <h3 className="px-5 pt-4 pb-2 text-[13px] font-medium text-gray-400">{t("discussions_title")}</h3>
      <ul className="divide-y divide-white/[0.05]">
        {threads.map(r => (
          <li key={r.url}>
            <a href={r.url} className="block px-5 py-3 group" rel="noopener">
              <span className="block text-[12px] text-gray-500">{r.forum || forumName(r.url)}</span>
              <span className="block text-[15px] text-blue-400 group-hover:underline truncate">{r.title}</span>
              {r.snippet && <span className="block text-[13px] text-gray-400 line-clamp-2 mt-0.5">{r.snippet}</span>}
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

// No summary for greetings or 1-2 letter queries ("sa", "hi"): there's nothing to summarise.
const NO_SUMMARY = new Set(["sa", "as", "selam", "merhaba", "slm", "mrb", "hi", "hello", "hey", "naber", "nbr", "test", "deneme"]);
const wantsSummary = (q: string) => !!q && q.replace(/[^\p{L}\p{N}]/gu, "").length >= 3 && !NO_SUMMARY.has(q.trim().toLowerCase());

const factKey = (label: string) => `kp_fact_${label.toLowerCase().replace(/\s+/g, "_")}`;
// Postgres JSONB doesn't keep key order, so the display order lives here.
const FACT_ORDER = ["Born", "Died", "Education", "Spouse", "Occupation", "Notable Works", "Political Party", "Children", "Siblings", "Grandchildren",
  // video games, films, books (Google shows these for a game)
  "Developer", "Series", "Publisher", "Release date", "Designer", "Genres", "Platforms"];
const orderedFacts = (facts?: Record<string, string[]>) =>
  (Object.entries(facts || {}) as [string, string[]][])
    .filter(([, v]) => Array.isArray(v) && v.length)
    .sort(([a], [b]) => (FACT_ORDER.indexOf(a) + 100) % 100 - (FACT_ORDER.indexOf(b) + 100) % 100);

// Top-of-page entity block (Google-style): name, short description, a strip of
// images and the key facts as cards. Only rendered when the data arrives with
// the results themselves, so it never pushes the page down afterwards.
// Portrait photos are cropped around the upper third, where the face is.
function topIfPortrait(img: HTMLImageElement) {
  if (img.naturalHeight > img.naturalWidth * 1.05) img.style.objectPosition = "center 22%";
}

function EntityHeader({ data, query }: { data: KnowledgePanelData; query: string }) {
  const { t } = useTranslation();
  // Pictures come with the search response (chosen on the server), so the
  // collage is complete in the first frame. A picture that fails to load is
  // replaced by the next spare instead of leaving a hole.
  const [failed, setFailed] = useState<Set<string>>(new Set());
  const { lang } = useTranslation();
  // Tiles from the server: photos (with their source), the entity's videos and posts.
  // No collage from the server (not enough different photos ready yet): no pictures here at
  // all, the photo stays in the side panel. Never one picture stretched across the row.
  const allTiles: Tile[] = data.tiles || [];
  const facts = orderedFacts(data.facts).slice(0, 4);
  const label = (k: string) => {
    const tr = t(factKey(k));
    return tr === factKey(k) ? k : tr;
  };
  // Without fact cards the photos take their place too (up to 9 tiles across the full width).
  const wide = facts.length === 0;
  // Fill the 2-row grid exactly: the big tile takes 2x2 cells, a portrait photo a whole
  // column (so its head stays in), the others one cell; spare small tiles grow into
  // full-height columns when there are not enough to fill the last column.
  const cols = wide ? 6 : 4;
  const usable = allTiles.filter((x, i, arr) => arr.findIndex(y => y.src === x.src) === i && !failed.has(x.src));
  const placed: { tile: Tile; tall: boolean }[] = [];
  let cells = 4;
  if (usable.length >= 3) {
    for (const tile of usable.slice(1)) {
      const tall = tile.kind === "photo" && !!tile.ar && tile.ar < 0.8;
      const need = tall ? 2 : 1;
      if (cells + need > cols * 2) continue;
      placed.push({ tile, tall });
      cells += need;
      if (cells === cols * 2) break;
    }
    // Not enough tiles for the last columns: make the last small ones full height.
    for (let i = placed.length - 1; i >= 0 && cells < cols * 2; i--) {
      if (!placed[i].tall) { placed[i].tall = true; cells += 1; }
    }
  }
  const tiles: Tile[] = usable.length >= 3 && cells === cols * 2 ? [usable[0], ...placed.map(p => p.tile)] : [];
  const tallSet = new Set(placed.filter(p => p.tall).map(p => p.tile.src));
  const imagesHref = `/search?q=${encodeURIComponent(query)}&tab=images`;

  return (
    <section className="mb-10">
      <h1 className="text-[28px] leading-tight font-semibold text-white">{data.title}</h1>
      {data.subtitle && <p className="text-[14px] text-gray-400 mt-1 first-letter:uppercase">{data.subtitle}</p>}
      {/* One block: photos and fact cards are 4px apart like the photos themselves, the
          two card rows are exactly as tall as the photo rows, only the outer corners are
          round. The cards sit above the side panel (same 480px column). */}
      <div className={clsx("mt-5 grid gap-1 grid-cols-1", !wide && "lg:grid-cols-[minmax(0,1fr)_480px]")}>
        {tiles.length > 0 && (
          <div aria-label={t("kp_more_images")}
            className={clsx("grid grid-flow-col-dense grid-rows-2 gap-1 rounded-2xl overflow-hidden h-[260px] bg-white/5",
              !wide && facts.length > 0 && "lg:rounded-r-none", wide ? "grid-cols-6" : "grid-cols-4")}>
            {tiles.map((tile, i) => {
              const big = i === 0;
              const external = tile.kind !== "photo" && tile.url;
              const body = (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={tile.src} alt="" loading="eager" decoding="async" draggable={false}
                    onError={() => setFailed(prev => new Set(prev).add(tile.src))}
                    // Portrait photos are cropped around the face; set before paint, nothing shifts.
                    onLoad={e => topIfPortrait(e.currentTarget)}
                    ref={img => { if (img?.complete) topIfPortrait(img); }}
                    className="absolute inset-0 w-full h-full object-cover" />
                  {tile.kind === "video" && (
                    <>
                      <span className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/10 to-transparent" />
                      {(tile.source || tile.publisher) && (
                        <span className="absolute top-2 left-2 max-w-[85%] truncate px-1.5 py-0.5 rounded bg-black/60 text-[11px] text-white">
                          {[tile.source, tile.publisher].filter(Boolean).join(" · ")}
                        </span>
                      )}
                      <span className="absolute bottom-2 left-2 right-2 flex items-end justify-between gap-2">
                        <span className="text-[12px] leading-snug text-white line-clamp-2">{tile.title}</span>
                        {fmtDuration(tile.duration) && <span className="shrink-0 px-1.5 py-0.5 rounded bg-black/70 text-[11px] text-white">▶ {fmtDuration(tile.duration)}</span>}
                      </span>
                    </>
                  )}
                  {tile.kind === "post" && (
                    <>
                      <span className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />
                      <span className="absolute top-2 left-2 px-1.5 py-0.5 rounded bg-black/60 text-[11px] text-white">{tile.source}</span>
                      <span className="absolute bottom-2 left-2 right-2 text-[12px] leading-snug text-white line-clamp-3">{tile.text}</span>
                    </>
                  )}
                  {big && tile.kind === "photo" && tile.source && (
                    <span className="absolute bottom-2 left-3 text-[11px] text-white/90 drop-shadow">{t("kp_source", { source: tile.source })}</span>
                  )}
                </>
              );
              const cls = clsx("relative block overflow-hidden bg-white/5", big && "col-span-2 row-span-2", tallSet.has(tile.src) && "row-span-2");
              return external
                ? <a key={tile.src} href={tile.url} target="_blank" rel="noopener noreferrer" className={cls}>{body}</a>
                : <Link key={tile.src} href={imagesHref} className={cls}>{body}</Link>;
            })}
          </div>
        )}
        {facts.length > 0 && tiles.length === 0 && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-1 rounded-2xl overflow-hidden lg:col-span-2">
            {facts.map(([k, v]) => (
              <div key={k} className="bg-white/[0.05] px-4 py-3 min-w-0 min-h-[96px] overflow-hidden">
                <div className="text-[12px] text-gray-400 mb-1.5">{label(k)}</div>
                <div className="text-[15px] leading-snug text-gray-100 line-clamp-3">{v.slice(0, 2).join(", ")}</div>
              </div>
            ))}
          </div>
        )}
        {facts.length > 0 && tiles.length > 0 && (
          <div className={clsx("grid grid-cols-2 grid-rows-2 gap-1 rounded-2xl overflow-hidden lg:h-[260px]", tiles.length > 0 && "lg:rounded-l-none")}>
            {facts.map(([k, v], i) => (
              <div key={k} className={clsx("bg-white/[0.05] px-4 py-3 min-w-0 min-h-[110px] overflow-hidden",
                facts.length === 1 && "col-span-2 row-span-2",
                facts.length === 2 && "row-span-2",
                facts.length === 3 && i === 2 && "col-span-2")}>
                <div className="text-[12px] text-gray-400 mb-1.5">{label(k)}</div>
                <div className="text-[15px] leading-snug text-gray-100 line-clamp-3">{v.slice(0, 2).join(", ")}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

// Featured snippet: a paragraph from a page that answers the question, then its source.
function FeaturedSnippet({ data, query }: { data: FeaturedData; query: string }) {
  const { t } = useTranslation();
  let host = "";
  try { host = new URL(data.url).hostname.replace(/^www\./, ""); } catch { }
  return (
    <section className="max-w-2xl mb-10 pb-8 border-b border-white/[0.07]">
      <p className="text-[16px] leading-[1.65] text-gray-100">
        <HighlightedText text={data.text} highlight={query} />
      </p>
      <a href={data.url} className="group mt-4 flex items-center gap-3" rel="noopener">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`${API.favicon}?url=${encodeURIComponent(host)}`} alt="" className="w-5 h-5 rounded" />
        <span className="min-w-0">
          <span className="block text-[12px] text-gray-400 truncate">{t("featured_from")} · {host}</span>
          <span className="block text-[17px] text-blue-400 group-hover:underline truncate">{data.title || host}</span>
        </span>
      </a>
    </section>
  );
}

// Knowledge Panel Component
// hideImage: the entity block above already shows the pictures, so the side
// panel only carries the "About" text and the facts (no repeated photo).
function KnowledgePanel({ data, hideImage = false, onMore }: { data: KnowledgePanelData | null; hideImage?: boolean; onMore?: () => void }) {
  const { t, isRtl } = useTranslation();
  const [openInNewTab, setOpenInNewTab] = useState(false);
  const [dataSaver, setDataSaver] = useState(false);

  useEffect(() => {
    const s = loadSettings();
    setOpenInNewTab(s.openInNewTab || false);
    setDataSaver(s.dataSaver || false);
  }, []);

  if (!data) return null;
  const facts = data.facts && typeof data.facts === 'object' ? data.facts : {};
  const factEntries = orderedFacts(facts);
  const factLabel = (k: string) => {
    const tr = t(factKey(k));
    return tr === factKey(k) ? k : tr;
  };

  return (
    <motion.div
      initial={{ opacity: 0, x: isRtl ? -20 : 20 }}
      animate={{ opacity: 1, x: 0 }}
      className={clsx("w-full lg:w-[480px] shrink-0", isRtl && "text-right")}
      dir={isRtl ? "rtl" : "ltr"}
    >
      <div className="bg-[#1a1a1a]/40 border border-white/10 rounded-3xl overflow-hidden shadow-2xl sticky top-32">
        {!dataSaver && !hideImage && data.image_url && (
          <div className="relative aspect-[11/10.4] w-full bg-[#1a1a1a] overflow-hidden">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={data.image_url}
              alt={data.title}
              className="w-full h-full object-cover transition-opacity duration-500 opacity-0"
              style={{ objectPosition: 'center 2.6%' }}
              onLoad={(e) => (e.currentTarget.classList.remove('opacity-0'))}
            />
            <div className="absolute inset-0 bg-white/5 animate-pulse" />
            <div className="absolute inset-x-0 bottom-0 h-32 bg-gradient-to-t from-[rgb(26,26,26)] via-[rgb(26,26,26)/0.8] to-transparent z-10" />
          </div>
        )}
        <div className="p-6 sm:p-8 relative pt-6">
          <h2 className="text-2xl sm:text-[28px] font-semibold text-white mb-3 tracking-tight leading-tight">{data.title}</h2>
          {(() => {
            if (!data.description) return null;

            // Smart Regex-based Truncation (Improved 4x)
            // 1. Normalize whitespace
            const cleanDesc = data.description.trim().replace(/\s+/g, ' ');

            const SOFT_LIMIT = 500;
            let text = cleanDesc;
            let isTruncated = false;

            if (text.length > SOFT_LIMIT) {
              // Try to find the last sentence end (., !, ?, or :) within the first 650 chars
              // but at least try to keep it around 500.
              const head = text.substring(0, 650);
              const sentenceMatch = head.match(/.*[.!?:]\s/);

              if (sentenceMatch && sentenceMatch[0].length >= 300) {
                text = sentenceMatch[0].trim();
                isTruncated = true;
              } else {
                // Fallback: trunc at word boundary
                const wordMatch = head.substring(0, SOFT_LIMIT).match(/.*?\s/g);
                if (wordMatch) {
                  text = head.substring(0, SOFT_LIMIT).match(/.*\s/)?.[0].trim() || head.substring(0, SOFT_LIMIT);
                  isTruncated = true;
                }
              }
            }

            return (
              <p className="text-[#bdc1c6] text-[14px] leading-relaxed mb-5 font-normal max-h-[260px] overflow-y-auto pr-1" style={{ scrollbarWidth: 'thin', scrollbarColor: '#3c4043 transparent' }}>
                {text}
                {isTruncated && (
                  <a href={data.url} target={openInNewTab ? "_blank" : "_self"} rel="noopener noreferrer" className="text-blue-400 hover:text-blue-300 ml-1 font-bold underline-offset-4 hover:underline">
                    {t("read_more")}
                  </a>
                )}
              </p>
            );
          })()}

          {factEntries.length > 0 && (
            <div className="border-t border-white/10 pt-4 mb-4">
              <h3 className="text-[10px] font-bold uppercase tracking-[0.2em] text-gray-500 mb-3">{t("quick_facts")}</h3>
              <div className="divide-y divide-white/5">
                {factEntries
                  .map(([label, values]) => (
                    <div key={label} className="flex flex-col sm:flex-row gap-1 sm:gap-3 py-3 items-baseline">
                      <span className="text-[12px] text-gray-500 font-bold sm:font-medium shrink-0 w-full sm:w-[110px] uppercase sm:normal-case tracking-wider sm:tracking-normal">{factLabel(label)}</span>
                      <div className="flex flex-wrap gap-x-1.5 gap-y-1 text-[13px] text-[#dadce0] font-normal leading-snug">
                        {values.map((v, i) => {
                          const isDate = /\d{4}/.test(v) && !/[a-zA-ZçğıöşüÇĞİÖŞÜ]{3,}\s*\(/.test(v) ? /^\d{1,2}?\s?\S*\s?\d{4}/.test(v) || /^\d{4}/.test(v) : false;
                          return (
                            <span key={i}>
                              {isDate ? (
                                <span className="text-[#dadce0]">{v}</span>
                              ) : (
                                <a
                                  href={`/search?q=${encodeURIComponent(v)}`}
                                  className="text-blue-400 hover:text-blue-300 transition-colors"
                                >
                                  {v}
                                </a>
                              )}
                              {i < values.length - 1 && <span className="text-gray-600">,</span>}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {data.music && data.listen && data.listen.length > 0 && (
            <div className="border-t border-white/10 pt-4 mb-4">
              <h3 className="text-[13px] text-gray-400 mb-3">{t("kp_listen")}</h3>
              <div className="flex flex-wrap gap-2">
                {data.listen.map(p => (
                  <a key={p.url} href={p.url} target="_blank" rel="noopener noreferrer" className="w-[76px] flex flex-col items-center gap-1.5 group">
                    <span className="w-11 h-11 rounded-full bg-white/[0.06] border border-white/10 flex items-center justify-center group-hover:bg-white/10 transition-colors">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={`${API.favicon}?url=${encodeURIComponent(p.url)}`} alt="" className="w-5 h-5 rounded-sm" />
                    </span>
                    <span className="w-full text-center text-[12px] leading-tight text-gray-300">{p.name}</span>
                  </a>
                ))}
              </div>
            </div>
          )}

          {data.human && data.profiles && data.profiles.length > 0 && (
            <div className="border-t border-white/10 pt-4 mb-4">
              <h3 className="text-[13px] text-gray-400 mb-3">{t("kp_profiles")}</h3>
              <div className="flex flex-wrap gap-2">
                {data.profiles.map(p => (
                  <a key={p.url} href={p.url} target="_blank" rel="noopener noreferrer"
                    className="w-[68px] flex flex-col items-center gap-1.5 group">
                    <span className="w-11 h-11 rounded-full bg-white/[0.06] border border-white/10 flex items-center justify-center group-hover:bg-white/10 transition-colors">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={`${API.favicon}?url=${encodeURIComponent(p.url)}`} alt="" className="w-5 h-5 rounded-sm" />
                    </span>
                    <span className="w-full text-center text-[12px] text-gray-300 truncate">{p.name}</span>
                  </a>
                ))}
              </div>
            </div>
          )}

          {data.related && data.related.length > 0 && (
            <div className="border-t border-white/10 pt-4 mb-4">
              <h3 className="text-[13px] text-gray-400 mb-3">
                {t(data.related_kind === "series" ? "kp_related_series" : data.related_kind === "people" ? "kp_related_people"
                  : data.related_kind === "similar" ? ((data.related_types || []).some(x => ["Q7889", "Q21125433"].includes(x)) ? "kp_related_games"
                    : (data.related_types || []).some(x => ["Q11424", "Q24862", "Q506240"].includes(x)) ? "kp_related_films" : "kp_related_similar")
                  : "kp_related")}
              </h3>
              <div className="grid grid-cols-4 gap-3">
                {data.related.slice(0, 4).map(r => (
                  <a key={r.title} href={`/search?q=${encodeURIComponent(r.title)}`} className="group min-w-0" title={r.title}>
                    <div className="aspect-[3/4] rounded-xl overflow-hidden bg-white/[0.05]">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      {r.image && <img src={r.image} alt="" loading="lazy" className="w-full h-full object-cover" style={{ objectPosition: "center 22%" }} />}
                    </div>
                    <div className="mt-1.5 text-[12px] text-gray-200 truncate group-hover:underline">{r.title}</div>
                    {r.year && <div className="text-[11px] text-gray-500">{r.year}</div>}
                  </a>
                ))}
              </div>
              {onMore && data.related.length > 4 && (
                <button onClick={onMore}
                  className="mt-4 w-full h-9 rounded-full bg-white/[0.06] hover:bg-white/[0.1] text-[13px] text-gray-200 inline-flex items-center justify-center gap-1">
                  {t("show_more_items")} <ChevronRight className="w-4 h-4" />
                </button>
              )}
            </div>
          )}

          <div className="border-t border-white/10 pt-4 flex justify-end">
            <a
              href={data.url}
              target={openInNewTab ? "_blank" : "_self"}
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-blue-400 hover:text-blue-300 font-medium transition-colors"
            >
              {t("wikipedia")}
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </div>
    </motion.div>
  );
}

// Helper component for highlighting text ("fosforlu" effect)
function HighlightedText({ text, highlight }: { text: string; highlight: string }) {
  if (!highlight.trim()) return <>{text}</>;

  const terms = highlight.trim().split(/\s+/).filter(w => w.length > 2).map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  if (terms.length === 0) return <>{text}</>;

  const regex = new RegExp(`(${terms.join('|')})`, 'gi');
  const parts = text.split(regex);

  return (
    <>
      {parts.map((part, i) =>
        regex.test(part) ? (
          <strong key={i} className="font-bold text-white bg-white/5 py-0.5 px-1 rounded-sm">
            {part}
          </strong>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </>
  );
}

// Normalize URL for consistent cache key
function normalizeUrl(url: string): string {
  try {
    const u = new URL(url);
    return u.origin.replace(/\/$/, '').toLowerCase();
  } catch {
    return url.toLowerCase();
  }
}

// Removed race mechanism - using backend API directly

// Safely parse root domain / clean hostname from URL
function safeGetCleanHostname(url: string): string {
  try {
    const host = new URL(url).hostname.replace(/^www\./i, '');
    return host;
  } catch {
    try {
      const hostname = (url.split('/')[2] || url).split(/[›\s]/)[0];
      return hostname.replace(/^www\./i, '');
    } catch {
      return url.replace(/^www\./i, '');
    }
  }
}

// Safely parse raw hostname from URL
function safeGetHostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    try {
      const hostname = url.split('/')[2] || url;
      return hostname.split(/[›\s]/)[0];
    } catch {
      return url;
    }
  }
}

// Safely parse origin from URL
function safeGetOrigin(url: string): string {
  try {
    return new URL(url).origin;
  } catch {
    try {
      const raw = url.split('/')[2] || url;
      const hostname = raw.split(/[›\s]/)[0];
      return `https://${hostname}`;
    } catch {
      return "https://";
    }
  }
}

// Favicon component — tüm yük backend /api/favicon üzerinde
function SearchFavicon({ pageUrl, dbFaviconUrl, onColorFound, onStatusChange }: {
  pageUrl: string,
  dbFaviconUrl?: string,
  onColorFound?: (color: string | null) => void,
  onStatusChange?: (failed: boolean) => void
}) {
  const cleanHostname = safeGetCleanHostname(pageUrl);
  // One icon URL per host (not per page): the browser cache then serves every
  // result from the same site, across searches, without a request.
  const getSanitizedSrc = (rawSrc?: string) => {
    if (!rawSrc || rawSrc.startsWith("http://") || rawSrc.startsWith("https://")) {
      return `${API.favicon}?url=${encodeURIComponent(cleanHostname || pageUrl)}`;
    }
    return rawSrc;
  };
  const [src, setSrc] = useState(getSanitizedSrc(dbFaviconUrl));
  const [isFailed, setIsFailed] = useState(false);

  useEffect(() => {
    setSrc(getSanitizedSrc(dbFaviconUrl));
    setIsFailed(false);
  }, [pageUrl, dbFaviconUrl]);

  useEffect(() => {
    const normalizedUrl = cleanHostname || normalizeUrl(pageUrl);
    const colorKey = `favicon_color_${normalizedUrl}`;
    let cancelled = false;

    try {
      const cachedColor = localStorage.getItem(colorKey);
      if (cachedColor) {
        onColorFound?.(cachedColor);
        return;
      }
    } catch { }

    fetch(`${API.faviconColor}?url=${encodeURIComponent(normalizedUrl)}`)
      .then(async res => {
        if (!res.ok) return null;
        const text = await res.text();
        try {
          return JSON.parse(text);
        } catch {
          return null;
        }
      })
      .then(data => {
        if (cancelled || !data) return;
        if (data.color) {
          onColorFound?.(data.color);
          try { localStorage.setItem(colorKey, data.color); } catch { }
        }
      })
      .catch(() => { });

    return () => { cancelled = true; };
  }, [pageUrl, onColorFound]);

  const handleError = () => {
    setIsFailed(true);
    onStatusChange?.(true);
  };

  useEffect(() => {
    onStatusChange?.(false);
  }, [pageUrl, onStatusChange]);

  if (isFailed || !src) {
    return (
      <span className="text-[10px] font-bold text-gray-400 uppercase flex items-center justify-center w-4 h-4">
        {cleanHostname.charAt(0)}
      </span>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt=""
      className="w-4 h-4 object-contain"
      onError={handleError}
    />
  );
}

// Format breadcrumb from URL
function formatBreadcrumb(url: string): string {
  try {
    const urlObj = new URL(url);
    const hostname = urlObj.hostname.replace('www.', '');
    const path = urlObj.pathname;

    if (path === '/' || path === '') {
      return hostname;
    }

    // Split path into segments
    const segments = path.split('/').filter(s => s);

    // Process each segment
    const processedSegments = segments.map(segment => {
      // If segment is too long, truncate it
      if (segment.length > 15) {
        return '...';
      }
      return segment;
    });

    // Join with " > " separator
    return `${hostname} > ${processedSegments.join(' > ')}`;
  } catch {
    return url;
  }
}

// Result card component
function ResultCard({ result, query }: { result: Result, query: string }) {
  const { t, isRtl, lang } = useTranslation();
  const hostname = safeGetHostname(result.url).replace('www.', '');
  const breadcrumb = formatBreadcrumb(result.url);

  const [visitCount, setVisitCount] = useState(0);
  const [cardColor, setCardColor] = useState<string | null>(null);
  const [isIconFailed, setIsIconFailed] = useState(false);
  const [openInNewTab, setOpenInNewTab] = useState(false);
  const [settings, setSettings] = useState<UserSettings | null>(null);

  // Yeni Özellikler için State'ler
  const [ranking, setRanking] = useState<'normal' | 'blocked' | 'downvoted' | 'shielded' | 'pinned' | 'upvoted'>('shielded');
  const [showShieldMenu, setShowShieldMenu] = useState(false);
  const [showDotMenu, setShowDotMenu] = useState(false);
  const [quickSummary, setQuickSummary] = useState<string | null>(null);
  const [isSummarizing, setIsSummarizing] = useState(false);
  const [isHidden, setIsHidden] = useState(false);

  useEffect(() => {
    const s = loadSettings();
    setSettings(s);
    setOpenInNewTab(s.openInNewTab || false);
    try {
      const history = JSON.parse(localStorage.getItem("rover_click_history") || "{}");
      const threeDaysAgo = Date.now() - (3 * 24 * 60 * 60 * 1000);
      const clicks = Array.isArray(history[result.url]) ? history[result.url] : [];
      const validClicks = clicks.filter((t: number) => t > threeDaysAgo);
      setVisitCount(validClicks.length);
    } catch { }

    // Yükleme sırasında Blocked listesini kontrol et
    const blockedList = JSON.parse(localStorage.getItem("rover_blocked_sites") || "[]");
    if (blockedList.includes(hostname)) {
      setIsHidden(true);
    }

    // Ranking verisini yükle
    const savedRanking = localStorage.getItem(`rover_ranking_${hostname}`);
    if (savedRanking) setRanking(savedRanking as 'normal' | 'blocked' | 'downvoted' | 'shielded' | 'pinned' | 'upvoted');
  }, [result.url, hostname]);

  const updateRanking = (newRank: string) => {
    setRanking(newRank as 'normal' | 'blocked' | 'downvoted' | 'shielded' | 'pinned' | 'upvoted');
    localStorage.setItem(`rover_ranking_${hostname}`, newRank);
    window.dispatchEvent(new CustomEvent('roverRankingUpdated', { detail: { hostname, ranking: newRank } }));

    if (newRank === 'blocked') {
      setIsHidden(true);
      const blockedList = JSON.parse(localStorage.getItem("rover_blocked_sites") || "[]");
      if (!blockedList.includes(hostname)) {
        blockedList.push(hostname);
        localStorage.setItem("rover_blocked_sites", JSON.stringify(blockedList));
      }
    }
  };

  useEffect(() => {
    const handleSync = (e: Event) => {
      const customEvent = e as CustomEvent<{ hostname: string, ranking: 'normal' | 'blocked' | 'downvoted' | 'shielded' | 'pinned' | 'upvoted' }>;
      if (customEvent.detail?.hostname === hostname) {
        setRanking(customEvent.detail.ranking);
        if (customEvent.detail.ranking === 'blocked') setIsHidden(true);
      }
    };
    window.addEventListener('roverRankingUpdated', handleSync);
    return () => window.removeEventListener('roverRankingUpdated', handleSync);
  }, [hostname]);

  const [siteAttributes, setSiteAttributes] = useState({
    language: 'Analyzing...',
    date: 'Analyzing...',
    ads: 'Analyzing...',
    adsColor: 'text-gray-500',
    speed: 'Analyzing...',
    https: result.url.startsWith('https://')
  });

  const [hasFetchedAttributes, setHasFetchedAttributes] = useState(false);
  const [hasReportedAi, setHasReportedAi] = useState(false);
  const [reportCount, setReportCount] = useState(0);

  useEffect(() => {
    setHasReportedAi(localStorage.getItem(`rover_ai_report_${result.url}`) === 'true');
  }, [result.url]);

  const handleAiReport = async () => {
    const newAction = hasReportedAi ? 'undo' : 'report';
    setHasReportedAi(!hasReportedAi);
    setReportCount(prev => hasReportedAi ? Math.max(0, prev - 1) : prev + 1);

    if (newAction === 'report') {
      localStorage.setItem(`rover_ai_report_${result.url}`, 'true');
    } else {
      localStorage.removeItem(`rover_ai_report_${result.url}`);
    }

    try {
      await fetch('/api/ai-report', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: result.url, action: newAction })
      });
    } catch (e) {
      console.error("Failed to report AI:", e);
    }
  };

  useEffect(() => {
    if (showShieldMenu && !hasFetchedAttributes) {
      const fetchRealData = async () => {
        console.log("Shield Menu: Starting to fetch data for URL:", result.url);
        try {
          const reqUrl = `/shield?url=${encodeURIComponent(result.url)}`;
          console.log("Shield Menu: Sending request to:", reqUrl);

          const res = await fetch(reqUrl);
          console.log("Shield Menu: Received response status:", res.status, res.statusText);

          if (res.ok) {
            const data = await res.json();
            console.log("Shield Menu: Successfully parsed JSON data:", data);
            setSiteAttributes({
              language: data.language || 'Unknown',
              date: data.date || 'Data unavailable',
              ads: data.ads || 'None detected',
              adsColor: data.ads?.includes('None') ? 'text-green-500' : 'text-yellow-500',
              speed: data.speed || 'Unknown',
              https: data.https
            });
          } else {
            const errorText = await res.text();
            console.error("Shield Menu: API returned error status. Body:", errorText);
            setSiteAttributes(prev => ({
              ...prev,
              language: 'Unknown',
              date: 'Unavailable',
              ads: 'Unavailable',
              speed: 'Unavailable'
            }));
          }

          try {
            const countRes = await fetch(`/api/ai-report?url=${encodeURIComponent(result.url)}`);
            if (countRes.ok) {
              const countData = await countRes.json();
              setReportCount(countData.report_count || 0);
            }
          } catch (e) {
            console.error("Shield Menu: Failed to fetch report count", e);
          }
        } catch (error) {
          console.error("Shield Menu: Network or Fetch exception occurred:", error);
          setSiteAttributes(prev => ({
            ...prev,
            language: 'Error',
            date: 'Error',
            ads: 'Error',
            speed: 'Error'
          }));
        } finally {
          setHasFetchedAttributes(true);
        }
      };
      fetchRealData();
    }
  }, [showShieldMenu, hasFetchedAttributes, result.url]);

  const handleQuickSummary = async () => {
    setShowDotMenu(false);
    if (quickSummary) return; // zaten varsa tekrar etme
    setIsSummarizing(true);
    setQuickSummary("");
    try {
      const qUrl = encodeURIComponent(`Briefly summarize the main purpose of this website in 2-3 sentences based on its URL: ${result.url}`);
      const res = await fetch(`${API.ai}?q=${qUrl}`);

      if (!res.ok) throw new Error("Failed");
      const reader = res.body?.getReader();
      if (!reader) throw new Error("No reader");

      const decoder = new TextDecoder();
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        setQuickSummary(prev => (prev || "") + chunk);
      }
    } catch {
      setQuickSummary("Özet çıkarılırken bir hata oluştu veya site analiz edilemedi.");
    }
    setIsSummarizing(false);
  };

  const [prefetched, setPrefetched] = useState(false);

  if (isHidden) return null;

  const trackClick = () => {
    try {
      const history = JSON.parse(localStorage.getItem("rover_click_history") || "{}");
      const now = Date.now();
      const threeDaysAgo = now - (3 * 24 * 60 * 60 * 1000);

      const clicks = Array.isArray(history[result.url]) ? history[result.url] : [];
      const validClicks = clicks.filter((t: number) => t > threeDaysAgo);
      validClicks.push(now);

      history[result.url] = validClicks;
      localStorage.setItem("rover_click_history", JSON.stringify(history));
      setVisitCount(validClicks.length);

      let region = "global";
      const raw = localStorage.getItem("rover_settings");
      if (raw) region = JSON.parse(raw).region || "global";

      fetch("/api/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: query, url: result.url, region: region, type: "click" })
      }).catch(() => console.error("Track failed"));
    } catch { }
  };

  const handleMouseEnter = () => {
    if (settings?.prefetchLinks !== false && !prefetched) {
      setPrefetched(true);

      console.log("[Prefetch] " + result.url);

      const link = document.createElement("link");
      link.rel = "prefetch";
      link.href = result.url;
      document.head.appendChild(link);
    }
  };

  const sSnippet = settings?.snippetStyle;
  const sFavicon = settings?.faviconStyle;
  const sUrl = settings?.urlStyle;
  const sLink = settings?.linkUnderlineStyle;
  const sSep = settings?.resultSeparatorStyle;

  return (
    <motion.div
      onMouseEnter={handleMouseEnter}
      className={clsx(
        "group max-w-2xl search-result-item pb-8 mx-4 sm:mx-0 relative",
        // Desktop'ta ayara göre göster
        sSep === "line" && "md:border-b-[2px] md:border-[#3d3d3d] md:mb-8",
        sSep === "hidden" && "md:border-none",
        sSep === "box" && "md:bg-white/5 md:border md:border-white/10 md:p-5 md:rounded-2xl md:mb-8"
      )}
    >
      <div className={clsx("flex flex-col lg:flex-row gap-8 lg:gap-14", isRtl && "flex-row-reverse")}>
        <div className={clsx("flex-1 min-w-0", isRtl && "text-right")}>
          <div className="flex items-center justify-between mb-2 relative group/header">
            <div className="flex items-center gap-3">
              {sFavicon !== "hide" && (
                <div
                  className={clsx("shortcut-container rounded-lg flex items-center justify-center overflow-hidden border border-white/5 shrink-0",
                    sFavicon === "large" ? "h-10 w-10" : "h-7 w-7"
                  )}
                  style={{
                    backgroundColor: (cardColor && isIconFailed) ? `color-mix(in srgb, ${cardColor}, transparent calc(100% - var(--shortcut-opacity)))` : 'rgba(128, 128, 128, 0.05)'
                  } as React.CSSProperties}
                >
                  <SearchFavicon pageUrl={result.url} dbFaviconUrl={result.favicon || undefined} onColorFound={setCardColor} onStatusChange={setIsIconFailed} />
                </div>
              )}
              <div className="flex flex-col overflow-hidden">
                <span className="text-sm font-medium text-[#dadce0] leading-none mb-1 truncate">{hostname}</span>
                {sUrl !== "hide" && (
                  <span className="text-[11px] text-gray-500 truncate max-w-xs md:max-w-md">
                    {sUrl === "full" ? result.url : breadcrumb}
                  </span>
                )}
              </div>
            </div>

            <div className="hidden sm:flex items-center gap-1 opacity-0 group-hover/header:opacity-100 transition-opacity">
              {settings?.anonymousViewPosition === 'header' && (
                <a
                  href={`/anonymous?url=${encodeURIComponent(result.url)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={t("anonymous_view")}
                  className="p-1.5 text-indigo-400 hover:text-indigo-300 rounded-md hover:bg-indigo-500/10 transition-colors"
                >
                  <EyeOff className="w-4 h-4" />
                </a>
              )}
              <a
                href={`/translate?url=${encodeURIComponent(result.url)}`}
                target="_blank"
                rel="noopener noreferrer"
                title="Sayfayı Çevir"
                className="p-1.5 text-gray-400 hover:text-white rounded-md hover:bg-white/10 transition-colors"
              >
                <Languages className="w-4 h-4" />
              </a>

              <div className="relative">
                <button
                  onClick={() => setShowShieldMenu(!showShieldMenu)}
                  title="Site Bilgisi"
                  className={clsx(
                    "p-1.5 rounded-md transition-colors",
                    ranking === 'pinned' ? "text-yellow-400 hover:bg-yellow-400/10" :
                      ranking === 'blocked' ? "text-red-400 hover:bg-red-400/10" :
                        ranking === 'downvoted' ? "text-orange-400 hover:bg-orange-400/10" :
                          ranking === 'upvoted' ? "text-blue-400 hover:bg-blue-400/10" :
                            "text-gray-400 hover:text-white hover:bg-white/10"
                  )}
                >
                  {ranking === 'pinned' ? <Pin className="w-4 h-4" /> :
                    ranking === 'blocked' ? <ShieldBan className="w-4 h-4" /> :
                      ranking === 'downvoted' ? <ArrowDownCircle className="w-4 h-4" /> :
                        ranking === 'upvoted' ? <ArrowUpCircle className="w-4 h-4" /> :
                          <Shield className="w-4 h-4" />}
                </button>
                {showShieldMenu && (
                  <div className="absolute top-full right-0 mt-2 w-80 bg-[#1e1e1e] border border-white/10 rounded-xl shadow-2xl z-50 overflow-hidden text-left" onMouseLeave={() => setShowShieldMenu(false)}>
                    <div className="p-4 flex items-center justify-between" style={{ backgroundColor: cardColor || '#3b82f6' }}>
                      <div className="flex items-center gap-2 pr-4">
                        <span className="text-white font-semibold mix-blend-difference line-clamp-1">{result.title}</span>
                      </div>
                      <button onClick={() => setShowShieldMenu(false)} className="text-white/70 hover:text-white mix-blend-difference shrink-0">
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                    <div className="p-4 bg-[#252525] flex items-center gap-2 border-b border-white/5">
                      <Globe className="w-4 h-4 text-gray-400 shrink-0" />
                      <span className="text-xs text-gray-300 truncate">{hostname}</span>
                    </div>
                    <div className="p-4">
                      <div className="mb-5 pb-5 border-b border-white/5">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs font-semibold text-gray-300">{t('shield_about_result')}</span>
                          <div title={t('shield_info_tooltip')} className="inline-flex cursor-default">
                            <Info className="w-3.5 h-3.5 text-gray-500" />
                          </div>
                        </div>
                        <p className="text-xs text-gray-400 leading-relaxed">
                          {result.snippet ? result.snippet : t('shield_no_desc')}
                        </p>
                      </div>

                      <div className="mb-4">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs font-semibold text-gray-300">{t('shield_personal_ranking')}</span>
                        </div>
                        <div className="flex bg-[#1a1a1a] rounded-lg border border-white/5 overflow-hidden">
                          <button onClick={() => updateRanking('blocked')} className={clsx("flex-1 py-1.5 flex justify-center hover:bg-white/5 border-r border-white/5 transition-colors", ranking === 'blocked' ? "text-red-400" : "text-gray-400")}>
                            <ShieldBan className="w-4 h-4" />
                          </button>
                          <button onClick={() => updateRanking('downvoted')} className={clsx("flex-1 py-1.5 flex justify-center hover:bg-white/5 border-r border-white/5 transition-colors", ranking === 'downvoted' ? "text-orange-400" : "text-gray-400")}>
                            <ArrowDownCircle className="w-4 h-4" />
                          </button>
                          <button onClick={() => updateRanking('shielded')} className={clsx("flex-1 py-1.5 flex justify-center hover:bg-white/5 border-r border-white/5 transition-colors", ranking === 'shielded' ? "text-white" : "text-gray-400")}>
                            <Shield className="w-4 h-4" />
                          </button>
                          <button onClick={() => updateRanking('upvoted')} className={clsx("flex-1 py-1.5 flex justify-center hover:bg-white/5 border-r border-white/5 transition-colors", ranking === 'upvoted' ? "text-blue-400" : "text-gray-400")}>
                            <ArrowUpCircle className="w-4 h-4" />
                          </button>
                          <button onClick={() => updateRanking('pinned')} className={clsx("flex-1 py-1.5 flex justify-center hover:bg-white/5 transition-colors", ranking === 'pinned' ? "text-yellow-400" : "text-gray-400")}>
                            <Pin className="w-4 h-4" />
                          </button>
                        </div>
                      </div>

                      <div className="mb-4 pb-4 border-b border-white/5">
                        <span className="text-xs text-gray-300 block mb-3 font-medium">
                          {t('shield_report_ai')}
                        </span>
                        <div className="flex items-center gap-3">
                          <button
                            onClick={handleAiReport}
                            className={clsx(
                              "px-4 py-1.5 border rounded-full text-xs font-medium transition-all",
                              hasReportedAi
                                ? "bg-red-500/10 border-red-500/30 text-red-400 hover:bg-red-500/20"
                                : "border-white/20 text-gray-300 hover:bg-white/5"
                            )}
                          >
                            {hasReportedAi ? t('shield_undo_report_btn') : t('shield_report_btn')}
                          </button>
                          {reportCount > 0 && (
                            <span className="text-[10px] text-gray-500 font-medium">
                              {reportCount > 1
                                ? t('shield_users_reported').replace('{count}', reportCount.toString())
                                : t('shield_user_reported').replace('{count}', reportCount.toString())}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="space-y-3">
                        <div className="flex items-start gap-3">
                          <LayoutDashboard className="w-4 h-4 text-gray-500 mt-0.5" />
                          <div className="flex flex-col">
                            <span className="text-[11px] text-gray-500">Ads/Trackers</span>
                            <span className={`text-xs font-semibold ${siteAttributes.adsColor}`}>{siteAttributes.ads}</span>
                          </div>
                        </div>
                        <div className="flex items-start gap-3">
                          <Lock className="w-4 h-4 text-gray-500 mt-0.5" />
                          <div className="flex flex-col">
                            <span className="text-[11px] text-gray-500">Website Connection</span>
                            <span className="text-xs text-gray-300">This site uses <span className={siteAttributes.https ? "text-green-500 font-semibold" : "text-yellow-500 font-semibold"}>{siteAttributes.https ? 'https' : 'http'}</span></span>
                          </div>
                        </div>
                        <div className="flex items-start gap-3">
                          <Globe className="w-4 h-4 text-gray-500 mt-0.5" />
                          <div className="flex flex-col">
                            <span className="text-[11px] text-gray-500">Domain Registration Date</span>
                            <span className="text-xs text-gray-300">{siteAttributes.date}</span>
                          </div>
                        </div>
                        <div className="flex items-start gap-3">
                          <Languages className="w-4 h-4 text-gray-500 mt-0.5" />
                          <div className="flex flex-col">
                            <span className="text-[11px] text-gray-500">Website Language</span>
                            <span className="text-xs text-gray-300">{siteAttributes.language}</span>
                          </div>
                        </div>
                        <div className="flex items-start gap-3">
                          <Zap className="w-4 h-4 text-gray-500 mt-0.5" />
                          <div className="flex flex-col">
                            <span className="text-[11px] text-gray-500">Website Speed</span>
                            <span className="text-xs text-gray-300">{siteAttributes.speed}</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="relative">
                <button
                  onClick={() => setShowDotMenu(!showDotMenu)}
                  className="p-1.5 text-gray-400 hover:text-white rounded-md hover:bg-white/10 transition-colors"
                >
                  <MoreVertical className="w-4 h-4" />
                </button>
                {showDotMenu && (
                  <div className="absolute top-full right-0 mt-2 w-64 bg-[#1e1e1e] border border-white/10 rounded-xl shadow-2xl z-50 overflow-hidden text-left py-2" onMouseLeave={() => setShowDotMenu(false)}>
                    <a href={`/search?q=site:${hostname}`} className="px-4 py-2 text-sm text-gray-300 hover:bg-white/5 hover:text-white flex items-center gap-2">
                      {t('more_results_from_site')}
                    </a>
                    <button onClick={() => { updateRanking('blocked'); setIsHidden(true); }} className="w-full text-left px-4 py-2 text-sm text-gray-300 hover:bg-white/5 hover:text-white flex items-center gap-2">
                      {t('remove_results_from_site')}
                    </button>
                    <a href={`https://web.archive.org/web/*/${result.url}`} target="_blank" rel="noopener noreferrer" className="px-4 py-2 text-sm text-gray-300 hover:bg-white/5 hover:text-white flex items-center gap-2">
                      {t('open_in_web_archive')}
                    </a>
                    <div className="my-2 border-t border-white/5"></div>
                    <button onClick={handleQuickSummary} className="w-full text-left px-4 py-2 text-sm text-gray-300 hover:bg-white/5 hover:text-white flex items-center gap-2">
                      {t('quick_summary')}
                    </button>
                    <a href={`/search?q=${encodeURIComponent('Summarize the page: ' + result.url)}&tab=ai`} className="w-full text-left px-4 py-2 text-sm text-gray-300 hover:bg-white/5 hover:text-white flex items-center gap-2">
                      {t('continue_in_assistant')}
                    </a>
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className={clsx(result.thumbnail && !result.video && "flex gap-4 items-start")}>
          <div className="min-w-0 flex-1">
          <div className="flex items-center flex-wrap gap-3 mb-2">
            <a
              href={applyRedirects(result.url, settings?.urlRedirects)}
              target={openInNewTab ? "_blank" : "_self"}
              rel="noopener noreferrer"
              onClick={trackClick}
            >
              <h3 className={clsx(
                "text-[20px] font-medium text-blue-400 group-hover:text-blue-300 transition-colors leading-tight",
                sLink === "always" && "underline",
                sLink === "hover" && "group-hover:underline"
              )}>
                {result.title.length > 57 ? result.title.slice(0, 57) + "..." : result.title}
              </h3>
            </a>
            {visitCount >= 3 && (
              <span className="px-2 py-0.5 bg-blue-500/10 text-blue-400 border border-blue-500/20 rounded-md text-[10px] font-bold uppercase tracking-widest flex items-center shrink-0">
                {t("frequently_visited") !== "frequently_visited" ? t("frequently_visited") : "Sık Ziyaret Ediyorsunuz"}
              </span>
            )}
          </div>

          {(() => {
            const snippet = sSnippet !== "title_only" && result.snippet ? (
              <p className={clsx("text-sm text-gray-300 leading-relaxed", sSnippet === "normal" && "line-clamp-3")}>
                <HighlightedText text={result.snippet} highlight={query} />
              </p>
            ) : null;
            const v = result.video;
            if (v && result.thumbnail) {
              // Video result (Google-style): source line, cover with duration on the left, text on the right.
              const meta2 = [fmtViews(v.views, lang) && `${fmtViews(v.views, lang)} ${t("views_short")}`, ago(v.date, lang)].filter(Boolean).join(" · ");
              return (
                <div className="mt-2">
                  <div className="text-[12px] text-gray-400 mb-2 truncate">
                    {[v.platform, v.publisher].filter(Boolean).join(" · ")}{meta2 && <span className="text-gray-500"> — {meta2}</span>}
                  </div>
                  <div className="flex gap-4 items-start">
                    <a href={applyRedirects(result.url, settings?.urlRedirects)} target={openInNewTab ? "_blank" : "_self"} rel="noopener noreferrer" onClick={trackClick}
                      className="relative w-[150px] sm:w-[168px] aspect-video shrink-0 rounded-xl overflow-hidden bg-white/[0.05]">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={result.thumbnail} alt="" loading="lazy" className="w-full h-full object-cover" />
                      {fmtDuration(v.duration) && <span className="absolute bottom-1.5 left-1.5 px-1.5 py-0.5 rounded bg-black/80 text-[11px] font-medium text-white">{fmtDuration(v.duration)}</span>}
                    </a>
                    <div className="min-w-0 flex-1">{snippet}</div>
                  </div>
                </div>
              );
            }
            return snippet ? <div className="mt-2.5">{snippet}</div> : null;
          })()}
          </div>
          {result.thumbnail && !result.video && (
            // A real picture of the page (never a logo), level with the title. It comes inside
            // the response as a small ready-made image, so it shows with the result.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={result.thumbnail} alt="" className="w-[92px] h-[92px] mt-1 shrink-0 rounded-xl object-cover bg-white/[0.05]"
              onError={e => { e.currentTarget.style.display = "none"; }} />
          )}
          </div>

          {result.sections && result.sections.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {result.sections.map(sec => (
                <a key={sec.anchor} href={`${result.url.split("#")[0]}#${sec.anchor}`} target={openInNewTab ? "_blank" : "_self"} rel="noopener noreferrer"
                  className="h-8 max-w-[220px] px-3 rounded-full border border-white/[0.12] hover:bg-white/[0.05] inline-flex items-center text-[12px] text-blue-300 truncate">
                  <span className="truncate">{sec.title}</span>
                </a>
              ))}
            </div>
          )}

          {result.sitelinks && result.sitelinks.length > 0 && (
            <div className="mt-4 ml-1 sm:ml-4 border-t border-white/[0.07]">
              {result.sitelinks.map(link => (
                <a key={link.url} href={applyRedirects(link.url, settings?.urlRedirects)}
                  target={openInNewTab ? "_blank" : "_self"} rel="noopener noreferrer"
                  className="group/sl flex items-center gap-4 py-3 border-b border-white/[0.07]">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[16px] text-blue-400 group-hover/sl:underline truncate">{link.title}</span>
                    {link.snippet && <span className="block text-[13px] text-gray-400 truncate mt-0.5">{link.snippet}</span>}
                  </span>
                  <ChevronRight className="w-4 h-4 text-gray-500 shrink-0" />
                </a>
              ))}
              <Link href={`/search?q=${encodeURIComponent(`site:${hostname} ${query}`)}`} className="inline-block mt-3 text-[13px] text-blue-400 hover:underline">
                {t("sitelinks_more", { host: hostname })}
              </Link>
            </div>
          )}

          {settings?.anonymousViewPosition !== 'header' && (
            <div className="hidden sm:flex mt-3 items-center">
              <a
                href={`/anonymous?url=${encodeURIComponent(result.url)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-400 hover:text-indigo-300 transition-colors bg-indigo-500/10 hover:bg-indigo-500/20 px-2 py-1 rounded-md"
              >
                <EyeOff className="w-3.5 h-3.5" />
                {t("anonymous_view")}
              </a>
            </div>
          )}

          {(isSummarizing || quickSummary) && (
            <div className="mt-4 p-4 bg-white/5 border border-white/10 rounded-xl">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold text-blue-400 uppercase tracking-widest">{t('ai_summary_title')}</span>
              </div>
              {isSummarizing && !quickSummary ? (
                <div className="flex items-center gap-2 text-gray-400 text-sm">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Generating summary...
                </div>
              ) : (
                <div className="text-sm text-gray-300 leading-relaxed prose prose-invert prose-p:my-1 prose-strong:text-white max-w-none">
                  <ReactMarkdown>{quickSummary}</ReactMarkdown>
                  {isSummarizing && <span className="inline-block w-1.5 h-4 ml-1 align-middle bg-blue-400 animate-pulse"></span>}
                </div>
              )}
            </div>
          )}

          {settings?.developerMode && (
            <div className="mt-4 p-4 bg-black/50 border border-white/10 rounded-xl overflow-x-auto">
              <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2 block">Geliştirici JSON Dökümü</span>
              <pre className="text-xs text-gray-300 font-mono leading-relaxed">
                {JSON.stringify(result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    </motion.div>
  );
}

// Related Searches component
function RelatedSearches({ query }: { query: string }) {
  const { t } = useTranslation();
  const [related, setRelated] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!query) return;
    setLoading(true);

    const fetchRelated = async () => {
      try {
        const response = await fetch(`${API.relatedSearches}?q=${encodeURIComponent(query)}`);
        if (!response.body) return;

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) {
            if (buffer.trim()) {
              try {
                const parsed = JSON.parse(buffer.trim());
                if (parsed.data && Array.isArray(parsed.data)) {
                  setRelated(parsed.data.slice(0, 6));
                }
              } catch { }
            }
            break;
          }

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');

          for (let i = 0; i < lines.length - 1; i++) {
            const line = lines[i].trim();
            if (!line) continue;
            try {
              const parsed = JSON.parse(line);
              if (parsed.data && Array.isArray(parsed.data)) {
                setRelated(parsed.data.slice(0, 6));
                if (parsed.type === "initial") {
                  setLoading(false);
                }
              }
            } catch { }
          }
          buffer = lines[lines.length - 1];
        }
      } catch (error) {
        console.error("Related Searches stream error:", error);
      } finally {
        setLoading(false);
      }
    };

    fetchRelated();
  }, [query]);

  if (loading || related.length === 0) return null;

  return (
    <div className="mt-20 pt-12 border-t border-white/5">
      <h3 className="text-sm font-black uppercase text-white tracking-widest mb-8">{t("related_searches")}</h3>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {related.map((term, i) => (
          <Link
            key={i}
            href={`/search?q=${encodeURIComponent(term)}`}
            className="p-6 rounded-3xl bg-white/5 border border-white/10 hover:border-blue-500/50 hover:bg-blue-600/5 transition-all flex items-center gap-4 group"
          >
            <SearchIcon className="w-4 h-4 text-gray-600 group-hover:text-blue-500 shrink-0" />
            <span className="text-sm font-bold text-gray-400 group-hover:text-white truncate">{term}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

// Pagination Component
function Pagination({ total, query, currentPage }: { total: number, query: string, currentPage: number }) {
  const itemsPerPage = 10;
  const maxPages = Math.ceil(total / itemsPerPage) || 1;

  if (maxPages <= 1) return null;

  const startPage = Math.max(1, currentPage - 2);
  const endPage = Math.min(maxPages, startPage + 4);

  const pages = [];
  for (let i = startPage; i <= endPage; i++) pages.push(i);

  return (
    <div className="hidden sm:flex justify-center items-center gap-3 mt-20 mb-32">
      <Link
        href={currentPage > 1 ? `/search?q=${encodeURIComponent(query)}&page=${currentPage - 1}` : '#'}
        className={clsx("p-4 rounded-2xl bg-[#1a1a1a] border border-white/10 text-gray-600 transition-all duration-300", currentPage > 1 ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
      >
        <ChevronRight className="w-4 h-4 rotate-180" />
      </Link>
      {pages.map(p => (
        <Link
          key={p}
          href={`/search?q=${encodeURIComponent(query)}&page=${p}`}
          className={clsx(
            "w-12 h-12 flex items-center justify-center rounded-2xl font-black text-sm transition-all duration-300",
            p === currentPage
              ? "bg-blue-600 text-white shadow-xl shadow-blue-600/30 scale-110"
              : "bg-[#1a1a1a] border border-white/10 text-gray-500 hover:border-blue-500/50 hover:bg-blue-600/10 hover:text-white hover:-translate-y-1 hover:shadow-xl hover:shadow-blue-500/20"
          )}
        >
          {p}
        </Link>
      ))}
      <Link
        href={currentPage < maxPages ? `/search?q=${encodeURIComponent(query)}&page=${currentPage + 1}` : '#'}
        className={clsx("p-4 rounded-2xl bg-[#1a1a1a] border border-white/10 text-gray-600 transition-all duration-300", currentPage < maxPages ? "hover:text-white hover:bg-white/5 hover:border-white/20 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/50" : "opacity-30 pointer-events-none")}
      >
        <ChevronRight className="w-4 h-4" />
      </Link>
    </div>
  );
}

interface AllResultsProps {
  q: string;
  pageParam: number;
  results: Result[];
  stats: { total: number, time: number, frontendTime?: number, timings?: Record<string, string> };
  loading: boolean;
  hasFetched: boolean;
  showTranslationIntent?: boolean;
  settings: UserSettings;
  metasearch?: boolean;
  knowledge?: KnowledgePanelData | null;
  featured?: FeaturedData | null;
  paa?: { question: string; answer: string; url: string; title: string }[];
  threads?: Thread[];
  safety?: "safe" | "unsafe" | null;
  strips?: { images: StripImage[]; videos: StripVideo[]; news: NewsItem[] };
}

// All Results (web search)
// eslint-disable-next-line @typescript-eslint/no-unused-vars
function AllResults({ q, pageParam, results, stats, loading, hasFetched, showTranslationIntent, spellcheckData, settings, metasearch, knowledge, featured, paa, threads, safety, strips }: AllResultsProps & { spellcheckData?: { correction: string | null, originalQuery: string, isAutoCorrected: boolean } | null }) {
  const { t, lang } = useTranslation();
  const [aiResponse, setAiResponse] = useState<string | null>(null);
  const [aiSources, setAiSources] = useState<{ url: string; title: string; host: string }[]>([]);
  // Starts as loading when there's a query, so the summary's space exists in the very first frame.
  // "commandra" written in the query is asking Commandra directly: it answers even
  // when the query is unsafe (it answers as it normally would). Otherwise unsafe
  // queries (decided by a model on the server) get no automatic summary.
  const explicitAi = /(^|\s)commandra(?=\s|$)/i.test(q);
  const aiQ = explicitAi ? q.replace(/(^|\s)commandra(?=\s|$)/gi, " ").replace(/\s+/g, " ").trim() : q;
  const aiBlocked = safety === "unsafe" && !explicitAi;
  const [aiLoading, setAiLoading] = useState(() => wantsSummary(aiQ));
  const [showFullAi, setShowFullAi] = useState(false);
  const [showRelatedStrip, setShowRelatedStrip] = useState(false);
  useEffect(() => setShowRelatedStrip(false), [q]);
  // "Show more" only when the summary is longer than the box.
  const aiBoxRef = useRef<HTMLDivElement>(null);
  const [aiOverflows, setAiOverflows] = useState(false);
  useEffect(() => {
    const el = aiBoxRef.current;
    if (el && !showFullAi) setAiOverflows(el.scrollHeight > el.clientHeight + 4);
  }, [aiResponse, showFullAi]);
  const [knowledgePanel, setKnowledgePanel] = useState<KnowledgePanelData | null>(null);
  const [dictionaryPanel, setDictionaryPanel] = useState<DictionaryPanel | null>(null);
  const [showMoreDict, setShowMoreDict] = useState(false);
  const [targetLang, setTargetLang] = useState("English");
  const [translatedWord, setTranslatedWord] = useState("");
  const [kpLoading, setKpLoading] = useState(false);
  const prevQRef = useRef<string | null>(null);

  const [rankingUpdates, setRankingUpdates] = useState(0);

  useEffect(() => {
    const handleSync = () => setRankingUpdates(prev => prev + 1);
    window.addEventListener('roverRankingUpdated', handleSync);
    return () => window.removeEventListener('roverRankingUpdated', handleSync);
  }, []);

  const sortedResults = useMemo(() => {
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const _trigger = rankingUpdates;

    return [...results].filter(r => {
      try {
        const h = new URL(r.url).hostname.replace('www.', '');
        return localStorage.getItem(`rover_ranking_${h}`) !== 'blocked';
      } catch { return true; }
    }).sort((a, b) => {
      try {
        const hA = new URL(a.url).hostname.replace('www.', '');
        const hB = new URL(b.url).hostname.replace('www.', '');
        const rankA = localStorage.getItem(`rover_ranking_${hA}`) || 'normal';
        const rankB = localStorage.getItem(`rover_ranking_${hB}`) || 'normal';

        const scoreMap: Record<string, number> = {
          'pinned': 3,
          'upvoted': 2,
          'shielded': 1,
          'normal': 0,
          'downvoted': -1,
          'blocked': -99
        };

        return (scoreMap[rankB] ?? 0) - (scoreMap[rankA] ?? 0);
      } catch { return 0; }
    });
  }, [results, rankingUpdates]);

  const getTranslateIntent = (query: string) => {
    const qTrim = query.trim();
    const langToLangMatch = qTrim.match(/^([a-zğüşöçı]+)\s+(?:to|2|-|a|en|in|auf|de|vers|naar|do|na|ke)\s+([a-zğüşöçı]+)\s+(.*)/i);
    if (langToLangMatch) {
      const w1 = langToLangMatch[1];
      const w2 = langToLangMatch[2];
      if (isKnownLanguage(w1) || isKnownLanguage(w2)) {
        return { isIntent: true, text: langToLangMatch[3].trim(), sourceLang: w1, targetLang: w2 };
      }
    }

    const langLangTranslateMatch = qTrim.match(/^([a-zğüşöçı]+)\s+([a-zğüşöçı]+)\s+(?:translate|translation|translator|çeviri|çevir|tercüme)\s*(.*)/i);
    if (langLangTranslateMatch) {
      return { isIntent: true, text: langLangTranslateMatch[3].trim() || "çeviri", sourceLang: langLangTranslateMatch[1], targetLang: langLangTranslateMatch[2] };
    }

    const standardMatch = qTrim.match(/^(?:translate|translation|translator|çeviri|çevir|tercüme|çevirmen|traducir|traductor|traduccion|traduire|traduction|übersetzen|übersetzer|übersetzung|tradurre|traduzione|traduzir|tradução|перевести|переводчик|перевод|翻訳|번역|vertalen|vertaling|μετάφراση|tłumacz|tłumaczyć|přeložit|překlad|terjemahkan|terjemahan|terjemah|dịch|แปล|werdêre|werger)\s*(.*)/i);

    return standardMatch
      ? { isIntent: true, text: standardMatch[1].trim(), sourceLang: "auto", targetLang: "" }
      : { isIntent: false, text: "", sourceLang: "auto", targetLang: "" };
  };

  const translateInfo = getTranslateIntent(q);

  useEffect(() => {
    if (!q) return;
    let active = true;

    if (q !== prevQRef.current) {
      setAiResponse(null);
      prevQRef.current = q;
    }

    setKnowledgePanel(null);
    setDictionaryPanel(null);
    setShowMoreDict(false);
    setTargetLang("");
    setTranslatedWord("");

    // The summary box is part of the first paint: its space is reserved right
    // away (skeleton) and the text streams into it, so nothing gets pushed down
    // later. It only disappears in the rare case that a dictionary entry takes
    // its place or no model answers.
    const aiAbort = new AbortController();
    let aiWanted = !!settings?.enableAiAnswers && wantsSummary(aiQ) && !(settings?.enableSmartTranslation !== false && translateInfo.isIntent);

    const fetchAiOverview = async () => {
      const key = `${lang}|${q.trim().toLowerCase()}`;
      const mem = aiSharedMemory.get(key);
      if (mem && mem.response && mem.isComplete) {
        setAiResponse(mem.response);
        setAiLoading(false);
        return;
      }
      setAiResponse("");
      setAiSources([]);
      setAiLoading(true);
      let full = "";
      try {
        const toneParam = settings?.aiTone || "Dengeli";
        let region = "global";
        try { region = JSON.parse(localStorage.getItem("rover_settings") || "{}").region || "global"; } catch { }
        const explicit = explicitAi ? `&explicit=1&ctx=${encodeURIComponent(q)}` : "";
        const res = await fetch(`${API.ai}?q=${encodeURIComponent(aiQ)}&tone=${encodeURIComponent(toneParam)}&lang=${lang}&region=${region}&sources=1${explicit}`, { signal: aiAbort.signal });
        if (!res.ok || res.headers.get("content-type")?.includes("text/html")) return;
        const reader = res.body?.getReader();
        if (!reader) return;
        const decoder = new TextDecoder();
        let raw = "";
        let gotSources = false;
        while (true) {
          const { done, value } = await reader.read();
          if (done || !active || !aiWanted) break;
          raw += decoder.decode(value, { stream: true });
          // First line: the results the summary is written from (shown as source chips).
          if (!gotSources) {
            const nl = raw.indexOf("\n");
            if (nl === -1) continue;
            try { setAiSources(JSON.parse(raw.slice(0, nl)).sources || []); } catch { setAiSources([]); }
            raw = raw.slice(nl + 1);
            gotSources = true;
          }
          full = raw;
          aiSharedMemory.set(key, { response: full, history: [], isComplete: false });
          if (settings?.aiTypingEffect !== false) setAiResponse(full);
        }
        if (full.trim()) {
          aiSharedMemory.set(key, { response: full, history: [], isComplete: true });
          setAiResponse(full);
        }
      } catch { } finally {
        if (active) {
          setAiLoading(false);
          if (!full.trim()) setAiResponse(null);
        }
      }
    };

    const fetchDictionary = async () => {
      if (q.trim().split(/\s+/).length > 3) return;
      try {
        const r = await fetch(`${API.dictionary}?q=${encodeURIComponent(q)}`);
        if (!active) return;
        if (r.ok) {
          const text = await r.text();
          let dict = null;
          try { dict = JSON.parse(text); } catch { }
          if (dict && dict.word) {
            // A dictionary entry takes the summary's place.
            aiWanted = false;
            aiAbort.abort();
            setAiLoading(false);
            setAiResponse(null);
            setDictionaryPanel(dict);
            const browserLang = navigator.language?.split("-")[0] || "en";
            if (dict.lang_code !== browserLang && LANG_NAME_MAP[browserLang]) {
              const tName = LANG_NAME_MAP[browserLang];
              setTargetLang(tName);
              fetch(`${API.translate}?q=${encodeURIComponent(dict.word)}&to=${encodeURIComponent(tName)}`)
                .then(async res => {
                  if (!res.ok) return null;
                  const tText = await res.text();
                  try { return JSON.parse(tText); } catch { return null; }
                })
                .then(data => { if (active && data) setTranslatedWord(data.translation); })
                .catch(() => { });
            }
          }
        }
      } catch { }
    };

    if (aiWanted) {
      setAiLoading(true);
      fetchAiOverview();
    } else {
      setAiLoading(false);
      setAiResponse(null);
    }
    if (settings?.enableSmartTranslation !== false && !translateInfo.isIntent) {
      fetchDictionary();
    }

    if (settings?.enableKnowledgePanels !== false && q.trim().length >= 3) {
      setKpLoading(true);
      fetch(`${API.knowledge}?q=${encodeURIComponent(q)}&lang=${lang}`)
        .then(r => r.ok ? r.json() : null)
        .then(panel => { if (panel && active) setKnowledgePanel(panel); })
        .catch(() => { })
        .finally(() => { if (active) setKpLoading(false); });
    } else {
      setKpLoading(false);
    }

    return () => { active = false; aiAbort.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  useEffect(() => {
    if (knowledge) {
      setKnowledgePanel(knowledge);
      setKpLoading(false);
    }
  }, [knowledge]);

  return (
    <>
      <FilterBar
        filters={ALL_FILTERS}
        total={stats.total}
        timeSecs={stats.time / 1000}
        metasearch={metasearch}
      />

      {spellcheckData && spellcheckData.correction && (
        <div className="mb-8 px-4 sm:px-0">
          {spellcheckData.isAutoCorrected ? (
            <div className="text-[15px] leading-relaxed">
              <span className="text-[#bdc1c6]">{t("showing_results_for")} </span>
              <Link
                href={`/search?q=${encodeURIComponent(spellcheckData.correction)}&spell_check=0`}
                className="text-blue-400 font-medium italic hover:underline"
              >
                &quot;{spellcheckData.correction}&quot;
              </Link>
              <div className="text-[13px] mt-1">
                <span className="text-gray-500">{t("search_instead_for")} </span>
                <Link
                  href={`/search?q=${encodeURIComponent(spellcheckData.originalQuery)}&spell_check=0`}
                  className="text-blue-400 hover:underline"
                >
                  {spellcheckData.originalQuery}
                </Link>
              </div>
            </div>
          ) : (
            <div className="text-[15px]">
              <span className="text-[#bdc1c6]">{t("did_you_mean")} </span>
              <Link
                href={`/search?q=${encodeURIComponent(spellcheckData.correction)}`}
                className="text-blue-400 font-medium italic hover:underline"
              >
                &quot;{spellcheckData.correction}&quot;
              </Link>
            </div>
          )}
        </div>
      )}

      {settings.enableKnowledgePanels !== false && knowledge && pageParam === 1 && (
        <>
          {showRelatedStrip && knowledge.related && knowledge.related.length > 0 && (
            <RelatedStrip title={knowledge.title} items={knowledge.related} kind={knowledge.related_kind} onClose={() => setShowRelatedStrip(false)} />
          )}
          <EntityHeader data={knowledge} query={q} />
        </>
      )}

      <div className="flex flex-col lg:flex-row items-start lg:gap-12 overflow-x-hidden">
        {/* Knowledge Panel - Hidden on mobile, visible on desktop */}
        {settings.enableKnowledgePanels && (
          <div className="hidden lg:block w-full lg:w-[480px] shrink-0 lg:order-2 mb-10 lg:mb-0">
            {/* The panel comes with the search answer (decided on the server, already checked
                against the results): no second request, no loading box, nothing pops in. */}
            <KnowledgePanel data={pageParam === 1 ? (knowledge ?? null) : null} hideImage={!!knowledge?.tiles?.length}
              onMore={() => { setShowRelatedStrip(true); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
          </div>
        )}

        <div className="flex-1 w-full lg:order-1">
          {/* Translate Panel - MOVED OUTSIDE LOADER TO RENDER INSTANTLY */}
          {settings?.enableSmartTranslation !== false && translateInfo.isIntent && (
            <motion.div
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              className="max-w-4xl mb-12"
            >
              <TranslateWidget
                initialQuery={translateInfo.text}
                initialSourceLang={translateInfo.sourceLang}
                initialTargetLang={translateInfo.targetLang}
              />
            </motion.div>
          )}

          {loading && !hasFetched ? (
            <div className="space-y-16 max-w-2xl">
              {[1, 2, 3].map((i) => (
                <div key={i} className="animate-pulse">
                  <div className="h-3 w-32 bg-white/5 rounded-full mb-5"></div>
                  <div className="h-8 w-full bg-white/5 rounded-2xl mb-5"></div>
                  <div className="h-5 w-3/4 bg-white/5 rounded-xl"></div>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-10">
              {/* Dictionary Panel */}
              {settings?.enableSmartTranslation !== false && dictionaryPanel && !translateInfo.isIntent && (
                <motion.div
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="max-w-4xl"
                >
                  <div className="p-6 bg-[#1a1a1a] border border-white/10 rounded-3xl mb-10 w-full max-w-3xl">

                    <div className="flex items-center justify-between mb-4">
                      <div className="flex flex-col gap-1">
                        <h2 className="text-4xl font-black tracking-tighter text-white capitalize">{dictionaryPanel.word}</h2>
                        {dictionaryPanel.phonetic && <span className="text-gray-400 font-mono text-sm">{dictionaryPanel.phonetic}</span>}
                      </div>
                      <button
                        onClick={() => {
                          const u = new SpeechSynthesisUtterance(dictionaryPanel.word);
                          u.lang = dictionaryPanel.lang_code || "en-US";
                          window.speechSynthesis.speak(u);
                        }}
                        className="w-12 h-12 flex flex-shrink-0 items-center justify-center rounded-full bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 transition-all border border-blue-500/20"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path><path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path></svg>
                      </button>
                    </div>

                    <div className="space-y-6 mt-8">
                      {dictionaryPanel.meanings.slice(0, showMoreDict ? 3 : 1).map((meaning: { partOfSpeech: string; definition: string; example?: string; synonyms?: string[] }, idx: number) => {
                        const nativePos = meaning.partOfSpeech;

                        return (
                          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} key={idx} className="relative">
                            <p className="text-[#dadce0] text-[15px] leading-relaxed font-medium mb-3">
                              <span className="text-blue-500 italic font-bold mr-2 capitalize">{nativePos}</span>
                              {idx + 1}. {meaning.definition}
                            </p>
                            {meaning.example && (
                              <div className="bg-[#202124] border border-white/10 rounded-xl p-3 inline-block ml-4 md:ml-8">
                                <p className="text-gray-400 text-[13px] italic">
                                  &quot;{meaning.example}&quot;
                                </p>
                              </div>
                            )}
                            {meaning.synonyms && meaning.synonyms.length > 0 && (
                              <p className="text-[12px] mt-3 flex gap-2 font-bold uppercase tracking-widest text-gray-500 ml-4 md:ml-8">
                                <span>{t("synonyms")}:</span>
                                <span className="text-blue-400 lowercase font-medium">{meaning.synonyms.join(", ")}</span>
                              </p>
                            )}
                          </motion.div>
                        )
                      })}
                    </div>

                    {dictionaryPanel.etymology && (
                      <div className="mt-8 pt-8 border-t border-white/5 text-center">
                        <span className="text-[10px] font-black text-gray-500 uppercase tracking-[0.2em] block mb-2">{t("origin")}</span>
                        <p className="text-[#dadce0] text-sm leading-relaxed max-w-xl mx-auto">{dictionaryPanel.etymology}</p>
                      </div>
                    )}

                    <div className="mt-8 pt-6 border-t border-white/5 flex flex-col gap-5">
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-bold text-gray-500 uppercase tracking-widest">{t("translate_to", { word: dictionaryPanel.word })}</span>
                        <select
                          className="bg-[#202124] border border-white/10 rounded-lg px-3 py-1.5 text-sm text-white font-medium outline-none focus:border-blue-500/50"
                          value={targetLang}
                          onChange={(e) => {
                            const val = e.target.value;
                            setTargetLang(val);
                            if (val) {
                              fetch(`${API.translate}?q=${encodeURIComponent(dictionaryPanel.word)}&to=${encodeURIComponent(val)}`)
                                .then(async res => {
                                  if (!res.ok) return null;
                                  const text = await res.text();
                                  try { return JSON.parse(text); } catch { return null; }
                                })
                                .then(data => { if (data) setTranslatedWord(data.translation); })
                                .catch(() => { });
                            } else {
                              setTranslatedWord("");
                            }
                          }}
                        >
                          {SUPPORTED_LANGUAGES.map(lang => (
                            <option key={lang.code} value={lang.name}>
                              {t(`lang_${lang.code}`) !== `lang_${lang.code}` ? t(`lang_${lang.code}`) : lang.name}
                            </option>
                          ))}
                        </select>
                      </div>

                      {translatedWord && (
                        <div className="pl-4 border-l-2 border-blue-500/30">
                          <span className="text-xs text-gray-500 font-bold block mb-1">{targetLang}</span>
                          <span className="text-lg text-white font-medium">1. {translatedWord}</span>
                        </div>
                      )}

                      {dictionaryPanel.meanings.length > 1 && (
                        <button
                          onClick={() => setShowMoreDict(!showMoreDict)}
                          className="w-full py-3 mt-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-bold uppercase tracking-widest text-gray-400 hover:text-white transition-all border border-transparent hover:border-white/10 flex justify-center items-center"
                        >
                          {showMoreDict ? t("show_less") : t("show_more")}
                        </button>
                      )}
                    </div>
                  </div>
                </motion.div>
              )}

              {/* AI Overview. Collapsed, the box has one fixed height whether it is
                  loading or done, so nothing below it moves when the text arrives. */}
              {settings.enableAiAnswers && !aiBlocked && (aiLoading || aiResponse) && (
                <section className="max-w-4xl mb-10 rounded-2xl border border-white/[0.08] bg-white/[0.02]">
                  <div className="px-6 pt-5 flex items-center gap-2.5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src="/commandra-logo.png" alt="" draggable={false} className="w-5 h-5 rounded object-cover" />
                    <span className="text-[13px] font-medium text-gray-300">{t("ai_overview", { name: APP.aiName })}</span>
                    {aiLoading && <Loader2 className="w-3.5 h-3.5 text-gray-500 animate-spin ml-1" />}
                  </div>
                  <div
                    ref={aiBoxRef}
                    style={{ WebkitMaskImage: !showFullAi && aiOverflows ? "linear-gradient(to bottom, black 70%, transparent 100%)" : "none" }}
                    className={clsx(
                      "px-6 pt-3 text-[15px] leading-[1.7] text-gray-200 prose prose-invert max-w-none [&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_li]:mb-1 [&_strong]:text-white overflow-hidden",
                      showFullAi ? "max-h-[4000px] pb-2" : "h-[176px]"
                    )}
                  >
                    {aiResponse ? (
                      <>
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{aiResponse}</ReactMarkdown>
                        {aiLoading && <span className="inline-block w-[2px] h-[1.1em] ml-1 bg-gray-400 animate-pulse align-middle" />}
                      </>
                    ) : (
                      <div className="space-y-3 pt-1">
                        <div className="h-3.5 w-full bg-white/[0.05] rounded animate-pulse" />
                        <div className="h-3.5 w-11/12 bg-white/[0.05] rounded animate-pulse" />
                        <div className="h-3.5 w-full bg-white/[0.05] rounded animate-pulse" />
                        <div className="h-3.5 w-4/5 bg-white/[0.05] rounded animate-pulse" />
                      </div>
                    )}
                  </div>
                  {/* Sources the summary was written from (the top results). */}
                  <div className="px-6 pt-2 pb-4 flex flex-wrap items-center gap-2 min-h-[52px]">
                    {aiSources.map(r => {
                      const host = r.host || safeGetCleanHostname(r.url);
                      return (
                        <a key={host} href={r.url} rel="noopener" title={r.title}
                          className="h-8 max-w-[200px] pl-1.5 pr-3 rounded-full border border-white/[0.08] hover:bg-white/[0.04] inline-flex items-center gap-2 text-[12px] text-gray-300">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={`${API.favicon}?url=${encodeURIComponent(host)}`} alt="" className="w-4 h-4 rounded-sm" />
                          <span className="truncate">{host}</span>
                        </a>
                      );
                    })}
                    <button
                      onClick={() => setShowFullAi(!showFullAi)}
                      disabled={!aiResponse || (!aiOverflows && !showFullAi)}
                      className="ml-auto h-8 px-3 rounded-full text-[12px] text-gray-400 hover:text-white hover:bg-white/[0.05] disabled:opacity-0 disabled:pointer-events-none"
                    >
                      {showFullAi ? t("show_less") : t("show_more")}
                    </button>
                  </div>
                </section>
              )}

              {featured?.text && pageParam === 1 && <FeaturedSnippet data={featured} query={q} />}
              {pageParam === 1 && knowledge?.music && <SongsBlock songs={knowledge.songs} />}
              {pageParam === 1 && knowledge?.music && <EventsBlock events={knowledge.events} />}

              {/* Search results */}
              {sortedResults.length > 0 ? (
                <div className="max-w-2xl">
                  {sortedResults.slice(0, 2).map((result, idx) => (
                    <div key={idx}>
                      <ResultCard result={result} query={q} />
                      {/* Çizgi: sadece sonuçlar arasında */}
                      {idx < 1 && <div className="md:hidden h-[8px] bg-[#0a0a0a] w-screen relative left-[50%] right-[50%] -mx-[50vw] my-8" />}
                    </div>
                  ))}

                  {settings?.enablePAA !== false && sortedResults.length > 0 && pageParam === 1 && <PeopleAlsoAsk query={q} initial={paa ?? []} />}

                  {pageParam === 1 && <NewsBlock items={strips?.news || []} query={q} />}
                  {pageParam === 1 && <ImagesStrip items={strips?.images || []} query={q} blur={safety === "unsafe" && settings?.blurExplicit !== false} />}
                  {pageParam === 1 && <DiscussionsBlock results={sortedResults} extra={threads} />}
                  {sortedResults.slice(2).map((result, idx) => (
                    <div key={idx + 2}>
                      {pageParam === 1 && idx === 2 && <VideosStrip items={strips?.videos || []} />}
                      {pageParam === 1 && idx === 4 && knowledge?.human && <BooksStrip books={knowledge.books} author={knowledge.title} />}
                      <ResultCard result={result} query={q} />
                      {/* Çizgi: sadece sonuçlar arasında, son sonuçtan sonra yok */}
                      {idx < sortedResults.slice(2).length - 1 && <div className="md:hidden h-[8px] bg-[#0a0a0a] w-screen relative left-[50%] right-[50%] -mx-[50vw] my-8" />}
                    </div>
                  ))}
                  <RelatedSearches query={q} />
                  {!settings?.infiniteScroll && (
                    <Pagination total={stats.total} query={q} currentPage={pageParam} />
                  )}
                </div>
              ) : hasFetched ? (
                <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full max-w-2xl">
                  <SearchIcon className="w-12 h-12 text-gray-700 mb-5" />
                  <h2 className="text-lg font-bold text-gray-600 mb-1">{t("no_results_found")}</h2>
                  <p className="text-xs text-gray-700">{t("try_different_keywords")}</p>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

// Main Controller: manages all search states and parallel fetching
function SearchController() {
  const { t, isRtl } = useTranslation();
  const searchParams = useSearchParams();
  const router = useRouter();
  const q = searchParams.get("q") || "";
  const pageParam = parseInt(searchParams.get("page") || "1");
  const activeTab = searchParams.get("tab") || "all";
  const dateFilter = searchParams.get("date_filter") || "";
  const sortFilter = searchParams.get("sort") || "";
  const sizeFilter = searchParams.get("size") || "";
  const colorFilter = searchParams.get("color") || "";
  const typeFilter = searchParams.get("image_type") || "";
  const durationFilter = searchParams.get("duration") || "";

  // Global Results State
  const [results, setResults] = useState<Result[]>([]);
  const [imageResults, setImageResults] = useState<ImageResult[]>([]);
  const [videoResults, setVideoResults] = useState<VideoResult[]>([]);
  const [newsResults, setNewsResults] = useState<NewsResult[]>([]);
  const [loading, setLoading] = useState(!!q);
  const [imageLoading, setImageLoading] = useState(!!q && activeTab === "images");
  const [videoLoading, setVideoLoading] = useState(!!q && activeTab === "videos");
  const [newsLoading, setNewsLoading] = useState(!!q && activeTab === "news");
  const [stats, setStats] = useState({ total: 0, time: 0, frontendTime: 0, timings: {} as Record<string, string> });
  const [metaStatus, setMetaStatus] = useState<{ active: boolean } | null>(null);
  const [searchKnowledge, setSearchKnowledge] = useState<KnowledgePanelData | null>(null);
  const [featured, setFeatured] = useState<FeaturedData | null>(null);
  const [searchPaa, setSearchPaa] = useState<{ question: string; answer: string; url: string; title: string }[]>([]);
  const [searchThreads, setSearchThreads] = useState<Thread[]>([]);
  const [searchSafety, setSearchSafety] = useState<"safe" | "unsafe" | null>(null);
  const [searchStrips, setSearchStrips] = useState<{ images: StripImage[]; videos: StripVideo[]; news: NewsItem[] }>({ images: [], videos: [], news: [] });
  const [imageStats, setImageStats] = useState({ total: 0, time: 0 });
  const [videoStats, setVideoStats] = useState({ total: 0, time: 0 });
  const [newsStats, setNewsStats] = useState({ total: 0, time: 0 });
  const [hasFetched, setHasFetched] = useState(false);
  const [spellcheckData, setSpellcheckData] = useState<{ correction: string | null, originalQuery: string, isAutoCorrected: boolean } | null>(null);
  const [settings, setSettings] = useState(() => loadSettings());
  const [, setTriggerRefetch] = useState(0);

  const [infinitePage, setInfinitePage] = useState(pageParam);
  // Tabs are preloaded in the background with free sources. When the user
  // actually opens Images / Videos / News, ask once more as the visible tab, so
  // the API may use its better (paid, quota-limited) sources if the free ones
  // were weak, e.g. news without anything from the last 24 hours.
  const openedTabs = useRef<Set<string>>(new Set([`${searchParams.get("tab") || "all"}|${searchParams.get("q") || ""}`]));
  useEffect(() => {
    if (!q || !["news", "images", "videos"].includes(activeTab)) return;
    const k = `${activeTab}|${q}`;
    if (openedTabs.current.has(k)) return;
    openedTabs.current.add(k);
    let region = "global", language = "en", safeSearch = true;
    try {
      const st = JSON.parse(localStorage.getItem("rover_settings") || "{}");
      region = st.region || "global"; language = st.language || "en"; safeSearch = st.safeSearch === true;
    } catch { }
    const endpoint = activeTab === "news" ? API.news : activeTab === "images" ? API.images : API.videos;
    const p = new URLSearchParams({ q, page: String(infinitePage), region, language, safe_search: String(safeSearch), active: "1" });
    fetch(`${endpoint}?${p.toString()}`).then(r => (r.ok ? r.json() : null)).then(data => {
      if (!data?.results?.length) return;
      if (activeTab === "news") setNewsResults(prev => (data.results.length >= prev.length || data.results[0]?.url !== prev[0]?.url ? data.results : prev));
      else if (activeTab === "images") {
        setImageResults(prev => (data.results.length > prev.length ? data.results : prev));
        // The count shown above the grid must be this answer's, not the first (background) one's.
        setImageStats(prev => (data.total_results > prev.total ? { total: data.total_results, time: data.took_ms } : prev));
      }
      else setVideoResults(prev => (data.results.length > prev.length ? data.results : prev));
    }).catch(() => { });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, q]);

  // Search responses by "query|page" for this visit (prefetched next pages live here).
  const pageCache = useRef(new Map<string, SearchData>());

  useEffect(() => {
    setInfinitePage(pageParam);
    // Never leave the previous page's results on screen under the new page number.
    if (!pageCache.current.has(`${q.toLowerCase().trim()}|${pageParam}`)) {
      setResults([]);
      setLoading(true);
      setHasFetched(false);
    }
    window.scrollTo({ top: 0 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pageParam]);

  const prevQRef = useRef<string | null>(null);

  useEffect(() => {
    const handleSettingsChanged = () => {
      setSettings(loadSettings());
      setTriggerRefetch(prev => prev + 1);
    };
    window.addEventListener("rover-settings-changed", handleSettingsChanged);
    return () => window.removeEventListener("rover-settings-changed", handleSettingsChanged);
  }, []);

  // Keyboard Shortcuts (J/K)
  useEffect(() => {
    if (!settings?.keyboardShortcuts) return;

    let currentIndex = -1;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key !== 'j' && e.key !== 'k') return;

      const items = Array.from(document.querySelectorAll('.search-result-item'));
      if (items.length === 0) return;

      if (e.key === 'j') {
        currentIndex = Math.min(currentIndex + 1, items.length - 1);
      } else if (e.key === 'k') {
        currentIndex = Math.max(currentIndex - 1, 0);
      }

      const target = items[currentIndex] as HTMLElement;
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        // Optional: add a temporary focus ring
        items.forEach(el => el.classList.remove('ring-2', 'ring-blue-500', 'ring-offset-4', 'ring-offset-[#0a0a0a]', 'rounded-xl'));
        target.classList.add('ring-2', 'ring-blue-500', 'ring-offset-4', 'ring-offset-[#0a0a0a]', 'rounded-xl');

        // Find the main link and focus it so Enter works
        const link = target.querySelector('a') as HTMLAnchorElement;
        if (link) link.focus({ preventScroll: true });
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [settings?.keyboardShortcuts, results]);

  // Infinite Scroll
  useEffect(() => {
    if (!settings?.infiniteScroll || loading) return;

    const handleScroll = () => {
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 500) {
        // Trigger next page logic here
        // Since Next.js uses URL for pagination, we can dynamically fetch next page and append
        // We use local infinitePage state to avoid URL changes and full reloads
        setInfinitePage(prev => prev + 1);
      }
    };

    // Throttle scroll
    let timeout: NodeJS.Timeout;
    const throttledScroll = () => {
      if (timeout) return;
      timeout = setTimeout(() => {
        handleScroll();
        timeout = undefined as unknown as NodeJS.Timeout;
      }, 500);
    };

    window.addEventListener('scroll', throttledScroll);
    return () => {
      window.removeEventListener('scroll', throttledScroll);
      if (timeout) clearTimeout(timeout);
    };
  }, [settings?.infiniteScroll, loading, results, pageParam, router, searchParams]);

  useEffect(() => {
    if (!q) {
      document.title = "Rover";
      return;
    }

    const targetTitle = `${q} - Rover`;
    document.title = targetTitle;

    const observer = new MutationObserver(() => {
      if (document.title !== targetTitle) {
        document.title = targetTitle;
      }
    });

    const titleElement = document.querySelector('title');
    if (titleElement) {
      observer.observe(titleElement, { childList: true, characterData: true, subtree: true });
    }

    const t1 = setTimeout(() => { document.title = targetTitle; }, 50);
    const t2 = setTimeout(() => { document.title = targetTitle; }, 200);

    return () => {
      observer.disconnect();
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [q]);

  useEffect(() => {
    if (!q) return;
    const isNewQuery = q !== prevQRef.current;
    prevQRef.current = q;

    if (isNewQuery) {
      setResults([]);
      setImageResults([]);
      setVideoResults([]);
      setNewsResults([]);
      setHasFetched(false);
    }

    setLoading(true);
    setImageLoading(true);
    setVideoLoading(true);
    setNewsLoading(true);

    // Extreme Speed: Parallel Fetching
    const fetchAll = async () => {
      if (infinitePage === 1) {
        // New query: drop the previous query's entity block / featured snippet.
        setSearchKnowledge(null);
        setFeatured(null);
        setSearchSafety(null);
        setSearchStrips({ images: [], videos: [], news: [] });
      }
      const frontendStartTime = performance.now();
      const absStartTime = Date.now();
      const timings: Record<string, string> = {};

      const logT = (name: string, start: number, end: number) => {
        const s = (start - frontendStartTime) / 1000;
        const e = (end - frontendStartTime) / 1000;
        timings[name] = `[${s.toFixed(3)}s - ${e.toFixed(3)}s]`;
      };

      const t0 = performance.now();

      let safeSearch = true;
      let region = 'global';
      let language = 'en';
      try {
        const raw = localStorage.getItem("rover_settings");
        if (raw) {
          const s = JSON.parse(raw);
          safeSearch = s.safeSearch === true;
          region = s.region || 'global';
          language = s.language || 'en';
        }
      } catch { }

      const t1 = performance.now();
      logT("settings", t0, t1);

      // 1. Web Search
      let historyUrlsStr = "";
      try {
        const history = JSON.parse(localStorage.getItem("rover_click_history") || "{}") as Record<string, number[]>;
        const threeDaysAgo = Date.now() - (3 * 24 * 60 * 60 * 1000);

        const urlCounts = Object.entries(history).map(([url, clicks]) => {
          const validCount = Array.isArray(clicks) ? clicks.filter((t: number) => t > threeDaysAgo).length : 0;
          return { url, count: validCount };
        });

        const topUrls = urlCounts
          .filter(item => item.count > 0)
          .sort((a, b) => b.count - a.count)
          .slice(0, 10)
          .map(item => item.url);

        historyUrlsStr = topUrls.join(",");
      } catch { }

      const t2 = performance.now();
      logT("history", t1, t2);

      const webParams = new URLSearchParams({
        q,
        page: String(infinitePage),
        safe_search: String(safeSearch),
        region: region,
        language: language,
        ...(historyUrlsStr ? { history_urls: historyUrlsStr } : {})
      });

      // Inject Lens parameters if active
      const activeLensId = searchParams.get("lens");
      if (activeLensId && activeLensId !== "all") {
        try {
          type StoredLens = { id: string; isBuiltIn?: boolean; sites?: string; excludeSites?: string; keywords?: string; excludeKeywords?: string; fileType?: string; region?: string };
          const storedLenses = (JSON.parse(localStorage.getItem("rover_lenses") || "[]") as StoredLens[])
            .map(l => (l.isBuiltIn ? (DEFAULT_LENSES.find(d => d.id === l.id) as StoredLens | undefined) || l : l));
          const allLenses = [...storedLenses, ...DEFAULT_LENSES.filter(dl => !storedLenses.some((sl: { id: string }) => sl.id === dl.id))];
          const activeLens = allLenses.find((l: { id: string; sites?: string; excludeSites?: string; keywords?: string; excludeKeywords?: string; fileType?: string; region?: string }) => l.id === activeLensId);
          if (activeLens) {
            if (activeLens.sites) webParams.set("lens_sites", activeLens.sites);
            if (activeLens.excludeSites) webParams.set("lens_exclude_sites", activeLens.excludeSites);
            if (activeLens.keywords) webParams.set("lens_keywords", activeLens.keywords);
            if (activeLens.excludeKeywords) webParams.set("lens_exclude_keywords", activeLens.excludeKeywords);
            if (activeLens.fileType) webParams.set("lens_file_type", activeLens.fileType);
            if (activeLens.region) webParams.set("lens_region", activeLens.region);
          }
        } catch (e) {
          console.error("Failed to inject lens params:", e);
        }
      }

      // Forward Rover Analytics & Protocol tracking mechanisms
      const rParams = ["r_src", "r_ua", "r_cli", "r_sv", "r_csrf", "r_ei", "r_sig", "r_vid", "r_oq", "r_lp"];
      for (const param of rParams) {
        const val = searchParams.get(param);
        if (val) webParams.set(param, val);
      }
      if (dateFilter && dateFilter !== "anytime") webParams.set("date_filter", dateFilter);
      if (sortFilter && sortFilter !== "relevance") webParams.set("sort", sortFilter);

      const t3 = performance.now();
      logT("paramsSetup", t2, t3);

      // Spellcheck check logic is now handled in the backend
      const spellCheckParam = searchParams.get("spell_check");
      if (spellCheckParam === "0") {
        webParams.set("spell_check", "0");
      }

      const t4 = performance.now();
      logT("spellcheckSetup", t3, t4);

      webParams.set("t_zero", String(absStartTime));

      console.log(`[FRONTEND] Final Search Request starting...`);

      const prefetchKey = `prefetch:${q.toLowerCase().trim()}`;
      let cachedPrefetch: SearchData | null = null;
      try {
        const raw = sessionStorage.getItem(prefetchKey);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Date.now() - parsed.ts < 60000) {
            cachedPrefetch = parsed.data;
          }
        }
      } catch { }

      const handleSearchData = (data: SearchData) => {
        const frontendEndTime = performance.now();
        logT("searchAPI", t4, frontendEndTime);

        if (data.backend_timings) {
          for (const [key, val] of Object.entries(data.backend_timings)) {
            timings[key] = String(val);
          }
        }

        timings.total = String(frontendEndTime - frontendStartTime);

        if (settings?.infiniteScroll && infinitePage > 1) {
          setResults(prev => {
            const existingUrls = new Set(prev.map(r => r.url));
            const newResults = (data.results || []).filter((r: Result) => !existingUrls.has(r.url));
            return [...prev, ...newResults];
          });
        } else {
          setResults(data.results || []);
        }

        if (data.spellcheck) {
          setSpellcheckData(data.spellcheck);
        } else {
          setSpellcheckData(null);
        }
        setStats({ total: data.total_results, time: data.took_ms, frontendTime: frontendEndTime - frontendStartTime, timings });
        setMetaStatus({ active: !!data.metasearch });
        setSearchKnowledge(data.knowledge || null);
        setFeatured(data.featured || null);
        setSearchPaa(data.people_also_ask || []);
        setSearchThreads(data.discussions || []);
        setSearchSafety(data.safety ?? null);
        setSearchStrips({ images: data.images_strip || [], videos: data.videos_strip || [], news: data.top_news || [] });
        setLoading(false);
        setHasFetched(true);
      };

      const freshKey = `fresh:${q.toLowerCase().trim()}:${infinitePage}`;
      // Results already on screen (from the typing prefetch, a prefetched next
      // page or this tab's recent visit) are only replaced when they were thin,
      // so the page never reshuffles under the reader.
      let shownCount = 0;
      const pageKey = `${q.toLowerCase().trim()}|${infinitePage}`;
      const prefetchedPage = pageCache.current.get(pageKey);
      if (prefetchedPage) {
        handleSearchData(prefetchedPage);
        shownCount = prefetchedPage.results?.length || 0;
      } else if (cachedPrefetch && infinitePage === 1) {
        handleSearchData(cachedPrefetch);
        shownCount = cachedPrefetch.results?.length || 0;
      } else if (infinitePage === 1) {
        try {
          const raw = sessionStorage.getItem(freshKey);
          if (raw) {
            const parsed = JSON.parse(raw);
            if (Date.now() - parsed.ts < 120000 && parsed.data?.took_ms < 60000) {
              handleSearchData(parsed.data);
              shownCount = parsed.data.results?.length || 0;
            }
          }
        } catch { }
      }
      {
        const searchAbort = new AbortController();
        const searchAbortTimer = setTimeout(() => searchAbort.abort(), 25000);
        fetch(`${API.search}?${webParams.toString()}`, { signal: searchAbort.signal })
          .then(r => r.json())
          .then(data => {
            clearTimeout(searchAbortTimer);
            if (shownCount < 5) handleSearchData(data);
            try { sessionStorage.setItem(freshKey, JSON.stringify({ data, ts: Date.now() })); } catch { }
            pageCache.current.set(pageKey, data);
            // The next two pages come from the server's cache in a few ms: load
            // them now so moving to page 2 or 3 is instant, with nothing changing on screen.
            if (data?.has_more && !settings?.infiniteScroll) {
              for (const next of [infinitePage + 1, infinitePage + 2]) {
                const k = `${q.toLowerCase().trim()}|${next}`;
                if (pageCache.current.has(k)) continue;
                const p = new URLSearchParams(webParams);
                p.set("page", String(next));
                p.set("prefetch", "1");
                fetch(`${API.search}?${p.toString()}`).then(r => r.ok ? r.json() : null)
                  .then(d => { if (d?.results?.length) pageCache.current.set(k, d); }).catch(() => { });
              }
            }
          })
          .catch((err) => {
            clearTimeout(searchAbortTimer);
            if (err?.name !== 'AbortError') setLoading(false);
            else setLoading(false);
          });
      }

      // 2. Image Search
      // `active` tells the API which tab the user is looking at: only that tab
      // may use the paid image/video/news APIs, the others use free sources.
      const imgParams = new URLSearchParams({
        q,
        page: String(infinitePage),
        safe_search: String(safeSearch),
        region: region,
        language: language,
        active: activeTab === "images" ? "1" : "0"
      });
      if (sizeFilter && sizeFilter !== "any") imgParams.set("size", sizeFilter);
      if (colorFilter && colorFilter !== "any") imgParams.set("color", colorFilter);
      if (typeFilter && typeFilter !== "any") imgParams.set("type", typeFilter);

      fetch(`${API.images}?${imgParams.toString()}`).then(r => r.json()).then(data => {
        if (settings?.infiniteScroll && infinitePage > 1) {
          setImageResults(prev => {
            const existingUrls = new Set(prev.map(r => r.url));
            const newResults = (data.results || []).filter((r: ImageResult) => !existingUrls.has(r.url));
            return [...prev, ...newResults];
          });
        } else {
          setImageResults(data.results || []);
        }
        setImageStats({ total: data.total_results, time: data.took_ms });
        setImageLoading(false);
      }).catch(() => setImageLoading(false));

      // 3. Video Search
      const videoParams = new URLSearchParams({
        q,
        page: String(infinitePage),
        safe_search: String(safeSearch),
        region: region,
        language: language,
        active: activeTab === "videos" ? "1" : "0"
      });
      if (durationFilter && durationFilter !== "any") videoParams.set("duration", durationFilter);

      fetch(`${API.videos}?${videoParams.toString()}`).then(r => r.json()).then(data => {
        if (settings?.infiniteScroll && infinitePage > 1) {
          setVideoResults(prev => {
            const existingUrls = new Set(prev.map(r => r.url));
            const newResults = (data.results || []).filter((r: VideoResult) => !existingUrls.has(r.url));
            return [...prev, ...newResults];
          });
        } else {
          setVideoResults(data.results || []);
        }
        setVideoStats({ total: data.total_results, time: data.took_ms });
        setVideoLoading(false);
      }).catch(() => setVideoLoading(false));

      // 4. News Search
      const newsParams = new URLSearchParams({
        q,
        page: String(infinitePage),
        region: region,
        language: language,
        active: activeTab === "news" ? "1" : "0"
      });
      fetch(`${API.news}?${newsParams.toString()}`).then(r => r.json()).then(data => {
        if (settings?.infiniteScroll && infinitePage > 1) {
          setNewsResults(prev => {
            const existingUrls = new Set(prev.map(r => r.url));
            const newResults = (data.results || []).filter((r: NewsResult) => !existingUrls.has(r.url));
            return [...prev, ...newResults];
          });
        } else {
          setNewsResults(data.results || []);
        }
        setNewsStats({ total: data.total_results, time: data.took_ms });
        setNewsLoading(false);
      }).catch(() => setNewsLoading(false));

      // We don't await. We let them finish as they can.
    };

    fetchAll();
  }, [q, infinitePage, dateFilter, sortFilter, sizeFilter, colorFilter, typeFilter, durationFilter, settings?.infiniteScroll]);

  if (!q && activeTab !== "reverse-image") {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center text-center w-full">
        <SearchIcon className="w-12 h-12 text-gray-700 mb-5" />
        <h2 className="text-xl font-bold text-gray-400 mb-2">{t("what_looking_for")}</h2>
        <p className="text-sm text-gray-600">{t("begin_exploring")}</p>
      </div>
    );
  }

  return (
    <MotionConfig reducedMotion={settings?.uiAnimations === false ? "always" : "user"}>
      <div className={clsx("relative w-full", isRtl && "text-right")} dir={isRtl ? "rtl" : "ltr"}>
        {/* Zero Flicker: Render all components, only show active one */}
        <div style={{ display: activeTab === "all" ? "block" : "none" }}>
          <AllResults q={q} pageParam={pageParam} results={results} stats={stats} loading={loading} hasFetched={hasFetched} spellcheckData={spellcheckData} settings={settings} metasearch={metaStatus?.active} knowledge={searchKnowledge} featured={featured} paa={searchPaa} threads={searchThreads} safety={searchSafety} strips={searchStrips} />
        </div>

        <div style={{ display: activeTab === "images" ? "block" : "none" }}>
          <ImageSearch q={q} pageParam={pageParam} results={imageResults} stats={imageStats} loading={imageLoading} safety={searchSafety} />
        </div>

        <div style={{ display: activeTab === "videos" ? "block" : "none" }}>
          <VideoSearch q={q} pageParam={pageParam} results={videoResults} stats={videoStats} loading={videoLoading} />
        </div>

        <div style={{ display: activeTab === "news" ? "block" : "none" }}>
          <NewsSearch q={q} pageParam={pageParam} results={newsResults} stats={newsStats} loading={newsLoading} />
        </div>

        {activeTab === "ai" && (
          <AiSearch key={q} q={q} />
        )}

        <div style={{ display: activeTab === "shopping" ? "block" : "none" }}>
          <ShoppingSearch key={q} q={q} pageParam={pageParam} />
        </div>

        <div
          style={{
            display: activeTab === "maps" ? "block" : "none",
            position: activeTab === "maps" ? "fixed" : "relative",
            left: "0",
            right: "0",
            bottom: "0",
            width: "100vw",
            overflow: "hidden",
          }}
          ref={(el) => {
            if (el && activeTab === "maps") {
              const header = document.querySelector('header') || document.querySelector('nav') || document.querySelector('[class*="header"]') || document.querySelector('[class*="Header"]');
              if (header) {
                const headerHeight = header.getBoundingClientRect().bottom;
                el.style.top = `${headerHeight}px`;
                el.style.height = `calc(100vh - ${headerHeight}px)`;
              }
            }
          }}
        >
          {activeTab === "maps" && <MapView key={q} query={q} />}
        </div>

        <div style={{ display: activeTab === "reverse-image" ? "block" : "none" }}>
          <ReverseImageSearch />
        </div>
      </div>
    </MotionConfig>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={<div />}>
      <SearchController />
    </Suspense>
  );
}
