"use client";

// Rover developer documentation: one page, docs-site layout (section nav on the
// left, content in the middle, "on this page" on the right), a live console
// that calls the real API, the endpoint reference and the key dashboard.

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { clsx } from "clsx";
import DocShell, { CodeBlock } from "../components/DocShell";
import { useTranslation } from "../lib/i18n";
import { API, API_BASE_URL } from "../config";
import { createKey, getMe, listKeys, revokeKey, type Account, type DevKey } from "../lib/account";

const BASE = "https://roversurf.com/api";

type Param = { name: string; type: string; required?: boolean; desc: { tr: string; en: string } };
type Field = { name: string; type: string; desc: { tr: string; en: string } };
type Endpoint = { id: string; path: string; title: { tr: string; en: string }; summary: { tr: string; en: string }; params: Param[]; fields: Field[]; sample: string };

const P = (name: string, type: string, tr: string, en: string, required = false): Param => ({ name, type, required, desc: { tr, en } });
const F = (name: string, type: string, tr: string, en: string): Field => ({ name, type, desc: { tr, en } });

const COMMON: Param[] = [
  P("page", "integer", "Sayfa numarası, 1'den başlar.", "Page number, starting at 1."),
  P("region", "string", "Ülke kodu (tr, us, de…) ya da global.", "Country code (tr, us, de…) or global."),
  P("safe_search", "boolean", "Yetişkin içeriği filtreler.", "Filters adult content."),
];

