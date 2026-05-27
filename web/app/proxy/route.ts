import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
  return handleProxy(request);
}

export async function POST(request: NextRequest) {
  return handleProxy(request);
}

async function handleProxy(request: NextRequest) {
  const searchParams = request.nextUrl.searchParams;
  let targetUrl = searchParams.get('url');

  // İlk açılışta Next.js Rewrite üzerinden geliyorsa URL'yi doğrudan path'ten kurtar
  if (!targetUrl && request.nextUrl.pathname.startsWith('/~/sj/default/')) {
    targetUrl = request.nextUrl.pathname.substring('/~/sj/default/'.length) + request.nextUrl.search;
    // Next.js path içindeki ardışık slash'leri (//) teke düşürür, bunu düzeltelim:
    if (targetUrl.startsWith('https:/') && !targetUrl.startsWith('https://')) {
      targetUrl = targetUrl.replace('https:/', 'https://');
    } else if (targetUrl.startsWith('http:/') && !targetUrl.startsWith('http://')) {
      targetUrl = targetUrl.replace('http:/', 'http://');
    }
  }

  console.log(`[PROXY] Incoming request for: ${targetUrl}`);

  if (!targetUrl || targetUrl === '') {
    return new NextResponse('Missing URL', { status: 400 });
  }

  try {
    const targetObj = new URL(targetUrl);

    // 1. Sadece GÜVENLİ başlıkları (headers) Next.js'den dışarıya aktarıyoruz.
    const safeHeadersToForward = ['accept', 'accept-language', 'content-type']; // user-agent kaldırıldı, zorunlu spoof edilecek
    const headers = new Headers();
    
    for (const key of safeHeadersToForward) {
      const val = request.headers.get(key);
      if (val) headers.set(key, val);
    }

    // Origin başlığını sadece orijinal istekte varsa yolla (GET isteklerini bozmamak için)
    if (request.headers.has('origin')) {
      headers.set('origin', targetObj.origin);
    }
    headers.set('referer', targetObj.origin + '/');
    
    // Tarayıcı parmak izini (User-Agent) anonimleştirmek için her zaman standart bir Windows Chrome profili kullanıyoruz.
    headers.set('user-agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36');

    console.log(`[PROXY] Fetching: ${targetUrl}`);
    console.log(`[PROXY] Headers:`, Object.fromEntries(headers.entries()));

    const fetchOptions: RequestInit = {
      method: request.method,
      headers,
      redirect: 'follow',
      signal: request.signal,
    };

    if (request.method !== 'GET' && request.method !== 'HEAD') {
      const arrayBuffer = await request.arrayBuffer();
      if (arrayBuffer.byteLength > 0) {
        fetchOptions.body = arrayBuffer;
      }
    }

    const response = await fetch(targetUrl, fetchOptions);
    console.log(`[PROXY] Response Status: ${response.status} from ${targetUrl}`);

    const finalUrl = response.url || targetUrl;
    const finalObj = new URL(finalUrl);

    const responseHeaders = new Headers(response.headers);
    
    // Güvenlik, sıkıştırma ve ÇEREZ başlıklarını temizle
    const headersToDelete = [
      'x-frame-options', 'content-security-policy', 'content-security-policy-report-only',
      'cross-origin-opener-policy', 'cross-origin-embedder-policy', 'cross-origin-resource-policy',
      'content-encoding', 'content-length', 'transfer-encoding', 'strict-transport-security',
      'set-cookie' // Çerez sızıntılarını ve Cloudflare 8KB sınır aşımı 502 hatasını engeller
    ];
    headersToDelete.forEach(h => responseHeaders.delete(h));
    
    responseHeaders.set('referrer-policy', 'unsafe-url');
    responseHeaders.set('access-control-allow-origin', '*');
    responseHeaders.set('access-control-allow-methods', 'GET, POST, OPTIONS, HEAD');
    responseHeaders.set('access-control-allow-headers', '*');
    responseHeaders.set('access-control-expose-headers', '*');

    const contentType = responseHeaders.get('content-type') || '';
    let finalStatus = response.status;
    if (finalStatus < 200 || finalStatus > 599) {
      console.log(`[PROXY] Clamping invalid status code ${finalStatus} to 500`);
      finalStatus = 500;
    }

    if (contentType.includes('text/html')) {
      let html = await response.text();
      
      // HTML içindeki CSP meta etiketlerini temizle (Western Digital gibi siteler için)
      html = html.replace(/<meta[^>]*http-equiv=["']?Content-Security-Policy["']?[^>]*>/gi, '');
      
      const baseUrl = finalObj.origin + finalObj.pathname;
      const baseOrigin = finalObj.origin;
      const baseTag = `<base href="/~/sj/default/${baseUrl}" />`;
      // DOM Kaçaklarını (JavaScript Leaks) engellemek için sahte çevre değişkenleri enjekte ediyoruz
      const spoofScript = `<script>
        // Anti-Bot ve Cloudflare Turnstile Atlatma Maskeleri
        Object.defineProperty(navigator, 'webdriver', { get: () => false, configurable: true });
        Object.defineProperty(navigator, 'languages', { get: () => ['tr-TR', 'tr', 'en-US', 'en'], configurable: true });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5], configurable: true });
        
        // Domain spoofing (Cloudflare'i kandırmak için)
        try {
          Object.defineProperty(document, 'domain', { get: () => '${finalObj.hostname}', configurable: true });
          Object.defineProperty(document, 'URL', { get: () => '${finalUrl}', configurable: true });
          Object.defineProperty(document, 'documentURI', { get: () => '${finalUrl}', configurable: true });
          Object.defineProperty(document, 'referrer', { get: () => '${finalObj.origin}/', configurable: true });
        } catch(e) {}

        // Orijinal Fetch ve XHR araya girerek Cloudflare cdn-cgi isteklerini zorla yönlendir
        const originalFetch = window.fetch;
        window.fetch = async function() {
          if (arguments[0] && typeof arguments[0] === 'string' && arguments[0].startsWith('/cdn-cgi/')) {
            arguments[0] = '/~/sj/default/${finalObj.origin}' + arguments[0];
          }
          return originalFetch.apply(this, arguments);
        };

        try { window.localStorage.clear(); window.sessionStorage.clear(); } catch(e){}
      </script>`;
      html = html.replace(/<head>/i, `<head>\n${spoofScript}\n${baseTag}`);
      
      html = html.replace(/(href|src|action)\s*=\s*(["'])\/(?!\/)([^"']*)\2/gi, `$1=$2/~/sj/default/${baseOrigin}/$3$2`);
      html = html.replace(/(href|src|action)\s*=\s*(["'])(https?:\/\/[^"']+)\2/gi, `$1=$2/~/sj/default/$3$2`);
      
      return new NextResponse(html, {
        status: finalStatus,
        headers: responseHeaders
      });
    }

    return new NextResponse(response.body, {
      status: finalStatus,
      headers: responseHeaders
    });
  } catch (error) {
    console.error(`[PROXY] Fetch Failed for ${targetUrl}:`, error);
    return new NextResponse(`Proxy Error: ${(error as Error).message}\nTarget: ${targetUrl}`, { 
      status: 500,
      headers: { 'Access-Control-Allow-Origin': '*' }
    });
  }
}
