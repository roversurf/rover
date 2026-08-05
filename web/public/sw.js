const PROXY_PREFIX = '/~/sj/default/';
let lastProxyOrigin = '';
let mainProxyOrigin = '';
function proxyFetch(event, apiUrl, request) {
  let bodyPromise = Promise.resolve(undefined);
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    bodyPromise = request.blob();
  }

  event.respondWith(
    bodyPromise.then(body => {
      const options = {
        method: request.method,
        headers: request.headers,
        body: body,
        redirect: request.redirect
      };

      if (request.mode === 'cors' || request.mode === 'no-cors') {
        options.mode = 'cors';
      }

      const isMainPage = request.mode === 'navigate';

      if (isMainPage) {
        self.clients.matchAll({ includeUncontrolled: true }).then(clients => {
          clients.forEach(client => client.postMessage({ type: 'PROXY_PROGRESS', step: 2, prog: 40 }));
        });
      }

      return fetch(apiUrl, options).then(response => {
        if (isMainPage) {
          self.clients.matchAll({ includeUncontrolled: true }).then(clients => {
            clients.forEach(client => client.postMessage({ type: 'PROXY_PROGRESS', step: 3, prog: 65 }));
            clients.forEach(client => client.postMessage({ type: 'PROXY_PROGRESS', step: 4, prog: 85 }));
          });
          
          // Arka planda HTML'in tamamen inmesini bekle ve 5. adımı (tamamlanma) tetikle
          const clone = response.clone();
          clone.blob().then(() => {
            self.clients.matchAll({ includeUncontrolled: true }).then(clients => {
              clients.forEach(client => client.postMessage({ type: 'PROXY_PROGRESS', step: 5, prog: 100 }));
            });
          }).catch(() => {});
        }
        return response;
      });
    }).catch(err => {
      return new Response('Nexus Proxy Fetch Error: ' + err.message, {
        status: 500,
        headers: { 'Access-Control-Allow-Origin': '*' }
      });
    })
  );
}

// Service Worker - Chunk Loading and Cache Management
const CACHE_NAME = 'rover-v3.4.3';
const STATIC_CACHE = 'rover-static-v3.4.3';

// Static assets to cache
const STATIC_ASSETS = [
  '/',
  '/manifest.json',
  '/rover-logo.png',
  '/vertex-logo.png',
  '/commandra-logo.png',
  '/ally-logo.png'
];

// Install event
self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

