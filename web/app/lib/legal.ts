// Privacy policy and terms. Written from what the code actually does
// (what is sent where, what is stored). Turkish and English; other
// interface languages show the English text.
//
// Owner TODO before publishing as final: data controller details
// (registered name/address), a contact e-mail (NEXT_PUBLIC_CONTACT_EMAIL),
// retention periods, governing law. Have these reviewed for KVKK/GDPR.

export type LegalDoc = { title: string; updated: string; intro: string; sections: { id: string; h: string; p: string[] }[] };

const UPDATED = { tr: "21 Kasım 2026", en: "November 21, 2026" };

export const PRIVACY: Record<"tr" | "en", LegalDoc> = {
  tr: {
    title: "Gizlilik Politikası",
    updated: UPDATED.tr,
    intro: "Bu sayfa, Rover'ı kullandığınızda hangi bilgilerin işlendiğini, nereye gönderildiğini ve neyin saklandığını anlatır. Rover, TurcoLabs tarafından geliştirilir.",
    sections: [
      { id: "aramalar", h: "Aramalarınız", p: [
        "Bir arama yaptığınızda sorgunuz, sonuçları getirmek için arama sağlayıcılarına iletilir: Brave Search API, SerpAPI (Google ve Yandex sonuçları için), Bing, DuckDuckGo, Yahoo, Startpage, Ecosia ve benzeri kaynaklar. Bu sağlayıcılara sizin IP adresiniz değil, Rover sunucusunun adresi gider.",
        "Aynı sorguyu tekrar aranınca hızlı yanıt verebilmek için sorgu metni ve bulunan sonuçlar önbellekte tutulur. Önbellek kaydı kişiye bağlı değildir: kimin aradığı değil, neyin arandığı saklanır.",
      ]},
      { id: "yapay-zeka", h: "Yapay zekâ özetleri", p: [
        "Commandra özeti, 'İlgili sorular' ve çeviri özellikleri, sorgunuzu ve ilgili arama sonuçlarının kısa metinlerini bir dil modeli sağlayıcısına gönderir (Groq, Google Gemini, OpenRouter veya fal.ai). Üretilen cevaplar, aynı soruya tekrar hızlı yanıt vermek için önbellekte tutulur.",
        "Yapay zekâ cevapları hatalı olabilir; önemli kararlar için kaynaklara bakın.",
      ]},
      { id: "kayitlar", h: "Sunucu kayıtları", p: [
        "Kötüye kullanımı engellemek ve hataları bulmak için isteklerin teknik kayıtları tutulur: istek yapılan adres, sorgu, IP adresi, tarayıcının gönderdiği teknik parametreler ve zaman bilgisi. IP adresi, istek sınırlarını uygulamak ve saldırıları engellemek için de kullanılır.",
        "Bir sonuca tıkladığınızda, sonuçların sıralamasını iyileştirmek için sorgu ve tıklanan adres kaydedilir; bu kayıt hesabınızla ilişkilendirilmez.",
      ]},
      { id: "hesap", h: "Hesabınız ve API anahtarlarınız", p: [
        "Hesap açarsanız e-posta adresiniz, isteğe bağlı adınız ve parolanızın tek yönlü özeti (scrypt) saklanır. Parolanızın kendisi hiçbir yerde tutulmaz.",
        "Giriş yaptığınızda tarayıcınıza yalnızca oturum için bir çerez (rover_session) yerleştirilir. Bu çerez JavaScript tarafından okunamaz; sunucuda yalnızca özeti tutulur. Oturumun açıldığı IP adresi ve tarayıcı bilgisi, hesabınızın güvenliği için oturumla birlikte saklanır.",
        "Oluşturduğunuz API anahtarlarının yalnızca özeti ve ilk birkaç karakteri saklanır; anahtarın tamamı yalnızca oluşturulduğu anda size gösterilir. Her anahtar için son kullanım zamanı ve istek sayısı tutulur.",
      ]},
      { id: "cihaz", h: "Cihazınızda tutulanlar", p: [
        "Ayarlarınız, arama geçmişiniz, kısayollarınız ve bazı önbellekler tarayıcınızın yerel depolamasında (localStorage) durur ve sunucuya gönderilmez. Kişiselleştirilmiş sıralama açıksa, sık ziyaret ettiğiniz adresler arama isteğiyle birlikte gönderilir ve yalnızca o aramanın sıralamasında kullanılır.",
        "Bu bilgileri tarayıcınızın site verilerini temizleyerek silebilirsiniz.",
      ]},
      { id: "ucuncu", h: "Üçüncü taraf hizmetler", p: [
        "Haritalar Mapbox ve OpenStreetMap (Nominatim) ile, bilgi kutuları Wikipedia ve Wikidata ile çalışır. Site ikonları Google, DuckDuckGo ve Yandex'in ikon servislerinden alınıp sunucumuzda saklanır. Bu hizmetlere giden istekler de sunucumuz üzerinden yapılır; harita döşemeleri ise doğrudan tarayıcınızdan Mapbox'a gider.",
        "Rover reklam göstermez ve bilgilerinizi reklam amacıyla kimseyle paylaşmaz.",
      ]},
      { id: "haklar", h: "Haklarınız", p: [
        "Hesabınızla ilgili verilerin bir kopyasını isteyebilir, düzeltilmesini veya silinmesini talep edebilirsiniz. Hesabınızı silmek oturumlarınızı ve API anahtarlarınızı da siler.",
        "Talepleriniz için bizimle iletişime geçin. Bu politika değiştiğinde, güncellenme tarihi bu sayfanın başında değişir.",
      ]},
    ],
  },
  en: {
    title: "Privacy Policy",
    updated: UPDATED.en,
    intro: "This page explains what information is processed when you use Rover, where it is sent and what is stored. Rover is built by TurcoLabs.",
    sections: [
      { id: "searches", h: "Your searches", p: [
        "When you search, your query is sent to search providers to fetch results: Brave Search API, SerpAPI (for Google and Yandex results), Bing, DuckDuckGo, Yahoo, Startpage, Ecosia and similar sources. These providers see the Rover server's address, not yours.",
        "To answer repeated queries quickly, the query text and its results are cached. Cache entries are not tied to a person: we store what was searched, not who searched it.",
      ]},
      { id: "ai", h: "AI summaries", p: [
        "The Commandra summary, 'People also ask' and translation send your query and short excerpts of related results to a language model provider (Groq, Google Gemini, OpenRouter or fal.ai). Generated answers are cached so the same question can be answered quickly again.",
        "AI answers can be wrong; check the sources for anything important.",
      ]},
      { id: "logs", h: "Server logs", p: [
        "To prevent abuse and find errors, technical request logs are kept: the endpoint, the query, your IP address, technical parameters sent by the browser and the time. The IP address is also used to apply rate limits and block attacks.",
        "When you click a result, the query and the clicked address are recorded to improve ranking. This record is not linked to your account.",
      ]},
      { id: "account", h: "Your account and API keys", p: [
        "If you create an account we store your e-mail address, your optional name and a one-way hash of your password (scrypt). Your password itself is never stored.",
        "When you sign in, your browser gets one session cookie (rover_session). JavaScript cannot read it and the server only keeps its hash. The IP address and browser that opened the session are stored with it for your account's security.",
        "For API keys you create, only a hash and the first few characters are stored; the full key is shown to you once, when it is created. We record when each key was last used and how many requests it made.",
      ]},
      { id: "device", h: "Stored on your device", p: [
        "Your settings, search history, shortcuts and some caches live in your browser's local storage and are not sent to the server. If personalised ranking is on, your frequently visited addresses are sent with a search and used only to rank that search.",
        "You can remove this data by clearing the site data in your browser.",
      ]},
      { id: "third", h: "Third-party services", p: [
        "Maps use Mapbox and OpenStreetMap (Nominatim); knowledge panels use Wikipedia and Wikidata. Site icons are fetched from Google, DuckDuckGo and Yandex icon services and stored on our server. Requests to these services go through our server, except map tiles, which your browser loads from Mapbox directly.",
        "Rover shows no ads and does not share your information with anyone for advertising.",
      ]},
      { id: "rights", h: "Your rights", p: [
        "You can ask for a copy of the data linked to your account, have it corrected or deleted. Deleting your account also deletes your sessions and API keys.",
        "Contact us for any request. When this policy changes, the date at the top of this page changes.",
      ]},
    ],
  },
};