const ENDPOINTS: Endpoint[] = [
  {
    id: "web", path: "/search", title: { tr: "Web araması", en: "Web search" },
    summary: { tr: "Birçok kaynaktan birleştirilmiş, sıralanmış web sonuçları. Bir arama 200'e kadar sonuç toplar; sayfalar 10'ar sonuç döner.", en: "Ranked web results merged from many sources. A search collects up to 200 results; pages return 10 each." },
    params: [P("q", "string", "Arama sorgusu.", "The search query.", true), ...COMMON,
      P("language", "string", "Arayüz dili (tr, en…); özet ve düzeltmeler bu dilde.", "Interface language (tr, en…); summaries and corrections use it."),
      P("date_filter", "string", "day, week, month, year veya custom.", "day, week, month, year or custom."),
      P("sort", "string", "relevance (varsayılan) veya newest.", "relevance (default) or newest.")],
    fields: [F("results[].title", "string", "Sayfa başlığı.", "Page title."), F("results[].url", "string", "Sayfa adresi.", "Page URL."),
      F("results[].snippet", "string", "Kısa açıklama.", "Short description."), F("results[].sources", "string[]", "Sonucu bulan kaynaklar.", "Sources that returned the result."),
      F("results[].sitelinks", "object[]", "Site adıyla aramada alt sayfalar.", "Sub-pages for navigational queries."),
      F("total_results", "integer", "Toplam sonuç sayısı.", "Total number of results."), F("has_more", "boolean", "Sonraki sayfa var mı.", "Whether there is a next page."),
      F("spellcheck", "object", "Yazım düzeltmesi; isAutoCorrected ise sonuçlar düzeltilmiş sorgu içindir.", "Spelling fix; if isAutoCorrected the results are for the corrected query."),
      F("knowledge", "object", "Varlık bilgisi (başlık, açıklama, bilgiler, görseller).", "Entity info (title, description, facts, images)."),
      F("people_also_ask", "object[]", "İlgili sorular ve kısa cevapları.", "Related questions with short answers."),
      F("featured", "object", "Soruya doğrudan cevap veren paragraf ve kaynağı.", "A paragraph that answers the question, with its source.")],
    sample: `{
  "query": "istanbul",
  "results": [
    { "title": "İstanbul - Vikipedi", "url": "https://tr.wikipedia.org/wiki/İstanbul",
      "snippet": "İstanbul, Türkiye'de yer alan şehir…", "sources": ["google", "bing"] }
  ],
  "total_results": 48,
  "has_more": true,
  "took_ms": 3.1
}`,
  },
  {
    id: "images", path: "/search/images", title: { tr: "Görseller", en: "Images" },
    summary: { tr: "Görseller; mümkün olduğunda gerçek genişlik ve yükseklikle. Sayfa başına 100 görsel.", en: "Images, with real width and height where available. 100 per page." },
    params: [P("q", "string", "Arama sorgusu.", "The search query.", true), ...COMMON,
      P("size", "string", "any, large, medium, small, icon.", "any, large, medium, small, icon."),
      P("image_type", "string", "any, photo, gif, clipart.", "any, photo, gif, clipart.")],
    fields: [F("results[].url", "string", "Görselin adresi.", "Image URL."), F("results[].thumbnail_url", "string", "Küçük görsel.", "Thumbnail."),
      F("results[].width", "integer", "Genişlik (px).", "Width (px)."), F("results[].height", "integer", "Yükseklik (px).", "Height (px)."),
      F("results[].page_url", "string", "Görselin bulunduğu sayfa.", "Page the image is on.")],
    sample: `{ "results": [ { "url": "https://…/kapadokya.jpg", "width": 1920, "height": 1080,
  "thumbnail_url": "https://…", "page_url": "https://…" } ], "total_results": 120 }`,
  },
  {
    id: "videos", path: "/search/videos", title: { tr: "Videolar", en: "Videos" },
    summary: { tr: "Videolar: süre, kanal, yayın tarihi ve izlenme sayısıyla.", en: "Videos with duration, channel, publish date and views." },
    params: [P("q", "string", "Arama sorgusu.", "The search query.", true), ...COMMON,
      P("duration", "string", "any, short (<4 dk), medium (4–20 dk), long (>20 dk).", "any, short (<4 min), medium (4–20 min), long (>20 min).")],
    fields: [F("results[].title", "string", "Video başlığı.", "Video title."), F("results[].duration", "string", "Süre (ör. 7:56).", "Duration (e.g. 7:56)."),
      F("results[].publisher", "string", "Kanal.", "Channel."), F("results[].views", "integer", "İzlenme.", "Views.")],
    sample: `{ "results": [ { "title": "Kapadokya Balon Turu 4K", "duration": "7:56",
  "publisher": "Kapadokya Sayfası", "views": 92255 } ] }`,
  },
  {
    id: "news", path: "/search/news", title: { tr: "Haberler", en: "News" },
    summary: { tr: "Güncel haberler; son 48 saatin haberleri en yeniden eskiye.", en: "Recent news; the last 48 hours newest first." },
    params: [P("q", "string", "Arama sorgusu.", "The search query.", true), ...COMMON, P("sort", "string", "relevance veya newest.", "relevance or newest.")],
    fields: [F("results[].title", "string", "Haber başlığı.", "Headline."), F("results[].source", "string", "Yayıncı.", "Publisher."),
      F("results[].date", "string", "ISO 8601 zaman damgası.", "ISO 8601 timestamp."), F("results[].thumbnail", "string", "Haber görseli.", "Story image.")],
    sample: `{ "results": [ { "title": "…", "source": "Hürriyet", "date": "2026-11-21T14:23:00+00:00" } ] }`,
  },
  {
    id: "suggest", path: "/suggest", title: { tr: "Otomatik tamamlama", en: "Autocomplete" },
    summary: { tr: "Yazılırken öneriler. NDJSON akışı: önce hızlı liste, ardından birleştirilmiş son liste gelir.", en: "Suggestions while typing. NDJSON stream: a fast list first, then the merged final list." },
    params: [P("q", "string", "Yazılan metin.", "Text typed so far.", true)],
    fields: [F("type", "string", "initial veya refined.", "initial or refined."), F("suggestions", "string[]", "Öneriler.", "Suggestions.")],
    sample: `{"type": "initial", "suggestions": ["istanbul hava durumu", "istanbul üniversitesi"]}`,
  },
  {
    id: "favicon", path: "/favicon", title: { tr: "Site ikonu", en: "Favicon" },
    summary: { tr: "Bir sitenin ikonunu görsel olarak döndürür; ikon yoksa baş harfli bir ikon.", en: "Returns a site's icon as an image; a letter icon if it has none." },
    params: [P("url", "string", "Site adresi veya alan adı.", "Site URL or domain.", true),
      P("metadata", "boolean", "true ise görsel yerine JSON (ikon adresi, ana renk).", "If true, JSON instead of the image (icon URL, main colour).")],
    fields: [F("(image)", "binary", "PNG/ICO/SVG görsel; 7 gün önbelleğe alınabilir.", "PNG/ICO/SVG image; cacheable for 7 days.")],
    sample: `curl -o icon.png "${BASE}/favicon?url=github.com"`,
  },
];