// Activate event
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => {
          if (cacheName !== CACHE_NAME && cacheName !== STATIC_CACHE) {
            return caches.delete(cacheName);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Fetch event - Chunk loading error handling
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  const isProxyReferrer = request.referrer && request.referrer.includes(PROXY_PREFIX);

  const isInternalAppRoute = ['/_next/', '/api/', '/favicon', '/anonymous', '/proxy', '/roveric', '/search'].some(p => url.pathname.startsWith(p)) || url.pathname === '/' || /\.(png|jpe?g|svg|gif|ico|json|txt|woff2?)$/i.test(url.pathname);

  if (url.origin !== location.origin && !isProxyReferrer && !url.pathname.startsWith(PROXY_PREFIX)) {
    return;
  }

  // --- NEXUS PROXY LOGIC START ---
  if (request.mode === 'navigate' && !url.pathname.startsWith(PROXY_PREFIX) && !isProxyReferrer) {
    if (isInternalAppRoute && url.origin === location.origin) {
      lastProxyOrigin = '';
      mainProxyOrigin = '';
    }
  }

  if (!isProxyReferrer) {
    if (url.origin === location.origin && (url.pathname.startsWith('/_next/') || url.pathname === '/')) {
      // Normal isteklerin aşağıda işlenmesine izin ver
    }
  }

  if (url.pathname.startsWith(PROXY_PREFIX)) {
    let targetStr = url.pathname.slice(PROXY_PREFIX.length) + url.search;

    if (targetStr.startsWith('http:/') && !targetStr.startsWith('http://')) {
      targetStr = targetStr.replace('http:/', 'http://');
    } else if (targetStr.startsWith('https:/') && !targetStr.startsWith('https://')) {
      targetStr = targetStr.replace('https:/', 'https://');
    }

    if (targetStr.startsWith('http')) {
      try {
        if (request.mode === 'navigate') {
          lastProxyOrigin = new URL(targetStr).origin;
        }
      } catch (e) { }
    } else if (targetStr.startsWith('//')) {
      targetStr = 'https:' + targetStr;
    } else {
      targetStr = 'https://' + targetStr;
    }

    const apiUrl = `/proxy?url=${encodeURIComponent(targetStr)}`;
    return proxyFetch(event, apiUrl, request);
  }

  let targetUrlStr = '';

  if (isProxyReferrer) {
    if (url.origin === location.origin) {
      if (url.pathname !== '/api/translate/batch') {
        try {
          const refUrl = new URL(request.referrer);
          const baseTargetStr = refUrl.pathname.slice(PROXY_PREFIX.length);
          if (baseTargetStr.startsWith('http')) {
            const baseOrigin = new URL(baseTargetStr).origin;
            targetUrlStr = baseOrigin + url.pathname + url.search;
          }
        } catch (e) { }
      }
    } else {
      targetUrlStr = url.href;
    }
  } else if (mainProxyOrigin || lastProxyOrigin) {
    if (url.origin === location.origin) {
      if (!isInternalAppRoute) {
        targetUrlStr = (mainProxyOrigin || lastProxyOrigin) + url.pathname + url.search;
      }
    } else {
      // Kendi sunucumuz dışına çıkan her istek dış bağlantıdır ve proxy'den geçmelidir
      targetUrlStr = url.href;
    }
  }

  if (targetUrlStr) {
    if (request.mode === 'navigate' && !url.pathname.startsWith(PROXY_PREFIX)) {
      // Eğer bir forma tıklandıysa (Arama vb.), iframe URL'sini proxy formatında tutmak için yönlendir
      const proxiedUrl = `${location.origin}${PROXY_PREFIX}${targetUrlStr}`;
      event.respondWith(Response.redirect(proxiedUrl, 302));
      return;
    }
    const apiUrl = `/proxy?url=${encodeURIComponent(targetUrlStr)}`;
    return proxyFetch(event, apiUrl, request);
  }
  // --- NEXUS PROXY LOGIC END ---

  // Block Cloudflare Insights and other tracking scripts
  if (url.hostname.includes('cloudflareinsights.com') ||
    url.pathname.includes('beacon.min.js') ||
    url.hostname.includes('google-analytics.com') ||
    url.hostname.includes('googletagmanager.com')) {
    event.respondWith(new Response('', { status: 204 }));
    return;
  }

  // CRITICAL: Don't intercept external favicon/image requests
  if (url.origin !== self.location.origin) {
    return; // Let browser handle external requests directly
  }

  // Special handling for Next.js chunk files — Network-first to prevent stale JS
  if (url.pathname.includes('/_next/static/chunks/')) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          // Cache successful response for offline fallback only
          if (response.ok) {
            const responseClone = response.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return response;
        })
        .catch(() => {
          // Only use cache as offline fallback (network failed)
          return caches.match(request).then((cachedResponse) => {
            if (cachedResponse) {
              return cachedResponse;
            }
            return caches.match('/');
          });
        })
    );
    return;
  }

  // Font preload optimization
  if (url.pathname.includes('/_next/static/media/') && url.pathname.includes('.woff2')) {
    event.respondWith(
      caches.match(request).then((response) => {
        if (response) {
          return response;
        }
        return fetch(request).then((response) => {
          if (response.ok) {
            const responseClone = response.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return response;
        });
      })
    );
    return;
  }

  // Favicon requests - bypass SW completely, let browser handle
  if (url.pathname.includes('/favicon') || url.pathname.endsWith('.ico')) {
    return; // Don't intercept, let browser fetch directly
  }

  // API requests - NEVER intercept, always go to network directly
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/api')) {
    return; // Let browser handle API calls directly
  }

  // Navigation requests (HTML pages) - NEVER intercept, always go to server
  if (request.mode === 'navigate') {
    return; // Let browser handle page navigation directly
  }

  // Normal cache strategy for static assets only (images, CSS, JS not covered above)
  if (request.method === 'GET') {
    event.respondWith(
      caches.match(request)
        .then((response) => {
          if (response) {
            return response;
          }
          return fetch(request).then((response) => {
            if (response.ok && url.origin === location.origin) {
              const responseClone = response.clone();
              caches.open(CACHE_NAME).then((cache) => {
                cache.put(request, responseClone);
              });
            }
            return response;
          });
        })
    );
  }
});

// Message handling
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SET_MAIN_ORIGIN') {
    mainProxyOrigin = event.data.origin;
  }

  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }

  if (event.data && event.data.type === 'CLEAR_CACHE') {
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => caches.delete(cacheName))
      );
    }).then(() => {
      event.ports[0].postMessage({ success: true });
    });
  }
});