export const TERMS: Record<"tr" | "en", LegalDoc> = {
  tr: {
    title: "Kullanım Koşulları",
    updated: UPDATED.tr,
    intro: "Rover'ı veya Rover API'sini kullanarak bu koşulları kabul etmiş olursunuz. Koşullar sade tutuldu; bir maddeyi anlamadıysanız bize yazın.",
    sections: [
      { id: "hizmet", h: "Hizmet", p: [
        "Rover, birden çok arama kaynağının sonuçlarını bir araya getiren bir arama motorudur. Sonuçlar ve bağlantı verilen sayfalar üçüncü taraflara aittir; içeriklerinden o sayfaların sahipleri sorumludur.",
        "Yapay zekâ özetleri otomatik olarak üretilir ve hatalı ya da eksik olabilir.",
      ]},
      { id: "kullanim", h: "Kabul edilebilir kullanım", p: [
        "Rover'ı yasalara aykırı amaçlarla, başkalarının haklarını ihlal etmek için ya da hizmeti yavaşlatacak, bozacak veya güvenlik önlemlerini aşacak şekilde kullanamazsınız. Otomatik yoğun istekler için web sitesini değil, API'yi kullanın.",
      ]},
      { id: "hesap", h: "Hesaplar", p: [
        "Hesap bilgilerinizin doğruluğundan ve parolanızın gizliliğinden siz sorumlusunuz. Hesabınızın izinsiz kullanıldığını düşünüyorsanız parolanızı değiştirin ve bize bildirin.",
        "Bu koşulları ihlal eden hesapları askıya alabilir veya kapatabiliriz.",
      ]},
      { id: "api", h: "API ve anahtarlar", p: [
        "API anahtarınız size özeldir; paylaşmayın, istemci tarafı koda veya herkese açık depolara koymayın. Sızan bir anahtarı Geliştiriciler sayfasından hemen iptal edin.",
        "API istek sınırlarına tabidir. Sınırları aşan veya hizmeti kötüye kullanan anahtarları uyarmadan iptal edebiliriz. API sonuçlarını kendi ürününüzde gösterirken kaynağın Rover olduğunu belirtin.",
      ]},
      { id: "lisans", h: "Açık kaynak ve markalar", p: [
        "Rover'ın kaynak kodu Mozilla Public License 2.0 (MPL-2.0) ile lisanslanmıştır; kodu bu lisansın şartlarına göre inceleyebilir, değiştirebilir ve dağıtabilirsiniz.",
        "Rover, Roveric, Commandra ve TurcoLabs adları ve logoları bu lisansın kapsamında değildir ve izinsiz kullanılamaz.",
      ]},
      { id: "sorumluluk", h: "Sorumluluk", p: [
        "Rover olduğu gibi sunulur. Hizmetin kesintisiz veya hatasız olacağını garanti etmeyiz. Yasaların izin verdiği ölçüde, hizmetin kullanımından doğan dolaylı zararlardan sorumlu değiliz.",
      ]},
      { id: "degisiklik", h: "Değişiklikler", p: [
        "Hizmeti ve bu koşulları değiştirebiliriz. Önemli değişikliklerde güncellenme tarihi bu sayfanın başında değişir; değişiklikten sonra hizmeti kullanmaya devam etmeniz yeni koşulları kabul ettiğiniz anlamına gelir.",
      ]},
    ],
  },
  en: {
    title: "Terms of Use",
    updated: UPDATED.en,
    intro: "By using Rover or the Rover API you agree to these terms. They are kept short; if something is unclear, write to us.",
    sections: [
      { id: "service", h: "The service", p: [
        "Rover is a search engine that combines results from several search sources. Results and linked pages belong to third parties, who are responsible for their content.",
        "AI summaries are generated automatically and may be wrong or incomplete.",
      ]},
      { id: "use", h: "Acceptable use", p: [
        "Do not use Rover for unlawful purposes, to infringe others' rights, or in a way that slows down, disrupts or bypasses the security of the service. For heavy automated use, use the API, not the website.",
      ]},
      { id: "accounts", h: "Accounts", p: [
        "You are responsible for the accuracy of your account details and for keeping your password secret. If you think your account was used without permission, change your password and tell us.",
        "We may suspend or close accounts that break these terms.",
      ]},
      { id: "api", h: "API and keys", p: [
        "Your API key is personal: don't share it or put it in client-side code or public repositories. Revoke a leaked key right away on the Developers page.",
        "The API is rate limited. We may revoke keys that exceed limits or abuse the service without notice. When you show API results in your product, credit Rover as the source.",
      ]},
      { id: "license", h: "Open source and trademarks", p: [
        "Rover's source code is licensed under the Mozilla Public License 2.0 (MPL-2.0); you may read, change and distribute it under that license.",
        "The names and logos of Rover, Roveric, Commandra and TurcoLabs are not covered by that license and may not be used without permission.",
      ]},
      { id: "liability", h: "Liability", p: [
        "Rover is provided as is. We don't guarantee it will be uninterrupted or error-free. To the extent the law allows, we are not liable for indirect damages arising from using the service.",
      ]},
      { id: "changes", h: "Changes", p: [
        "We may change the service and these terms. For significant changes the date at the top of this page changes; continuing to use the service after a change means you accept the new terms.",
      ]},
    ],
  },
};