const SECTIONS = [
  { id: "overview", tr: "Genel bakış", en: "Overview" },
  { id: "quickstart", tr: "Hızlı başlangıç", en: "Quickstart" },
  { id: "console", tr: "Canlı deneme", en: "Try it" },
  { id: "auth", tr: "Kimlik doğrulama", en: "Authentication" },
  { id: "keys", tr: "API anahtarları", en: "API keys" },
  ...ENDPOINTS.map(e => ({ id: e.id, tr: e.title.tr, en: e.title.en, endpoint: true })),
  { id: "errors", tr: "Hatalar", en: "Errors" },
  { id: "limits", tr: "Limitler ve kullanım", en: "Limits and usage" },
  { id: "submit", tr: "Site gönder", en: "Submit a site" },
];

const ERRORS: [number, string, { tr: string; en: string }][] = [
  [400, "bad_request", { tr: "Eksik veya hatalı parametre.", en: "Missing or invalid parameter." }],
  [401, "invalid_api_key", { tr: "Gönderilen anahtar geçersiz veya iptal edilmiş.", en: "The key sent is invalid or revoked." }],
  [403, "forbidden", { tr: "İstek engellendi (şüpheli istek).", en: "Request blocked (suspicious request)." }],
  [429, "too_many_requests", { tr: "İstek sınırı aşıldı; kısa bir süre bekleyip tekrar deneyin.", en: "Rate limit exceeded; wait a moment and retry." }],
  [500, "server_error", { tr: "Sunucu hatası; tekrar deneyin.", en: "Server error; retry." }],
];

function fmtDate(iso: string | null, lang: string) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" }); } catch { return iso.slice(0, 10); }
}

export default function DocsPage() {
  const { t, lang } = useTranslation();
  const L = (o: { tr: string; en: string }) => (lang === "tr" ? o.tr : o.en);
  const [active, setActive] = useState("overview");
  const [me, setMe] = useState<Account | null | undefined>(undefined);
  const [keys, setKeys] = useState<DevKey[]>([]);
  const [newName, setNewName] = useState("");
  const [fresh, setFresh] = useState<DevKey | null>(null);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [lang3, setLang3] = useState<"curl" | "Python" | "JavaScript">("curl");
  // live console
  const [cEndpoint, setCEndpoint] = useState(ENDPOINTS[0]);
  const [cQuery, setCQuery] = useState("istanbul");
  const [cOut, setCOut] = useState<string>("");
  const [cMeta, setCMeta] = useState<string>("");
  const [cBusy, setCBusy] = useState(false);
  const [siteUrl, setSiteUrl] = useState("");
  const [siteMsg, setSiteMsg] = useState<string | null>(null);

  useEffect(() => {
    getMe().then(u => { setMe(u); if (u) listKeys().then(setKeys).catch(() => setKeys([])); });
  }, []);

  // Highlight the section in view.
  useEffect(() => {
    const obs = new IntersectionObserver(entries => {
      const vis = entries.filter(e => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (vis[0]) setActive(vis[0].target.id);
    }, { rootMargin: "-20% 0px -70% 0px" });
    SECTIONS.forEach(s => { const el = document.getElementById(s.id); if (el) obs.observe(el); });
    return () => obs.disconnect();
  }, []);

  const samples = useMemo(() => ({
    curl: `curl "${BASE}/search?q=istanbul&region=tr" \\\n  -H "X-Rover-Key: rvr_YOUR_KEY"`,
    Python: `import requests\n\nr = requests.get(\n    "${BASE}/search",\n    params={"q": "istanbul", "region": "tr"},\n    headers={"X-Rover-Key": "rvr_YOUR_KEY"},\n    timeout=10,\n)\nfor item in r.json()["results"]:\n    print(item["title"], item["url"])`,
    JavaScript: `const res = await fetch("${BASE}/search?q=istanbul&region=tr", {\n  headers: { "X-Rover-Key": "rvr_YOUR_KEY" },\n});\nconst { results } = await res.json();\nresults.forEach(r => console.log(r.title, r.url));`,
  }), []);

  const runConsole = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cQuery.trim()) return;
    setCBusy(true);
    setCOut("");
    const param = cEndpoint.id === "favicon" ? "url" : "q";
    const extra = cEndpoint.id === "favicon" ? "&metadata=true" : "";
    const url = `${API_BASE_URL}${cEndpoint.path}?${param}=${encodeURIComponent(cQuery.trim())}${extra}`;
    const t0 = performance.now();
    try {
      const res = await fetch(url);
      const text = await res.text();
      const ms = Math.round(performance.now() - t0);
      let pretty = text;
      try {
        const lines = text.trim().split("\n");
        pretty = lines.length > 1 ? lines.map(l => JSON.stringify(JSON.parse(l), null, 2)).join("\n") : JSON.stringify(JSON.parse(text), null, 2);
      } catch { }
      setCMeta(`${res.status} · ${ms} ms`);
      setCOut(pretty.length > 6000 ? pretty.slice(0, 6000) + "\n…" : pretty);
    } catch {
      setCMeta("network error");
    }
    setCBusy(false);
  };

  const onCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setKeyError(null);
    try {
      const k = await createKey(newName.trim() || "Default");
      setFresh(k); setNewName(""); setKeys(await listKeys());
    } catch (err) {
      const code = `acct_err_${(err as Error).message}`;
      setKeyError(t(code) === code ? (err as Error).message : t(code));
    }
  };

  const onRevoke = async (id: number) => {
    if (!window.confirm(t("dev2_revoke_confirm"))) return;
    await revokeKey(id).catch(() => null);
    setKeys(await listKeys().catch(() => []));
    if (fresh?.id === id) setFresh(null);
  };

  const onSubmitSite = async (e: React.FormEvent) => {
    e.preventDefault();
    setSiteMsg(null);
    try {
      const res = await fetch(API.submitUrl, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: siteUrl.trim() }) });
      const data = await res.json().catch(() => ({}));
      setSiteMsg(res.ok ? t("dev2_site_ok") : (data.detail || t("dev2_site_fail")));
      if (res.ok) setSiteUrl("");
    } catch { setSiteMsg(t("dev2_site_fail")); }
  };

  const H2 = ({ id, children }: { id: string; children: React.ReactNode }) => (
    <h2 id={id} className="scroll-mt-20 text-[22px] font-semibold text-white pt-14 first:pt-0">{children}</h2>
  );

  return (
    <DocShell section={t("docs_nav_title")} wide>
      <div className="grid gap-10 lg:grid-cols-[200px_minmax(0,1fr)] xl:grid-cols-[200px_minmax(0,1fr)_180px]">
        {/* Section nav */}
        <aside className="hidden lg:block">
          <nav className="sticky top-6 space-y-0.5 text-[13px]">
            {SECTIONS.map(s => (
              <a key={s.id} href={`#${s.id}`}
                className={clsx("block rounded-md px-2.5 py-1.5 transition-colors", "endpoint" in s && "pl-5 font-mono text-[12px]",
                  active === s.id ? "bg-white/[0.06] text-white" : "text-gray-500 hover:text-gray-200")}>
                {"endpoint" in s ? ENDPOINTS.find(e => e.id === s.id)!.path : L(s)}
              </a>
            ))}
          </nav>
        </aside>

        <article className="min-w-0 max-w-3xl">
          <section id="overview" className="scroll-mt-20">
            <p className="text-[13px] text-blue-400 font-medium">Rover API · v1</p>
            <h1 className="mt-2 text-[34px] leading-tight font-semibold text-white">{t("dev2_title")}</h1>
            <p className="mt-3 text-[16px] leading-relaxed text-gray-400">{t("dev2_intro")}</p>
            <dl className="mt-8 grid grid-cols-2 sm:grid-cols-4 gap-px rounded-lg overflow-hidden border border-white/[0.08] bg-white/[0.08]">
              {[
                [lang === "tr" ? "Taban adres" : "Base URL", "roversurf.com/api"],
                [lang === "tr" ? "Biçim" : "Format", "JSON · NDJSON"],
                [lang === "tr" ? "Kimlik" : "Auth", "X-Rover-Key"],
                [lang === "tr" ? "Tekrarlanan arama" : "Repeat search", "~2 ms"],
              ].map(([k, v]) => (
                <div key={k} className="bg-[#0b0b0c] px-4 py-3">
                  <dt className="text-[12px] text-gray-500">{k}</dt>
                  <dd className="mt-1 text-[14px] text-gray-100 font-mono truncate">{v}</dd>
                </div>
              ))}
            </dl>
          </section>

          <H2 id="quickstart">{t("dev2_quickstart")}</H2>
          <ol className="mt-4 space-y-3 text-[15px] text-gray-300">
            {[1, 2, 3].map(n => (
              <li key={n} className="flex gap-3">
                <span className="mt-0.5 h-6 w-6 shrink-0 rounded-full border border-white/[0.15] text-[12px] text-gray-400 inline-flex items-center justify-center">{n}</span>
                <span>{t(`dev2_step_${n}`)}</span>
              </li>
            ))}
          </ol>
          <div className="mt-5 flex gap-1 text-[13px]">
            {(["curl", "Python", "JavaScript"] as const).map(k => (
              <button key={k} onClick={() => setLang3(k)} className={clsx("h-8 px-3 rounded-md", lang3 === k ? "bg-white/[0.08] text-white" : "text-gray-400 hover:text-white")}>{k}</button>
            ))}
          </div>
          <div className="mt-2"><CodeBlock code={samples[lang3]} label={lang3} /></div>

          <H2 id="console">{lang === "tr" ? "Canlı deneme" : "Try it"}</H2>
          <p className="mt-2 text-[15px] text-gray-400">{lang === "tr" ? "Gerçek API'ye istek atar; cevabı ve süresini gösterir." : "Calls the real API and shows the response and its timing."}</p>
          <form onSubmit={runConsole} className="mt-4 flex flex-wrap gap-2">
            <select value={cEndpoint.id} onChange={e => setCEndpoint(ENDPOINTS.find(x => x.id === e.target.value)!)}
              className="h-10 rounded-md bg-[#111113] border border-white/[0.12] px-3 text-[13px] font-mono text-gray-200">
              {ENDPOINTS.map(e => <option key={e.id} value={e.id}>GET {e.path}</option>)}
            </select>
            <input value={cQuery} onChange={e => setCQuery(e.target.value)} placeholder={cEndpoint.id === "favicon" ? "github.com" : "q"}
              className="h-10 flex-1 min-w-[200px] rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white focus:outline-none focus:border-white/30" />
            <button disabled={cBusy} className="h-10 px-5 rounded-md bg-white text-[#0b0b0c] text-[14px] font-medium hover:bg-gray-200 disabled:opacity-50">{cBusy ? "…" : (lang === "tr" ? "Gönder" : "Send")}</button>
          </form>
          {(cOut || cMeta) && (
            <div className="mt-3 rounded-lg border border-white/[0.08] bg-[#111113] overflow-hidden">
              <div className="px-4 h-9 flex items-center border-b border-white/[0.06] text-[12px] font-mono text-gray-400">{cMeta}</div>
              <pre className="px-4 py-3 max-h-[420px] overflow-auto text-[12.5px] leading-relaxed text-gray-200 font-mono">{cOut}</pre>
            </div>
          )}

          <H2 id="auth">{lang === "tr" ? "Kimlik doğrulama" : "Authentication"}</H2>
          <p className="mt-3 text-[15px] leading-relaxed text-gray-400">
            {lang === "tr"
              ? "Anahtarınızı her istekte X-Rover-Key başlığıyla (veya Authorization: Bearer ile) gönderin. Anahtarsız istekler de çalışır, ancak anahtarla yapılan istekler hesabınızda sayılır ve geçersiz bir anahtar 401 döner."
              : "Send your key in the X-Rover-Key header (or Authorization: Bearer) with every request. Requests without a key also work, but keyed requests are counted on your account and an invalid key returns 401."}
          </p>
          <div className="mt-4"><CodeBlock code={`X-Rover-Key: rvr_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`} label="HTTP" /></div>
          <p className="mt-3 text-[14px] text-gray-500">{t("dev2_auth_note")}</p>

          <H2 id="keys">{t("api_keys_label")}</H2>
          <p className="mt-2 text-[15px] text-gray-400">
            {lang === "tr" ? "Anahtarlarınızı Geliştiriciler sayfasından oluşturup yönetebilirsiniz." : "Create and manage your keys on the Developers page."}{" "}
            <Link href="/developers#keys" className="text-gray-200 underline underline-offset-4 hover:text-white">{t("developers")} →</Link>
          </p>

          {ENDPOINTS.map(ep => (
            <section key={ep.id}>
              <H2 id={ep.id}>{L(ep.title)}</H2>
              <div className="mt-3 inline-flex items-center gap-2 rounded-md border border-white/[0.08] bg-[#111113] px-3 h-9 font-mono text-[13px]">
                <span className="text-emerald-400">GET</span><span className="text-gray-200">/api{ep.path}</span>
              </div>
              <p className="mt-3 text-[15px] leading-relaxed text-gray-400">{L(ep.summary)}</p>
              <h3 className="mt-6 text-[14px] font-medium text-white">{lang === "tr" ? "Parametreler" : "Parameters"}</h3>
              <div className="mt-2 rounded-lg border border-white/[0.08] divide-y divide-white/[0.05]">
                {ep.params.map(p => (
                  <div key={p.name} className="px-4 py-2.5 grid gap-1 sm:grid-cols-[170px_minmax(0,1fr)] text-[14px]">
                    <div className="font-mono text-[13px]">
                      <span className="text-gray-100">{p.name}</span> <span className="text-gray-500">{p.type}</span>
                      {p.required && <span className="ml-1.5 text-[11px] text-amber-300">{lang === "tr" ? "zorunlu" : "required"}</span>}
                    </div>
                    <div className="text-gray-400">{L(p.desc)}</div>
                  </div>
                ))}
              </div>
              <h3 className="mt-6 text-[14px] font-medium text-white">{lang === "tr" ? "Yanıt alanları" : "Response fields"}</h3>
              <div className="mt-2 rounded-lg border border-white/[0.08] divide-y divide-white/[0.05]">
                {ep.fields.map(f => (
                  <div key={f.name} className="px-4 py-2.5 grid gap-1 sm:grid-cols-[210px_minmax(0,1fr)] text-[14px]">
                    <div className="font-mono text-[13px]"><span className="text-gray-100">{f.name}</span> <span className="text-gray-500">{f.type}</span></div>
                    <div className="text-gray-400">{L(f.desc)}</div>
                  </div>
                ))}
              </div>
              <div className="mt-4"><CodeBlock code={ep.sample} label={t("dev2_response")} /></div>
            </section>
          ))}

          <H2 id="errors">{lang === "tr" ? "Hatalar" : "Errors"}</H2>
          <p className="mt-2 text-[15px] text-gray-400">{lang === "tr" ? "Hatalar HTTP durum kodu ve {\"detail\": \"kod\"} gövdesiyle döner." : "Errors come back with an HTTP status and a {\"detail\": \"code\"} body."}</p>
          <div className="mt-4 rounded-lg border border-white/[0.08] divide-y divide-white/[0.05]">
            {ERRORS.map(([code, name, d]) => (
              <div key={code} className="px-4 py-2.5 grid gap-1 sm:grid-cols-[70px_190px_minmax(0,1fr)] text-[14px]">
                <span className="font-mono text-gray-100">{code}</span><span className="font-mono text-[13px] text-gray-400">{name}</span><span className="text-gray-400">{L(d)}</span>
              </div>
            ))}
          </div>

          <H2 id="limits">{lang === "tr" ? "Limitler ve kullanım" : "Limits and usage"}</H2>
          <div className="mt-4 grid gap-6 sm:grid-cols-3">
            {[1, 2, 3].map(n => (
              <div key={n}>
                <h3 className="text-[15px] font-medium text-white">{t(`dev2_limit_${n}_title`)}</h3>
                <p className="mt-2 text-[14px] leading-relaxed text-gray-400">{t(`dev2_limit_${n}_text`)}</p>
              </div>
            ))}
          </div>

          <H2 id="submit">{t("add_site_title")}</H2>
          <p className="mt-2 text-[15px] text-gray-400">{t("add_site_desc")}</p>
          <form onSubmit={onSubmitSite} className="mt-4 flex flex-wrap gap-2">
            <input value={siteUrl} onChange={e => setSiteUrl(e.target.value)} type="url" required placeholder="https://example.com"
              className="h-9 flex-1 min-w-[240px] rounded-md bg-transparent border border-white/[0.12] px-3 text-[14px] text-white placeholder:text-gray-600 focus:outline-none focus:border-white/30" />
            <button className="h-9 px-4 rounded-md border border-white/[0.12] text-[14px] text-gray-200 hover:bg-white/[0.05]">{t("add_site_button")}</button>
          </form>
          {siteMsg && <p className="mt-3 text-[14px] text-gray-300">{siteMsg}</p>}
        </article>

        {/* On this page (endpoints) */}
        <aside className="hidden xl:block">
          <div className="sticky top-6 text-[12px]">
            <p className="text-gray-500 mb-2">{lang === "tr" ? "Uç noktalar" : "Endpoints"}</p>
            {ENDPOINTS.map(e => (
              <a key={e.id} href={`#${e.id}`} className={clsx("block py-1 font-mono", active === e.id ? "text-white" : "text-gray-500 hover:text-gray-300")}>{e.path}</a>
            ))}
          </div>
        </aside>
      </div>
    </DocShell>
  );
}
